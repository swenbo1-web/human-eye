"""Start observation and seal pixel proposals before the current mesh ray audit."""
import argparse
from pathlib import Path
import math
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_context import CYCLE, PRIVATE, ROLES, artifact, fresh, read, verify

RENDER = PRIVATE / "render/RENDER_LAYERS.json"
BOUND = PRIVATE / "BOUND.json"
CLOCK = PRIVATE / "OBSERVATION_START.json"
FREEZE = PRIVATE / "FROZEN_MARKERS.json"


def start():
    before = read(BOUND)["before"]
    for item in before:
        verify(item["image"])
    layer = artifact(RENDER)
    return fresh(CLOCK, dict(cycle_id=CYCLE, start_epoch=time.time(), start_monotonic_s=time.perf_counter(),
        layers=layer, before_bound=artifact(BOUND), stage="No 020 witness ray or signed depth has been read"))


def freeze(notes):
    notes = notes.resolve(strict=True)
    clock = read(CLOCK)
    verify(clock["layers"])
    verify(clock["before_bound"])
    if (PRIVATE / "WITNESS_AUDIT.json").exists() or not notes.is_relative_to(PRIVATE):
        raise ValueError("visual_mark_freeze_must_precede_new_ray_depth")
    req = read(notes)
    rows = req["markers"]
    prior = read(BOUND)["prior_neighborhoods"]
    pairs = {(site, side) for site in ("A", "B") for side in ("left", "right")}
    if len(rows) != 4 or {(row["name"], row["side"]) for row in rows} != pairs:
        raise ValueError("both_sites_and_both_screen_sides_required")
    for row in rows:
        if row["semantic_status"] not in ("suggested", "uncertain") or not row["reason"].strip():
            raise ValueError("independent_homology_has_not_been_established_by_registration")
        for role, center, r in (("front", "front_pixel", "uncertainty_px"),
                                ("angled", "oblique_pixel", "oblique_uncertainty_px")):
            old_x, old_y, old_r = prior[row["name"]][row["side"]][role]
            xy = row[center]
            if (len(xy) != 2 or any(not math.isfinite(v) for v in xy)
                    or math.dist((old_x, old_y), xy) > old_r
                    or not 0 < row[r] <= old_r):
                raise ValueError("visual_marker_left_its_registered_019_neighborhood")
    elapsed = time.perf_counter()-clock["start_monotonic_s"]
    if elapsed <= 0:
        raise ValueError("invalid_visual_observation_wall")
    return fresh(FREEZE, dict(cycle_id=CYCLE, locked_before_current_ray_depth=True, markers=rows,
        visual_rationale=req["visual_rationale"], active_marking_window_wall_s=elapsed,
        manual_timing_scope="Elapsed from opening layered evidence for visual registration through locking, including visual discussion and recording.",
        independent=req.get("independent"), observation=artifact(CLOCK), visual_notes=artifact(notes),
        registered_at_epoch=time.time(), reconfirm_by_user=True))


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--start", action="store_true")
    arg.add_argument("--freeze", type=Path)
    a = arg.parse_args()
    if a.start and not a.freeze:
        result = start()
    elif a.freeze and not a.start:
        result = freeze(a.freeze)
    else:
        arg.error("choose one stage")
    print(result["sha256"])
