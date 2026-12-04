"""Reproduce the one justified Wind section through the frozen 074 App."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
from unittest.mock import patch

from audit075 import source_images
from harness075 import ROOT, TOOL, model_submissions, need, ordinary, pin, put, read


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_bilateral_change_evidence_053"))
import run053 as scene


PRODUCT = ROOT.parent.with_name("M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074")/"product_geometry_005/PRODUCT.json"
COMMIT = "202f0a7c39dd7fc50cc292ff18ba52d137de52ee"
SESSION = "wind-reference-075-baseline"


def original_directory(leaf, _owner, _registration, content):
    directory=leaf/"open_current_originals"
    directory.mkdir()
    content["local_refine"]["review_originals_root"] = str(directory)
    return content


def preflight(leaf,ask,tools):
    schema=tools[TOOL]["inputSchema"]["properties"]
    ref=schema["reference_ref"]["const"]
    args={"op":"review","session_id":SESSION,"preview_ref":"current",
          "profile_detail":"opposite_eye","reference_ref":ref}
    raw,body=ask("ACTUAL_WIND_BILATERAL",TOOL,args)
    current=body["opposite_eye_comparison"]
    section=current["section"]
    coverage=current["patch"]
    need(not raw["isError"] and body["read_only"] and body["writes"]==0
         and section["status"]=="measured" and section["width_mm"]==7.
         and coverage["valid"]<coverage["total"],"Old bilateral facts or current unknown coverage changed")
    raw,repeat=ask("SAME_WIND_BILATERAL",TOOL,args)
    repeated=repeat["opposite_eye_comparison"]
    need(not raw["isError"] and repeated["section"]==section and repeated["patch"]==coverage,
         "Real same-stage Wind reply changed")
    raw,foreign=ask("FOREIGN_WIND_REFERENCE",TOOL,{**args,"reference_ref":ref+"-mismatch"})
    need(raw["isError"] and foreign["status"]=="unknown","Wrong comparison reference produced a result")
    raw, profile=ask("ACTUAL_WIND_VERTICAL",TOOL,{"op":"review","session_id":SESSION,
                     "preview_ref":"current","profile_detail":"summary"})
    native=profile["local_profile"]
    section_rows=native["sections"]
    vertical=section_rows["vertical_radius_div_2"]
    need(not raw["isError"] and native["writes"]==0 and vertical["status"]=="unknown"
         and vertical["reason"]=="first_layer_or_continuity_unverified"
         and vertical["full_width_mm"]==7.,"Live Wind vertical uncertainty was lost")
    raw,pictures=ask("ACTUAL_WIND_CURRENT_ORIGINALS",TOOL,{"op":"view_preview","session_id":SESSION,
                     "preview_ref":"current","view_set":"complete","deliver_originals":"current"})
    images=list(source_images(leaf,pictures,raw))
    public=[row for row in images if row["file"]]
    need(not raw["isError"] and len(images)==6 and {row["role"] for row in public}==
         {"target_angle_preview","portrait_preview"},"Ordinary current Wind originals are incomplete")
    return {"actual_section":section,"actual_patch":coverage,"native_binding":current["binding"],
            "actual_vertical":vertical,"repeated_same_read":True,"current_originals":public}


def evaluate(leaf):
    need(not leaf.exists(),"Read-only evidence cannot be overwritten")
    manifest=read(PRODUCT)
    source, declared=Path(manifest["path"]),manifest["product"]
    need(declared["commit"]==COMMIT,"Frozen 074 product identity changed")
    result={"status":"pending","candidate":pin(PRODUCT),"calls":[],"formal_request":False}
    begun=perf_counter_ns()
    try:
        with patch.multiple(scene,ROOT=ROOT.parent,SESSION=SESSION), \
             patch.multiple(scene.product,ROOT=ROOT.parent,SOURCE=source,SESSION=SESSION), \
             patch.multiple(scene.ordinary,ROOT=ROOT.parent,SESSION=SESSION), \
             patch.object(scene.ordinary.PREV.STD,"ROOT",ROOT.parent):
            scene.product.connect_helpers()
            need(scene.product.repair.verify_product(COMMIT)==declared,"The fixed product bytes differ")
            with scene.owned(leaf,"base","base",declared,admitted_dossier=scene.DOSSIER,inlet=original_directory) as info:
                before=scene.native(info,"before")
                with ordinary(leaf,source,declared,info["ordinary_config"],{"review","view_preview"},result) as (ask,_,_,tools,_):
                    schema=tools[TOOL]["inputSchema"]["properties"]
                    need(set(schema["op"]["enum"])=={"review","view_preview","measure"},
                         "Wind reference scope gained edit authority")
                    result.update(preflight(leaf,ask,tools))
                after=scene.native(info,"after")
                scene.ordinary.assert_same(before,after)
                need(before["scope"] is None and after["scope"] is None,
                     "Read-only App unexpectedly created edit authority")
                result.update(native_before=before,native_after=after)
        for item in result["current_originals"]:
            need(pin(item["file"])["sha256"]==item["sha256"],"Current original path did not survive ordinary process closure")
        result["status"]="legacy_normal_app_verified"
    except Exception:
        result["failure"]=traceback.format_exc()
    finally:
        result.update(actual_turns=model_submissions(leaf,None),wall_ns=perf_counter_ns()-begun)
        leaf.mkdir(parents=True,exist_ok=True)
        put(leaf/"RESULT.json",result)
    print(result["status"],result.get("failure",""),flush=True)
    return "failure" not in result


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    opts=cli.parse_args()
    raise SystemExit(0 if evaluate(ROOT/opts.generation) else 1)
