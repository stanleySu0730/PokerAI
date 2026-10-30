"""Poker judgment checks for the heads-up, no-rake cash-game study policies.

This diagnostic separates clear errors from patterns needing poker review.
It is not a strength or profitability benchmark.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pokerai.web.analysis import AnalysisService


def strategic_reviews(name, actions):
    """Review heuristics, separate from proven no-fold invariants.

    A multiple of Monte Carlo SE is a screening threshold, not a calibrated
    confidence bound: systematic continuation/range error is not included.
    """
    by_id = {action["id"]: action for action in actions}
    findings = []
    if name == "72 offsuit unopened":
        shove = by_id.get(4, {}).get("frequency", 0)
        raises = sum(a["frequency"] for a in actions if a["id"] >= 2)
        if shove > .05:
            findings.append({"kind": "weak_hand_deep_shove", "all_in_frequency": shove,
                "reason": "Deep weak-hand open jams need strategic review; this threshold is a diagnostic, not a proof of incorrect play."})
        if raises > .50:
            findings.append({"kind": "weak_hand_opening_aggression", "raise_frequency": raises,
                "reason": "Frequent 72o opens need review under the assumed opponent; this is not a universal opening ban."})
    call, fold = by_id.get(1), by_id.get(0)
    if name == "AA on dangerous flop" and call and fold and fold["frequency"] > .05 and call["ev_bb"] > 3 * call["se_bb"]:
        findings.append({"kind": "overpair_small_bet_fold", "fold_frequency": fold["frequency"],
            "call_ev_bb": call["ev_bb"], "call_se_bb": call["se_bb"],
            "reason": "AA folds to a small flop bet despite a positive call estimate exceeding three Monte Carlo SEs. Review model bias and policy quality; do not impose a universal postflop AA no-fold rule."})
    return findings


def audit(samples=4):
    fresh = {"board": [], "position": "IP", "pot_bb": 1.5, "hero_commit_bb": 0.5,
             "to_call_bb": 0.5, "hero_stack_bb": 99.5, "opponent_stack_bb": 99,
             "opponent_action": "none", "samples": samples, "depth": 1, "seed": 7}
    cases = [("AA unopened", {**fresh, "hole": ["As", "Ah"]}, "no_fold"),
             ("KK unopened", {**fresh, "hole": ["Ks", "Kh"]}, "no_fold"),
             ("QQ unopened", {**fresh, "hole": ["Qs", "Qh"]}, "no_fold"),
             ("AK suited unopened", {**fresh, "hole": ["As", "Ks"]}, "no_fold"),
             ("AK offsuit unopened", {**fresh, "hole": ["As", "Kh"]}, "no_fold"),
             ("72 offsuit unopened", {**fresh, "hole": ["7s", "2h"]}, "review"),
             ("AA facing raise", {**fresh, "hole": ["As", "Ah"], "position": "OOP", "pot_bb": 4,
                 "hero_commit_bb": 1, "to_call_bb": 2, "hero_stack_bb": 99, "opponent_stack_bb": 97,
                 "opponent_action": "raise"}, "no_fold"),
             ("AA facing shove", {**fresh, "hole": ["As", "Ah"], "position": "OOP", "pot_bb": 101,
                 "hero_commit_bb": 1, "to_call_bb": 99, "hero_stack_bb": 99, "opponent_stack_bb": 0,
                 "opponent_action": "all_in"}, "no_fold"),
             ("Royal flush facing bet", {**fresh, "hole": ["As", "Ks"], "board": ["Qs", "Js", "Ts", "2h", "3c"],
                 "pot_bb": 8, "hero_commit_bb": 0, "to_call_bb": 2, "hero_stack_bb": 97,
                 "opponent_stack_bb": 95, "opponent_action": "bet"}, "no_fold"),
             ("AA on dangerous flop", {**fresh, "hole": ["As", "Ah"], "board": ["Ks", "Qh", "Jh"],
                 "pot_bb": 8, "hero_commit_bb": 0, "to_call_bb": 2, "hero_stack_bb": 97,
                 "opponent_stack_bb": 95, "opponent_action": "bet"}, "review")]
    river_cases = [("River top quads", ["As", "Ah"], ["Ac", "Ad", "Ks", "7h", "2c"]),
                   ("River nut flush", ["As", "6s"], ["Ks", "8s", "3s", "5h", "2d"]),
                   ("River nut straight", ["As", "Kh"], ["Qs", "Jd", "Tc", "7h", "2s"]),
                   ("River dry top set", ["As", "Ah"], ["Ad", "Kh", "9d", "6c", "2s"]),
                   ("River shared nuts", ["7h", "2d"], ["As", "Kd", "Qh", "Jc", "Ts"])]
    for name, hole, board in river_cases:
        for position in ("IP", "OOP"):
            cases.append((name + " " + position, {**fresh, "hole": hole, "board": board, "position": position,
                "pot_bb": 8, "hero_commit_bb": 0, "to_call_bb": 2, "hero_stack_bb": 97,
                "opponent_stack_bb": 95, "opponent_action": "bet"}, "no_fold"))
    service, rows, violations, review = AnalysisService(ROOT), [], [], []
    for name, payload, expectation in cases:
        for opponent in ("unknown", "calling_station", "overfolder"):
            for mode in ("adaptive", "neural", "blueprint"):
                result = service.analyze({**payload, "opponent": opponent, "mode": mode})
                actions = result["actions"] + result["other_actions"]
                fold = next((a["frequency"] for a in actions if a["id"] == 0), 0)
                shove = next((a["frequency"] for a in actions if a["id"] == 4), 0)
                row = {"case": name, "opponent": opponent, "mode": mode, "fold_frequency": fold,
                       "all_in_frequency": shove, "expectation": expectation,
                       "actions": actions, "poker_sanity": result.get("poker_sanity")}
                rows.append(row)
                if expectation == "no_fold" and fold > 1e-12:
                    violations.append({"case": name, "opponent": opponent, "mode": mode, "fold_frequency": fold})
                review.extend({"case": name, "opponent": opponent, "mode": mode, **finding}
                              for finding in strategic_reviews(name, actions))
    return {"scope": "100BB/player heads-up cash-game sanity cases, three policy tabs and three opponent assumptions; not an equilibrium or strength test.",
            "samples": samples, "seed": 7, "case_count": len(rows), "violation_count": len(violations),
            "violations": violations, "review_findings": review, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, choices=range(4, 65), default=4)
    parser.add_argument("--require-clean", action="store_true")
    args = parser.parse_args()
    report = audit(args.samples)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key not in ("rows", "violations")}, indent=2))
    if args.require_clean and report["violation_count"]:
        raise SystemExit(1)
