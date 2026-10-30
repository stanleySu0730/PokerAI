"""Known synthetic weaknesses and a Bayesian mixture learned from legal observations."""
import numpy as np
from .game import CARDS, HandObservation, TablePolicy, actor, equilibrium, normalize


class Archetype:
    def __init__(self, name: str):
        if name not in ("calling_station", "overfolder", "maniac", "tight", "random"):
            raise ValueError(name)
        self.name = name

    def probabilities(self, card, history, player):
        facing = history.endswith("b")
        if self.name == "calling_station":
            p = (0.85, 0.95, 1.0)[card] if facing else (0.05, 0.10, 0.80)[card]
        elif self.name == "overfolder":
            p = (0.02, 0.05, 0.75)[card] if facing else (0.10, 0.20, 0.80)[card]
        elif self.name == "maniac":
            p = (0.70, 0.80, 1.0)[card] if facing else (0.90, 0.90, 0.95)[card]
        elif self.name == "tight":
            p = (0.0, 0.10, 1.0)[card] if facing else (0.01, 0.02, 0.95)[card]
        else:
            p = 0.5
        return np.array([1 - p, p])


PROFILE_NAMES = ("equilibrium", "calling_station", "overfolder", "maniac", "tight", "random")


def profiles(baseline=None):
    return [baseline or equilibrium()] + [Archetype(n) for n in PROFILE_NAMES[1:]]


class MixturePolicy:
    def __init__(self, candidates, weights):
        self.candidates = candidates
        self.weights = np.asarray(weights).copy()

    def probabilities(self, card, history, player):
        return normalize(sum(w * p.probabilities(card, history, player)
                             for w, p in zip(self.weights, self.candidates)))


class OpponentModel:
    """Hypothesis posterior with forgetting, latent-card marginalization, and a floor.

    Posterior weights describe persistent opponent types. To query within a
    hand, condition each hypothesis on its earlier actions for that candidate
    card; using fixed weights at every node would incorrectly resample the
    opponent type at each action. This is a finite hypothesis library, not a
    universal opponent estimator. Forgetting enables adaptation to changes.
    """
    def __init__(self, baseline=None, forgetting=0.97):
        if not 0 < forgetting <= 1:
            raise ValueError("forgetting must be in (0,1]")
        self.candidates = profiles(baseline)
        self.weights = np.ones(len(self.candidates)) / len(self.candidates)
        self.forgetting = forgetting
        self.hands = 0
        self.shifts = 0
        self.last_shift_hand = None
        self._reference = self.weights.copy()

    @staticmethod
    def _action_likelihood(candidate, card, opponent_seat, history):
        value = 1.0
        for t, action in enumerate(history):
            prefix = history[:t]
            if actor(prefix) == opponent_seat:
                value *= candidate.probabilities(card, prefix, opponent_seat)["cb".index(action)]
        return value

    def update(self, observation: HandObservation):
        cards = [c for c in CARDS if c != observation.hero_card]
        revealed = observation.revealed_opponent_card
        likelihoods = []
        for candidate in self.candidates:
            likelihoods.append(sum(self._action_likelihood(candidate, c, 1 - observation.hero_seat,
                                                          observation.history)
                                   for c in cards if revealed is None or c == revealed) / len(cards))
        prior = self.weights ** self.forgetting
        posterior = prior * np.maximum(likelihoods, 1e-12)
        posterior /= posterior.sum()
        self.weights = 0.999 * posterior + 0.001 / len(posterior)
        self.hands += 1
        if self.hands % 20 == 0:
            if 0.5 * np.abs(self.weights - self._reference).sum() > 0.5:
                self.shifts += 1
                self.last_shift_hand = self.hands
            self._reference = self.weights.copy()

    @property
    def confidence(self):
        entropy = -sum(w * np.log(max(w, 1e-12)) for w in self.weights)
        return float((1 - entropy / np.log(len(self.weights))) * self.hands / (self.hands + 30))

    def probabilities(self, card, history, player):
        weights = self.weights * np.array([self._action_likelihood(p, card, player, history)
                                           for p in self.candidates])
        if weights.sum() < 1e-12:
            weights = self.weights
        weights /= weights.sum()
        return normalize(sum(w * p.probabilities(card, history, player)
                             for w, p in zip(weights, self.candidates)))

    def snapshot(self):
        # Resolve the latent-type mixture once per information set. The search
        # traverses these same nodes many times; recomputing Bayes weights on
        # each traversal wastes most of the refresh budget.
        from .game import HISTORIES, info_key
        return TablePolicy({info_key(c, h): self.probabilities(c, h, actor(h)).tolist()
                            for h in HISTORIES for c in CARDS})

    def summary(self):
        return {"hands": self.hands, "confidence": self.confidence,
                "posterior": dict(zip(PROFILE_NAMES, self.weights.tolist())),
                "shift_flags": self.shifts, "last_shift_hand": self.last_shift_hand}
