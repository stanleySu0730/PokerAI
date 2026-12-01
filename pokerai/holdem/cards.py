"""Exact best-five-of-seven hand ranking without a third-party evaluator.

Card integer = rank_index*4 + suit, rank_index 0..12 represents 2..A.
Ranks are lexicographically comparable tuples; larger tuples win.
"""
from collections import Counter
from itertools import combinations

RANKS = "23456789TJQKA"
SUITS = "cdhs"
CATEGORIES = ("high card", "pair", "two pair", "three of a kind", "straight", "flush",
              "full house", "four of a kind", "straight flush")


def card(text: str) -> int:
    text = text.strip()
    if len(text) != 2 or text[0].upper() not in RANKS or text[1].lower() not in SUITS:
        raise ValueError(f"Invalid card: {text!r}; use e.g. As, Td, 2c")
    return 4 * RANKS.index(text[0].upper()) + SUITS.index(text[1].lower())


def show(c: int) -> str:
    return RANKS[c // 4] + SUITS[c % 4]


def hand_class(hole):
    """Map two private cards to one of the 169 rank/suitedness classes."""
    high, low = sorted(hole, key=lambda c: c // 4, reverse=True)
    ranks = RANKS[high // 4] + RANKS[low // 4]
    return ranks if high // 4 == low // 4 else ranks + ("s" if high % 4 == low % 4 else "o")


def straight_high(ranks) -> int:
    values = set(ranks)
    if 14 in values:
        values.add(1)
    for high in range(14, 4, -1):
        if all(high - d in values for d in range(5)):
            return high
    return 0


def evaluate(cards) -> tuple[int, ...]:
    """Rank 5-7 distinct cards, including wheel straights and board ties."""
    cards = tuple(cards)
    if not 5 <= len(cards) <= 7 or len(set(cards)) != len(cards) or any(not 0 <= c < 52 for c in cards):
        raise ValueError("Expected 5-7 distinct cards from a standard deck")
    ranks = [c // 4 + 2 for c in cards]
    counts = Counter(ranks)
    flush_suit = next((s for s in range(4) if sum(c % 4 == s for c in cards) >= 5), None)
    flush = sorted((c // 4 + 2 for c in cards if c % 4 == flush_suit), reverse=True) if flush_suit is not None else []
    if flush and (high := straight_high(flush)):
        return (8, high)
    quads = sorted((r for r, n in counts.items() if n == 4), reverse=True)
    if quads:
        return (7, quads[0], max(r for r in ranks if r != quads[0]))
    trips = sorted((r for r, n in counts.items() if n >= 3), reverse=True)
    if trips:
        pairs = sorted((r for r, n in counts.items() if n >= 2 and r != trips[0]), reverse=True)
        if pairs:
            return (6, trips[0], pairs[0])
    if flush:
        return (5, *flush[:5])
    if high := straight_high(ranks):
        return (4, high)
    if trips:
        kickers = sorted((r for r in counts if r != trips[0]), reverse=True)[:2]
        return (3, trips[0], *kickers)
    pairs = sorted((r for r, n in counts.items() if n >= 2), reverse=True)
    if len(pairs) >= 2:
        return (2, pairs[0], pairs[1], max(r for r in ranks if r not in pairs[:2]))
    if pairs:
        return (1, pairs[0], *sorted((r for r in counts if r != pairs[0]), reverse=True)[:3])
    return (0, *sorted(counts, reverse=True)[:5])


def reference_rank5(cards):
    """Independent five-card oracle for tests; seven-card production is direct."""
    ranks = sorted((c // 4 + 2 for c in cards), reverse=True)
    counts = sorted(((ranks.count(r), r) for r in set(ranks)), reverse=True)
    same_suit = len({c % 4 for c in cards}) == 1
    distinct = sorted(set(ranks))
    high = 5 if distinct == [2, 3, 4, 5, 14] else (distinct[-1] if len(distinct) == 5 and distinct[-1] - distinct[0] == 4 else 0)
    pattern = [n for n, _ in counts]
    ordered = [r for _, r in counts]
    if same_suit and high:
        return (8, high)
    if pattern == [4, 1]:
        return (7, *ordered)
    if pattern == [3, 2]:
        return (6, *ordered)
    if same_suit:
        return (5, *ranks)
    if high:
        return (4, high)
    if pattern == [3, 1, 1]:
        return (3, *ordered)
    if pattern == [2, 2, 1]:
        return (2, *ordered)
    if pattern == [2, 1, 1, 1]:
        return (1, *ordered)
    return (0, *ranks)


def reference_rank7(cards):
    return max(reference_rank5(c) for c in combinations(cards, 5))
