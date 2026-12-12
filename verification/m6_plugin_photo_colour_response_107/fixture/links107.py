"""Independently reconcile a successful ordinary delivery with its registration, review and cold-open."""
import re
import sys
import json
from pathlib import Path
from hashlib import sha256
from time import perf_counter
from urllib.parse import unquote

import numpy as np

from context107 import ROOT,FIX,pin,read,save,exact,rgb


def responses(slot):
    result=[]
    for path in (slot/"service_wire").glob("*/OUT.jsonl"):
        inputs={record["id"]:record["params"]["arguments"] for record in
                map(json.loads,(path.parent/"IN.jsonl").read_bytes().splitlines())
                if record.get("method")=="tools/call"}
        stamp=pin(path)
        with path.open("rb") as data:
            while True:
                idx=data.tell()
                raw=data.readline()
                if not raw:
                    break
                reply=json.loads(raw)
                call=inputs.get(reply.get("id"))
                items=reply.get("result",{}).get("content",[])
                if call and items and items[0]["type"]=="text":
                    try:
                        body=json.loads(items[0]["text"])
                    except json.JSONDecodeError:
                        continue
                    if isinstance(body,dict):
                        result.append({"request":call,"body":body,"rpc_id":reply["id"],
                                       "service":stamp,"actual_offset":idx})
    return result





def digest(values):
    return sha256(json.dumps(values,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def physical(path,slot):
    assert path.resolve(strict=True)==path and path.is_relative_to(slot/"delivery")
    info=path.stat()
    assert info.st_nlink==1 and info.st_ino!=0
    return {"file":pin(path),"device":info.st_dev,"id":info.st_ino,"nlink":info.st_nlink,"mtime_ns":info.st_mtime_ns}


def snapshots(slot):
    if slot.is_relative_to(ROOT/"engineering"):
        done=read(slot/"RESULT.json")
        for name in ("gallery","view","review","save","verification","repeated_commit"):
            if name in done:
                path=exact(done[name])
                record=read(path)
                yield record["request"],record["value"],pin(path)
    else:
        for event in responses(slot):
            yield event["request"],event["body"],{"wire":event["service"],"offset":event["actual_offset"]}


def validate(folder):
    started=perf_counter()
    verdict=read(folder/"DIAGNOSTIC.json")
    backing=read(folder/"BACKING.json")
    proof=read(exact(verdict["measured"]))
    assert proof["role"]=="actual_native_cold_open"
    active=exact(proof["delivery"])
    slot=active.parent.parent
    assert active.parent.name=="delivery" and active.is_relative_to(ROOT)
    world=read(folder/"JOB.json")
    events=list(snapshots(slot))
    save_request=next(body for request,body,_ in events if request.get("op")=="commit" and body.get("saved_sha256")==proof["delivery"]["sha256"])
    ticket=save_request["preview_ref"]
    view=next(body for request,body,_ in events if request.get("op")=="view_preview" and body.get("preview_ref")==ticket)
    photos={v["role"]:v for v in view["originals_delivery"]["files"]}
    collected={}
    for key,view_role in (("front","front"),("oblique","target_angle")):
        captured={phase:photos[view_role+"_"+phase] for phase in ("before","preview")}
        collected[key]={"actual_trial":captured}
    check={"ordinary_role":"ordinary_saved_file","active_or_saved_file":proof["delivery"],"preview_ref":ticket,
           "actual_ordinary_result":pin(slot/"RESULT.json"),"camera_readback":collected,"assessment":backing.get("ordinary")}
    save(folder/"CHAIN.json",check)
    assert check["ordinary_role"] in ("ordinary_saved_file","App_formal_actual_saved_file")
    source={"scope":world["entry"]}
    slot=exact(check["actual_ordinary_result"]).parent
    native={"original_photographs":proof["images"]}
    draft=check["preview_ref"]
    complete=[]
    for request,body,binding in events:
        delivery=body.get("user_delivery")
        if delivery and delivery["status"]=="complete":
            proof=body.get("verification") if request["op"]=="commit" else body
            assert proof["verified"] and proof["saved"] and proof["saved_file_unchanged"]
            saved=proof["save_receipt"]
            if draft!=saved["preview_ref"]:
                continue
            assert saved["operation_id"]==request["operation_id"] and not proof["save_reapplied"]
            if request["op"]=="commit":
                assert request["preview_ref"]==draft and request["review_ref"]==saved["review_ref"]
            receipt=Path(proof["operation_binding"]["receipt_file"])
            assert receipt.is_relative_to(slot/"delivery") and pin(receipt)["sha256"]==proof["operation_binding"]["receipt_sha256"]
            complete.append((request,proof,delivery,binding))
    assert complete
    _,proof,delivery,_=complete[0]
    saved=proof["save_receipt"]
    links=delivery["links"]
    assert all(item[2]["links"]==links and item[1]["save_receipt"]==saved for item in complete)
    assert set(links)=={"registered_front","registered_oblique","repaired_front","repaired_oblique","editable_blend"}
    assert exact(check["active_or_saved_file"])==Path(links["editable_blend"])==Path(saved["path"])
    physical_file=physical(Path(links["editable_blend"]),slot)
    assert physical_file["file"]==check["active_or_saved_file"]
    registration=saved["colour_photos"]
    images={}
    for role in ("front","oblique"):
        reviewed=check["camera_readback"][role]["actual_trial"]
        phases={
            "registered_"+role:(Path(links["registered_"+role]),role,source["scope"]["views"][role]["file"],
                                 "registered",registration["baseline"],None),
            "rerendered_"+role:(Path(reviewed["before"]["path"]),("front" if role=="front" else "target_angle")+"_before",
                                  reviewed["before"],"review",registration["active"],draft),
            "repaired_"+role:(Path(links["repaired_"+role]),("front" if role=="front" else "target_angle")+"_preview",
                               reviewed["preview"],"review",registration["active"],draft)}
        for name,(path,label,authority,kind,identity,preview) in phases.items():
            evidence=physical(path,slot)
            assert evidence["file"]["sha256"]==authority["sha256"]
            source_file=exact(authority)
            if kind=="review":
                assert source_file==path
            else:
                assert not path.samefile(source_file)
            assert path.parent.name==digest([registration["registration"],kind,identity,preview])
            sidecar=path.with_suffix(".json")
            assert read(sidecar)==[path.parent.name,label,authority["sha256"],
                                     [evidence[k] for k in ("device","id")]+[authority["bytes"],evidence["mtime_ns"]]]
            frozen=native["original_photographs"]["on" if name.startswith("repaired_") else "off"][role]["file"]
            rendered=rgb(exact(frozen))
            actual=rgb(path)
            assert actual.shape==rendered.shape==(1440,1440,3) and np.array_equal(actual,rendered)
            images[name]={**evidence,"receipt":pin(sidecar),"source":authority,"cold":frozen,
                          "cold_rgb_same":True,"cold_png_same":frozen["sha256"]==authority["sha256"]}
    assert len({(k["device"],k["id"]) for k in images.values()})==len(images)
    cited=[]
    for final in slot.glob("turn_*/FINAL.txt"):
        literals=re.findall(r"\]\(([^\n)]+)\)",final.read_text(encoding="utf8"))
        paths=[Path(re.sub("^/([a-zA-Z]:/)",r"\1",unquote(q))) for q in literals]
        cited.append({"terminal":pin(final),"links":literals,
                      "matches_literal_roles":{k:Path(v) in paths for k,v in links.items()}})
    result={"receipt":check["actual_ordinary_result"],"operation_id":saved["operation_id"],"draft":draft,
            "registration":registration,"actual_packages":[dict(request=r,proof=b,checked_ns=d["checked_ns"]) for r,p,d,b in complete],
            "review_ref":saved["review_ref"],"all_links":links,"delivered_file":physical_file,"photo_evidence":images,
            "rerendered_before_differs_from_registered_bytes":{q:images["registered_"+q]["file"]["sha256"]!=
                 images["rerendered_"+q]["file"]["sha256"] for q in ("front","oblique")},
            "terminal":cited,"elapsed_s":perf_counter()-started}
    save(folder/"LINKS.json",result)
    print(folder.name,saved["operation_id"],len(complete),[r["matches_literal_roles"] for r in cited])


if __name__=="__main__":
    for arg in sys.argv[1:]:
        folder=(FIX/arg).resolve(strict=True)
        assert folder.parent==FIX
        validate(folder)
