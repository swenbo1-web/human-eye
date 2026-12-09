"""Check ordinary JSON-RPCs, git provenance, cleanup links and sealed 098 raw bytes."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE.parent / "m6_posed_garment_contact_095_review"))
from review import read, checked, hash_file

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098")
PIN = "9ab3d88c13eae49a204fc5b680f1df652c7285af"
FOLDER = "verification/m6_plugin_garment_contact_transition_098"


def local(record):
    return checked(dict(record,path=str(ROOT/record["relative"])))


def custody():
    evidence = json.loads(subprocess.check_output(["git","show",f"{PIN}:{FOLDER}/EVIDENCE.json"]))
    manifest = read(checked(evidence["inventory"]))
    for entry in evidence["source_files"]:
        raw = subprocess.check_output(["git","show",f"{PIN}:{FOLDER}/{entry['relative']}"])
        assert sha256(raw).hexdigest()==entry["sha256"]
    paths = set()
    for f in manifest["files"]:
        path=checked(f).resolve()
        assert path.is_relative_to(ROOT) and path==(ROOT/f["relative"]).resolve()
        paths.add(path)
    assert len(paths)==len(manifest["files"])==manifest["entries"]==1408
    assert manifest["file_bytes"]==sum(f["bytes"] for f in manifest["files"])
    clean=ROOT/"cleanup_098_receipts"
    log=read(clean/"CLEANUP_RESULT.json")
    rows=[json.loads(line)["file"] for line in (clean/"ACTUAL_DELETIONS.jsonl").read_bytes().splitlines()]
    absent={(ROOT/r["relative"]).resolve() for r in rows}
    assert len(absent)==len(rows)==log["counts"]["removed_files"] and not (absent & paths)
    assert all(p.is_relative_to(ROOT) and not p.exists() for p in absent)
    assert sum(r["bytes"] for r in rows)==log["counts"]["removed_bytes"]
    decoded=opened=0
    for r in log["post_clean"]["reopened"]:
        p=local(r["receipt"])
        assert p==Path(r["path"])
        if p.suffix.lower()==".png":
            with Image.open(p) as im:
                im.load()
                assert list(im.size)==r["dimensions"]
            decoded+=1
        else:
            assert p.suffix.lower()==".blend" and r["code"]==0 and r["new_pid"]>0
            local(r["log"])
            opened+=1
    restores=read(local(log["live_restoration_audit"]))["same_actual_native_before_after"]
    for r in restores:
        assert local(r["before"]).read_bytes()==local(r["actual_after_restore"]).read_bytes()
    census=log["counts"]["owner_exit_recheck"]
    assert not census["processes"] and not census["listeners"]
    return dict(files=len(paths),bytes=manifest["file_bytes"],inventory_sha256=evidence["inventory"]["sha256"],
                confirmed_source_files=len(evidence["source_files"]),removed_files=len(absent),
                removed_bytes=log["counts"]["removed_bytes"],decoded_png=decoded,
                implementation_cold_opens_verified=opened,byte_identical_native_restore_records=len(restores))


def business():
    book=read(ROOT/"engineering/ORDINARY_098_FINAL.json")
    slots=[]
    for slot in book["slots"]:
        filename=checked(slot["result"])
        case=read(filename)
        folder=filename.parent/"production"
        tx={v["id"]:v for v in map(json.loads,(folder/"TX.jsonl").read_bytes().splitlines()) if v.get("method")=="tools/call"}
        rx={v["id"]:v for v in map(json.loads,(folder/"RX.jsonl").read_bytes().splitlines()) if "id" in v}
        calls=[]
        for row in slot["business"]:
            received=read(checked(row["wire"]))
            ident=received["rpc_id"]
            assert tx[ident]["params"]["arguments"]==received["request"]
            assert received["request"]["op"]==row["op"]
            r=rx[ident]["result"]
            assert bool(r.get("isError"))==received["is_error"]==row["error"]
            assert json.loads(r["content"][0]["text"])==received["value"]
            assert sum(b["type"]=="image" for b in r["content"])==row["raw_images"]
            calls.append(dict(id=ident,op=row["op"],reason=row["reason"],images=row["raw_images"]))
        assert set(tx)=={v["id"] for v in calls}
        close=case["owned_close"]
        assert close["process_reaped"] and not close["released_port"]["any_listener"] and case["asset_unchanged"]
        slots.append(dict(case=slot["case"],status=slot["status"],calls=calls))
    assert len(slots)==10 and sum(len(s["calls"]) for s in slots)==book["actual_ordinary_business"]==34
    writes=[]
    for case in ("b_transition_current_001/midpose","b_transition_shifted_002/shifted"):
        ticket=read(ROOT/f"engineering/{case}/PREVIEW.json")
        b=ticket["value"]
        assert b["reason"]=="posed_contact_repair_readback_contact_time_dose_or_protection_failed"
        assert b["exact_restoration_verified"] and b["layer_created_temporarily"] and not b["saved"]
        sample=b["preview_readback"]["samples"]
        last=sample[-1]
        assert len(sample)==33 and last["finite_relation"]["passes"] is False
        assert not last["finite_relation"]["encoded_contact_pairs"] and len(last["finite_relation"]["rounding_sensitive_pairs"])==5
        writes.append(dict(rpc=ticket["rpc_id"],samples=len(b["finite_source_samples"]),nonzero_fit=len(b["finite_dose_observations"]),
                           actual_post_write=len(sample),first_refusal_frame=last["frame"],native_seconds=b["native_wall_ns"]/1e9,
                           exact_restoration=True,saved=False))
    return dict(slots=slots,refused_previews=writes,preopen_failures=len(book["preopen_failures"]),model_submissions=0,user_files=0)


if __name__=="__main__":
    result=dict(ordinary=business(),custody=custody())
    (HERE/"RECEIPTS.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
