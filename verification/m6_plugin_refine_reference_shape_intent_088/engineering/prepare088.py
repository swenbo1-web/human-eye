"""Freeze the ordinary 088 runtime and the 087 request evidence."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_refine_decision_argument_recovery_087/engineering"))
from prepare087 import host, inherited, read, pin, put, ensure, raw_line

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088")
PAST = ROOT.parent / "M6-PLUGIN-REFINE-DECISION-ARGUMENT-RECOVERY-087"
PLAN = "0c164256a232a510af262172b3a66eb9e4bfbf00"
A_COMMIT = "569f81357e1c92fd18b3001d179c3bf8389e43af"
A_PRODUCT = ROOT / "product_087/PRODUCT.json"
GALLERY = ROOT / "fixture/GALLERY.json"
BOOK = ROOT / "engineering_inputs/CASEBOOK.json"
LOCKED = BOOK.with_name("ACTUAL_087_INPUTS.json")
prior = inherited.prior


def capture_old(fixed, lane):
    wire = PAST / "consumer/formal_001" / lane / "service_wire" / str(fixed["wire"]["service_subdir"])
    rpc_id = fixed["wire"]["rpc_id"]
    req, ret = (raw_line(wire / f"{arm.upper()}.jsonl", rpc_id) for arm in ("in", "out"))
    ensure(sha256(req).hexdigest() == fixed["wire"]["in_sha256"] and
           sha256(ret).hexdigest() == fixed["wire"]["out_sha256"], "Archived request or reply does not match planning pin")
    request = json.loads(req)["params"]["arguments"]
    parts = json.loads(ret)["result"]["content"]
    body = json.loads(next(part["text"] for part in parts if part["type"] == "text"))
    images = [sha256(b64decode(part["data"], validate=True)).hexdigest() for part in parts if part["type"] == "image"]
    ensure(request == fixed["request"] and images == fixed["wire"]["model_received_images"], fixed["request"])
    return {"request": request, "body": body, "images": images, "wire": fixed["wire"]}


def stage():
    inherited.ROOT, inherited.GALLERY = ROOT, GALLERY
    inherited.A_COMMIT, inherited.A_PRODUCT = A_COMMIT, A_PRODUCT
    product = inherited.prepare()
    BOOK.parent.mkdir(exist_ok=True)
    fixed = subprocess.check_output(["git", "-C", str(VERIFY.parent), "show",
        f"{PLAN}:verification/m6_reference_shape_intent_088/CASEBOOK.json"])
    if not BOOK.exists():
        with BOOK.open("xb") as stream:
            stream.write(fixed)
    ensure(BOOK.read_bytes() == fixed, "Frozen 088 casebook changed")
    book = read(BOOK)
    runtime = read(product)["product"]["identity"]
    ensure(runtime["source_sha256"] == book["stock_sources"]["source_sha256"] and
           len(runtime["source_files"]) == book["stock_sources"]["files"], "Wrong exact baseline source")
    inputs = {
        "wind": {axis: capture_old(item, "wind_readonly_B") for axis, item in book["baseline_wind"]["actual_087"].items()},
        "artec": {label: capture_old(book["artec_operator_positive_and_normal"][label], "artec_full_B")
                  for label in ("changed", "unchanged")},
    }
    if not LOCKED.exists():
        put(LOCKED, inputs)
    ensure(read(LOCKED) == inputs, "Original 087 service replay differs")
    return product


if __name__ == "__main__":
    print(stage())
