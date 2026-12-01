"""Verify the R1 handoff from the actual plugin responses and saved geometry."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_local_refine_entry_021_review"))
from recheck import BLENDER, IMPLEMENTATION, ROOT as PARENT, content, dump, load, sha, wire

ROOT = PARENT.with_name(PARENT.name + "-R1")
SLOT = ROOT / "runtime/primary_002"
RENDERS = ROOT / "fixture/independent_visual_002"
COMMIT = "7f3bbea09a65bd38e5934def51d50e09e0706664"
INVENTORY = "2431b56bbc0b83281ae56577212a56ec2ae605a1bfd2f94672527aa146f6213b"


def verify_source():
    index = ROOT / "RAW_INVENTORY.json"
    assert sha(index) == INVENTORY
    files = load(index)["files"]
    assert len({f["relative"] for f in files}) == len(files) == 1042
    for f in files:
        path = (ROOT / f["relative"]).resolve(strict=True)
        assert path.is_relative_to(ROOT) and path == Path(f["path"])
        assert path.stat().st_size == f["bytes"] and sha(path) == f["sha256"], path
    base_git = ["git", "-C", str(IMPLEMENTATION)]
    names = subprocess.check_output(base_git + ["diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT]).decode().splitlines()
    directory = "verification/m6_plugin_local_refine_entry_021_r1/"
    for name in names:
        assert name.startswith(directory)
        assert (IMPLEMENTATION / name).read_bytes() == subprocess.check_output(base_git + ["show", COMMIT + ":" + name])
    manifest = load(ROOT / "candidate/PATCH_REPRODUCTION.json")
    assert sha(IMPLEMENTATION / directory / "PRODUCT_R1.patch") == manifest["incremental_patch_sha256"]
    assert sha(IMPLEMENTATION / "verification/m6_plugin_local_refine_entry_021/PRODUCT.patch") == manifest["prior_patch_sha256"]
    for name, digest in manifest["candidate_manifest"].items():
        for folder in ("src", "reproduced"):
            assert sha(ROOT / "candidate" / folder / name) == digest, name
    return {"raw_files": len(files), "raw_bytes": sum(f["bytes"] for f in files), "inventory_sha256": INVENTORY,
            "git_files": len(names), "candidate_files": len(manifest["candidate_manifest"]), "commit": COMMIT}


def state_geometry(folder):
    h = hashlib.sha256()
    order = ("points", "base", "native_triangles", "triangle_loops", "native_polygons",
             "evaluated_corner_normals", "authored_corner_normals", "matrix_world")
    with np.load(folder / "EVALUATED.npz", allow_pickle=False) as mesh:
        for name in order:
            a = mesh[name]
            h.update(repr((a.dtype.str, a.shape)).encode("ascii"))
            h.update(a.tobytes())
    return h.hexdigest()


def check_images(calls):
    poses = {}
    pngs = {}
    timings = []
    widths = {}
    states = {state: state_geometry(RENDERS / state) for state in ("before", "light", "subtle")}
    by_digest = {digest: name for name, digest in states.items()}
    assert len(by_digest) == 3
    previous = wire(PARENT / "runtime/primary_003/ordinary")
    assert states["before"] == content(previous[8][1])["base_geometry_sha256"]
    assert states["light"] == content(previous[9][1])["evaluated_geometry_sha256"]
    assert states["subtle"] == content(previous[16][1])["evaluated_geometry_sha256"]
    assert calls[12][0]["params"]["arguments"] == content(calls[11][1])["visual"]
    assert content(calls[9][1])["preview_ref"] != content(calls[19][1])["preview_ref"]
    for request_id, stroke_id, expected_renders in ((6,5,2),(8,5,0),(12,9,2),(13,9,0),(20,19,0),(21,19,1)):
        request, response = calls[request_id]
        body, stroke = content(response), content(calls[stroke_id][1])
        assert not response["isError"] and request["params"]["arguments"]["preview_ref"] == body["preview_ref"] == stroke["preview_ref"]
        assert body["evaluated_geometry_sha256"] == stroke["evaluated_geometry_sha256"]
        assert body["work"]["preview_renders_this_request"] == expected_renders
        clock = load(SLOT / "ordinary" / f"{request_id:03d}_CLOCK.json")
        commit_clock = load(SLOT / "ordinary/023_CLOCK.json")
        assert clock["received_ns"] < commit_clock["start_ns"]
        raw_bytes = 0
        assert len(response["content"]) == len(body["images"]) + 1
        for number, item in enumerate(body["images"], 1):
            idx = item["content_index"]
            assert idx == number and item["preview_ref"] == body["preview_ref"]
            attachment = response["content"][idx]
            assert attachment["type"] == "image" and attachment["mimeType"] == "image/png"
            raw = base64.b64decode(attachment["data"], validate=True)
            assert hashlib.sha256(raw).hexdigest() == item["sha256"] and len(raw) == item["bytes"]
            raw_bytes += len(raw)
            which = by_digest[item["evaluated_geometry_sha256"]]
            assert which == ("before" if item["state"] == "before" else by_digest[stroke["evaluated_geometry_sha256"]])
            view, camera = item["view"], item["camera"]
            pose = load(RENDERS / which / "NATIVE_REOPEN.json")["views"][view]
            assert camera["world_camera"] == pose["world_camera"] and camera["full_resolution"] == pose["resolution"]
            assert camera["scale"] == pose["scale"] and camera == poses.setdefault(view, camera)
            assert camera["crop"] == (None if view == "portrait" else pose["target_crop"])
            with Image.open(io.BytesIO(raw)) as transmitted, Image.open(RENDERS / which / (view+".png")) as independent:
                rgb = transmitted.convert("RGB")
                full = independent.convert("RGB")
                expected = full.crop(tuple(camera["crop"])) if camera["crop"] else full
                assert rgb.size == expected.size and rgb.tobytes() == expected.tobytes(), (request_id, view, which)
                widths[view] = rgb.width / camera["full_resolution"][0] * camera["scale"] * 1000
            assert raw == pngs.setdefault((which,view),raw)
        timings.append({"request_id":request_id, "images":len(body["images"]), "new_renders":expected_renders,
                        "png_bytes":raw_bytes, "elapsed_s":(clock["received_ns"]-clock["start_ns"])/1e9})
    for view in ("front","target_angle","portrait"):
        states_in_board = ("before","subtle") if view=="portrait" else ("before","light","subtle")
        panels = [np.asarray(Image.open(io.BytesIO(pngs[state,view])).convert("RGB")) for state in states_in_board]
        with Image.open(ROOT / "fixture/client_comparisons" / (view+"_comparison.png")) as board:
            assert np.array_equal(np.asarray(board.convert("RGB"))[32:], np.concatenate(panels, axis=1))
    for request_id in (10,15,18):
        _,r = calls[request_id]
        assert r["isError"] and len(r["content"]) == 1
    return {"endpoint_digests_match_021":True, "all_pngs_exact":sum(x["images"] for x in timings),
            "distinct_pngs":len(set(pngs.values())), "projected_width_mm":widths,
            "returned_image_bytes":sum(x["png_bytes"] for x in timings), "requests":timings,
            "baseline_capture_s":content(calls[5][1])["visual_before"]["wall_ns"]/1e9}


def check_entry(calls):
    off = wire(SLOT / "ordinary_disabled")
    catalog = {t["name"]:t for t in calls[2][1]["tools"]}
    tool = catalog.pop("human_eye_local_refine")
    assert catalog == {t["name"]:t for t in off[2][1]["tools"]} and len(catalog) == 6
    assert {"view_preview","verify_delivery"} <= set(tool["inputSchema"]["properties"]["op"]["enum"])
    assert content(calls[22][1])["checks"]["status"] == "pass"
    assert content(calls[17][1])["base_evaluated_geometry_exact"]
    for case, expected in (("contact_fail_001",(1,0)),("contact_unknown_001",(0,2))):
        folder = ROOT / "runtime" / case
        test = wire(folder / "ordinary")
        checks = content(test[7][1])["checks"]["contact_and_face_orientation"]["contacts"]
        assert (checks["new_penetration_count"],checks["unknown_pair_count"]) == expected
        assert content(test[6][1])["status"] == "preview_view" and test[8][1]["isError"]
        assert content(test[9][1])["base_evaluated_geometry_exact"] and not list((folder/"delivery").glob("*.blend"))
    return {"ordinary_tools_preserved":len(catalog), "configured_tool":tool["name"],
            "refused_new_crossings":1, "refused_unresolved_pairs":2}


def check_delivery(calls):
    reconnect = wire(SLOT / "ordinary_reconnect")
    original = content(calls[23][1])
    assert original["reopen"] == "verification_pending" and original["status"] == "saved"
    assert load(SLOT / "ordinary/023_CLOCK.json")["client_response_deliberately_discarded"]
    proofs = [content(reconnect[k][1]) for k in (2,3,4,5,6)]
    assert [x["status"] for x in proofs] == ["verified","verified","unknown","verification_failed","verified"]
    first, repeat, missing, changed, restored = proofs
    assert not missing["verified"] and not changed["verified"] and not first["verification_cache_hit"]
    assert first["save_receipt"] == repeat["save_receipt"] == original and repeat["verification_cache_hit"]
    assert first["saved_file"] == repeat["saved_file"] and restored["verification_cache_hit"]
    assert all(x.get("save_reapplied") is False for x in proofs)
    actual = Path(original["path"])
    assert list((SLOT / "delivery").glob("*.blend")) == [actual] and sha(actual) == original["saved_sha256"]
    process = first["verification"]["process"]
    readback = first["verification"]["readback"]
    assert readback["pid"] == process["pid"] != original["saved_host_pid"]
    assert process["process_reaped"] and process["exit_code"] == 0 and all(readback["checks"].values())
    assert readback["evaluated_geometry_sha256"] == content(calls[22][1])["evaluated_geometry_sha256"]
    assert readback["restored_geometry_sha256"] == original["evaluated_geometry_sha256"]
    assert readback["base_geometry_sha256_from_zero_weight"] == original["base_geometry_sha256"]
    case = load(SLOT / "RESULT.json")
    start = load(SLOT / "ordinary_reconnect/002_CLOCK.json")
    assert case["gui_closed"]["process_reaped"] and case["gui_closed_before_verification_ns"] < start["start_ns"]
    repeat_clock = load(SLOT / "ordinary_reconnect/003_CLOCK.json")
    return {"file_sha256":sha(actual), "reopen_after_gui_closed":True, "readback_checks":len(readback["checks"]),
            "result_order":[x["status"] for x in proofs], "cache_preserved_file":True,
            "first_s":(start["received_ns"]-start["start_ns"])/1e9,
            "cached_s":(repeat_clock["received_ns"]-repeat_clock["start_ns"])/1e9,
            "whole_engineering_sequence_s":(case["ended_ns"]-case["started_ns"])/1e9}


def open_delivered_file():
    saved = next((SLOT/"delivery").glob("*.blend"))
    original_hash = sha(saved)
    with tempfile.TemporaryDirectory(prefix="human_eye_r1_reopen_") as temp:
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
        for k in ("TEMP","TMP","BLENDER_USER_CONFIG","BLENDER_USER_DATAFILES","BLENDER_USER_SCRIPTS"):
            env[k] = temp
        proc = subprocess.run([str(BLENDER),"--background","--factory-startup","--disable-autoexec","-t","2",str(saved),
              "--python-exit-code","22","--python",str(HERE/"read_layer.py"),"--",str(PARENT),str(saved)],
              cwd=temp,env=env,capture_output=True,timeout=90,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    assert proc.returncode == 0, (proc.stdout[-1000:], proc.stderr[-1000:])
    assert sha(saved) == original_hash
    row, = [s for s in proc.stdout.splitlines() if s.startswith(b"R1_REOPEN ")]
    return json.loads(row.split(b" ",1)[1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = verify_source()
    calls = wire(SLOT / "ordinary")
    dump(args.output, {"source":source, "entry":check_entry(calls), "images":check_images(calls),
                       "delivery":check_delivery(calls), "fresh_reopen":open_delivered_file()})
