"""Seeded opponent-comparison latency and numerical replay checks."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pokerai.web.analysis import AnalysisService
from pokerai.holdem.policies import PROFILE_NAMES


def signature(result):
    data = {key: result[key] for key in ("rows", "other_rows", "equity_shift_pp", "policy_mode")}
    for column in ("reference", "selected"):
        values = result[column]
        data[column] = {key: values[key] for key in ("actions", "other_actions", "equity", "player_model")}
        encoded = json.dumps(values["opponent_range"], sort_keys=True).encode()
        data[column]["range_sha256"] = hashlib.sha256(encoded).hexdigest()
    return data


def benchmark(repeats=3, samples=8):
    common = {"hole": ["As", "Kh"], "position": "IP", "hero_commit_bb": 0,
              "opponent": "custom", "opponent_action": "auto", "samples": samples, "depth": 1, "seed": 7,
              "player_model": {"name": "Loose regular", "confidence": 0.65,
                  "weights": {key: 70 if key == "calling_station" else 30 if key == "maniac" else 0 for key in PROFILE_NAMES}}}
    cases = {
        "preflop": {**common, "board": [], "pot_bb": 1.5, "hero_commit_bb": 0.5,
                    "to_call_bb": 0.5, "hero_stack_bb": 99.5, "opponent_stack_bb": 99},
        "flop": {**common, "board": ["Qs", "Jh", "2d"], "pot_bb": 8, "to_call_bb": 2,
                 "hero_stack_bb": 97, "opponent_stack_bb": 95},
        "river": {**common, "board": ["Qs", "Jh", "2d", "9c", "4h"], "pot_bb": 20,
                  "to_call_bb": 0, "hero_stack_bb": 90, "opponent_stack_bb": 90},
    }
    cold_ms, cached_ms, signatures, cache_hits, example = [], [], {}, [], None
    for repeat in range(repeats):
        service = AnalysisService(ROOT)
        for warm in (False, True):
            hits = {"results": 0, "values": 0}
            start = time.perf_counter()
            for name, payload in cases.items():
                for mode in ("adaptive", "neural", "blueprint"):
                    result = service.compare({**payload, "mode": mode})
                    key, actual = f"{name}/{mode}", signature(result)
                    if key in signatures and signatures[key] != actual:
                        raise AssertionError(f"Comparison replay mismatch: {key}")
                    signatures[key] = actual
                    for column in ("reference", "selected"):
                        hits["results"] += bool(result[column]["cached"])
                        hits["values"] += bool(result[column]["values_cached"])
                    if repeat == 0 and not warm and key == "flop/adaptive":
                        example = {"spot": {**payload, "mode": mode}, "comparison": result}
            (cached_ms if warm else cold_ms).append(1000 * (time.perf_counter() - start))
            cache_hits.append({"repeat": repeat, "warm": warm, **hits})
    return {"scope": "Nine comparison calls per batch (18 analysis columns); preflop/flop/river across three policy tabs. Model load, JSON transport and browser rendering excluded. Each repeat starts a fresh service, then repeats the batch with caches populated. Global feature/likelihood caches are not reset.",
            "repeats": repeats, "samples": samples, "depth": 1, "seed": 7,
            "uncached_batches_ms": cold_ms, "cached_batches_ms": cached_ms,
            "median_uncached_batch_ms": statistics.median(cold_ms), "median_cached_batch_ms": statistics.median(cached_ms),
            "cache_hits": cache_hits, "seeded_replay": True, "signatures": signatures}, example


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--example", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--samples", type=int, choices=range(4, 65), default=8)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 20:
        parser.error("repeats must be between 1 and 20")
    report, example = benchmark(args.repeats, args.samples)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.example:
        args.example.parent.mkdir(parents=True, exist_ok=True)
        args.example.write_text(json.dumps(example, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "signatures"}, indent=2))
