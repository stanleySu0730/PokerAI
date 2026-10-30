"""Reproducible local study latency measurements with seeded output checks."""
from pathlib import Path
import argparse
import copy
from contextlib import nullcontext
import json
import platform
import statistics
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pokerai.web.analysis import AnalysisService
from pokerai.holdem.engine import HoldemState


def benchmark(repeats=3, reuse_values=True):
    common = {"hole": ["As", "Kh"], "position": "IP", "hero_commit_bb": 0,
              "opponent": "unknown", "opponent_action": "auto", "samples": 8, "depth": 1, "seed": 7}
    cases = {
        "preflop": {**common, "board": [], "pot_bb": 1.5, "hero_commit_bb": 0.5,
                    "to_call_bb": 0.5, "hero_stack_bb": 99.5, "opponent_stack_bb": 99},
        "flop": {**common, "board": ["Qs", "Jh", "2d"], "pot_bb": 8, "to_call_bb": 2,
                 "hero_stack_bb": 97, "opponent_stack_bb": 95},
        "river": {**common, "board": ["Qs", "Jh", "2d", "9c", "4h"], "pot_bb": 20,
                  "to_call_bb": 0, "hero_stack_bb": 90, "opponent_stack_bb": 90},
    }
    times, signatures, reused = [], {}, []
    for repeat in range(repeats):
        service = AnalysisService(ROOT)
        start = time.perf_counter()
        hits = 0
        for name, payload in cases.items():
            for mode in ("adaptive", "neural", "blueprint"):
                if not reuse_values:
                    service.value_cache.clear()
                result = service.analyze({**payload, "mode": mode})
                signature = {key: result[key] for key in ("actions", "other_actions", "equity", "pot_odds", "spr")}
                case_key = f"{name}/{mode}"
                if case_key in signatures and signatures[case_key] != signature:
                    raise AssertionError(f"Seeded analysis changed across repeats: {case_key}")
                signatures[case_key] = signature
                hits += bool(result.get("values_cached", False))
        times.append(1000 * (time.perf_counter() - start))
        reused.append(hits)
    state = HoldemState(stacks=200)
    for _ in range(4):
        state.step(1)
    clone_times = []
    for _ in range(repeats):
        start = time.perf_counter()
        for _ in range(2000):
            state.clone()
        clone_times.append(1000 * (time.perf_counter() - start))
    return {"python": platform.python_version(), "platform": platform.platform(), "repeats": repeats,
            "scope": "Nine uncached full-result requests per repeat; model loading excluded. Three spots across three policy tabs. Samples=8, depth=1, seed=7.",
            "rollout_value_reuse_enabled": reuse_values,
            "batch_ms": times, "median_batch_ms": statistics.median(times),
            "value_cache_hits_per_batch": reused,
            "clone_2000_ms": clone_times, "median_clone_2000_ms": statistics.median(clone_times),
            "signatures": signatures}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--reference", action="store_true", help="Use deepcopy and disable rollout-value reuse for a controlled reference")
    args = parser.parse_args()
    context = patch.object(HoldemState, "clone", lambda self: copy.deepcopy(self)) if args.reference else nullcontext()
    with context:
        report = benchmark(reuse_values=not args.reference)
    report["branch_copy"] = "deepcopy reference" if args.reference else "mutable-container copies"
    if args.compare:
        previous = json.loads(args.compare.read_text(encoding="utf-8"))
        report["seeded_parity"] = report["signatures"] == previous["signatures"]
        if not report["seeded_parity"]:
            raise AssertionError("Analysis outputs changed from the saved baseline")
        report["batch_speedup"] = previous["median_batch_ms"] / report["median_batch_ms"]
        report["clone_speedup"] = previous["median_clone_2000_ms"] / report["median_clone_2000_ms"]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "signatures"}, indent=2))
