"""Match the original ordinary response to actual model input, then verify retained files and native state."""
import json
from pathlib import Path
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_posed_garment_contact_095_review"))
from review import checked, hash_file, pictures, read

RUN = Path("D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096")
PIN = "1028a9c518a44b73546f8e4715873f3a6a0deaf491f44ce87eaab8160d625b2c"


def source(record):
    return checked(dict(record, path=str(RUN / record["relative"])))


def inspect_model(native):
    folder = RUN / "consumer/natural_near_001/near"
    shot = read(folder / "FORMAL_EVIDENCE.json")
    stock = read(folder / "FORMAL_STOCK_AND_CLOCKS.json")
    score = read(folder / "NEAR_SCORE.json")
    assert shot["actual_submission_count"] == 1 and shot["native_pose_and_source_untouched"]
    assert not shot["actual_blend_writes"] and not list((folder / "delivery").rglob("*.blend"))
    assert len(shot["actual_measured_evidence"]) == len(stock["formal_requests"]) == 2
    arrival = []
    with checked(shot["initial_model_received"]["actual_app_rx"]).open("rb") as stream:
        stream.seek(shot["initial_model_received"]["ordered_model_content"][0]["offset"])
        user = json.loads(stream.readline())["params"]["item"]
        user_photos = pictures(user["content"])
        assert user["role"] == "user" and len(set(user_photos)) == 2
        for effect, rpc in zip(shot["actual_measured_evidence"], stock["formal_requests"]):
            sent = map(json.loads, Path(rpc["request_path"]).read_bytes().splitlines())
            req, = [v for v in sent if v.get("params", {}).get("arguments") == effect["request"]]
            received = map(json.loads, Path(rpc["response_path"]).read_bytes().splitlines())
            reply, = [v for v in received if v.get("id") == req["id"]]
            blocks = reply["result"]["content"]
            wire = json.loads(blocks[0]["text"])
            bitmaps = pictures(blocks)
            actual = effect["measured_fields_arriving_in_model"][0]
            stream.seek(actual["rx_offset"])
            output = json.loads(stream.readline())["params"]["item"]["output"]
            seen, = [json.loads(b["text"]) for b in output if b["type"]=="input_text" and b["text"].startswith("{")]
            assert pictures(output) == bitmaps == user_photos
            assert seen["sample_findings"] == wire["sample_findings"]
            sample, = seen["sample_findings"]
            assert sample["pair_coverage_complete"] and sample["frame"] == native["near"]["frame"]
            assert all(sample[k] == 0 for k in ("crossing_pairs", "boundary_touch_pairs", "coplanar_overlap_pairs"))
            assert abs(sample["clearance"]["distance_mm"] - native["near"]["independent_gap_mm"]) < 1e-9
            arrival.append(dict(op=rpc["op"], rpc=req["id"], seconds=actual["since_prompt_ns"]/1e9,
                                gap_mm=sample["clearance"]["distance_mm"], sha256=bitmaps))
    assert [r["op"] for r in arrival] == ["inspect_garment_contact","view_garment_contact"]
    final = checked(shot["terminal_answer"]).read_text(encoding="utf-8")
    links = shot["verified_openable_links"]
    assert all(x["literal"] in final for x in links) and len(links) == 2
    assert {hash_file(checked(x["actual_original_file"])) for x in links} == set(user_photos)
    assert all(t in final for t in ("0.6342447 mm", "49.34375", "33198", "13323", "已保持原样"))
    tie = read(RUN / "cleanup_096_receipts/NATIVE_REOPEN.json")["tie"]
    assert sample["clearance"]["squared_distance_m2_exact"] == tie["squared_metres_exact"]
    assert tie["witness_shared_vertex"] in tie["common_vertices"]
    usage = read(checked(shot["costs"]))["turns"][0]["account_usage_delta"]
    return dict(calls=arrival, opening_photos=2, openable_originals=2, actual_writes=0,
                shared_nearest_corner=tie["witness_shared_vertex"], first_complete_seconds=score["first_complete_visible_answer"]["since_question_ns"]/1e9,
                terminal_seconds=score["final_reply_since_question_ns"]/1e9, whole_seconds=score["whole_slot_ns"]/1e9, usage=usage)


def inspect_trial(native):
    folder = RUN / "engineering/b_trial_001/midpose"
    prepare, denied, trial = [read(folder / f"{name}.json") for name in ("TRIAL_PREPARE","TRIAL_AUTHORITY_WITHHELD","TRIAL_PREVIEW")]
    assert denied["request"]["authorize"] is False and denied["value"]["error"] == "posed_contact_explicit_preview_authority_required"
    assert trial["request"]["authorize"] is True and trial["request"]["plan_ref"] == prepare["value"]["plan_ref"]
    assert prepare["value"]["crossing_vertices_within_license"] == [native["licensed_crossing_vertex"]]
    x = trial["value"]
    assert x["stopped_phase"] == "fit_native_displacement" and x["proposal"] == native["original_replay"]
    assert x["exact_restoration_verified"] and not x["layer_created_temporarily"] and not x["saved"]
    snapshots = []
    for index in range(1,8):
        before, after = [read(folder / f"TRIAL_{state}_{index:02}.json")["response"]["result"]
                         for state in ("BEFORE","REFUSED")]
        assert before["executed"] and after["executed"] and before["result"] == after["result"]
        snapshots.append(json.loads(before["result"])["frame"])
    return dict(reason=x["proposal"]["reason"], actual_temporary_layers=0, saved=0, unchanged_pose_snapshots=snapshots,
                ordinary_seconds=trial["wall_ns"]/1e9, native_seconds=x["native_wall_ns"]/1e9)


def custody():
    inventory = RUN / "RAW_INVENTORY.json"
    assert hash_file(inventory) == PIN
    entries = read(inventory)
    paths = {checked(r).resolve() for r in entries["files"]}
    assert all(p.is_relative_to(RUN) for p in paths)
    assert len(paths) == len(entries["files"]) == entries["entries"] == 812
    assert sum(r["bytes"] for r in entries["files"]) == entries["file_bytes"]
    folder = RUN / "cleanup_096_receipts"
    receipt = read(folder / "CLEANUP_RESULT.json")
    removed = [json.loads(line)["file"] for line in (folder / "ACTUAL_DELETIONS.jsonl").read_bytes().splitlines()]
    deleted = {(RUN / x["relative"]).resolve() for x in removed}
    assert len(deleted) == len(removed) == receipt["counts"]["removed_files"]
    assert all(p.is_relative_to(RUN) and not p.exists() for p in deleted)
    assert sum(x["bytes"] for x in removed) == receipt["counts"]["removed_bytes"]
    images = receipt["retained"]["images"]
    for row in images:
        with Image.open(source(row["file"])) as im:
            im.load()
            assert list(im.size) == row["dimensions"]
    for pair in read(folder / "INDEPENDENT_STATES.json")["native_before_after"]:
        before, after = [source(pair[side]) for side in ("before", "after")]
        if before.name.startswith("EDIT_GUARD"):
            a, b = read(before), read(after)
            assert checked(a["rx"]).read_bytes() == checked(b["rx"]).read_bytes()
            assert all(a[k] == b[k] for k in a if k not in ("tx","rx","elapsed_ns"))
        else:
            assert before.read_bytes() == after.read_bytes()
    final = receipt["counts"]["owner_exit_recheck"]
    assert not final["processes"] and not final["listeners"]
    return dict(files=len(paths), retained_bytes=entries["file_bytes"], inventory_sha256=PIN,
                deleted_files=len(removed), deleted_bytes=receipt["counts"]["removed_bytes"], decoded_pngs=len(images))


if __name__ == "__main__":
    fit = read(HERE / "FIT.json")
    output = dict(formal=inspect_model(fit), trial=inspect_trial(fit), custody=custody())
    (HERE / "RESULT.json").write_text(json.dumps(output, indent=2)+"\n", encoding="utf-8", newline="\n")
