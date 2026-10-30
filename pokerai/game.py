"""Two-player Kuhn poker. Private observations never include the other card.

Both players ante one chip. The deck is J,Q,K; one card each; one betting
round and a one-chip bet. Actions c/b mean check/bet, or fold/call when facing
a bet. Payoffs are net chips, zero-sum. Kuhn has no big blind.
"""
from dataclasses import dataclass
from itertools import permutations
from typing import Protocol
import numpy as np

CARDS = (0, 1, 2)
CARD_NAMES = ("J", "Q", "K")
DEALS = tuple(permutations(CARDS, 2))
HISTORIES = ("", "c", "b", "cb")
TERMINALS = ("cc", "bc", "bb", "cbc", "cbb")


def actor(history: str) -> int:
    if history not in HISTORIES:
        raise ValueError(f"Not a decision history: {history!r}")
    return len(history) % 2


def info_key(card: int, history: str) -> str:
    return f"{card}:{history}"


def action_labels(history: str) -> tuple[str, str]:
    actor(history)
    return ("fold", "call") if history.endswith("b") else ("check", "bet")


def payoff(cards: tuple[int, int], history: str, player: int = 0) -> float:
    if history not in TERMINALS:
        raise ValueError(f"Not a terminal history: {history!r}")
    if len(set(cards)) != 2 or any(c not in CARDS for c in cards):
        raise ValueError("Deal must contain two distinct J/Q/K cards")
    if history == "bc":
        value = 1.0
    elif history == "cbc":
        value = -1.0
    else:
        value = (1.0 if cards[0] > cards[1] else -1.0) * (1 if history == "cc" else 2)
    return value if player == 0 else -value


def normalize(values) -> np.ndarray:
    values = np.asarray(values, dtype=np.float64)
    if values.shape != (2,) or not np.all(np.isfinite(values)) or np.any(values < 0):
        raise ValueError("A policy must contain two finite nonnegative probabilities")
    return values / values.sum() if values.sum() > 0 else np.array([0.5, 0.5])


class Policy(Protocol):
    def probabilities(self, card: int, history: str, player: int) -> np.ndarray: ...


@dataclass
class TablePolicy:
    table: dict[str, list[float]]

    def probabilities(self, card: int, history: str, player: int) -> np.ndarray:
        if actor(history) != player:
            raise ValueError("Wrong player for history")
        return normalize(self.table.get(info_key(card, history), [0.5, 0.5]))


def equilibrium(alpha: float = 1 / 3) -> TablePolicy:
    """Analytic Kuhn Nash family, used as an independent solver oracle."""
    if not 0 <= alpha <= 1 / 3:
        raise ValueError("alpha must be in [0,1/3]")
    bets = {"": (alpha, 0, 3 * alpha), "c": (1 / 3, 0, 1),
            "b": (0, 1 / 3, 1), "cb": (0, alpha + 1 / 3, 1)}
    return TablePolicy({info_key(c, h): [1 - bets[h][c], bets[h][c]]
                        for h in HISTORIES for c in CARDS})


@dataclass(frozen=True)
class HandObservation:
    """All information legally available to one player after a hand."""
    hero_card: int
    hero_seat: int
    history: str
    revealed_opponent_card: int | None = None

    def __post_init__(self):
        if self.hero_card not in CARDS or self.hero_seat not in (0, 1):
            raise ValueError("Invalid hero observation")
        if self.history not in TERMINALS:
            raise ValueError("A hand observation must be terminal")
        if self.revealed_opponent_card is not None:
            if self.history in ("bc", "cbc"):
                raise ValueError("Folded hands must not reveal the opponent card")
            if self.revealed_opponent_card not in CARDS or self.revealed_opponent_card == self.hero_card:
                raise ValueError("Invalid revealed card")


def observe(cards: tuple[int, int], history: str, hero: int) -> HandObservation:
    return HandObservation(cards[hero], hero, history,
                           cards[1 - hero] if history in ("cc", "bb", "cbb") else None)


def play_hand(policies: tuple[Policy, Policy], rng: np.random.Generator,
              cards: tuple[int, int] | None = None) -> tuple[tuple[int, int], str]:
    cards = DEALS[int(rng.integers(len(DEALS)))] if cards is None else cards
    history = ""
    while history not in TERMINALS:
        seat = actor(history)
        probs = normalize(policies[seat].probabilities(cards[seat], history, seat))
        history += "cb"[int(rng.choice(2, p=probs))]
    return cards, history
