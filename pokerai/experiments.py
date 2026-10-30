"""Paired, seat-balanced experiments and a behavior-switch diagnostic."""
from pathlib import Path
import csv
import json
import time
import numpy as np
from .agent import AdaptiveAgent
from .game import DEALS, observe, payoff, play_hand
from .metrics import expected_value, exploitability, standard_error
from .opponents import Archetype, PROFILE_NAMES, profiles


def balanced_value(hero, opponent):
    return (expected_value(hero, opponent) - expected_value(opponent, hero)) / 2


def _session(hero, opponent, deals, seeds, switch=None, trace_every=50):
    rewards, timings, trace = [], [], []
    for hand, (cards, seed) in enumerate(zip(deals, seeds)):
        seat = hand % 2
        active_opponent = switch if switch is not None and hand >= len(deals) // 2 else opponent
        if isinstance(hero, AdaptiveAgent):
            start = time.perf_counter()
            hero.refresh()
            timings.append(time.perf_counter() - start)
        else:
            timings.append(0.0)
        policies = (hero, active_opponent) if seat == 0 else (active_opponent, hero)
        start = time.perf_counter()
        cards, history = play_hand(policies, np.random.default_rng(int(seed)), cards)
        timings[-1] += time.perf_counter() - start
        rewards.append(payoff(cards, history, seat))
        if isinstance(hero, AdaptiveAgent):
            hero.update(observe(cards, history, seat))
            if (hand + 1) % trace_every == 0 or hand == len(deals) - 1:
                trace.append({"hand": hand + 1, "recent_return_chips": float(np.mean(rewards[-trace_every:])),
                              **hero.diagnostics()})
    return np.array(rewards), np.array(timings), trace


def evaluate(baseline, network=None, hands=600, sessions=3, search_iterations=400,
             seed=7, output="results", risk_budget=0.15):
    if hands < 2 or hands % 2 or sessions < 1:
        raise ValueError("Use an even number of hands >=2 and at least one session")
    path = Path(output)
    path.mkdir(parents=True, exist_ok=True)
    opponents = profiles(baseline)
    report = {"game": "kuhn", "units": "net chips/hand (no big blind exists in Kuhn)",
              "seed": seed, "hands_per_session": hands, "sessions": sessions,
              "search_iterations": search_iterations, "risk_budget_chips": risk_budget,
              "baseline_exploitability_chips": exploitability(baseline), "rows": [],
              "uncertainty_note": "95% intervals use paired blocks of 50 hands; approximate, especially for few blocks.",
              "latency_note": "Timing includes complete simulated hand plus any search refresh, not neural inference alone.",
              "guard_note": "Exact guard applies to each frozen Kuhn policy; it is not a safety theorem for the evolving agent."}
    if network is not None:
        report["ppo_exploitability_chips"] = exploitability(network.table())
    for opponent_index, (name, opponent) in enumerate(zip(PROFILE_NAMES, opponents)):
        names = ["mccfr", "adaptive_search"] + (["ppo", "hybrid"] if network is not None else [])
        samples, timings, paired = {n: [] for n in names}, {n: [] for n in names}, {n: [] for n in names}
        final_diagnostics = {n: [] for n in names}
        frozen_values = {n: [] for n in names}
        for session in range(sessions):
            session_seed = seed + 10000 * opponent_index + session
            rng = np.random.default_rng(session_seed)
            deals = [DEALS[int(i)] for i in rng.integers(len(DEALS), size=hands)]
            seeds = rng.integers(0, 2**31, size=hands)
            agents = {"mccfr": baseline,
                      "adaptive_search": AdaptiveAgent(baseline, search_iterations=search_iterations,
                                                       risk_budget=risk_budget, seed=session_seed)}
            if network is not None:
                agents["ppo"] = network.table()
                agents["hybrid"] = AdaptiveAgent(baseline, network, search_iterations=search_iterations,
                                                 risk_budget=risk_budget, seed=session_seed)
            base_rewards = None
            for agent_name in names:
                agent = agents[agent_name]
                rewards, latency, trace = _session(agent, opponent, deals, seeds)
                if agent_name == "mccfr":
                    base_rewards = rewards
                delta = rewards - base_rewards
                samples[agent_name].extend(rewards.tolist())
                timings[agent_name].extend(latency.tolist())
                # Shared deals/action random numbers reduce comparison variance.
                paired[agent_name].extend(float(np.mean(delta[i:i + 50])) for i in range(0, hands, 50))
                frozen = agent.cached_policy if isinstance(agent, AdaptiveAgent) else agent
                frozen_values[agent_name].append(balanced_value(frozen, opponent))
                if isinstance(agent, AdaptiveAgent):
                    final_diagnostics[agent_name].append(agent.diagnostics())
                    (path / f"trace_{name}_{agent_name}_{session}.json").write_text(
                        json.dumps(trace, indent=2), encoding="utf-8")
        for agent_name in names:
            rewards = samples[agent_name]
            delta = float(np.mean(paired[agent_name]))
            # Last partial block, if any, is weighted for the reported point estimate.
            delta = float(np.mean(rewards) - np.mean(samples["mccfr"]))
            paired_se = standard_error(paired[agent_name])
            row = {"opponent": name, "agent": agent_name, "hands": len(rewards),
                   "chips_per_hand": float(np.mean(rewards)),
                   "delta_vs_mccfr": delta,
                   "paired_block_delta_ci95": [delta - 1.96 * paired_se, delta + 1.96 * paired_se],
                   "final_frozen_exact_chips_per_hand": float(np.mean(frozen_values[agent_name])),
                   "mean_hand_ms_including_search": 1000 * float(np.mean(timings[agent_name])),
                   "p95_hand_ms_including_search": 1000 * float(np.percentile(timings[agent_name], 95)),
                   "diagnostics": final_diagnostics[agent_name]}
            report["rows"].append(row)
            print(f"{name:16s} {agent_name:16s} {row['chips_per_hand']:+.3f} chips/hand "
                  f"delta={delta:+.3f} frozen-EV={row['final_frozen_exact_chips_per_hand']:+.3f}", flush=True)
    (path / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    fields = ["opponent", "agent", "hands", "chips_per_hand", "delta_vs_mccfr",
              "final_frozen_exact_chips_per_hand", "mean_hand_ms_including_search", "p95_hand_ms_including_search"]
    with (path / "benchmark.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(report["rows"])
    rng = np.random.default_rng(seed + 90000)
    deals = [DEALS[int(i)] for i in rng.integers(len(DEALS), size=hands)]
    seeds = rng.integers(0, 2**31, size=hands)
    hero = AdaptiveAgent(baseline, network, search_iterations=search_iterations, seed=seed, risk_budget=risk_budget)
    rewards, _, trace = _session(hero, Archetype("calling_station"), deals, seeds, switch=Archetype("maniac"))
    shift = {"switch_after_hand": hands // 2, "before": "calling_station", "after": "maniac", "trace": trace,
             "note": "Posterior/TV shift flags are diagnostics; no detection-accuracy claim from one synthetic switch."}
    (path / "behavior_switch.json").write_text(json.dumps(shift, indent=2), encoding="utf-8")
    return report
