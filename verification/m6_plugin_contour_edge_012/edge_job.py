"""Execute one public-input contour solve in an isolated native Blender process."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "m6_plugin_reference_contour_011"))
from blender_job import identity, main as readback, save
from contour_blender import apply_positions
from edge_candidate import analyze


def main():
    request = Path(sys.argv[sys.argv.index("--") + 1]).resolve(strict=True)
    config = json.loads(request.read_bytes())
    if config["action"] == "reopen":
        return readback()
    if config["action"] != "analyze":
        raise ValueError("unknown_side_bound_experiment_action")
    work = request.parent
    original = identity(bpy.data.filepath)
    reference = identity(config["reference"])
    if original["sha256"] != config["current_sha256"] or reference["sha256"] != config["reference_sha256"]:
        raise ValueError("owned_input_or_registered_reference_changed")
    start = perf_counter_ns()
    analysis, proposal = analyze(reference["path"], work)
    result = {"status": analysis["status"], "reason": analysis["reason"], "input": original,
              "reference": reference, "edit": None, "Blender": bpy.app.version_string,
              "stage_ns": {"candidate_ns": perf_counter_ns()-start}}
    save(work/"ANALYSIS.json", analysis)
    result["analysis"] = identity(work/"ANALYSIS.json")
    if config["save_model"] and analysis["status"] != "unknown":
        saved = work/"result.blend"
        if proposal is None:
            start_save = perf_counter_ns()
            bpy.ops.wm.save_as_mainfile(filepath=str(saved), copy=True)
            result["edit"] = {"written": True, "native_vertices_changed": 0, "save_ns": perf_counter_ns()-start_save}
        else:
            save(work/"PROPOSAL.json", proposal)
            result["proposal"] = identity(work/"PROPOSAL.json")
            result["edit"] = apply_positions(proposal, saved)
        result["saved"] = identity(saved)
    if (work/"CONSTRAINTS.npz").is_file():
        result["constraints"] = identity(work/"CONSTRAINTS.npz")
    if identity(original["path"]) != original:
        raise RuntimeError("owned_input_changed_on_disk")
    save(work/"NATIVE_RESULT.json", result)


if __name__ == "__main__":
    main()
