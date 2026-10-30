"""Exact values and information-set-consistent best responses for Kuhn."""
from itertools import product
import numpy as np
from .game import CARDS, DEALS, HISTORIES, TERMINALS, TablePolicy, actor, info_key, payoff


def deal_value(p0, p1, cards, history="") -> float:
    if history in TERMINALS:
        return payoff(cards, history)
    seat = actor(history)
    probs = (p0 if seat == 0 else p1).probabilities(cards[seat], history, seat)
    return float(sum(probs[a] * deal_value(p0, p1, cards, history + "cb"[a]) for a in range(2)))


def expected_value(p0, p1) -> float:
    return sum(deal_value(p0, p1, cards) for cards in DEALS) / len(DEALS)


def best_response(opponent, hero_seat: int):
    """Backward induction at information sets, weighted by opponent reach.

    One decision is shared by all compatible hidden deals. Own earlier reach
    is excluded (counterfactual reach); never maximize separately by deal.
    Tests cross-check this against exhaustive enumeration of all 64 policies.
    """
    candidate = TablePolicy({})
    histories = sorted((h for h in HISTORIES if actor(h) == hero_seat), key=len, reverse=True)
    for history in histories:
        for card in CARDS:
            values = np.zeros(2)
            for cards in DEALS:
                if cards[hero_seat] != card:
                    continue
                reach = 1 / len(DEALS)
                for t, action in enumerate(history):
                    prefix = history[:t]
                    seat = actor(prefix)
                    if seat != hero_seat:
                        reach *= opponent.probabilities(cards[seat], prefix, seat)["cb".index(action)]
                for a in range(2):
                    ps = (candidate, opponent) if hero_seat == 0 else (opponent, candidate)
                    values[a] += reach * (1 if hero_seat == 0 else -1) * deal_value(
                        *ps, cards, history + "cb"[a])
            a = int(np.argmax(values))
            candidate.table[info_key(card, history)] = [float(a == 0), float(a == 1)]
    value = expected_value(candidate, opponent) if hero_seat == 0 else -expected_value(opponent, candidate)
    return value, candidate


def exploitability(policy) -> float:
    """NashConv/2 in chips/hand for a policy specifying both seats."""
    return (best_response(policy, 0)[0] + best_response(policy, 1)[0]) / 2


def standard_error(samples) -> float:
    return float(np.std(samples, ddof=1) / np.sqrt(len(samples))) if len(samples) > 1 else 0.0
