"""Check one reconstruction dose in registered scene units and physical metres."""

import numpy as np


def dose(scope, delta, metres_distance, amount, inward_tolerance_m=0.):
    total = float(metres_distance.sum())
    cap = float(amount * scope["weights"].sum())
    if (not np.isfinite(metres_distance).all() or total > cap or
            np.min(delta @ scope["direction"]) * scope["metres"] < -inward_tolerance_m):
        raise ValueError("local_refine_eye_surface_outside_allowed_outward_dose")
    return {"actual_total_displacement_mm": total * 1000, "actual_total_dose_limit_mm": cap * 1000}
