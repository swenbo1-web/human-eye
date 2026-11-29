"""Render anonymously from independently reopened formal R1 deliveries."""

import argparse
from pathlib import Path
import secrets
import shutil
from time import perf_counter_ns
import traceback

import numpy as np

from fixture_r1 import (LOCK,ROOT,STUDIO_ROLES,capture,checked,inputs,inspect_slot,pin,read,same_native,save)
from make016 import raw_rgb
from review016 import rendered_group, check_no_route_tags

ART=ROOT/"presentation"
BLIND_SCOPE="Anonymized viewports and common registered renders. Audience ratings are pending."


def validate_openable(raw):
    scene=raw.get("survey") or raw["open_without_aligned_character"]
    arrays=[i for i in scene["images"] if i["source"] in ("FILE","MOVIE","SEQUENCE","TILED")]
    return bool(not scene["libraries"] and all(i["packed"] for i in arrays))


def validate_view(receipt,views):
    for role,frame in receipt["studio_frames"].items():
        exact={k:v for k,v in frame.items() if k not in ("file","image","render_ns")}
        if exact!=views["studio_registration"][role]:
            raise ValueError("Saved artifact rendered outside the registered framing")


def matching_geometry(first,other):
    if "survey" in first and "survey" in other:
        a,b=(item["survey"] for item in (first,other))
        old={i["name"]:i["packed"] for i in a["images"] if i["packed"]}
        new={i["name"]:i["packed"] for i in b["images"] if i["packed"]}
        return (same_native(a["native"],b["native"]) and a["texture_nodes"]==b["texture_nodes"]
                and old==new and same_deformation(first,other))
    if "survey" not in first and "survey" not in other:
        return first["open_without_aligned_character"]==other["open_without_aligned_character"]
    return False


def same_deformation(first,second):
    a=first.get("saved_deformation")
    b=second.get("saved_deformation")
    if a is None or b is None:
        return a is None and b is None
    if not same_native(a["evaluated"]["native"],b["evaluated"]["native"]):
        return False
    k,l=(value.get("keys") for value in (a,b))
    if k is None or l is None:
        return k is None and l is None
    return ({name:v for name,v in k.items() if name!="coordinates"}==
            {name:v for name,v in l.items() if name!="coordinates"}
            and same_native(k["coordinates"],l["coordinates"]))


def relative_view_hints(receipt):
    image=(receipt.get("survey") or receipt["open_without_aligned_character"])["images"]
    hint=receipt["current_render_file_hint"].replace("\\","/")
    if hint!="//review.png":
        return False
    for each in image:
        if not each["packed"] or each["source"]!="FILE":
            continue
        path=each["file"].replace("\\","/")
        packed=[p.replace("\\","/") for p in each["packed_file_hints"]]
        if not path.startswith("//textures/") or ".." in path or any(p!=path for p in packed):
            return False
    return True


def exact_rgb(first,second):
    return all(np.array_equal(raw_rgb(first["studio_frames"][role]["image"]),
                              raw_rgb(second["studio_frames"][role]["image"])) for role in STUDIO_ROLES)


def anonymous_copy(original,paint,stage,name):
    dest=stage/"anonymous_assets/presentation/review"/(name+".blend")
    dest.parent.mkdir(parents=True,exist_ok=True)
    attempt=stage/"opening_view"/name
    record={}
    try:
        result,save_process=capture(original,attempt,operation="anonymous_save",destination=str(dest))
        derivative=result["anonymous"]
        after,proof=capture(derivative,stage/"anonymous_reopen"/name,studio_roles=STUDIO_ROLES,allow_unaligned_scene=True)
        assert validate_openable(after) and matching_geometry(paint,after) and exact_rgb(paint,after)
        assert relative_view_hints(after)
        record.update(status="same_native_and_RGB_with_shared_opening_view",saved=derivative,save_process=save_process,
                      reopen_process=proof,native_opening_viewports=result["registered_opening_native_viewports"])
    except Exception:
        record.update(status="original_bytes_fallback_for_viewport",error=traceback.format_exc(),saved=original)
    return record


def source_rows(formal,raw,frozen):
    slots=raw["slots"]
    assert [one["id"] for one in slots]==frozen["authorized_formal_slots"]
    for slot in slots:
        root=ROOT/"inspection"/slot["id"]
        index=root/"RESULT.json"
        if not index.exists():
            standalone=formal.parent/slot["id"]/"RESULT.json"
            if standalone.is_file():
                inspect_slot(standalone,root)
        if not index.exists():
            yield slot,dict(status="not_run_without_standalone_result"),None
            continue
        result=read(index)
        standalone=read(checked(result["run_slot"]))
        assert standalone["id"]==slot["id"] and standalone.get("receipt")==slot.get("receipt")
        yield slot,result,pin(index)


def main(formal,output):
    started=perf_counter_ns()
    fixed=inputs()
    raw=read(formal)
    if output not in (ART,ROOT/"presentation_002"):
        raise ValueError("Presentation generation needs a fresh owned target")
    private=output/"private"
    private.mkdir(parents=True,exist_ok=False)
    out=output/"review"
    out.mkdir(exist_ok=False)
    baseline=read(checked(fixed["original_material_views"]))
    framing=read(checked(fixed["view_config"]))
    rows=[]
    for slot,result,index in source_rows(formal,raw,fixed):
        identity=slot["id"]
        record=dict(slot=identity,arm=slot["arm"],independent_native=index,native_status=result["status"],
                    status=result["status"])
        rows.append(record)
        if result["status"]!="independently_reopened":
            continue
        source=result["delivery"]
        try:
            area=private/"actual_registered"/identity
            actual,process=capture(source,area,studio_roles=STUDIO_ROLES,allow_unaligned_scene=True)
            validate_view(actual,framing)
            assert validate_openable(actual)
            first=read(checked(result["readback"]))
            assert matching_geometry(first,actual)
            record.update(source=source,registered_readback=pin(area/"RECEIPT.json"),process=process,
                          status="eligible_for_blind_review",view_receipt=actual,
                          detected_route_tags_in_named_data=("survey" in actual and not check_no_route_tags(actual["survey"])))
        except Exception:
            record.update(status="cannot_render_or_offer_standalone_copy",error=traceback.format_exc())
    ready=[r for r in rows if r["status"]=="eligible_for_blind_review"]
    if not ready:
        return save(private/"RESULT.json",dict(status="no_eligible_anonymous_outputs",formal=pin(formal),rows=rows,
            produced_count=0,wall_ns=perf_counter_ns()-started))
    secrets.SystemRandom().shuffle(ready)
    labels=[str(i+1) for i in range(len(ready))]
    assets=[]
    for label,row in zip(labels,ready,strict=True):
        dest=out/(label+".blend")
        current=anonymous_copy(row["source"],row["view_receipt"],private,label)
        source=current["saved"]
        with checked(source).open("rb") as rawfile,dest.open("xb") as newfile:
            shutil.copyfileobj(rawfile,newfile)
        assert pin(dest)["sha256"]==source["sha256"]
        final=pin(dest)
        confirmed,public_process=capture(final,private/"public_file_reopens"/label,allow_unaligned_scene=True)
        assert validate_openable(confirmed) and matching_geometry(row["view_receipt"],confirmed)
        row.update(label=label,anonymous_setup=current,anonymous_output=final,actual_public_file_reopen=public_process)
        assets.append(dict(label=label,file=pin(dest)))
    views=rendered_group(out,labels,baseline,ready)
    for row in rows:
        row.pop("view_receipt",None)
    mapping=save(private/"BLIND_MAP.json",dict(status="sealed_pending_user_feedback",
                  source_matrix=pin(formal),input=pin(LOCK),blackout=BLIND_SCOPE,
                  label_to_slot={r["label"]:r["slot"] for r in ready},rows=rows))
    visible=save(out/"OPEN.json",dict(images=views,blends=assets,
             instruction="请逐份与修前比较。外观选改善、相当或更差，再选愿意保留或不愿保留。画面左侧是参考眼，右侧是修整目标。"))
    return save(private/"RESULT.json",dict(status="blind_package_sealed",formal=pin(formal),blind_map=mapping,
                          public=visible,produced_count=len(ready),wall_ns=perf_counter_ns()-started))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--formal",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=ART)
    args=parser.parse_args()
    print(main(args.formal.resolve(),args.output.resolve()))
