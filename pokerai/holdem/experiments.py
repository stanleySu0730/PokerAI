"""Seat/button-balanced Hold'em evaluation with shared shuffled decks."""
from pathlib import Path
import csv
import json
import time
import numpy as np
from .agent import HoldemAdaptiveAgent
from .engine import HoldemState, N_ACTIONS
from .neural import NeuralPolicy
from .policies import HeuristicPolicy, PROFILE_NAMES, masked_normalize, decision_probabilities
from .config import DEFAULT_STACK, MAX_BET_SIZES, POT_BET_FRACTIONS


def run_session(agent, opponent, decks, action_seeds, stack, switch=None, log_hands=False):
    rewards, latency, traces, histories = [], [], [], []
    searches_before = 0
    for hand, (deck, seed) in enumerate(zip(decks, action_seeds)):
        hero = hand % 2
        button = (hand // 2) % 2
        rng = np.random.default_rng(int(seed))
        state = HoldemState(stacks=stack, button=button, deck=deck)
        active = switch if switch is not None and hand >= len(decks) // 2 else opponent
        while not state.terminal:
            obs = state.observation()
            policy = agent if obs.player == hero else active
            before = time.perf_counter()
            probs = masked_normalize(policy.probabilities(obs), obs.legal_mask)
            if obs.player == hero:
                probs = decision_probabilities(probs, obs)
            elapsed = time.perf_counter() - before
            if obs.player == hero:
                latency.append(elapsed)
            state.step(int(rng.choice(N_ACTIONS, p=probs)))
        rewards.append(state.rewards[hero] / state.big_blind)
        if isinstance(agent, HoldemAdaptiveAgent):
            agent.update_hand(state.observation(hero))
            if (hand + 1) % 10 == 0 or hand == len(decks) - 1:
                traces.append({"hand": hand + 1, **agent.diagnostics()})
        if log_hands:
            final = state.observation(hero)
            histories.append({"hand": hand + 1, "hero": hero, "button": button,
                              "hero_hole": final.hole, "board": final.board,
                              "opponent_hole_at_showdown": final.opponent_hole,
                              "net_bb": rewards[-1], "actions": [
                                  {"player": e.player, "street": e.street, "kind": e.kind,
                                   "raise_to": e.raise_to, "abstract_action": e.abstract_action}
                                  for e in final.history]})
    return np.asarray(rewards), np.asarray(latency), traces, histories


def evaluate_holdem(network, blueprint, hands=80, sessions=2, stack=DEFAULT_STACK, samples=4,
                    depth=1, seed=7, output="results_holdem"):
    if hands < 4 or hands % 4 or sessions < 1:
        raise ValueError("hands must be a positive multiple of four (seat/button balance)")
    path = Path(output); path.mkdir(parents=True, exist_ok=True)
    rows = []
    for index, name in enumerate(PROFILE_NAMES):
        opponent = HeuristicPolicy(name)
        names = ("heuristic", "cfr_blueprint", "ppo", "hybrid")
        rewards = {n: [] for n in names}; times = {n: [] for n in names}
        session_deltas = {n: [] for n in names}
        diagnostics = {n: [] for n in names}
        for session in range(sessions):
            rng = np.random.default_rng(seed + index * 10000 + session)
            decks = [rng.permutation(52).tolist() for _ in range(hands)]
            action_seeds = rng.integers(2**31, size=hands)
            agents = {"heuristic": HeuristicPolicy(), "cfr_blueprint": blueprint,
                      "ppo": NeuralPolicy(network),
                      "hybrid": HoldemAdaptiveAgent(network, blueprint, samples=samples, depth=depth,
                                                     seed=seed + index * 10000 + session)}
            reference = None
            for agent_name in names:
                result, timing, trace, histories = run_session(agents[agent_name], opponent, decks, action_seeds,
                                                               stack, log_hands=(agent_name == "hybrid" and session == 0))
                if agent_name == "heuristic":
                    reference = result
                rewards[agent_name].extend(result.tolist()); times[agent_name].extend(timing.tolist())
                session_deltas[agent_name].append(float(np.mean(result - reference)))
                if isinstance(agents[agent_name], HoldemAdaptiveAgent):
                    diagnostics[agent_name].append(agents[agent_name].diagnostics())
                    (path / f"trace_{name}_{session}.json").write_text(json.dumps(trace, indent=2), encoding="utf-8")
                    if histories:
                        (path / f"hands_{name}.json").write_text(json.dumps(histories, indent=2), encoding="utf-8")
        for agent_name in names:
            sample = np.asarray(rewards[agent_name]); timing = np.asarray(times[agent_name])
            deltas = np.asarray(session_deltas[agent_name])
            row = {"opponent": name, "agent": agent_name, "hands": len(sample),
                   "bb_per_hand": float(sample.mean()), "mbb_per_hand": float(1000 * sample.mean()),
                   "delta_vs_heuristic_bb": float(deltas.mean()),
                   "session_delta_standard_error": float(deltas.std(ddof=1) / np.sqrt(sessions)) if sessions > 1 else None,
                   "mean_decision_ms": float(1000 * timing.mean()) if len(timing) else 0,
                   "p95_decision_ms": float(1000 * np.percentile(timing, 95)) if len(timing) else 0,
                   "diagnostics": diagnostics[agent_name]}
            rows.append(row)
            print(f"Hold'em {name:16s} {agent_name:14s} {row['bb_per_hand']:+.3f} bb/hand, "
                  f"decision={row['mean_decision_ms']:.2f}ms", flush=True)
    report = {"game": "heads_up_no_limit_holdem", "stack_chips": stack, "stack_bb": stack / 2,
              "small_blind": 1, "big_blind": 2, "rake": 0, "seed": seed, "hands_per_session": hands,
              "sessions": sessions, "search_samples": samples, "search_depth": depth, "rows": rows,
              "bet_sizing": {"pot_fractions": list(POT_BET_FRACTIONS), "max_bet_sizes": MAX_BET_SIZES,
                             "ranking": "policy_probability", "preserve_fold_call_mass": True},
              "gto_or_exploitability_guarantee": False,
              "note": "Synthetic opponents, small runs, sampled ranges and truncated search. Results validate execution; use many more independent hands/seeds before performance claims.",
              "latency_note": "Policy-only decision times include search when used, exclude engine steps and end-of-hand model updates."}
    (path / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    fields = ["opponent", "agent", "hands", "bb_per_hand", "mbb_per_hand", "delta_vs_heuristic_bb",
              "session_delta_standard_error", "mean_decision_ms", "p95_decision_ms"]
    with (path / "benchmark.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    rng = np.random.default_rng(seed + 70000)
    decks = [rng.permutation(52).tolist() for _ in range(max(hands, 40))]
    seeds = rng.integers(2**31, size=len(decks))
    agent = HoldemAdaptiveAgent(network, blueprint, samples=samples, depth=depth, seed=seed + 70000)
    _, _, trace, _ = run_session(agent, HeuristicPolicy("calling_station"), decks, seeds, stack,
                                 switch=HeuristicPolicy("maniac"))
    (path / "behavior_switch.json").write_text(json.dumps({"switch_after_hand": len(decks) // 2,
        "before": "calling_station", "after": "maniac", "trace": trace,
        "note": "An illustrative synthetic trace, not measured shift-detection accuracy."}, indent=2), encoding="utf-8")
    return report
