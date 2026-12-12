"""Recompute per-slot file and arrival joins from the unmodified terminal and transport records."""
from collections import Counter
from pathlib import Path
import json

from app103 import ROOT, CONSUMER, PLAN, read, pin, need, checked
from score103 import run, store


def identify(x):
    path=checked(x)
    stat=path.stat()
    return stat.st_dev, stat.st_ino


def inspect(index,plan):
    slot=plan["slots"][index]
    p=CONSUMER/"m001"/slot
    reply=read(p/"USER_FILES.json")
    events=read(p/"ACTUAL_INPUT_WITH_WAIT.json")["rows"]
    user=read(p/"NATURAL_103_SCORE.json")
    parsed=read(p/"ORIGINAL_VS_RGB.json")
    status=read(p/"RESULT.json")
    ids=[]
    rows=[]
    for ev,call in zip(events,user["calls"],strict=True):
        headers=ev["frames"]
        need(ev["arguments"]==call["actual_arguments"] and ev['op']==call['op'],"Mismatched call")
        pictures=[b["file"] for b in call["picture_blocks"]]
        picture_bytes=sum(b["bytes"] for b in call["picture_blocks"])
        need(ev["wire_png"]==[b["sha256"] for b in call["picture_blocks"]],"SHA order")
        matches=[q for q in headers if q["png_sha256"]==ev["wire_png"] and q["png_sha256"]]
        waits=[q["wait_cell"] for q in headers if q["wait_cell"]]
        received={k for h in headers for k,v in h["exact"].items() if v}
        rows.append(dict(op=ev["op"],arguments=ev["arguments"],status=ev["status"],first=ev["first"],
                         returned=ev["service_arrived"],wire_ns=call["wire_receive_ns_from_prompt"]-call["wire_send_ns_from_prompt"],
                         arrival=headers[-1]["seconds"],waits=waits,response_chars=ev["wire_chars"],
                         body_complete=any(q["body_entire"] for q in headers),fields=sorted(received),
                         png=ev["wire_png"],png_bytes=picture_bytes,roles=ev["wire_roles"],
                         received=len(ev["wire_png"]) if matches else 0,rx_offsets=[q["offset"] for q in matches]))
    origin=plan["manifest"]["photos"][index]
    expected=[q["sha256"] for q in origin]
    attached=user["exact_actual_initial_model_photos"]
    need(user["original_attachments_exact"] and
         [q["sha256"] for q in attached["ordered_model_content"]]==expected, "Original user payload")
    for a,b in zip(origin,attached["attachments"],strict=True):
        need(identify(a)!=identify(b),"App coupled to registration")
        ids.extend([identify(a),identify(b)])
    files=reply["checked_files"]
    pub=p/"delivery"/"open_local_refine_colour_images"
    images=[pin(x) for x in sorted(pub.glob("*/*.png"))]
    ids.extend(map(identify,images))
    need(len(ids)==len(set(ids)) and all(checked(r).stat().st_nlink==1 for r in images),"Aliased files")
    record=dict(slot=slot,status=status["status"],attachments=expected,actions=rows,files=files,
                independent_public=len(images),independent_png_bytes=sum(x["bytes"] for x in images),
                wire_images=sum(len(row["png"]) for row in rows),
                delivered_images=sum(row["received"] for row in rows),
                wire_png_bytes=sum(row["png_bytes"] for row in rows),wire_ns=sum(row["wire_ns"] for row in rows),
                transport={k:sum(x.stat().st_size for x in (p/"service_wire").glob("*/"+k+".jsonl")) for k in ("IN","OUT")},
                user_roles=reply["opened_review_roles"],rgb_vs_bytes=parsed["originals"],usage=user["account_usage"],
                final_ns=user["first_final_since_prompt_ns"],end_ns=user["turn_end_since_prompt_ns"],total_ns=user["wall_ns"],
                views=[x["reported_optical_regions"] for x in user["calls"] if x["reported_optical_regions"]],
                actual_file_joins_complete=False)
    kept=[x for x in rows if x["op"]=="commit" and x["status"]=="saved"]
    if kept:
        proposal=kept[0]["arguments"]["preview_ref"]
        review,=[x for x in rows if x["op"]=="review" and x["arguments"].get("preview_ref")==proposal]
        view,=[x for x in rows if x["op"]=="view_preview" and x["arguments"].get("preview_ref")==proposal]
        verified=kept[0]
        ordered=view["arrival"]<review["first"]<verified["first"]
        record.update(selected=proposal,review_ordered=ordered,full_receipt_time=verified["arrival"])
        if len(files)==5:
            chosen=[files[k]["sha256"] for k in ("registered_front","registered_oblique","repaired_front","repaired_oblique")]
            record["actual_file_joins_complete"]=bool(
                ordered and view["received"]==4 and view["roles"]==["front_before","front_preview","target_angle_before","target_angle_preview"]
                and chosen==expected+view["png"][1::2] and "user_delivery" in verified["fields"]
                and sorted(files)==reply["opened_review_roles"] and
                all(checked(v).resolve().is_relative_to(p/"delivery") for v in files.values()))
    return record,ids


if __name__=="__main__":
    plan=read(PLAN)
    results=[]
    identities=set()
    for i in (0,1):
        run(i)
        row,ids=inspect(i,plan)
        need(not identities.intersection(ids),"Shared identities across slots")
        identities.update(ids)
        results.append(row)
    total=dict(sum((Counter(x["usage"]) for x in results),Counter()))
    store(ROOT/"intake/CLIENT_READBACK.json",dict(cases=results,total=total))
    print(total)
