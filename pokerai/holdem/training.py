"""Auditable decision coverage for full-hand Hold'em training."""
from .cards import hand_class as preflop_class
from .engine import STREET_NAMES


class TrainingCoverage:
    def __init__(self):
        self.decisions = dict.fromkeys(STREET_NAMES, 0)
        self.preflop_positions = {"small_blind": 0, "big_blind": 0}
        self.preflop_classes = set()

    def observe(self, obs):
        self.decisions[STREET_NAMES[obs.street]] += 1
        if obs.street == 0:
            position = "small_blind" if obs.player == obs.button else "big_blind"
            self.preflop_positions[position] += 1
            self.preflop_classes.add(preflop_class(obs.hole))

    def summary(self):
        return {"decisions_by_street": dict(self.decisions),
                "preflop_decisions_by_position": dict(self.preflop_positions),
                "preflop_classes_seen": len(self.preflop_classes),
                "preflop_classes": sorted(self.preflop_classes),
                "possible_preflop_classes": 169}
