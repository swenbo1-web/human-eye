"""Strictly owned Blender commands for both 013 arms."""
from __future__ import annotations

from hashlib import file_digest
import json
import os
from pathlib import Path
import runpy
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "m6_plugin_reference_contour_011/native_backend.py"
EDGE = HERE.parent / "m6_plugin_contour_edge_012"


def same_file(path, pin):
    path = Path(path).resolve(strict=True)
    if str(path) != pin["path"] or path.stat().st_size != pin["bytes"]:
        return False
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == pin["sha256"]


def save(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def run(request_path):
    import bpy

    path = Path(request_path).resolve(strict=True)
    request = json.loads(path.read_bytes())
    owned = path.parents[3] / "NATIVE_SCOPE.json"
    scope = json.loads(owned.read_bytes())
    mode = scope["mode"]
    if mode not in ("read_only", "edit") or not same_file(bpy.data.filepath, scope["input_blend"]):
        raise ValueError("native_scope_or_current_blend_changed")
    if Path(bpy.data.filepath).resolve() != Path(request["blender_input"]).resolve():
        raise ValueError("owned_current_file_mismatch")
    if bpy.context.preferences.filepaths.use_auto_save_temporary_files:
        raise ValueError("owned_automatic_blend_save_must_be_disabled")
    if request["action"] not in ("inventory", "render", "capture", "contour", "edit", "preserve"):
        raise ValueError("unavailable_owned_native_action")
    if mode == "read_only" and request["action"] in ("edit", "preserve"):
        raise PermissionError("read_only_native_blend_write_denied")
    if request["action"] != "contour":
        runpy.run_path(str(OLD), init_globals={"REQUEST": str(path)})
        return

    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    start = perf_counter_ns()
    if (HERE / "contour013.py").is_file():
        from contour013 import observe

        observed, proposal = observe(request["reference"], path.parent, contact=True)
    else:
        if mode != "read_only":
            raise ValueError("the_013_contact_engine_must_be_available_to_edit")
        if str(EDGE) not in sys.path:
            sys.path.insert(0, str(EDGE))
        from edge_candidate import analyze

        observed, _ = analyze(request["reference"], path.parent)
        proposal = None
        observed["contact_summary"] = {"decision": "unknown", "reason": "contact_engine_not_loaded",
                                       "selected_fraction": None, "full_new_contacts": None,
                                       "chosen_new_contacts": None, "proposed_m_max": None}
    if mode == "edit" and proposal is not None:
        save(path.parent / "PROPOSAL.json", proposal)
    observed.update(owned_blender_pid=os.getpid(), native_command_ns=perf_counter_ns()-start)
    save(path.parent / "BLENDER_RESULT.json", observed)
    print("m6-013 reference contour read finished")


if "REQUEST" in globals():
    run(REQUEST)
