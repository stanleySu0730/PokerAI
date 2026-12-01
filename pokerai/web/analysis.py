"""Validate user-selected spots and analyze them with the existing Hold'em model."""
from collections import OrderedDict
from decimal import Decimal, InvalidOperation
from pathlib import Path
import json
import time
import numpy as np
from pokerai.holdem.cards import card, evaluate, CATEGORIES
from pokerai.holdem.engine import HoldemState, STREET_NAMES, call_pot_odds
from pokerai.holdem.agent import HoldemAdaptiveAgent
from pokerai.holdem.neural import load_holdem_ppo, NeuralPolicy
from pokerai.holdem.opponent import HoldemOpponentModel
from pokerai.holdem.policies import PROFILE_NAMES, decision_probabilities
from pokerai.holdem.sanity import poker_sanity_rules, POKER_SANITY_VERSION
from pokerai.holdem.search import load_blueprint, rollout
from pokerai.holdem.config import DEFAULT_STACK_BB, DEFAULT_CHECKPOINT, DEFAULT_BLUEPRINT, MAX_BET_SIZES, POT_BET_FRACTIONS
from .player_model import parse_player_model
from .ranges import sampled_range
from .comparison import comparison_rows

CHIPS_PER_BB = 1000
ALLOWED_FIELDS = {"hole", "board", "position", "pot_bb", "hero_stack_bb", "opponent_stack_bb",
                  "to_call_bb", "hero_commit_bb", "opponent", "opponent_action", "samples", "depth", "seed", "mode", "player_model"}
OPPONENT_ACTIONS = ("auto", "none", "check", "call", "bet", "raise", "all_in")


def event_action(event):
    """Give an engine action its poker meaning at the time it was made."""
    if event.kind == "call":
        return "check" if event.to_call == 0 else "call"
    if event.kind == "raise":
        if event.raise_to == event.street_contributions[event.player] + event.stacks[event.player]:
            return "all_in"
        return "bet" if event.current_bet == 0 else "raise"
    return event.kind


def validate_opponent_action(obs, selected):
    last = next((event for event in reversed(obs.history)
                 if event.player != obs.player and event.street == obs.street), None)
    actual = event_action(last) if last is not None else "none"
    matches = selected == "auto" or selected == actual
    if last is not None and selected in ("bet", "raise"):
        matches = last.kind == "raise" and (last.current_bet == 0) == (selected == "bet")
    if not matches:
        raise ValueError("The selected opponent action does not match this node: the entered amounts "
                         f"describe {actual.replace('_', ' ')}. Adjust the amount to call, your bet, "
                         "remaining stacks, or position.")
    return actual


def chips(value, label, minimum=0, maximum=2000, *, chips_per_bb=CHIPS_PER_BB):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a number")
    try:
        number = Decimal(str(value))
        if not number.is_finite() or not Decimal(str(minimum)) <= number <= Decimal(str(maximum)):
            raise ValueError(f"{label} must be between {minimum} and {maximum} BB")
        if number != number.quantize(Decimal("0.01")):
            raise ValueError(f"{label} supports up to two decimal places")
        amount = number * chips_per_bb
        if amount != int(amount):
            raise ValueError(f"{label} must be in increments of {1 / chips_per_bb:g} BB")
        return int(amount)
    except InvalidOperation as error:
        raise ValueError(f"{label} must be a number") from error


def integer(value, label, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be an integer from {minimum} to {maximum}")
    return value


def build_observation(payload):
    """Infer the shortest legal current-street sequence matching the input.

    Earlier streets are unspecified and represented by a matched pot. Current
    events are produced by the real betting engine, rather than fabricated
    legality masks. No hidden opponent cards are supplied by the user.
    """
    if not isinstance(payload, dict):
        raise ValueError("The spot must be a JSON object")
    if set(payload) - ALLOWED_FIELDS:
        raise ValueError("Unknown spot fields")
    selected_action = payload.get("opponent_action", "auto")
    if selected_action not in OPPONENT_ACTIONS:
        raise ValueError("Unknown opponent action")
    hole_text, board_text = payload.get("hole"), payload.get("board", [])
    if not isinstance(hole_text, list) or len(hole_text) != 2 or not all(isinstance(c, str) for c in hole_text):
        raise ValueError("Select exactly two hole cards")
    if not isinstance(board_text, list) or len(board_text) not in (0, 3, 4, 5) or not all(isinstance(c, str) for c in board_text):
        raise ValueError("Select 0, 3, 4 or 5 board cards")
    hole, board = tuple(card(c) for c in hole_text), tuple(card(c) for c in board_text)
    if len(set((*hole, *board))) != len(hole) + len(board):
        raise ValueError("A card cannot appear twice in the hand and board")
    position = payload.get("position", "IP")
    if position not in ("IP", "OOP"):
        raise ValueError("Position must be IP or OOP")
    pot = chips(payload.get("pot_bb", 6), "Pot", 0.01, 4000)
    remaining = [chips(payload.get("hero_stack_bb", DEFAULT_STACK_BB - 3), "Your remaining stack", 0.01),
                 chips(payload.get("opponent_stack_bb", DEFAULT_STACK_BB - 3), "Opponent remaining stack")]
    owed = chips(payload.get("to_call_bb", 0), "Amount to call")
    own = chips(payload.get("hero_commit_bb", 0), "Your current-street contribution")
    if remaining[1] == 0 and owed == 0:
        raise ValueError("No betting remains against an all-in opponent when there is nothing to call")
    prior_pot = pot - 2 * own - owed
    if prior_pot < 0:
        raise ValueError("The pot must include both current-street contributions and the opponent's bet")
    street = {0: 0, 3: 1, 4: 2, 5: 3}[len(board)]
    button = 0 if position == "IP" else 1
    starting = (remaining[0] + own + prior_pot // 2,
                remaining[1] + own + owed + prior_pot // 2)
    if street == 0:
        if prior_pot:
            raise ValueError("Preflop pot must equal twice your contribution plus the amount to call")
        state = HoldemState(stacks=starting, button=button, small_blind=CHIPS_PER_BB // 2,
                            big_blind=CHIPS_PER_BB, seed=7)
        if position == "IP":
            if own == CHIPS_PER_BB // 2 and owed == CHIPS_PER_BB // 2:
                pass  # unopened small blind decision
            elif own >= CHIPS_PER_BB and owed > 0:
                state.act("call") if own == CHIPS_PER_BB else state.act("raise", own)
                state.act("raise", own + owed)
            else:
                raise ValueError("For IP preflop use 0.5 BB committed / 0.5 BB to call, or a limp/raise facing a re-raise")
        else:
            if own == CHIPS_PER_BB:
                state.act("call") if owed == 0 else state.act("raise", own + owed)
            elif own > CHIPS_PER_BB and owed > 0:
                state.act("call")
                state.act("raise", own)
                state.act("raise", own + owed)
            else:
                raise ValueError("OOP preflop requires at least the 1 BB blind already committed")
        # Replace only visible hero cards; the random dummy deal is discarded
        # entirely by the planner, which samples its own consistent worlds.
        state.holes[0] = hole
        available = [c for c in range(52) if c not in hole]
        state.holes[1] = tuple(available[:2])
        state.deck = available[2:]
    else:
        if own and not owed:
            raise ValueError("Matched bets finish a street; advance the board or set your current-street contribution to zero")
        state = HoldemState.__new__(HoldemState)
        state.pot_sizing_seat = None
        available = [c for c in range(52) if c not in (*hole, *board)]
        state.holes = [hole, tuple(available[:2])]
        state.deck = available[2:]
        state.cursor, state.board, state.street = 0, list(board), street
        state.button, state.big_blind, state.small_blind = button, CHIPS_PER_BB, CHIPS_PER_BB // 2
        state.starting_stacks = starting
        state.stacks = [remaining[0] + own, remaining[1] + own + owed]
        state.contributions = [prior_pot // 2, prior_pot // 2]
        state.street_contributions = [0, 0]
        state.current_bet, state.last_full_raise = 0, CHIPS_PER_BB
        state.pending, state.actor = {0, 1}, 1 - button
        state.history, state.terminal, state.folded, state.rewards = [], False, None, None
        if own:
            if position == "IP":
                state.act("call")  # OOP checks to hero
            state.act("raise", own)
            state.act("raise", own + owed)
        elif owed:
            if position == "OOP":
                state.act("call")  # hero checks to the IP bettor
            state.act("raise", owed)
        elif position == "IP":
            state.act("call")  # OOP checks; hero may act in position
    if state.terminal or state.actor != 0 or state.street != street:
        raise ValueError("This input describes a completed betting round rather than a live hero decision")
    if state.pot != pot or state.stacks != remaining or state.street_contributions != [own, own + owed]:
        raise ValueError("The entered pot, contributions and stacks do not form a consistent betting spot")
    obs = state.observation(0)
    validate_opponent_action(obs, selected_action)
    return obs


class AssumedOpponent(HoldemOpponentModel):
    """User-selected type prior; confidence describes an assumption, not observed evidence."""
    def __init__(self, name="unknown", player_model=None):
        super().__init__(particles=64)
        if name not in ("unknown", "custom", *PROFILE_NAMES):
            raise ValueError("Unknown opponent profile")
        self.assumption = name
        self.player_name = name.replace("_", " ").title()
        self.assumption_strength = 0.0 if name == "unknown" else 1.0
        if name == "custom":
            spec = parse_player_model(player_model)
            self.weights = np.array([spec["weights"][key] for key in PROFILE_NAMES])
            self.assumption_strength = spec["confidence"]
            self.player_name = spec["name"]
        elif player_model is not None:
            raise ValueError("Select the custom opponent profile to use a player model")
        elif name != "unknown":
            self.weights = np.zeros(len(PROFILE_NAMES))
            self.weights[PROFILE_NAMES.index(name)] = 1.0

    @property
    def confidence(self):
        return self.assumption_strength

    @property
    def cache_signature(self):
        # Names are cosmetic; include every parameter affecting sampling or policy.
        return ("manual_style_mixture_v1", tuple(float(w) for w in self.weights), self.confidence)

    def description(self):
        return {"name": self.player_name, "weights": dict(zip(PROFILE_NAMES, map(float, self.weights))),
                "confidence": self.confidence, "evidence_source": "manual_assumption",
                "observed_hands": 0}


def action_label(obs, action):
    if action == 0:
        return "Fold"
    if action == 1:
        return "Check" if obs.to_call == 0 else "Call"
    if action == 4:
        return "All-in"
    size = POT_BET_FRACTIONS[action - 2]
    sizing = "pot" if size == 1 else f"{100 * size:g}% pot"
    return ("Bet " if obs.current_bet == 0 else "Raise ") + sizing


def evaluate_actions(obs, prior, model, samples, seed, *, include_range=False):
    """Future net-chip changes from the entered spot; fold has EV zero.

    These are rollout estimates, not solved game-theoretic action values.
    Hidden cards and future boards are shared across actions within a sample.
    """
    rng = np.random.default_rng(seed)
    holes = model.sample_holes(obs, rng, samples)
    outcomes = {int(a): [] for a in np.flatnonzero(obs.legal_mask)}
    equity = []
    for hole in holes:
        world = HoldemState.from_observation(obs, rng, hole)
        continuation_seed = int(rng.integers(2**31))
        for action in outcomes:
            child = world.clone()
            child.step(action)
            value = rollout(child, obs.player, prior, model, np.random.default_rng(continuation_seed))
            outcomes[action].append(value + obs.contributions[obs.player] / obs.big_blind)
        showdown = world.clone()
        while showdown.street < 3:
            showdown._deal_street()
        hero = evaluate((*showdown.holes[obs.player], *showdown.board))
        opponent = evaluate((*showdown.holes[1 - obs.player], *showdown.board))
        equity.append(float(hero > opponent) + 0.5 * float(hero == opponent))
    estimates = {a: {"ev_bb": float(np.mean(values)),
                      "se_bb": float(np.std(values, ddof=1) / np.sqrt(samples)) if samples > 1 else 0.0}
                 for a, values in outcomes.items()}
    values = estimates, float(np.mean(equity))
    return (*values, sampled_range(obs, holes, seed)) if include_range else values


class AnalysisService:
    def __init__(self, root=None):
        root = Path(root) if root is not None else Path(__file__).resolve().parents[2]
        self.checkpoint = root / DEFAULT_CHECKPOINT
        self.network = load_holdem_ppo(self.checkpoint)
        self.blueprint = load_blueprint(root / DEFAULT_BLUEPRINT)
        metadata = self.network.checkpoint_metadata
        self.trained_stack_bb = metadata["stack_chips"] / metadata.get("big_blind", 2)
        self.starts_preflop = metadata.get("starts_preflop", False)
        self.training_coverage = metadata.get("training_coverage", {})
        self.cache = OrderedDict()
        self.value_cache = OrderedDict()

    def adaptive_agent(self, model, samples, depth, seed):
        agent = HoldemAdaptiveAgent(self.network, self.blueprint, samples=samples, depth=depth, seed=seed)
        agent.model, agent.policy = model, NeuralPolicy(self.network, model)
        return agent

    def compare(self, payload):
        """Hold the node, policy mode and sampling settings fixed; change the opponent.

        Each column has its own assumed range and continuation behavior. Value
        shifts across these hypotheses do not measure an exploitative profit gain.
        """
        start = time.perf_counter()
        selected = self.analyze(payload)  # Validate the original request first.
        reference_payload = {**payload, "opponent": "unknown"}
        reference_payload.pop("player_model", None)
        reference = self.analyze(reference_payload)
        rows, other = comparison_rows(reference, selected)
        return {"comparison_type": "opponent_assumptions", "reference": reference, "selected": selected,
                "rows": rows, "other_rows": other, "policy_mode": selected["mode"],
                "seed": payload.get("seed", 7), "samples": selected["samples"], "depth": selected["depth"],
                "reference_label": "Unknown · mixed prior", "selected_label": selected["player_model"]["name"],
                "equity_shift_pp": 100 * (selected["equity"] - reference["equity"]),
                "elapsed_ms": 1000 * (time.perf_counter() - start),
                "notes": ["Same node, policy mode, seed, sample count and search depth in both columns.",
                          "Reference uses the six-style mixed prior with zero assumption strength; selected uses your player model.",
                          "Each column uses its own assumed opponent cards and continuation actions. The same seed does not guarantee matching sampled hands; no paired uncertainty is computed.",
                          "EV shifts describe sensitivity to model assumptions, not profit gains or measured exploitability.",
                          "The Baseline policy tab keeps the same frequencies across models; its sampled EVs can still change.",
                          "These research policies and the unknown-opponent reference are not verified GTO solutions."]}

    def analyze(self, payload):
        obs = build_observation(payload)
        samples = integer(payload.get("samples", 32), "Samples", 4, 64)
        depth = integer(payload.get("depth", 1), "Depth", 1, 2)
        seed = integer(payload.get("seed", 7), "Seed", 0, 2**31 - 1)
        mode = payload.get("mode", "adaptive")
        if mode not in ("adaptive", "neural", "blueprint"):
            raise ValueError("Unknown analysis mode")
        model = AssumedOpponent(payload.get("opponent", "unknown"), payload.get("player_model"))
        key = json.dumps(payload, sort_keys=True)
        if key in self.cache:
            self.cache.move_to_end(key)
            return {**self.cache[key], "cached": True, "values_cached": True}
        start = time.perf_counter()
        if mode == "adaptive":
            agent = self.adaptive_agent(model, samples, depth, seed)
            neural = agent.policy
            frequencies = agent.probabilities(obs)
            search_used = agent.searches > 0
        else:
            neural = NeuralPolicy(self.network, model)
            frequencies = (neural if mode == "neural" else self.blueprint).probabilities(obs)
            search_used = False
        frequencies = decision_probabilities(frequencies, obs)
        # Rollout values use the same neural continuation in every policy tab,
        # independently of search depth. Key on the actual observation and all
        # current opponent assumptions, not the selected frequency source.
        value_key = (obs, model.cache_signature, samples, seed + 19)
        values_cached = value_key in self.value_cache
        if values_cached:
            self.value_cache.move_to_end(value_key)
            estimates, equity, opponent_range = self.value_cache[value_key]
        else:
            estimates, equity, opponent_range = evaluate_actions(obs, neural, model, samples, seed + 19, include_range=True)
            self.value_cache[value_key] = (estimates, equity, opponent_range)
            if len(self.value_cache) > 64:
                self.value_cache.popitem(last=False)
        effective_call = min(obs.to_call, obs.stacks[0])
        actions, other_actions = [], []
        for action in np.flatnonzero(obs.legal_mask):
            action = int(action)
            target = obs.legal_targets[action]
            entry = {"id": action, "label": action_label(obs, action), "frequency": float(frequencies[action]),
                            "amount_bb": effective_call / obs.big_blind if action == 1 else (
                                (target - obs.street_contributions[0]) / obs.big_blind if action >= 2 else 0),
                            "raise_to_bb": target / obs.big_blind if action >= 2 else None, **estimates[action]}
            (other_actions if action >= 2 and frequencies[action] == 0 else actions).append(entry)
        result = {"actions": actions, "recommended": max(actions, key=lambda a: a["frequency"])["id"],
                  "other_actions": other_actions,
                  "poker_sanity": {"rules": list(poker_sanity_rules(obs)), "source": "explicit_cash_game_rules",
                                   "version": POKER_SANITY_VERSION,
                                   "checkpoint_training_version": self.network.checkpoint_metadata.get("poker_sanity_version", 0)},
                  "bet_sizing": {"max_sizes": MAX_BET_SIZES, "ranking": "policy_probability",
                                 "pot_fractions": list(POT_BET_FRACTIONS),
                                 "selected_action_ids": [a["id"] for a in actions if a["id"] >= 2],
                                 "preserve_fold_call_mass": True, "passive_mass_stage": "after_poker_sanity"},
                  "equity": equity, "equity_samples": samples, "opponent_range": opponent_range,
                  "pot_bb": obs.pot / obs.big_blind,
                  "pot_odds": call_pot_odds(obs.to_call, obs.pot, obs.stacks[obs.player]),
                  "spr": min(obs.stacks) / max(obs.pot, obs.big_blind),
                  "made_hand": CATEGORIES[evaluate((*obs.hole, *obs.board))[0]] if len(obs.board) >= 3 else (
                      "Pocket pair" if obs.hole[0] // 4 == obs.hole[1] // 4 else "Suited" if obs.hole[0] % 4 == obs.hole[1] % 4 else "Offsuit"),
                  "street": STREET_NAMES[obs.street].capitalize(), "mode": mode,
                  "trained_stack_bb": self.trained_stack_bb,
                  "opponent": model.assumption, "player_model": model.description(),
                  "blueprint": {**self.blueprint.provenance(obs), "used_by_policy": mode != "neural"},
                  "search_used": search_used, "samples": samples, "depth": depth,
                  "opponent_action": validate_opponent_action(obs, payload.get("opponent_action", "auto")),
                  "selected_opponent_action": payload.get("opponent_action", "auto"),
                  "elapsed_ms": 1000 * (time.perf_counter() - start), "cached": False,
                  "values_cached": values_cached,
                  "history": [{"player": "You" if e.player == 0 else "Opponent", "kind": e.kind,
                               "action": event_action(e),
                               "amount_bb": (e.raise_to - e.street_contributions[e.player] if e.kind == "raise"
                                             else min(e.to_call, e.stacks[e.player]) if e.kind == "call" else 0) / obs.big_blind,
                               "raise_to_bb": e.raise_to / obs.big_blind if e.raise_to is not None else None,
                               "street": e.street} for e in obs.history],
                  "notes": ["Earlier-street action history is unspecified; the current-street line is reconstructed from your node inputs.",
                            "At most two bet/raise sizes are retained by policy weight; fold and check/call mass is preserved.",
                            "Opponent profile is a scenario assumption, not evidence learned from this spot.",
                            "Action values and showdown equity are sampled estimates. GTO strength remains unverified."]}
        self.cache[key] = result
        if len(self.cache) > 64:
            self.cache.popitem(last=False)
        return result
