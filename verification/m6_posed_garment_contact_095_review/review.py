"""Reconcile 095 cold measurements, raw service and model bytes, terminal links and cleanup."""
from base64 import b64decode
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

RUN = Path("D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095")
HERE = Path(__file__).resolve().parent
PIN = "c05c2241d4f12bdfcd6def9b8ea26c946ff17cdf9397d04120bb220ed0a0e843"


def read(path):
    return json.loads(Path(path).read_bytes())


def hash_file(path):
    with Path(path).open("rb") as fp:
        return file_digest(fp, "sha256").hexdigest()


def checked(record):
    p = Path(record["path"])
    assert p.stat().st_size == record["bytes"] and hash_file(p) == record["sha256"], p
    return p


def pictures(blocks):
    items = []
    for b in blocks:
        if b["type"] in ("input_image", "image"):
            raw = b64decode(b["image_url"].split(",", 1)[1] if b["type"] == "input_image" else b["data"], validate=True)
            with Image.open(BytesIO(raw)) as im:
                im.load()
                assert im.size == (1024,1024)
            items.append(sha256(raw).hexdigest())
    return items


def formal(cold):
    parent = RUN / "consumer/formal_001"
    shot, = read(parent/"AUDITED.json")["shots"]
    effect, = shot["actual_measured_evidence"]
    assert shot["actual_submission_count"] == 1 and not shot["actual_blend_writes"]
    assert not list((parent/"s01/delivery").glob("*.blend"))
    rpc, = read(parent/"s01/FORMAL_STOCK_AND_CLOCKS.json")["formal_requests"]
    req, = [v for v in map(json.loads,Path(rpc["request_path"]).read_bytes().splitlines()) if v.get("method")=="tools/call"]
    assert req["params"]["arguments"] == effect["request"]
    ret, = [v for v in map(json.loads,Path(rpc["response_path"]).read_bytes().splitlines()) if v.get("id")==req["id"]]
    text = json.loads(ret["result"]["content"][0]["text"])
    six = pictures(ret["result"]["content"])
    assert len(six) == 6 and len(set(six)) == 6
    rx = checked(shot["initial_model_received"]["actual_app_rx"])
    with rx.open("rb") as f:
        f.seek(shot["initial_model_received"]["ordered_model_content"][0]["offset"])
        first = json.loads(f.readline())["params"]["item"]
        assert first["role"] == "user" and pictures(first["content"]) == six[:2]
        arrived = effect["measured_fields_arriving_in_model"][0]
        f.seek(arrived["rx_offset"])
        scored = json.loads(f.readline())["params"]["item"]["output"]
        assert pictures(scored) == six
        measured, = [json.loads(b["text"]) for b in scored if b["type"] == "input_text" and b["text"].startswith("{")]
        assert measured["sample_findings"] == text["sample_findings"] and measured["limitations"] == text["limitations"]
    final = checked(shot["terminal_answer"]).read_text(encoding="utf-8")
    final_hashes = set()
    for link in shot["verified_openable_links"]:
        assert link["literal"] in final
        final_hashes.add(hash_file(checked(link["actual_original_file"])))
    assert final_hashes == set(six) and all(term in final for term in ("49.5","33198","13323","1 mm"))
    stage = [r for r in cold["midpose"]["rows"] if r["frame"] == 49.5][0]
    given = sorted([row[0],row[1]] for row in measured["sample_findings"][1]["native_pairs"])
    assert given == stage["crossings"]
    assert all(measured["limitations"][key] == "unknown" for key in
               ("exact_first_contact_time","repair_amount","cloth_thickness","solid_penetration_depth"))
    no_run = read(RUN/"consumer/S02_NOT_RUN.json")
    frozen = read(checked(no_run["frozen_before_model"]))
    assert frozen["slots"]["s02"]["case_key"]=="original" and not no_run["actual_model_submissions"]
    observed = {str(r["frame"]):r["minimum_mm"] for r in cold["original"]["rows"]}
    for frame, gap in no_run["native_gap_mm"].items():
        assert abs(observed[frame]-gap) < 2e-6 and gap > no_run["threshold_mm"]
    cost = read(checked(shot["costs"]))
    return dict(s01=dict(rpc=req["id"], images_in_user_input=2, result_images=len(six), terminal_png_sha256=six,
                         first_evidence_seconds=arrived["since_prompt_ns"]/1e9, actual_repair_saves=0,
                         usage=cost["turns"][0]["account_usage_delta"]),
                s02=dict(natural_submissions=0, eligible_minimum_mm=min(no_run["native_gap_mm"].values()), threshold_mm=1))


def custody():
    inv = RUN/"RAW_INVENTORY.json"
    assert hash_file(inv) == PIN
    manifest = read(inv)
    files = {checked(x).resolve() for x in manifest["files"]}
    assert all(p.is_relative_to(RUN) for p in files)
    assert len(files) == len(manifest["files"]) == manifest["entries"] == 1180
    assert sum(x["bytes"] for x in manifest["files"]) == manifest["file_bytes"]
    folder = RUN/"cleanup_095_receipts"
    cleanup = read(folder/"CLEANUP_RESULT.json")
    deleted = [json.loads(line)["file"] for line in (folder/"ACTUAL_DELETIONS.jsonl").read_bytes().splitlines()]
    paths = {(RUN/x["relative"]).resolve() for x in deleted}
    assert len(paths)==len(deleted)==cleanup["counts"]["removed_files"] and all(p.is_relative_to(RUN) and not p.exists() for p in paths)
    removed_bytes = sum(x["bytes"] for x in deleted)
    assert removed_bytes == cleanup["counts"]["removed_bytes"]
    n = 0
    for x in cleanup["reopened"]:
        path = checked(dict(x["receipt"],path=x["path"]))
        if path.suffix.lower() == ".png":
            with Image.open(path) as im:
                im.load()
            n += 1
    assert n == 141 and not cleanup["final_process_check"]["processes"] and not cleanup["final_process_check"]["listeners"]
    return dict(files=len(files), inventory_sha256=PIN, retained_bytes=manifest["file_bytes"], removed_files=len(paths),
                removed_bytes=removed_bytes, pngs_decoded=n)


if __name__ == "__main__":
    native = read(HERE/"COLD.json")
    results = dict(custody=custody(), formal=formal(native))
    (HERE/"RESULT.json").write_text(json.dumps(results, indent=2)+"\n", encoding="utf-8",newline="\n")
