"""Freeze the first A nomination, run actual geometry, then qualify an independent location control."""

from pathlib import Path
import argparse
import sys

from fixture071 import ROOT, need, pin, put, read, worker
from shape_compare071 import compare
from shape_score071 import score


def run(ranks, scene_registry, independent_location, generation):
    registry = read(scene_registry)
    source = registry["case_current"]["f02"]["asset"]
    framing = registry["coarse_frame"]
    need(Path(generation).name == generation, "Expected an owned experiment directory name")
    folder = ROOT / generation
    folder.mkdir(parents=True, exist_ok=False)
    ranking = read(ranks)
    eligible = [row for row in ranking["candidates"] if row["two_view"] == "verified_sampled_native_triangle"
                and "local_shape_residual" in row["evidence"]["supported_observations"]]
    need(eligible and pin(source["path"]) == source and pin(framing["path"]) == framing,
         "The fixed A rule or its ordinary source unavailable")
    first = eligible[0]
    a = put(folder / "A_NOMINATION.json", {"source_sha256": source["sha256"], "source_triangle": first["source_triangle"],
            "center_world_mm": first["hit_world_mm"], "source_rule_result": pin(ranks),
            "selection": "First A two-view nomination with measured local geometric support, before private scoring"})
    compare(folder / "blind_geometry", source["path"], framing["path"], a["path"])
    first_fit = read(folder / "blind_geometry/PRE_SCORE.json")
    needs_control = (first_fit["status"] == "unknown_ring_coverage" and not first_fit["verified_candidate_aperture"])
    if needs_control:
        # A supplied no qualified aperture. Keep score geometry unopened until both fits are frozen.
        design = read(independent_location)
        raw, worker_log = worker(folder / "operator_registration", source["path"], "register_operator_control",
                                 framing=framing, pixel=design["center_px"])
        b = put(folder / "OPERATOR_NOMINATION.json", {"source_sha256": source["sha256"],
               "source_triangle": raw["source_triangle"], "center_world_mm": raw["center_world_mm"],
               "selection": raw["selection"], "registration_process": worker_log, "precommitted_location": pin(independent_location)})
        compare(folder / "operator_geometry", source["path"], framing["path"], b["path"])
    score(folder / "private_blind_score", folder / "blind_geometry/PRE_SCORE.json")
    if needs_control:
        score(folder / "private_operator_score", folder / "operator_geometry/PRE_SCORE.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("ranks", "scene_registry", "independent_location"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--generation", default="experiment_001")
    run(**vars(cli.parse_args(sys.argv[1:])))
