"""Describe the actual opponent-card samples used by web EV/equity rollouts.

This is an empirical histogram of a finite-particle sampler, not an exact
posterior or an entered/solved range. Zero sampled mass does not exclude a hand.
"""
from collections import Counter
from functools import lru_cache
from itertools import combinations
from pokerai.holdem.cards import RANKS, show

GRID_RANKS = RANKS[::-1]


def hand_class(hole):
    high, low = sorted(hole, key=lambda c: c // 4, reverse=True)
    ranks = RANKS[high // 4] + RANKS[low // 4]
    return ranks if high // 4 == low // 4 else ranks + ("s" if high % 4 == low % 4 else "o")


@lru_cache(maxsize=128)
def available_counts(blocked):
    """Only known hero/board cards block combinations; no hidden deal is read."""
    available = [c for c in range(52) if c not in blocked]
    return Counter(hand_class(hole) for hole in combinations(available, 2))


def sampled_range(obs, holes, seed):
    if not holes:
        raise ValueError("A sampled range needs at least one opponent hand")
    blocked = tuple(sorted((*obs.hole, *obs.board)))
    counts = available_counts(blocked)
    combos = Counter()
    for hole in holes:
        if len(hole) != 2 or len(set(hole)) != 2 or any(c not in range(52) or c in blocked for c in hole):
            raise ValueError("Opponent range sample collides with known cards or contains invalid cards")
        combos[tuple(sorted(hole))] += 1
    grouped = {}
    for hole, count in sorted(combos.items()):
        grouped.setdefault(hand_class(hole), []).append({"cards": [show(c) for c in hole],
                                                       "count": count, "weight": count / len(holes)})
    cells = []
    for row, first in enumerate(GRID_RANKS):
        for column, second in enumerate(GRID_RANKS):
            name = first + second if row == column else (
                first + second + "s" if row < column else second + first + "o")
            total = 6 if row == column else 4 if row < column else 12
            sampled = grouped.get(name, [])
            count = sum(combo["count"] for combo in sampled)
            cells.append({"hand": name, "row": row, "column": column,
                          "total_combos": total, "available_combos": counts[name],
                          "blocked_combos": total - counts[name], "sample_count": count,
                          "sample_weight": count / len(holes), "sampled_combos": sampled})
    return {"source": "analysis_samples", "grid_ranks": GRID_RANKS,
            "sample_count": len(holes), "unique_combos": len(combos), "sampling_seed": seed,
            "available_combos": sum(counts.values()), "blocked_cards": [show(c) for c in blocked],
            "cells": cells,
            "notes": ["Histogram of the actual opponent hands used for sampled EV and showdown equity.",
                      "Finite-particle samples with replacement; empty cells can still be possible.",
                      "Adaptive strategy search uses separate samples. This is not a solved or entered range."]}
