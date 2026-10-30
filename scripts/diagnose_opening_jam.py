"""Independent terminal-only check of a 100BB 72o opening shove.

Integrates the modeled opponent's fold/call probabilities for each sampled
hole hand and board. No PPO/CFR continuations or action search are used.
"""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pokerai.holdem.cards import evaluate
from pokerai.holdem.engine import HoldemState
from pokerai.holdem.policies import PROFILE_NAMES, style_probabilities
from pokerai.web.analysis import build_observation


def diagnose(worlds=8192, seed=4181):
    payload = {"hole": ["7s", "2h"], "board": [], "position": "IP", "pot_bb": 1.5,
               "hero_commit_bb": .5, "to_call_bb": .5, "hero_stack_bb": 99.5,
               "opponent_stack_bb": 99, "opponent_action": "none"}
    obs = build_observation(payload)
    rng = np.random.default_rng(seed)
    available = [c for c in range(52) if c not in obs.hole]
    template = HoldemState.from_observation(obs, rng, tuple(available[:2]))
    template.step(4)
    opponent = template.observation(template.actor)
    # The shove leaves exactly a fold/call decision and no future betting.
    assert np.flatnonzero(opponent.legal_mask).tolist() == [0, 1]
    calls = {}
    for hole in combinations(available, 2):
        calls[hole] = np.array([style_probabilities(name, hole, (), opponent.to_call,
            opponent.pot, opponent.stacks[opponent.player], opponent.legal_mask)[1] for name in PROFILE_NAMES])
    fold_child = template.clone()
    fold_child.step(0)
    fold_value = (fold_child.rewards[obs.player] + obs.contributions[obs.player]) / obs.big_blind
    outcomes, call_rates, equities = [], [], []
    call_cost = obs.stacks[obs.player] / obs.big_blind
    matched_pot = 2 * min(obs.starting_stacks) / obs.big_blind
    for _ in range(worlds):
        cards = rng.choice(available, 7, replace=False)
        hole, board = tuple(sorted(map(int, cards[:2]))), tuple(map(int, cards[2:]))
        hero_rank, villain_rank = evaluate((*obs.hole, *board)), evaluate((*hole, *board))
        share = float(hero_rank > villain_rank) + .5 * float(hero_rank == villain_rank)
        call_value = matched_pot * share - call_cost
        p_call = calls[hole]
        outcomes.append((1 - p_call) * fold_value + p_call * call_value)
        call_rates.append(p_call)
        equities.append(share)
    outcomes, call_rates = np.array(outcomes), np.array(call_rates)
    columns = {}
    for index, name in enumerate((*PROFILE_NAMES, "unknown_mixture")):
        values = outcomes[:, index] if index < len(PROFILE_NAMES) else outcomes.mean(axis=1)
        mean, se = float(values.mean()), float(values.std(ddof=1) / np.sqrt(worlds))
        columns[name] = {"ev_bb": mean, "se_bb": se, "normal_95_interval_bb": [mean - 1.96 * se, mean + 1.96 * se],
                         "opponent_call_rate": float(call_rates[:, index].mean()) if index < len(PROFILE_NAMES) else float(call_rates.mean())}
    return {"scope": "One fixed heads-up no-rake 100BB opening node. Uniform legal opponent holes and boards; synthetic style fold/call probabilities integrated per world. No PPO/CFR continuation. Not real-player profitability evidence.",
            "spot": payload, "worlds": worlds, "seed": seed, "fold_ev_bb": 0,
            "shove_opponent_folds_ev_bb": fold_value, "shove_call_cost_bb": call_cost,
            "matched_pot_bb": matched_pot, "uniform_showdown_equity": float(np.mean(equities)), "models": columns}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--worlds", type=int, default=8192)
    parser.add_argument("--seed", type=int, default=4181)
    args = parser.parse_args()
    if args.worlds < 2:
        parser.error("At least two worlds are required")
    report = diagnose(args.worlds, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["models"], indent=2))
