"""Reconstruct frozen 085 inputs without changing the 084 archive."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/"m6_plugin_refine_cheekward_center_direction_084/engineering"))
from prepare084 import inherited

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OBSERVATION-TO-TRIAL-085")
A_COMMIT="d71f4fc3e023654ee33040899c4d673c82eff17a"
A_PRODUCT=ROOT/"product_084_b/PRODUCT.json"
GALLERY=ROOT/"fixture/GALLERY.json"
BOOK=ROOT/"engineering_inputs/CASEBOOK.json"
EXACT=BOOK.with_name("ACTUAL_084_REPLAY.json")
ensure, host, pin, put, read = inherited.ensure, inherited.host, inherited.pin, inherited.put, inherited.read


def staged():
    inherited.ROOT,inherited.GALLERY=ROOT,GALLERY
    inherited.A_COMMIT,inherited.A_PRODUCT=A_COMMIT,A_PRODUCT
    product=inherited.prepare()
    BOOK.parent.mkdir(exist_ok=True)
    locked=subprocess.check_output(["git","-C",str(VERIFY.parent),"show",
        "b7e1f960:verification/m6_observation_to_trial_085/CASEBOOK.json"])
    if not BOOK.exists():
        with BOOK.open("xb") as fp:
            fp.write(locked)
    ensure(BOOK.read_bytes()==locked, "Planning casebook changed")
    book=read(BOOK)
    files={}
    for rel,digest in book["084_wire"].items():
        source = ROOT.parent/rel
        actual = pin(source)
        ensure(actual["sha256"]==digest,actual)
        files[source.name] = actual
    reduced={}
    for filename,record in files.items():
        filtered={}
        with Path(record["path"]).open(encoding="utf-8-sig") as fp:
            for line in fp:
                row=json.loads(line)
                if row.get("id") in (6,7,8,9,10,12,13):
                    ensure(row["id"] not in filtered,row["id"])
                    filtered[row["id"]]=row
        reduced[filename]=filtered
    arguments={str(i):r["params"]["arguments"] for i,r in reduced["IN.jsonl"].items()}
    replies,pictures={},{}
    for i,row in reduced["OUT.jsonl"].items():
        content = row["result"]["content"]
        replies[str(i)]=json.loads(next(item["text"] for item in content if item["type"]=="text"))
        pictures[str(i)]=[sha256(base64.b64decode(item["data"],validate=True)).hexdigest()
                          for item in content if item["type"]=="image"]
    boxes=book["observation"]
    ensure([arguments[str(i)]["target"]["box"] for i in boxes["region_rpc_ids"]]==boxes["boxes_in_original_order"] and
           [pictures[str(i)] for i in boxes["region_rpc_ids"]]==boxes["raw_png_sha256_per_reply"],"Frozen photo route changed")
    original=replies["6"]["next_actions"]["inspect_changed_target_material_point"]["prepare_trial_if_selected"]
    explicit=replies["10"]["next_actions"]["prepare_with_confirmed_strength"][0]["arguments"]
    ensure({**original["arguments"],"strength":original["choose_strength"][0]}==explicit and
           original["arguments"]["target"]["pixel"]==book["engineering_only"]["point"] and
           original["arguments"]["reference"]["pixel"]==book["engineering_only"]["reference_point"],original)
    bound=replies["12"]["next_actions"]["bind_reconstruct_eye"]["arguments"]
    ensure(arguments["13"]["protect"]==[*bound["protect"],"other_skin"] and
           arguments["13"]["region_ref"]==bound["region_ref"] and
           "hard_features" in replies["13"]["error"],"Original rejection no longer reproducible")
    outcome={"wire":files,"requests":arguments,"original_photo_hashes":pictures,
             "returned_first_candidate_argument":original,"same_explicit_trial_argument":explicit,
             "original_binding_error":replies["13"]["error"],"original_request_read_context_only":True}
    if not EXACT.exists():
        put(EXACT,outcome)
    ensure(read(EXACT)==outcome,"Frozen wire replay differs")
    return product


if __name__=="__main__":
    print(staged())
