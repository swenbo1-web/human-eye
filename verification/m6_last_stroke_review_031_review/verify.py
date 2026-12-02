"""Verify the archive, reopen the two engineering files, and re-time real picture delivery and reversion."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_refine_keep_center_030_review"))
from check import app_events, blob_id, checked, git, hash_file, production, read, trees
from model_calls import native_state

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031")
PREV = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
FOLDER = "verification/m6_plugin_refine_last_stroke_review_031"
HEAD = "ce9aff52bc6511d8a646bbeded9f2483f2e9e82c"
MANIFEST = "1a71940e55c27cefd0a3d8dea9289797cd46e8ce1305f33ca11c541b54852a21"


def archive():
    evidence = read(REPO / FOLDER / "EVIDENCE.json")
    index = checked(evidence["inventory"])
    assert index == ROOT / "RAW_INVENTORY.json" and hash_file(index) == MANIFEST
    manifest = read(index)
    files = {row["relative"]: checked(row) for row in manifest["files"]}
    assert all(path == (ROOT / key).resolve() and path.is_relative_to(ROOT) for key, path in files.items())
    assert len(files) == len(manifest["files"]) == manifest["entries"] == 2775
    assert sum(p.stat().st_size for p in files.values()) == manifest["file_bytes"]
    assert all(checked(v) == files[k] for k, v in evidence["primary_evidence"].items())
    tracked = trees(REPO, HEAD)
    assert all(tracked[FOLDER + "/" + v["relative"]] == blob_id(checked(v).read_bytes()) for v in evidence["source_files"])
    commits = [HEAD, "b9b20406c77efedb226f24203eb4eded9ad67f54", "082608ae222d20d18761d62580fd3f02466c00f0",
               "78f9765357ebb9ccfbdef5d561d0a1b3117c15cb", "784c5022045c01bf8bf8f71232b2505a5c08c992"]
    assert evidence["parent"] == commits[3]
    for revision, parent in zip(commits, commits[1:]):
        assert git(REPO, "rev-parse", revision + "^").decode().strip() == parent
    sources = {}
    for arm, revision in (("original", commits[4]), ("candidate", commits[2]), ("candidate_final", commits[1])):
        pins = read(ROOT / arm / "PRODUCT.json")
        assert pins["commit"] == pins["product"]["commit"] == revision
        ident = pins["product"]["identity"]
        tree = trees(REPO, revision)
        with tarfile.open(checked(pins["archive"])) as tar:
            for item in ident["source_files"]:
                path = item["path"]
                body = tar.extractfile(path).read()
                assert sha256(body).hexdigest() == item["sha256"] and tree[path] == blob_id(body)
                assert (ROOT / arm / "src" / path).read_bytes() == body
        sources[arm] = [revision, ident["source_sha256"], len(ident["source_files"])]
    return dict(sha256=MANIFEST, raw_files=len(files), raw_bytes=manifest["file_bytes"], sources=sources)


def one(case):
    dock = ROOT / "engineering/candidate_002" / case
    hold = read(dock / "DIRECT_COMMIT_WITHOUT_REQUIRED_PHOTOS.json")["result"]
    missing = ["complete"] if case == "face" else ["closeup"]
    assert hold["status"] == "awaiting_visual_review" and hold["saved"] is False and hold["writes"] == 0
    assert not hold["automatic_retry"] and hold["missing_view_sets"] == missing
    assert read(dock / "PENDING_AFTER_FAILED_VIEW.json")["result"]["missing_view_sets"] == missing
    cold = read(ROOT / "scoring" / (case + "_final_views") / "RESULT.json")
    delivery = checked(cold["delivery"])
    args = [cold["processes"]["accepted"]["argv"][0], "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
            str(delivery), "--python-exit-code", "43", "--python", str(HERE / "reopen.py"), "--", str(ROOT), str(PREV), case]
    command = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
    state, = [json.loads(line[len(b"M6_STATES="):]) for line in command.stdout.splitlines() if line.startswith(b"M6_STATES=")]
    assert hash_file(delivery) == cold["delivery"]["sha256"]
    assert all(p["reaped"] and p["exit_code"] == 0 for p in cold["processes"].values())
    assert len({p["pid"] for p in cold["processes"].values()}) == 3

    slot = ROOT / "runtime/formal_001" / case
    turn = read(slot / "turn_1/TURN.json")
    rows, sent, _ = production(slot)
    app, received, usage = app_events(slot, turn["turn_id"])
    assert [(r["name"], r["args"]) for r in rows] == app and [v for _, v in received] == sent
    preview, = [r["body"] for r in rows if r["body"].get("status") == "previewed"]
    revert, = [r for r in rows if r["body"].get("status") == "reverted"]
    assert revert["args"]["preview_ref"] == preview["preview_ref"]
    assert not any(r["args"].get("op") == "commit" for r in rows)
    assert not list((slot / "delivery").glob("*.blend")) and read(slot / "ACTUAL_DELIVERY.json")["status"] == "no_saved_draft"
    assert native_state(slot, "SELECTED") == native_state(slot, "AFTER")
    assert native_state(slot, "AFTER")["evaluated"] == state["local_f32"]["accepted"]
    required = {}
    for row in rows:
        body = row["body"]
        if body.get("status") != "preview_view":
            continue
        assert body["preview_ref"] == preview["preview_ref"] and body["base_geometry_sha256"] == preview["selected_geometry_sha256"]
        assert body["evaluated_geometry_sha256"] == preview["evaluated_geometry_sha256"]
        for image in body["images"]:
            role, digest = image["role"], image["sha256"]
            pins = cold["published_vs_reopened"][role]
            published, rerender = checked(pins["published_png"]), checked(pins["reopened_png"])
            assert published.read_bytes() == rerender.read_bytes() and digest == pins["reopened_png"]["sha256"]
            arrival = next(t for t, entry in received if entry == (digest, (image["width"], image["height"])))
            assert role not in required and turn["posted_ns"] < arrival < revert["sent"]
            required[role] = round((arrival - turn["posted_ns"]) / 1e9, 6)
    kinds = ("front", "target_angle", "portrait") + (("closeup",) if case == "richie" else ())
    assert set(required) == {f"{k}_{end}" for k in kinds for end in ("before", "preview")}
    slot_result = read(slot / "RESULT.json")
    assert slot_result["observed_turn_submissions"] == 1 and slot_result["gui_close"]["process_reaped"]
    assert slot_result["app_close"]["readers_joined"] and slot_result["app_close"]["exit_code"] == slot_result["gui_close"]["exit_code"] == 0
    return dict(engineering_delivery=cold["delivery"], reopened_now=state, missing_view_sets_in_held_save=missing,
                model_image_seconds=required, all_model_image_blocks=len(received), required_complete_seconds=max(required.values()),
                revert_started_seconds=(revert["sent"] - turn["posted_ns"]) / 1e9, independent_start_and_end_equal=True,
                model_saved_files=0, final_seconds=(turn["final_ns"] - turn["posted_ns"]) / 1e9,
                calls=len(rows), errors=sum(r["error"] for r in rows), settled_usage=usage)


if __name__ == "__main__":
    result = {"archive": archive(), "assets": {case: one(case) for case in ("face", "richie")}}
    (HERE / "RESULTS.json").write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf8"))
    print("030 reference meshes, three weights, required renders, App receipt, actual revert and no model file verified.")
