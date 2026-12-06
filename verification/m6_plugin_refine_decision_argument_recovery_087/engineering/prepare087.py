"""Stage fixed 087 source and verify exact 086 receipt lineage."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/"m6_plugin_refine_reviewed_draft_decision_086/engineering"))
from prepare086 import ensure,host,inherited,pin,put,read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-DECISION-ARGUMENT-RECOVERY-087")
GALLERY = ROOT/"fixture/GALLERY.json"
A_COMMIT = "bcf6abc0360972b949574ecc69249d5f4e737985"
A_PRODUCT = ROOT/"product_086/PRODUCT.json"
BOOK = ROOT/"engineering_inputs/CASEBOOK.json"
SEEDS = BOOK.with_name("EXACT_086_REQUESTS.json")
PAST = ROOT.parent/"M6-PLUGIN-REFINE-REVIEWED-DRAFT-DECISION-086"/"consumer/formal_001"


def raw_line(path,sequence):
    with path.open("rb") as fp:
        return next(line for line in fp if str(json.loads(line).get("id"))==str(sequence))


def body(row):
    content=row["result"]["content"]
    return json.loads(next(part["text"] for part in content if part["type"]=="text"))


def verify_sources(book):
    known={}
    for slot,fixed in book["historical_requests_engineering_only"].items():
        wire=PAST/slot/"service_wire"/str(fixed["wires"]["view"]["wrapper_pid"])
        states={}
        for phase,receipt in fixed["wires"].items():
            io={}
            for direction in ("in","out"):
                entry=raw_line(wire/(direction.upper()+".jsonl"),receipt["rpc_id"])
                ensure(sha256(entry).hexdigest()==receipt[direction+"_line_sha256"],(phase, direction))
                io[direction]=json.loads(entry)
            states[phase]={"request":io["in"]["params"]["arguments"],"reply":body(io["out"])}
        bad,good=[states[phase] for phase in ("rejected","accepted")]
        ensure(bad["request"]==fixed["error_request"] and bad["reply"]==fixed["error_reply"] and
               good["request"]==fixed["issued_correct_request"] and states["view"]["reply"]["reviewed_draft"]
               ["choices"]["retain_and_verify"]["arguments"]==good["request"],fixed)
        prep_id=3 if slot=="prepared_B" else 8
        prep=body(json.loads(raw_line(wire/"OUT.jsonl",prep_id)))
        original_req=json.loads(raw_line(wire/"IN.jsonl",prep_id))["params"]["arguments"]
        ensure(prep["status"]=="prepared" and prep["selection"]["target"]["triangle"]==
               prep["selection"]["reference"]["triangle"]==fixed["previous_face"],prep)
        choice=prep["selection"]
        explicit={**{k:{"image_ref":choice[k]["image_ref"],"pixel":choice[k]["pixel"]}
                      for k in ("target","reference")},
                  "op":"prepare_reference_trial","session_id":good["request"]["session_id"],
                  "feature":"horizontal_relief","preserve":choice["preserve"],"strength":choice["strength"]}
        if slot=="prepared_B":
            ensure(explicit==original_req,explicit)
        else:
            observation_body=body(json.loads(raw_line(wire/"OUT.jsonl",5)))
            recovered=next(x for x in observation_body["observation_to_trial"]["candidates"]
                           if x.get("next_request",{}).get("arguments",{}).get("observation_ref")==original_req["observation_ref"])
            ensure(all(recovered["selection"][k]==explicit[k] for k in ("target","reference","feature","preserve")),recovered)
        ensure(choice["strength"]=="moderate",choice)
        known[str(fixed["previous_face"])]={"slot":slot,"native_selection":choice,"explicit_prepare":explicit,
            "old_error":bad["request"],"old_good":good["request"],"old_response":bad["reply"],
            "old_4png_hashes":fixed["required_originals"],"saved":good["reply"]["save_receipt"],
            "true_wire":{"IN":pin(wire/"IN.jsonl"),"OUT":pin(wire/"OUT.jsonl")}}
    return known


def stage():
    inherited.ROOT,inherited.GALLERY=ROOT,GALLERY
    inherited.A_PRODUCT,inherited.A_COMMIT=A_PRODUCT,A_COMMIT
    selected=inherited.prepare()
    BOOK.parent.mkdir(exist_ok=True)
    locked=subprocess.check_output(["git","-C",str(VERIFY.parent),"show",
        "d9d92eeda:verification/m6_decision_argument_recovery_087/CASEBOOK.json"])
    if not BOOK.exists():
        with BOOK.open("xb") as fp:
            fp.write(locked)
    ensure(BOOK.read_bytes()==locked,"Frozen casebook changed")
    book=read(BOOK)
    ensure(read(selected)["product"]["identity"]["source_sha256"]==book["stock"]["hash"],"Wrong stock bytes")
    known=verify_sources(book)
    if not SEEDS.exists():
        put(SEEDS,known)
    ensure(read(SEEDS)==known, "Exact old native targets or wire changed")
    return selected


if __name__=="__main__":
    print(stage())
