"""Validated manual player assumptions, separate from learned observations."""
import math
from pokerai.holdem.policies import PROFILE_NAMES


def parse_player_model(data):
    if not isinstance(data, dict) or set(data) != {"name", "weights", "confidence"}:
        raise ValueError("Player model needs name, weights, and confidence only")
    name = data["name"]
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60 or any(ord(c) < 32 for c in name):
        raise ValueError("Player name must contain 1–60 characters without control characters")
    weights = data["weights"]
    if not isinstance(weights, dict) or set(weights) != set(PROFILE_NAMES):
        raise ValueError("Player weights must specify all six opponent styles")
    for value in (*weights.values(), data["confidence"]):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not math.isfinite(value)):
            raise ValueError("Player weights and assumption strength must be finite numbers")
    if any(not 0 <= w <= 100 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Player weights must be between 0 and 100, with a positive total")
    if not 0 <= data["confidence"] <= 1:
        raise ValueError("Player assumption strength must be between 0 and 1")
    total = sum(weights.values())
    return {"name": name.strip(), "weights": {key: weights[key] / total for key in PROFILE_NAMES},
            "confidence": float(data["confidence"])}
