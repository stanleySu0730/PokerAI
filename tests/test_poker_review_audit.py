import unittest
from scripts.audit_poker_sanity import strategic_reviews


class ReviewAuditTests(unittest.TestCase):
    def test_weak_hand_opens_and_shoves_are_separate_review_findings(self):
        actions = [{"id": 0, "frequency": .2}, {"id": 1, "frequency": .1},
                   {"id": 2, "frequency": .3}, {"id": 3, "frequency": .3}, {"id": 4, "frequency": .1}]
        findings = strategic_reviews("72 offsuit unopened", actions)
        self.assertEqual([row["kind"] for row in findings], ["weak_hand_deep_shove", "weak_hand_opening_aggression"])
        self.assertEqual(strategic_reviews("AA unopened", actions), [], "Review triggers are context-specific")

    def test_noisy_overpair_values_do_not_trigger_the_three_se_review(self):
        actions = [{"id": 0, "frequency": .1, "ev_bb": 0, "se_bb": 0},
                   {"id": 1, "frequency": .9, "ev_bb": 5, "se_bb": 2}]
        self.assertEqual(strategic_reviews("AA on dangerous flop", actions), [])
        actions[1]["se_bb"] = 1
        self.assertEqual(strategic_reviews("AA on dangerous flop", actions)[0]["kind"], "overpair_small_bet_fold")
        actions[0]["frequency"] = 0
        self.assertEqual(strategic_reviews("AA on dangerous flop", actions), [])


if __name__ == "__main__":
    unittest.main()
