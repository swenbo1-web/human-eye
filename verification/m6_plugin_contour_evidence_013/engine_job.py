"""Run the 013 public-reference candidate on one isolated Blender snapshot."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy

HERE = Path(__file__).resolve().parent
for layout in (HERE,HERE.parent/"m6_plugin_reference_contour_011"):
    if str(layout) not in sys.path:
        sys.path.insert(0,str(layout))

from blender_job import identity, main as raw_readback, save
from contour_blender import apply_positions
from contour013 import observe


def main():
    request = Path(sys.argv[sys.argv.index("--")+1]).resolve(strict=True)
    config = json.loads(request.read_bytes())
    if config["action"]=="reopen":
        return raw_readback()
    if config["action"]!="analyze":
        raise ValueError("unknown_013_native_job")
    work = request.parent
    scene = identity(bpy.data.filepath)
    ref = identity(config["reference"])
    if scene["sha256"]!=config["current_sha256"] or ref["sha256"]!=config["reference_sha256"]:
        raise ValueError("actual_native_input_identity_changed")
    opened = perf_counter_ns()
    analysis,proposal = observe(ref["path"],work,contact=config["contact_selection"])
    value = {"status":analysis["status"],"reason":analysis["reason"],"input":scene,"reference":ref,
             "contact_summary":analysis["contact_summary"],"Blender":bpy.app.version_string,
             "stage_ns":{"candidate_ns":perf_counter_ns()-opened},"edit":None}
    save(work/"ANALYSIS.json",analysis)
    value["analysis"] = identity(work/"ANALYSIS.json")
    if config["save_model"] and (analysis["status"]=="no_change" or proposal is not None):
        dst = work/"result.blend"
        if proposal:
            save(work/"PROPOSAL.json",proposal)
            value["proposal"] = identity(work/"PROPOSAL.json")
            value["edit"] = apply_positions(proposal,dst)
        else:
            start = perf_counter_ns()
            bpy.ops.wm.save_as_mainfile(filepath=str(dst),copy=True)
            value["edit"] = {"written":True,"native_vertices_changed":0,"save_ns":perf_counter_ns()-start}
        value["saved"] = identity(dst)
    if identity(scene["path"])!=scene:
        raise RuntimeError("native_source_was_changed_on_disk")
    save(work/"NATIVE_RESULT.json",value)


if __name__=="__main__":
    main()
