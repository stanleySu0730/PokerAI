"""Local heads-up practice hands. Only the server owns the deal and the runout."""
from collections import OrderedDict
from secrets import token_urlsafe

import numpy as np

from pokerai.holdem.cards import CATEGORIES, evaluate, show
from pokerai.holdem.config import DEFAULT_STACK_BB
from pokerai.holdem.engine import HoldemState, STREET_NAMES
from pokerai.holdem.policies import PROFILE_NAMES, HeuristicPolicy, decision_probabilities
from pokerai.holdem.sanity import poker_sanity_rules
from .analysis import AssumedOpponent, chips, event_action


TABLE_CHIPS_PER_BB = 100


class HandConflict(ValueError):
    """The client tried to act on a completed or older decision."""


class HandExpired(ValueError):
    """The locally held deal is no longer available."""


class TableOpponent(AssumedOpponent):
    """A named synthetic style, with the Academy's actual-play sizing and safeguards."""
    def __init__(self, name):
        if name not in PROFILE_NAMES:
            raise ValueError("Choose one of the six opponent types.")
        super().__init__(name)
        self.style = HeuristicPolicy(name)

    def probabilities(self, obs):
        return decision_probabilities(self.style.probabilities(obs), obs)


def action_text(obs, action):
    bb = obs.big_blind
    if action == 0:
        return "Fold"
    if action == 1:
        return f"Call {min(obs.to_call, obs.stacks[obs.player]) / bb:g} BB" if obs.to_call else "Check"
    verb = "All-in to" if action == 4 else "Raise to" if obs.current_bet else "Bet"
    return f"{verb} {obs.legal_targets[action] / bb:g} BB"


def history_text(event, bb):
    kind = event_action(event)
    if kind == "call":
        return f"Call {min(event.to_call, event.stacks[event.player]) / bb:g} BB"
    if event.raise_to is not None:
        verb = {"raise": "Raise to", "all_in": "All-in to", "bet": "Bet"}[kind]
        return f"{verb} {event.raise_to / bb:g} BB"
    return kind.title()


class PracticeHand:
    def __init__(self, state, opponent, rng):
        self.state = state
        self.opponent = opponent
        self.rng = rng
        self.decisions = []
        self.review = None
        self.opening_turns = self.advance_bot()

    def advance_bot(self):
        turns = []
        while self.state.actor == 1:
            # Public snapshot before the bot acts, so the client can pause
            # without sleeping in the request or holding the table lock.
            turns.append(self.view())
            obs = self.state.observation(1)
            probs = self.opponent.probabilities(obs)
            self.state.step(int(self.rng.choice(len(probs), p=probs)))
        return turns

    def act(self, revision, action):
        if type(revision) is not int or revision != len(self.decisions) or self.state.terminal:
            raise HandConflict("The hand has moved on. Reload the table to see the current decision.")
        obs = self.state.observation(0)
        if isinstance(action, dict) and set(action) == {"raise_to_bb"}:
            target = chips(action["raise_to_bb"], "Bet size", chips_per_bb=obs.big_blind)
            # Only an exact match has a frequency in this decision's model menu.
            slot = next((a for a in range(2, len(obs.legal_targets)) if obs.legal_targets[a] == target), None)
            self.state.act("raise", target, abstract_action=slot)
        elif type(action) is int and action in range(len(obs.legal_targets)) and obs.legal_targets[action] >= 0:
            self.state.step(action)
        else:
            raise ValueError("Choose an available action.")
        self.decisions.append((obs, self.state.history[-1]))
        return self.advance_bot()

    def view(self):
        obs = self.state.observation(0)
        bb = obs.big_blind
        bounds = self.state.raise_to_bounds() if obs.actor == 0 else None
        custom_raise = None if bounds is None else {
            "min_bb": bounds[0] / bb, "max_bb": bounds[1] / bb, "step_bb": 1 / bb,
            "verb": "Raise" if obs.current_bet else "Bet"}
        result = None
        pot = obs.pot
        if obs.terminal:
            # Heads-up settlement returns the unmatched part of the last bet.
            pot = 2 * min(obs.contributions)
            result = {"ending": "showdown" if self.state.folded is None else "fold",
                      "net_bb": obs.rewards[0] / bb, "folded": self.state.folded,
                      "uncalled_bb": (obs.pot - pot) / bb}
            if obs.opponent_hole is not None:
                result["hand_ranks"] = [CATEGORIES[evaluate((*hole, *obs.board))[0]]
                                        for hole in (obs.hole, obs.opponent_hole)]
        return {"revision": len(self.decisions), "opponent": self.opponent.assumption,
                "button": obs.button, "actor": obs.actor, "street": STREET_NAMES[obs.street],
                "hole": list(map(show, obs.hole)), "board": list(map(show, obs.board)),
                "opponent_hole": list(map(show, obs.opponent_hole)) if obs.opponent_hole else None,
                "stacks_bb": [value / bb for value in obs.stacks], "pot_bb": pot / bb,
                "street_bets_bb": [0, 0] if obs.terminal else [v / bb for v in obs.street_contributions],
                "result": result, "custom_raise": custom_raise,
                "actions": [{"id": a, "label": action_text(obs, a)}
                                              for a, target in enumerate(obs.legal_targets) if target >= 0],
                "history": [{"player": e.player, "street": STREET_NAMES[e.street], "action": history_text(e, bb)}
                            for e in obs.history]}

    def coaching(self, service):
        if not self.state.terminal:
            raise HandConflict("The review opens after a fold or showdown.")
        if self.review is None:
            # The seed is independent of the deal. The agent sees only immutable
            # observations captured immediately before each human decision.
            agent = service.adaptive_agent(self.opponent, samples=32, depth=1, seed=7)
            rows = []
            for obs, event in self.decisions:
                mix = agent.probabilities(obs)
                best = int(np.argmax(mix))
                chosen = event.abstract_action
                rows.append({"street": STREET_NAMES[obs.street], "board": list(map(show, obs.board)),
                             "pot_bb": obs.pot / obs.big_blind, "to_call_bb": obs.to_call / obs.big_blind,
                             "played": history_text(event, obs.big_blind), "recommended": action_text(obs, best),
                             "played_frequency": float(mix[chosen]) if chosen is not None else None,
                             "frequency": float(mix[best]),
                             "rules": list(poker_sanity_rules(obs))})
            self.review = {"decisions": rows}
        return self.review


class PlayService:
    """Bounded in-process hands, accessed under the HTTP service lock."""
    def __init__(self, analysis):
        self.analysis = analysis
        self.hands = OrderedDict()

    def deal(self, payload):
        if not isinstance(payload, dict) or set(payload) != {"opponent", "seat"}:
            raise ValueError("Choose an opponent type and seat.")
        model = TableOpponent(payload["opponent"])
        if payload["seat"] not in ("button", "big_blind"):
            raise ValueError("Choose the button or big blind.")
        button = 0 if payload["seat"] == "button" else 1
        state = HoldemState(seed=None, stacks=DEFAULT_STACK_BB * TABLE_CHIPS_PER_BB, button=button,
                            small_blind=TABLE_CHIPS_PER_BB // 2, big_blind=TABLE_CHIPS_PER_BB, pot_sizing_seat=0)
        hand = PracticeHand(state, model, np.random.default_rng())
        hand_id = token_urlsafe(24)
        self.hands[hand_id] = hand
        if len(self.hands) > 64:
            self.hands.popitem(last=False)
        return {"hand_id": hand_id, **hand.view(), "opponent_turns": hand.opening_turns}

    def handle(self, operation, payload):
        if operation == "deal":
            return self.deal(payload)
        keys = {"hand_id", "revision", "action"} if operation == "act" else {"hand_id"}
        if not isinstance(payload, dict) or set(payload) != keys or not isinstance(payload["hand_id"], str):
            raise ValueError("Invalid hand request.")
        hand_id = payload["hand_id"]
        if hand_id not in self.hands:
            raise HandExpired("This hand is no longer on the server. Deal a new hand.")
        self.hands.move_to_end(hand_id)
        hand = self.hands[hand_id]
        if operation == "review":
            return hand.coaching(self.analysis)
        if operation == "act":
            turns = hand.act(payload["revision"], payload["action"])
            return {"hand_id": hand_id, **hand.view(), "opponent_turns": turns}
        return {"hand_id": hand_id, **hand.view()}
