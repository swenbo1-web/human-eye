"""Validate only operator-registered inputs to the same-side trial."""
from math import isfinite


def bounds(data, config):
    if type(data) is not dict or set(data) != {"held", "repeat_mm", "historical_blend_sha256"}:
        raise ValueError("same_side_native_reference_required")
    held = data["held"]
    err = data["repeat_mm"]
    sha = data["historical_blend_sha256"]
    if (type(held) is not list or not 8 <= len(held) <= 2048 or len(set(held)) != len(held)
            or any(type(item) is not int or item < 0 for item in held)
            or bool(set(held) & (set(config["support"]) | set(config["licensed"])))
            or bool(set(config["support"]) & set(config["licensed"]))
            or type(err) not in (float, int) or not isfinite(err) or not .001 <= err <= .10
            or type(sha) is not str or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha)):
        raise ValueError("same_side_invalid_independent_pose_or_bound")
    return data
