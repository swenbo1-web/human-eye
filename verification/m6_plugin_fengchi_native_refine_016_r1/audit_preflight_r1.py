"""Independent 003 live preflight, through the original app and native wire."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_r1 import BASELINE, SOURCE_SHA, app_submissions
from audit_capture import pin, read, save
from audit_preflight import match_original, same_snapshot
from audit_versions import Snapshot, checked
from verify_observation import verify_observer


def check_receipt(outer, baseline):
    root = checked(outer).parent
    run = read(root/"RESULT.json")
    assert run["status"] == "pass" and not app_submissions(root)[0]
    assert checked(run["owned_input"]) == root/"native/input.blend"
    assert run["owned_input"]["sha256"] == SOURCE_SHA
    assert run["app_close"]["exit_code"] == 0 and run["app_close"]["readers_joined"] and not run["app_close"]["pids"]
    assert run["gui_close"]["process_reaped"] and not run["gui_close"]["released_port"]["any_listener"]
    assert run["gui_close"]["source_unchanged"] and run["gui_close"]["owned_copy_unchanged"]
    native, observer, wire, tools = match_original(root, run["calls"])
    status, inspect, store = native
    assert [call["name"] for call in native] == ["get_addon_status","execute_blender_code","execute_blender_code"]
    inspection = run["status_gate"]["inspected"]
    text, = [x["text"] for x in inspect["reply"]["result"]["content"] if x["type"] == "text"]
    assert text.startswith("Code executed successfully: KNOWN=")
    assert json.loads(text.partition("KNOWN=")[2].strip()) == inspection
    assert Path(inspection["filepath"]).resolve() == root/"native/input.blend"
    assert not inspection["texts"] and not inspection["libraries"] and not any(inspection["scene_custom_properties"])
    assert inspection["mesh"] == "Character mesh" and inspection["vertices"] == 28318
    assert inspection["materials"] == [f"Material {n:02}" for n in range(1,6)]
    assert inspection["pid"] == run["owned_blender_pid"] and "EyesReferenceUV" in inspection["uv_layers"]
    current = run["status_gate"]
    same_snapshot(Snapshot(checked(current["before_observation"])), Snapshot(checked(current["after_observation"])))
    before = Snapshot(checked(current["before_observation"]))
    notes, arrays = before.mesh(inspection["object_name"])
    with np.load(checked(baseline["native"]), allow_pickle=False) as fixture:
        assert np.array_equal(arrays["local"],fixture["vertices_local"])
        assert np.array_equal(arrays["corner_normal"],fixture["corner_normals"])
        assert np.array_equal(arrays["loop_vertex"],fixture["loop_vertex_indices"])
    suspect = ("..", "codex data", "fps-blender-models")
    for image in inspection["images"]:
        values = [value.replace("\\", "/") for value in (image["filepath"], *image["paths"])]
        assert all(value.startswith("//textures/") and not any(x in value.lower() for x in suspect) for value in values)
        assert Path(image["resolved"]).resolve().is_relative_to(root/"native/textures")
        assert image["packed"] > 0 and len(image["packed_sha256"]) == 64
    assert len(inspection["images"]) == 4
    assert current["save_stdout"]["finished"] == ["FINISHED"]
    assert current["save_stdout"]["pid"] == run["owned_blender_pid"]
    saved = checked(current["saved"])
    assert saved == root/"native/result.blend"
    assert Path(current["save_stdout"]["saved"]).resolve() == saved
    for row in (inspect,store):
        note = read(checked(row["audit"]))
        assert note["native_request_id"] == row["rpc_id"] and note["reply_sha256"] == row["reply_sha256"]
        assert note["capture"]["status"] == "captured" and note["capture"]["expected_pid"] == inspection["pid"]
        assert not note["possible_concurrent_native_execute"]
    views = []
    if run["arm"] == "B":
        call, = observer
        assert call["name"] == "observe_eye_region" and call["arguments"] == {}
        view, = verify_observer(checked(call["observer_native"]).parents[1])
        assert view["body_mode"] == "material" and view["native_render_count"] == 3
        assert view["untouched_native_and_view"] and len(view["exact_source_crops"]) == 4
        assert view["image"]["sha256"] == current["observed"]["image"]["sha256"]
        views = [view]
    else:
        assert not observer
    category = [{"name":x["name"],"packed_sha256":x["packed_sha256"],"packed_bytes":x["packed"],
                 "fallback":x["filepath"],"entries":x["paths"]} for x in inspection["images"]]
    return {"status":"live_verified","actual_native_initial":current["before_observation"],"immutable_003":run["owned_input"],
            "native_call_records":tools,"same_003_native_coordinates_and_normals":True,
            "textures":category,"source_live_pid":inspection["pid"],"source_session_uid":notes["session_uid"],
            "technical_uv_preserved":True,
            "same_readonly_geometry_and_view":True,"actual_observer":views,"native_and_observer_archive":wire,
            "ordinary_saved":current["saved"],"independent_reopen_tracked_with_separate_receipt":True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preflight", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    top = read(args.preflight)
    assert top["status"] == "pass" and top["model_submissions"] == 0
    cmap = {arm: read(checked(top["catalogs"][arm])) for arm in "AB"}
    assert cmap["A"]["blender_native"] == cmap["B"]["blender_native"]
    baseline = read(BASELINE)
    rows = {arm: check_receipt(top["arms"][arm], baseline) for arm in "AB"}
    assert rows["A"]["textures"] == rows["B"]["textures"]
    args.out.parent.mkdir(parents=True,exist_ok=False)
    save(args.out, {"status":"independent_live_preflight_pass","preflight":pin(args.preflight),
                   "source":pin(__file__),"identical_ordinary_native_schema":True,"arms":rows,
                   "separate_saved_file_independent_reopen_required":True})
    print(pin(args.out))


if __name__ == "__main__":
    main()
