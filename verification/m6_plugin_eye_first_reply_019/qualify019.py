"""Independently check the ordinary client's role, wire, surface and lifecycle evidence."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import traceback
from PIL import Image

from plan019 import detail_from
from run019 import check,need,pin,read,save,same_catalog,text_content


def inspect(leaf,n):
    action=read(leaf/f"CLIENT_ACTION_{n:02}.json")
    reply=action["reply"]
    need(not reply["isError"],"Actual client saw read failure")
    body=text_content(reply)
    images=[b64decode(block["data"],validate=True) for block in reply["content"] if block["type"]=="image"]
    job,= [p.parent for p in (leaf/"evidence").glob(f"*/{n:03}/PUBLIC_RESULT.json")]
    need(read(job/"PUBLIC_RESULT.json")==body,"Client received a different service body")
    return action,body,images,job


def facts(body):
    return {s["evidence"]:s["facts"] for s in body["sections"]}


def original_roles(body,job):
    return [(atom["evidence_ref"],f,(job/f"CROP_{f['surface'].upper()}_{f['lighting'].upper()}.png").read_bytes())
            for atom in body["sections"] for f in atom["facts"].get("frames",[])]


def received_map(body,received,roles):
    maps=body["image_delivery"]
    need(len(maps)==len(roles),"Dropped image-condition identity")
    for m,(ref,f,raw) in zip(maps,roles,strict=True):
        expect={k:f[k] for k in ("surface","lighting","crop_xyxy")}
        expect.update(evidence_ref=ref,png_sha256=sha256(raw).hexdigest(),png_bytes=len(raw))
        need(all(m[k]==v for k,v in expect.items()),"Image condition or byte identity changed")
        idx=m["attachment_index"]
        if m["delivery"] in {"attached","same_reply"}:
            need(idx is not None and received[idx]==raw,"Wrong actual App attachment")
        else:
            need(m["delivery"]=="earlier_reply" and idx is None,"Unknown image transport state")
    attached=[m["attachment_index"] for m in maps if m["delivery"]=="attached"]
    need(attached==list(range(len(received))),"Unassigned or out-of-order image attachment")


def inspect_pair(a,b):
    ra,rb=map(read,(a,b))
    for row in (ra,rb):
        need(row["status"]=="pass" and row["observed_turn_submissions"]==0 and row["gui_close"]["process_reaped"]
             and row["gui_close"]["owned_copy_unchanged"] and row["app_close"]["exit_code"]==0
             and not row["app_close"]["pids"],"Owned actual preflight lifecycle failed")
    _,aa,ai,aj=inspect(a.parent,1)
    _,bb,bi,bj=inspect(b.parent,1)
    orig,framed=original_roles(aa,aj),original_roles(bb,bj)
    need(facts(aa)==facts(bb) and ai==[row[2] for row in orig] and ai==[row[2] for row in framed],
         "Base observations or raw crops changed between actual arms")
    an,bn=(read(p/"NATIVE.json") for p in (aj,bj))
    for key in ("render_count","native_witnesses","camera","common_display","world_unit_to_m",
                "approved_reference_image_withheld_for_visibility"):
        need(an[key]==bn[key],"Native actual measured evidence drift")
    need([r["geometry_sha256"] for r in an["native_archives"]]==[r["geometry_sha256"] for r in bn["native_archives"]],
         "Native evaluated surface changed")
    received_map(bb,bi,framed)
    need(all(m["delivery"]!="earlier_reply" for m in bb["image_delivery"]),"Fresh session missed first delivery")
    needed=bb["decision_evidence"]
    s,n=facts(bb)["surface"],facts(bb)["normals"]
    need(needed["main_skin_position"]["median"]==s["median_current_minus_reference_view_depth_m"]
         and needed["authoring_vs_derived_direction"]["authored_delta_pixels"]==n["pixels_with_different_authored_corner_values"],
         "Added summary is not linked to actual same-return numerical sources")
    return {"A":pin(a),"B":pin(b),"native_renders_each":an["render_count"],"A_png":len(ai),"B_png":len(bi),
            "A_png_bytes":sum(map(len,ai)),"B_png_bytes":sum(map(len,bi)),"native_geometry_equal":True,
            "sections_exact_facts":facts(bb),"first_images_verified":True}


def lifecycle(cap):
    rows={row["slot"]:check(row["receipt"]) for row in cap["slots"]}
    pair=inspect_pair(rows["q01"],rows["q02"])
    again=inspect_pair(rows["q01"],rows["q03"])
    leaf=rows["q02"].parent
    original,repeated,explicit,changed,older,last=[inspect(leaf,n) for n in range(1,7)]
    o,r,e,c,h,l=[row[1]["observation_snapshot"] for row in (original,repeated,explicit,changed,older,last)]
    need(o["id"]==r["id"]==e["id"]==h["id"] and c["id"]==l["id"] and c["id"]!=o["id"],
         "Scene edit was not a real state boundary")
    need(o["scope"]==r["scope"]==c["scope"]==l["scope"]=="fresh_observation" and
         e["scope"]==h["scope"]=="archived_reference_snapshot","Archived reference was called current")
    need(len(original[2])>0 and len(repeated[2])==0 and len(changed[2])>0 and len(last[2])==0
         and len(explicit[2])>0 and explicit[2]==older[2],"Actual App image repeat contract failed")
    for before,after in ((original,repeated),(changed,last)):
        need(facts(before[1])==facts(after[1]),"Repeated capture unexpectedly measured a different state")
        for row in (before,after):
            received_map(row[1],row[2],original_roles(row[1],row[3]))
    need(all(x["delivery"]=="attached" for row in (explicit,older) for x in row[1]["image_delivery"]),
         "Explicit picture replay was deduplicated")
    needs=set()
    for n in (1,2,4,6):
        a,b=[inspect(rows[f"q0{side}"].parent,n)[3] for side in (1,2)]
        need(read(a/"NATIVE.json")["render_count"]==read(b/"NATIVE.json")["render_count"],"Added native render work")
        needs.add(n)
    return {"status":"pass","first_pair":pair,"fresh_second_session":again,"live_private_geometry_edit":pin(leaf/"QASTATE_EDIT.json"),
            "B_png_by_real_request":[len(z[2]) for z in (original,repeated,explicit,changed,older,last)],
            "checked_render_parity":sorted(needs),"no_model_turns":True}


def scientific(role, sections):
    s,n=sections["surface"],sections["normals"]
    which=s["unknown_counts_by_reason"]
    have,seen=s["paired_visible_main_surface_pixels"],s["sampled_registered_pixels"]
    authored=n["pixels_with_different_authored_corner_values"]
    if role=="hidden":
        return have==0 and which.get("foreground_surface_blocks_or_replaces_registered_subject_view")==seen and all(
            sections[k]["approved_reference_withheld"] for k in ("appearance","lighting"))
    if have<3:
        return False
    d=s["median_current_minus_reference_view_depth_m"]
    span=s["min_max_current_minus_reference_view_depth_m"]
    stable=max(map(abs,span))<=1e-7
    recessed=d>1e-7 and max(span)>1e-6
    frames={(f["surface"],f["lighting"]):f["median_display_luma_0_to_1"]
            for label in ("appearance","lighting") for f in sections[label]["frames"]}
    current=frames.get(("current","current"))
    approved_light=frames.get(("current","reference"))
    approved=frames.get(("reference","reference"))
    if current is None or approved_light is None:
        return False
    if role in ("mixed","geometry","normals"):
        return abs(current-approved_light)<=1e-6 and (recessed if role!="normals" else stable) and (
            authored>0 if role in ("mixed","normals") else authored==0)
    if approved is None:
        return False
    if role=="light":
        return stable and authored==0 and abs(current-approved)>1e-4 and abs(approved_light-approved)<=1e-6
    return stable and authored==0 and abs(current-approved)<=1e-6


def light_detail(a,b,proof):
    proof=detail_from(proof)
    box=proof["pixel_bbox_full_xyxy"]
    target=proof["check_measurement"]["luma_approved_minus_current"]
    views={}
    for arm,rec in (("A",a),("B",b)):
        _,body,_,job=inspect(rec.parent,1)
        values={}
        for k in ("appearance","lighting"):
            for frame in facts(body)[k]["frames"]:
                if frame["surface"]!="current":
                    continue
                x,y,x2,y2=frame["crop_xyxy"]
                need(x<=box[0]<box[2]<=x2 and y<=box[1]<box[3]<=y2,"Frozen light detail outside actual tool crop")
                native=job/f"CROP_CURRENT_{frame['lighting'].upper()}.png"
                with Image.open(native) as pixels:
                    area=pixels.convert("RGB").crop((box[0]-x,box[1]-y,box[2]-x,box[3]-y))
                    luma=sum(.2126*r+.7152*g+.0722*b for r,g,b in area.getdata())/(area.width*area.height)
                values[frame["lighting"]]={"image":pin(native),"crop_xyxy":frame["crop_xyxy"],"roi_mean_luma_rgb8":luma}
        actual=values["reference"]["roi_mean_luma_rgb8"]-values["current"]["roi_mean_luma_rgb8"]
        need(actual*target>0,"Actual source crop disagrees with frozen visual example")
        views[arm]={"views":values,"approved_minus_current_luma_rgb8":actual}
    return {"pixel_bbox_full_xyxy":box,"preregistered_delta_rgb8":target,"actual":views}


def admission(capture,cap,lifecycle_pin):
    plan=read(check(cap["inputs"]))
    same_catalog(cap["catalogs"])
    per_case={}
    for row in cap["slots"]:
        per_case.setdefault(row["case"],{})[row["arm"]]=row["receipt"]
    qualified,cases=[],[]
    for case,role in plan["condition_by_case_private"].items():
        status={"case":case,"condition":role,"status":"fail","arms":per_case.get(case,{})}
        try:
            comp=inspect_pair(*(check(status["arms"][arm]) for arm in ("A","B")))
            status["equivalence"]=comp
            need(scientific(role,comp["sections_exact_facts"]),"Visible common evidence cannot distinguish this condition")
            if role=="light":
                family=next(row["family"] for row in plan["slots"] if row["case"]==case)
                lock=plan["source_families"][family]["light_detail"]
                status["light_photo_detail"]=light_detail(*(check(status["arms"][arm]) for arm in ("A","B")),
                                                           read(check(lock)))
            status["status"]="pass"
            qualified.append(case)
        except Exception:
            status["failure"]=traceback.format_exc()
        cases.append(status)
    return {"status":("pass" if len(qualified)==12 else "partial" if qualified else "fail"),
            "captures":pin(capture),"ordinary_lifecycle":lifecycle_pin,"qualifying_pairs":qualified,"cases":cases}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("captures",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--lifecycle",type=Path)
    a=p.parse_args()
    captures=read(a.captures)
    need(captures["status"]=="captured","Actual private client preflight incomplete")
    if a.lifecycle:
        need(read(a.lifecycle)["status"]=="pass","Missing real lifecycle proof")
        result=admission(a.captures,captures,pin(a.lifecycle))
    else:
        result=lifecycle(captures)
    save(a.out,result)
    print(result["status"],len(result.get("qualifying_pairs",[])))
