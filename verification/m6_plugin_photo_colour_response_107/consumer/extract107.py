"""Parse only existing App receipts. No model turn and no tool request."""
from pathlib import Path
import hashlib
import json
import sys

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107")
PATH=ROOT/"consumer/p001/7618e8c3"


def pin(path):
    path=Path(path)
    with path.open("rb") as f:
        return dict(path=str(path),bytes=path.stat().st_size,sha256=hashlib.file_digest(f,'sha256').hexdigest())


def load(name):
    return json.loads((PATH/name).read_bytes())


def check(name,data):
    if sys.argv[1:]==["--extract"]:
        with (PATH/name).open("x",encoding="utf8") as f:
            json.dump(data,f,indent=2,allow_nan=False)
    assert data==load(name)


def main():
    name="ACTUAL_LAYER_ASSESSMENT.json"
    receipt=load(name)
    assert not receipt["reply"].get("isError")
    check("FORECAST.json",dict(request=receipt["request"],value=receipt["body"]))
    native=ROOT/"engineering/b_new_001/texture"
    client=load("APP_ZERO_MODEL_ATTESTATION.json")
    assert load("RESULT.json")["count_actual_turns"]==0
    phases=[(r["op"],(r["wire_returned_ns"]-r["wire_sent_ns"])/1.e9) for r in client["actual_business"]]
    print(phases)
    v=load("ACTUAL_COLOUR_VERIFY.json")["body"]
    assert v["verified"] and v["saved_file_unchanged"]
    links={k:pin(f) for k,f in v["user_delivery"]["links"].items()}
    original=json.loads((native/"VERIFY.json").read_bytes())["value"]["user_delivery"]["links"]
    assert set(links)==set(original) and links.pop("editable_blend")==client["delivery"] and len(links)==4
    for k,item in links.items():
        assert item["sha256"]==pin(original[k])["sha256"]
        assert Path(item["path"]).resolve().is_relative_to(PATH/"delivery")
        assert not Path(item["path"]).samefile(original[k])
    check("APP_EVIDENCE.json",dict(raw=pin(PATH/name),derived=pin(PATH/"FORECAST.json"),
            fields={"value":"body","request":"request"},save=client["delivery"],opened=links,
            reference=pin(native/"VERIFY.json"),
            operations=[dict(op=op,seconds=wall) for op,wall in phases]))
    print(pin(PATH/"FORECAST.json"))


if __name__=="__main__":
    main()
