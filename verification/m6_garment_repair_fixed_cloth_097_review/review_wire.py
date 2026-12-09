"""Verify the 097 ordinary JSON-RPCs and reconcile sealed files, deletion receipts and retained originals."""
import json
from pathlib import Path
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE.parent/"m6_posed_garment_contact_095_review"))
from review import read, checked, hash_file

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097")
PIN = "1aaf8e226485d3720663bdeb70e12293d7844c927fd576eca971896e6d69f426"


def relative(record):
    return checked(dict(record,path=str(ROOT/record["relative"])))


def wire():
    totals=read(ROOT/"engineering/ORDINARY_097_FINAL.json")
    cases=[]
    for slot in totals["slots"]:
        file=checked(slot["result"])
        result=read(file)
        tx=[json.loads(line) for line in (file.parent/"production/TX.jsonl").read_bytes().splitlines()]
        rx=[json.loads(line) for line in (file.parent/"production/RX.jsonl").read_bytes().splitlines()]
        out=[]
        for business in slot["business"]:
            evidence=read(checked(business["wire"]))
            number=evidence["rpc_id"]
            req,=[v for v in tx if v.get("id")==number and v.get("method")=="tools/call"]
            ret,=[v for v in rx if v.get("id")==number]
            assert req["params"]["arguments"]==evidence["request"]
            assert req["params"]["arguments"]["op"]==business["op"]
            assert bool(ret["result"].get("isError"))==evidence["is_error"]==business["error"]
            b=ret["result"]["content"]
            answer=json.loads(b[0]["text"])
            assert answer==evidence["value"] and sum(x["type"]=="image" for x in b)==business["raw_images"]
            out.append(dict(id=number,op=business["op"],status=answer.get("status"),reason=answer.get("reason",answer.get("error")),
                            images=business["raw_images"]))
        assert result["asset_unchanged"] and result["owned_close"]["process_reaped"] and result["owned_close"]["released_port"]
        cases.append(dict(case=slot["case"],status=slot["status"],whole_s=slot["whole_ns"]/1e9,calls=out))
    assert len(cases)==9 and sum(len(c["calls"]) for c in cases)==totals["actual_ordinary_business"]==30
    root=ROOT/"engineering/b_physical_001/midpose"
    trial=read(root/"PREVIEW.json")["value"]
    revert=read(root/"REVERT.json")["value"]
    assert trial["layer_created_temporarily"] and not trial["saved"] and revert["exact_restoration_verified"] and not revert["saved"]
    assert trial["preview_readback"]["status"]=="observed" and len(trial["preview_readback"]["samples"])==69
    bend=read(ROOT/"engineering/b_anchor_001/anchor_bend/PREVIEW.json")["value"]
    assert bend["reason"]=="posed_contact_cloth_fixed_neighbor_holdout_disagrees" and not bend["layer_created_temporarily"]
    assert bend["proposal"]["reason"]=="cloth_fixed_neighbor_holdout_disagrees"
    return dict(cases=cases, model_repair_submissions=0, user_saves=0, native_preview_s=trial["native_wall_ns"]/1e9,
                reverted=True, bend=bend["proposal"]["fixed_cloth_evidence"])


def custody():
    inv=ROOT/"RAW_INVENTORY.json"
    assert hash_file(inv)==PIN
    manifest=read(inv)
    files={checked(v).resolve() for v in manifest["files"]}
    assert all(p.is_relative_to(ROOT) for p in files)
    assert len(files)==len(manifest["files"])==manifest["entries"]==1145
    assert sum(v["bytes"] for v in manifest["files"])==manifest["file_bytes"]
    folder=ROOT/"cleanup_097_receipts"
    summary=read(folder/"CLEANUP_RESULT.json")
    deletions=[json.loads(line)["file"] for line in (folder/"DELETIONS.jsonl").read_bytes().splitlines()]
    gone={(ROOT/v["relative"]).resolve() for v in deletions}
    assert len(gone)==len(deletions)==summary["counts"]["removed_files"]
    assert all(p.is_relative_to(ROOT) and not p.exists() for p in gone)
    removed=sum(v["bytes"] for v in deletions)
    assert removed==summary["counts"]["removed_bytes"]
    pngs=blends=0
    for row in summary["retained"]["actual_reopened"]:
        p=relative(row["receipt"])
        if p.suffix.lower()==".png":
            with Image.open(p) as im:
                im.load()
                assert list(im.size)==row["dimensions"]
            pngs+=1
        else:
            assert p.suffix.lower()==".blend" and row["code"]==0 and row["new_pid"]>0
            relative(row["log"])
            blends+=1
    for row in read(relative(summary["native_actual_states"]))["ordinary_restore_pairs"]:
        assert relative(row["initial"]).read_bytes()==relative(row["actual_final"]).read_bytes()
    close=summary["counts"]["owner_exit_recheck"]
    assert not close["processes"] and not close["listeners"]
    return dict(files=len(files),bytes=manifest["file_bytes"],inventory_sha256=PIN,removed_files=len(gone),
                removed_bytes=removed,pngs_decoded=pngs,implementation_cold_opens_verified=blends)


if __name__=="__main__":
    data=dict(ordinary=wire(),custody=custody())
    (HERE/"RESULT.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8",newline="\n")
