import copy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from pokerai.holdem.cards import card, evaluate
from pokerai.holdem.engine import HoldemState
from pokerai.holdem.policies import BlueprintPolicy, HeuristicPolicy, decision_probabilities, info_key
from pokerai.holdem.search import load_blueprint
from pokerai.web.analysis import AnalysisService, build_observation


def opening():
    return {"hole": ["7s", "2h"], "board": [], "position": "IP", "pot_bb": 1.5,
            "hero_commit_bb": .5, "to_call_bb": .5, "hero_stack_bb": 99.5,
            "opponent_stack_bb": 99, "opponent_action": "none", "samples": 4, "seed": 4321}


class BlueprintSupportTests(unittest.TestCase):
    def setUp(self):
        self.obs = build_observation(opening())
        self.key = info_key(self.obs, True)
        self.table = {self.key: [0, 0, 0, 0, 1]}

    def test_legacy_entry_is_preserved_but_uses_fallback_without_coverage(self):
        saved = copy.deepcopy(self.table)
        policy = BlueprintPolicy(self.table)
        np.testing.assert_array_equal(policy.probabilities(self.obs), HeuristicPolicy().probabilities(self.obs))
        provenance = policy.provenance(self.obs)
        self.assertEqual(provenance["source"], "heuristic_fallback")
        self.assertEqual(provenance["reason"], "node_support_unavailable")
        self.assertIsNone(provenance["node_decisions"], "Unknown coverage is not zero observed decisions")
        self.assertTrue(provenance["table_hit"])
        self.assertEqual(provenance["table_weight"], 0)
        self.assertEqual(decision_probabilities(policy.probabilities(self.obs), self.obs)[4], 0)
        self.assertEqual(self.table, saved)

    def test_supported_entries_blend_and_remain_private_card_isolated(self):
        policy = BlueprintPolicy(self.table, {self.key: 32}, prior_decisions=32)
        fallback = HeuristicPolicy().probabilities(self.obs)
        expected = .5 * fallback + .5 * np.array([0, 0, 0, 0, 1])
        np.testing.assert_allclose(policy.probabilities(self.obs), expected)
        self.assertEqual(policy.provenance(self.obs)["table_weight"], .5)
        self.assertEqual(policy.provenance(self.obs)["node_decisions"], 32)
        changed = replace(self.obs, opponent_hole=(card("As"), card("Ah")))
        np.testing.assert_array_equal(policy.probabilities(changed), policy.probabilities(self.obs))
        self.assertEqual(policy.provenance(changed), policy.provenance(self.obs))
        less = BlueprintPolicy(self.table, {self.key: 1})
        self.assertLess(less.provenance(self.obs)["table_weight"], .04)
        self.assertGreater(policy.probabilities(self.obs)[4], 0, "A supported entry can still select a shove; this is not a universal ban")

    def test_zero_and_unseen_coverage_are_distinct_and_inputs_are_validated(self):
        zero = BlueprintPolicy(self.table, {self.key: 0})
        self.assertEqual(zero.provenance(self.obs)["node_decisions"], 0)
        self.assertEqual(zero.provenance(self.obs)["reason"], "zero_recorded_decisions")
        unseen = BlueprintPolicy().provenance(self.obs)
        self.assertEqual(unseen["reason"], "unseen_node")
        self.assertFalse(unseen["table_hit"])
        for invalid in ([1], {self.key: True}, {self.key: -1}, {self.key: 1.5}, {"missing": 1}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                BlueprintPolicy(self.table, invalid)
        for prior in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                BlueprintPolicy(self.table, prior_decisions=prior)

    def test_artifact_loader_keeps_legacy_and_support_schemas_explicit(self):
        root = Path(__file__).resolve().parent / ".tmp"
        root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as directory:
            path = Path(directory) / "coverage.json"
            artifact = {"game": "heads_up_no_limit_holdem", "table": self.table}
            path.write_text(json.dumps(artifact), encoding="utf-8")
            loaded = load_blueprint(path)
            self.assertEqual(loaded.table, self.table)
            self.assertIsNone(loaded.node_support)
            artifact.update(node_support_schema=1, node_support={self.key: 16}, blueprint_prior_decisions=16)
            path.write_text(json.dumps(artifact), encoding="utf-8")
            loaded = load_blueprint(path)
            self.assertEqual(loaded.provenance(self.obs)["table_weight"], .5)
            self.assertEqual(loaded.node_support, {self.key: 16})
            artifact["node_support_schema"] = 2
            path.write_text(json.dumps(artifact), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_blueprint(path)

    def test_web_discloses_fallback_and_never_hides_the_underlying_legal_shove(self):
        service = AnalysisService()
        service.blueprint = BlueprintPolicy(self.table)
        for mode in ("adaptive", "neural", "blueprint"):
            result = service.analyze({**opening(), "mode": mode})
            provenance = result["blueprint"]
            self.assertEqual(provenance["source"], "heuristic_fallback")
            self.assertIsNone(provenance["node_decisions"])
            self.assertEqual(provenance["used_by_policy"], mode != "neural")
            all_actions = result["actions"] + result["other_actions"]
            self.assertEqual(len([a for a in all_actions if a["id"] == 4]), 1)
            self.assertLessEqual(sum(a["id"] >= 2 and a["frequency"] > 0 for a in result["actions"]), 2)
            if mode == "blueprint":
                self.assertEqual(next(a["frequency"] for a in all_actions if a["id"] == 4), 0)

    def test_independent_jam_diagnostic_accounting_matches_terminal_engine(self):
        for seed in (7, 4181, 4182):
            world = HoldemState.from_observation(self.obs, np.random.default_rng(seed), (card("As"), card("Ah")))
            world.step(4)
            folded = world.clone()
            folded.step(0)
            self.assertEqual((folded.rewards[0] + self.obs.contributions[0]) / self.obs.big_blind, 1.5)
            world.step(1)
            hero, opponent = evaluate((*world.holes[0], *world.board)), evaluate((*world.holes[1], *world.board))
            share = float(hero > opponent) + .5 * float(hero == opponent)
            future_value = (world.rewards[0] + self.obs.contributions[0]) / self.obs.big_blind
            self.assertEqual(future_value, 200 * share - 99.5)


if __name__ == "__main__":
    unittest.main()
