"""Replay the frozen 091 points through actual ordinary product and Blender."""
from argparse import ArgumentParser
import hashlib
from pathlib import Path
import subprocess
import sys

import numpy as np

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/"m6_plugin_subdivided_skin_visibility_090/engineering"))
from prepare090 import (
    PAIRS as PAST_PAIRS, PROGRAM as PAST_PROGRAM, ROOT as PAST, copy_exact, ensure, exact, export, fixed, pin, read,
)
import check090 as ordinary

ROOT=PAST.with_name("M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091")
PLANNING="1ebf176fd9230fbefc08a775b90ed6e54b256f53"
OLD_LOCK="d013aa8485c7761c48bf6799fad32b32870cdd8a"
A="45a3a8bd1fc725d0ea8596d63a901b40e913ba63"
A_PRODUCT=ROOT/"product_090_A/PRODUCT.json"
CASEBOOK=ROOT/"engineering_inputs/CASEBOOK.json"
HOLDOUT=ROOT/"engineering_inputs/HOLDOUT.json"
SOURCES=ROOT/"engineering_inputs/FROZEN_ORDINARY_SOURCES.json"
ARCHIVAL_PROGRAM=PAST_PROGRAM
plain_compare=ordinary.exact_pair
plain_trial=ordinary.reviewed_trial
plain_observe=ordinary.observe


def from_git(name, commit):
    return subprocess.check_output(
        ["git","show",f"{commit}:verification/m6_continuous_stroke_midpoint_091/{name}"],
        cwd=VERIFY.parent,
    )


def frozen_catalog(path, payload):
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists():
        with path.open("xb") as file:
            file.write(payload)
    ensure(path.read_bytes()==payload,f"Frozen public source changed: {path}")


def lock():
    frozen_catalog(CASEBOOK,from_git("CASEBOOK.json",PLANNING))
    contents=from_git("HOLDOUT.json",PLANNING)
    ensure(contents==from_git("HOLDOUT.json",OLD_LOCK),"Second material pair changed since freeze")
    frozen_catalog(HOLDOUT,contents)
    book=read(CASEBOOK)
    ensure(hashlib.sha256(contents).hexdigest()==book["holdout_sha256"] and
           book["holdout_lock_commit"]==OLD_LOCK and book["baseline_product"]==A,
           "Planning pin conflict")
    pairs=read(PAST_PAIRS)["pairs"]
    control_index=PAST/"gallery/c02/PAIR_INDEX.json"
    controls=read(control_index)["pairs"]
    entries={
        "main":pairs["holdout"],"second":pairs["dev"],"fallback":pairs["holdout"],
        "clear_control":pairs["dev"],"plane":pairs["plane"],"wind":pairs["wind"],
        **controls,
    }
    records={}
    for case,entry in entries.items():
        gallery=read(exact(entry["gallery"]))["cases"][entry["case"]]["sources"]
        for identity in gallery.values():
            for evidence in [identity["source"],identity["native"],
                             *[view["file"] for view in identity["views"].values()]]:
                exact(evidence)
        if "history_solver" in entry:
            exact(entry["history_solver"])
        private=ROOT/"fixture"/case
        staged={**entry,"gallery":copy_exact(entry["gallery"],private/"GALLERY.json")}
        if "history_solver" in entry:
            staged["history_solver"]=copy_exact(entry["history_solver"],private/"HISTORY_WORLD.npz")
        records[case]=staged
    points={
        "main":{role:{"image":item["image_ref"],"pixel":item["pixel"],
                      "face":item["triangle"],"world":item["world"],"sha256":item["source_sha256"],
                      "barycentric":item["barycentric"]}
                for role,item in book["known_model_origin"].items()},
        "second":{role:{"image":item["registration_image"],"pixel":item["pixel_xy"],
                        "face":item["native_triangle"],"world":item["world_m"],"sha256":item["asset"]["sha256"],
                        "barycentric":item["barycentric"]}
                  for role,item in read(HOLDOUT)["endpoints"].items()},
    }
    return fixed(SOURCES,{"casebook":pin(CASEBOOK),"holdout":pin(HOLDOUT),"past_pair_index":pin(PAST_PAIRS),
                          "past_control_index":pin(control_index),"past_73260_program":pin(ARCHIVAL_PROGRAM),
                          "points":points,"pairs":records,"private_operator_strength":"moderate"})


def compare(rpc,leaf,session,sources,seed,case):
    requested=leaf.name[2:]
    points=read(SOURCES)["points"].get(requested)
    if points is None:
        return plain_compare(rpc,leaf,session,sources,seed,case)
    for role,point in points.items():
        ensure(sources[role]["source"]["sha256"]==point["sha256"] and
               sources[role]["views"]["front"]["image_ref"]==point["image"],
               f"Fresh session registered the wrong frozen {role} source")
    request=ordinary.exact_point(session,sources,points["current"]["pixel"],points["historical"]["pixel"])
    result=ordinary.invoke(rpc,leaf,"DECLARED_POINT_AND_INDEPENDENT_HISTORICAL_PIXEL",request,expect_error=None)
    if result.get("material_correspondence",{}).get("status")!="matched":
        return {"request":request,"result":result,"can_assess":False}
    match=ordinary.matcher(result)
    for role,point in points.items():
        endpoint=match[role]
        ensure(endpoint["triangle"]==point["face"] and
               np.linalg.norm(np.asarray(endpoint["world"])-point["world"])*1000<.008 and
               np.allclose(endpoint["barycentric"],point["barycentric"],atol=.002,rtol=0),
               f"Both exact material endpoints must remain fixed: {role}: {endpoint}")
    ensure(result["writes"]==0 and match["signed_outward_mm"]<-.021,result)
    return {"request":request,"result":result,"can_assess":bool(
        match["selected_reference_is_match"] and result.get("transfer")=="supported")}


def trial(rpc,leaf,owner,subject,before,session,sources,case,entry,kind):
    shared_case={"main":"holdout","second":"dev","fallback":"holdout"}.get(case,case)
    outcome=plain_trial(rpc,leaf,owner,subject,before,session,sources,shared_case,entry,kind)
    return outcome


def observe(rpc,leaf,session,sources,case):
    result=plain_observe(rpc,leaf,session,sources,case)
    if case=="plane":
        comparisons=[read(path)["value"] for path in leaf.glob("ORDINARY_*") if path.suffix==".json"]
        ensure(comparisons and all(c.get("writes",0)==0 and not c.get("geometry_edit_authorized",False)
            and c.get("transfer")!="supported" for c in comparisons),"No-inner-point plane gained a correction.")
    return result


def get_product(commit,arm):
    marker=A_PRODUCT if arm=="A" else ROOT/"product_091_B/PRODUCT.json"
    ensure(len(commit)==40 and (arm!="A" or commit==A),"Act on a frozen complete candidate commit only")
    return export(marker,commit)


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--arm",choices=("A","B"),default="A")
    cli.add_argument("--commit",default=A)
    cli.add_argument("--product",type=Path)
    cli.add_argument("--case",action="append",required=True)
    cli.add_argument("--mode",choices=("readonly","revert","save","guard"),default="revert")
    args=cli.parse_args()
    lock()
    entries=read(SOURCES)["pairs"]
    ordinary.ROOT=ROOT
    ordinary.PROGRAM=ARCHIVAL_PROGRAM
    ordinary.exact_pair=compare
    ordinary.reviewed_trial=trial
    ordinary.observe=observe
    product=args.product or get_product(args.commit,args.arm)
    ensure(read(product)["product"]["commit"]==args.commit,"Requested exact product does not match")
    passed=[ordinary.exercise(args.generation,args.arm,name,entries[name],product,args.mode) for name in args.case]
    raise SystemExit(0 if all(passed) else 1)


if __name__=="__main__":
    main()
