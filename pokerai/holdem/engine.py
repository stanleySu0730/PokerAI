"""Heads-up no-limit Hold'em with full streets and arbitrary legal raise-to amounts.

The neural/search action interface is an abstraction: fold, check/call,
half-pot, pot, all-in. Chip accounting is integer-valued. Heads-up unmatched
contributions are returned before showdown settlement. There is no rake.
"""
from dataclasses import dataclass
import copy
import math
import numpy as np
from .cards import evaluate
from .config import POT_BET_FRACTIONS

ACTION_NAMES = ("fold", "check/call", f"{100 * POT_BET_FRACTIONS[0]:g}%-pot",
                f"{100 * POT_BET_FRACTIONS[1]:g}%-pot", "all-in")
STREET_NAMES = ("preflop", "flop", "turn", "river")
N_ACTIONS = 5


def call_pot_odds(to_call, pot, stack):
    """Break-even equity for a call, excluding chips the opponent must get back."""
    call = min(to_call, stack)
    contestable_pot = pot - (to_call - call)
    return call / max(1, contestable_pot + call)


@dataclass(frozen=True)
class ActionEvent:
    player: int
    street: int
    board: tuple[int, ...]
    pot: int
    stacks: tuple[int, int]
    street_contributions: tuple[int, int]
    current_bet: int
    last_full_raise: int
    button: int
    kind: str
    raise_to: int | None
    abstract_action: int | None
    legal_mask: tuple[bool, ...]

    @property
    def to_call(self):
        return max(0, self.current_bet - self.street_contributions[self.player])


@dataclass(frozen=True)
class Observation:
    player: int
    hole: tuple[int, int]
    board: tuple[int, ...]
    button: int
    street: int
    stacks: tuple[int, int]
    starting_stacks: tuple[int, int]
    contributions: tuple[int, int]
    street_contributions: tuple[int, int]
    current_bet: int
    last_full_raise: int
    big_blind: int
    small_blind: int
    actor: int | None
    pending: tuple[int, ...]
    history: tuple[ActionEvent, ...]
    terminal: bool
    rewards: tuple[float, float] | None
    opponent_hole: tuple[int, int] | None
    legal_targets: tuple[int, ...]
    pot_sizing_seat: int | None = None

    @property
    def pot(self):
        return sum(self.contributions)

    @property
    def to_call(self):
        return max(0, self.current_bet - self.street_contributions[self.player])

    @property
    def legal_mask(self):
        return np.array([x >= 0 for x in self.legal_targets], dtype=bool)


class HoldemState:
    def __init__(self, seed=7, stacks=200, button=0, small_blind=1, big_blind=2, deck=None,
                 *, pot_sizing_seat=None):
        starting = (stacks, stacks) if isinstance(stacks, int) else tuple(stacks)
        if len(starting) != 2 or any(not isinstance(s, int) or s < 1 for s in starting):
            raise ValueError("Two positive integer stacks required")
        if button not in (0, 1) or not isinstance(small_blind, int) or not isinstance(big_blind, int) or not 0 < small_blind <= big_blind:
            raise ValueError("Invalid button/blinds")
        self.starting_stacks = starting
        self.stacks = list(starting)
        self.button = button
        self.pot_sizing_seat = pot_sizing_seat
        self.small_blind, self.big_blind = small_blind, big_blind
        shuffled = np.random.default_rng(seed).permutation(52).tolist() if deck is None else list(deck)
        if len(shuffled) != 52 or set(shuffled) != set(range(52)):
            raise ValueError("deck must be a permutation of all 52 cards")
        # First card goes to the big blind; button is dealt last each pass.
        self.holes = [None, None]
        self.holes[1 - button] = (shuffled[0], shuffled[2])
        self.holes[button] = (shuffled[1], shuffled[3])
        self.deck = shuffled[4:]
        self.cursor = 0
        self.board = []
        self.street = 0
        self.contributions = [0, 0]
        self.street_contributions = [0, 0]
        self.history = []
        self.terminal = False
        self.folded = None
        self.rewards = None
        self._pay(button, min(small_blind, self.stacks[button]))
        self._pay(1 - button, min(big_blind, self.stacks[1 - button]))
        self.current_bet = max(self.street_contributions)
        self.last_full_raise = big_blind
        self.pending = {p for p in (0, 1) if self.stacks[p] > 0}
        self.actor = button
        self._progress()

    @property
    def pot(self):
        return sum(self.contributions)

    def clone(self):
        # Copy every mutable container. Cards, rewards, starting stacks, and
        # frozen ActionEvents contain only immutable values and can be shared.
        # Keep this list in sync if additional mutable state fields are added.
        branch = copy.copy(self)
        for name in ("stacks", "holes", "deck", "board", "contributions", "street_contributions", "history"):
            setattr(branch, name, getattr(self, name).copy())
        branch.pending = self.pending.copy()
        return branch

    def _pay(self, player, amount):
        if amount < 0 or amount > self.stacks[player]:
            raise ValueError("Invalid chip transfer")
        self.stacks[player] -= amount
        self.contributions[player] += amount
        self.street_contributions[player] += amount

    def raise_to_bounds(self):
        """Inclusive street totals in chips, including a short all-in as the sole size."""
        player = self.actor
        if self.terminal or self.stacks[1 - player] == 0:
            return None
        maximum = self.street_contributions[player] + self.stacks[player]
        if maximum <= self.current_bet:
            return None
        return min(self.current_bet + self.last_full_raise, maximum), maximum

    def legal_targets(self, player=None):
        player = self.actor if player is None else player
        if self.terminal or player != self.actor:
            return (-1,) * N_ACTIONS
        owed = max(0, self.current_bet - self.street_contributions[player])
        targets = [-1, self.street_contributions[player] + min(owed, self.stacks[player]), -1, -1, -1]
        if owed:
            targets[0] = 0
        bounds = self.raise_to_bounds()
        if bounds is not None:
            minimum, maximum = bounds
            after_call_pot = self.pot + min(owed, self.stacks[player])
            targets[4] = maximum  # short all-in raises are permitted
            for slot, fraction in zip((2, 3), POT_BET_FRACTIONS):
                target = max(minimum, self.current_bet + math.ceil(fraction * after_call_pot))
                if target < maximum:
                    targets[slot] = target
            if targets[2] == targets[3]:
                targets[3] = -1
            # Practice shortcuts and coach frequencies use the pot-size menu.
            # A human can also submit any legal street total through act().
            if player == self.pot_sizing_seat and maximum > max(minimum, self.current_bet + after_call_pot):
                targets[4] = -1
        return tuple(targets)

    def observation(self, player=None):
        player = self.actor if player is None else player
        if player not in (0, 1):
            raise ValueError("Choose a seat for terminal observations")
        opponent_hole = self.holes[1 - player] if self.terminal and self.folded is None else None
        return Observation(player, self.holes[player], tuple(self.board), self.button, self.street,
                           tuple(self.stacks), self.starting_stacks, tuple(self.contributions),
                           tuple(self.street_contributions), self.current_bet, self.last_full_raise,
                           self.big_blind, self.small_blind, self.actor, tuple(sorted(self.pending)),
                           tuple(self.history), self.terminal, self.rewards, opponent_hole,
                           self.legal_targets(player), self.pot_sizing_seat)

    def step(self, action: int):
        if not isinstance(action, (int, np.integer)) or not 0 <= action < N_ACTIONS:
            raise ValueError("Action index must be 0..4")
        targets = self.legal_targets()
        if targets[action] < 0:
            raise ValueError(f"Illegal action {action}")
        if action == 0:
            self.act("fold", abstract_action=action)
        elif action == 1:
            self.act("call", abstract_action=action)
        else:
            self.act("raise", targets[action], abstract_action=action)
        return self

    def act(self, kind: str, raise_to=None, abstract_action=None):
        if self.terminal:
            raise ValueError("Hand is over")
        player = self.actor
        owed = max(0, self.current_bet - self.street_contributions[player])
        if kind == "fold" and owed == 0:
            raise ValueError("Cannot fold when check is available")
        if kind not in ("fold", "call", "raise"):
            raise ValueError("Unknown action kind")
        if kind == "raise":
            bounds = self.raise_to_bounds()
            if bounds is None:
                raise ValueError("Raising is unavailable at this decision")
            minimum, maximum = bounds
            if type(raise_to) is not int or not minimum <= raise_to <= maximum:
                raise ValueError(f"Choose a street total from {minimum / self.big_blind:g} to {maximum / self.big_blind:g} BB")
        event = ActionEvent(player, self.street, tuple(self.board), self.pot, tuple(self.stacks),
                            tuple(self.street_contributions), self.current_bet, self.last_full_raise,
                            self.button, kind, raise_to, abstract_action,
                            tuple(t >= 0 for t in self.legal_targets(player)))
        self.history.append(event)
        if kind == "fold":
            self.folded = player
            self.stacks[1 - player] += self.pot
            self._finish()
            return
        if kind == "call":
            self._pay(player, min(owed, self.stacks[player]))
            self.pending.discard(player)
        else:
            increment = raise_to - self.current_bet
            self._pay(player, raise_to - self.street_contributions[player])
            self.current_bet = raise_to
            if increment >= self.last_full_raise:
                self.last_full_raise = increment
            self.pending = {1 - player} if self.stacks[1 - player] > 0 else set()
        self.actor = 1 - player
        self._progress()

    def _deal_street(self):
        self.street += 1
        count = 3 if self.street == 1 else 1
        self.cursor += 1  # burn one unknown card
        self.board.extend(self.deck[self.cursor:self.cursor + count])
        self.cursor += count
        self.street_contributions = [0, 0]
        self.current_bet = 0
        self.last_full_raise = self.big_blind
        self.pending = {p for p in (0, 1) if self.stacks[p] > 0}
        self.actor = 1 - self.button

    def _progress(self):
        self.pending = {p for p in self.pending if self.stacks[p] > 0}
        if min(self.stacks) == 0:
            live = next((p for p in (0, 1) if self.stacks[p] > 0), None)
            if live is not None and self.street_contributions[live] < self.current_bet:
                self.pending = {live}
                self.actor = live
                return
            while self.street < 3:
                self._deal_street()
            self._showdown()
            return
        if not self.pending:
            if self.street == 3:
                self._showdown()
            else:
                self._deal_street()
            return
        if self.actor not in self.pending:
            self.actor = 1 - self.actor

    def _showdown(self):
        matched = min(self.contributions)
        for player in (0, 1):
            self.stacks[player] += self.contributions[player] - matched
        a = evaluate((*self.holes[0], *self.board))
        b = evaluate((*self.holes[1], *self.board))
        if a == b:
            self.stacks[0] += matched
            self.stacks[1] += matched
        else:
            self.stacks[0 if a > b else 1] += 2 * matched
        self._finish()

    def _finish(self):
        self.terminal = True
        self.actor = None
        self.pending = set()
        self.rewards = tuple(float(self.stacks[p] - self.starting_stacks[p]) for p in (0, 1))
        assert sum(self.stacks) == sum(self.starting_stacks)
        assert sum(self.rewards) == 0

    @classmethod
    def from_observation(cls, obs: Observation, rng, opponent_hole):
        """Build a simulated world from public data, never clone the true deal."""
        known = set((*obs.hole, *obs.board, *opponent_hole))
        if len(known) != len(obs.hole) + len(obs.board) + 2:
            raise ValueError("Simulation cards collide")
        state = cls.__new__(cls)
        state.starting_stacks = obs.starting_stacks
        state.pot_sizing_seat = obs.pot_sizing_seat
        state.stacks = list(obs.stacks)
        state.button, state.small_blind, state.big_blind = obs.button, obs.small_blind, obs.big_blind
        state.holes = [None, None]
        state.holes[obs.player], state.holes[1 - obs.player] = obs.hole, tuple(opponent_hole)
        state.deck = rng.permutation([c for c in range(52) if c not in known]).tolist()
        state.cursor = 0
        state.board = list(obs.board)
        state.street = obs.street
        state.contributions = list(obs.contributions)
        state.street_contributions = list(obs.street_contributions)
        state.history = list(obs.history)
        state.terminal, state.folded, state.rewards = False, None, None
        state.current_bet, state.last_full_raise = obs.current_bet, obs.last_full_raise
        state.pending, state.actor = set(obs.pending), obs.actor
        return state
