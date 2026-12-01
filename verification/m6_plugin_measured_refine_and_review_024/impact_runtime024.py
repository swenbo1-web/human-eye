"""Exercise the targeted 024 portrait inspection through the ordinary stdio service."""

from __future__ import annotations

import argparse
from base64 import b64decode
from secrets import token_hex
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024").resolve()
SESSION = "local-refine-024-impact"
sys.path.insert(0, str(HERE.parent/"m6_plugin_dent_measure_and_view_023"))
import run023 as common


def captured(leaf, tag, wire):
    import json
    body = json.loads(wire["content"][0]["text"])
    paths = {}
    for row in body.get("images", []):
        raw = b64decode(wire["content"][row["content_index"]]["data"], validate=True)
        path = leaf/f'{tag}_{row["role"]}.png'
        with path.open("xb") as out:
            out.write(raw)
        actual = common.pin(path)
        common.need(actual["sha256"] == row["sha256"] and actual["bytes"] == row["bytes"],
                    "Typed client image differs from product metadata")
        paths[row["role"]] = actual
    common.put(leaf/f"{tag}.json", {"business":body,"is_error":wire["isError"],"received_images":paths})
    common.need(not wire["isError"],f"{tag}: {body}")
    return body, paths


def same_original_crop(paths, portrait, impact, name):
    crop = impact["window"]["crop_xyxy"]
    with Image.open(paths[f"impact_{name}"]["path"]) as png, Image.open(portrait[f"portrait_{name}"]["path"]) as master:
        a = np.asarray(png.convert("RGB"))
        b = np.asarray(master.crop(tuple(crop)).convert("RGB"))
    common.need(np.array_equal(a,b), f"{name} target crop changed the actual native portrait pixels")
    return a


def exercise(row, root, label, gui, source, support):
    owner = None
    began = perf_counter_ns()
    result = {"status":"fail","model_calls":0,"case":label}
    try:
        owner = gui.Owned(root/"native",row["asset"],support,
                          {"cycle_id":ROOT.name,"status":"available","token":token_hex(16)})
        reg=common.read(common.repair.checked(row["registration"]))
        common.repair.prepare_owner(owner,root,reg["object_name"])
        config=common.make_config(root,owner,row,source,support)
        with common.repair.r1.client(root/"ordinary",config,source["identity"]) as rpc:
            common.put(root/"TOOLS.json", rpc.rpc("tools/list",{}))
            calls_times = {}
            def call(tag,view):
                start = perf_counter_ns()
                response = rpc.rpc("tools/call",{"name": common.TOOL,
                    "arguments":{"op":"view_preview","preview_ref":"current","session_id":SESSION,"view_set":view}})
                calls_times[tag] = perf_counter_ns()-start
                return captured(root,tag,response)
            before,_ = call("INITIAL_LOCAL","detail")
            review, first = call("TARGETED","impact")
            repeated, again = call("REPEAT_TARGETED","impact")
            full, portrait = call("FULL_FACE","portrait")
            common.need(review["status"]=="impact_view" and review["scope_ref"]==before["scope_ref"]
                and repeated["scope_ref"]==before["scope_ref"]==full["scope_ref"]
                and review["evaluated_geometry_sha256"]==before["evaluated_geometry_sha256"]==
                repeated["evaluated_geometry_sha256"]==full["evaluated_geometry_sha256"],
                "Same-session ordinary results do not bind exactly one preview")
            facts = review["impact"]
            if label in {"regression","heldout"}:
                common.need(facts["status"]=="review_visible_region" and facts["window"]["outside_both_local_frames"]
                    and all(count==0 for count in facts["protected_moved_vertices"].values()),
                    "Far patch did not qualify for localized visual reinspection")
                expect=json_count(row["independent"],label)
                common.need(facts["exact_moved_vertices"]==facts["outside_registered_zone_vertices"]==expect,
                    "Changed vertices do not agree with independent frozen geometry")
            if label=="zero":
                common.need(facts["status"]=="zero_source_displacement" and facts["portrait_rgb_exact"]
                    and not first,"Zero control should establish no motion without showing a misleading patch")
            target_measurement = None
            if label == "no_reference":
                response = rpc.rpc("tools/call", {"name":common.TOOL, "arguments":{
                    "op":"measure","session_id":SESSION,"scope_ref":review["scope_ref"],"preview_ref":"current"}})
                target_measurement, _ = captured(root,"MEASURE_VIEWED_WITHOUT_REFERENCE",response)
                common.need(target_measurement["status"] == "target_depth_unknown"
                            and target_measurement.get("target_depth_mm") is None
                            and target_measurement["evaluated_geometry_sha256"] == review["evaluated_geometry_sha256"],
                            "Unknown authority case must preserve the viewed geometry and abstain from target depth")
            visual_delta=None
            if first:
                a,b=(same_original_crop(first,portrait,facts,state) for state in ("before","preview"))
                diff=np.abs(a.astype(np.int16)-b.astype(np.int16)).max(axis=-1)
                visual_delta={"changed": int(np.count_nonzero(diff)), "peak":int(diff.max()),
                              "at_least_ten":int(np.count_nonzero(diff>=10))}
                common.need(all(again[k]["sha256"]==v["sha256"] for k,v in first.items())
                    and repeated["impact_work"]["reused_geometry_and_crops"], "Exact warm same-draft pixels not reused")
            common.need(not list((root/"delivery").glob("*.blend")), "Read-only visual inspection saved an editable draft")
        result.update(status="pass",effect=facts,window_visual_delta=visual_delta,archived_receipts=first,
                      complete_portrait=portrait,tool_wall_ns=calls_times, target_measurement=target_measurement,
                      actual_gui_pid=owner.pid,elapsed_ns=perf_counter_ns()-began)
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            try:
                result["closure"]=common.repair.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failed",cleanup_error=traceback.format_exc())
        common.put(root/"RESULT.json",result)
    return result


def json_count(ref, case):
    data=common.read(common.repair.checked(ref))
    return data["moved_source_vertices"] if case=="regression" else len(data["physically_changed_vertices"])


def main(name, product, plan):
    common.ROOT=ROOT
    common.SOURCE=product
    common.SESSION=SESSION
    common.connect_helpers()
    root=ROOT/name
    root.mkdir(exist_ok=False,parents=True)
    inputs=common.read(plan)
    identity=common.BASE.get_identity()
    gui=common.BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:key for key,row in inputs.items()}
    support=gui.prepare()
    rows=[]
    for label,row in inputs.items():
        leaf=root/label
        leaf.mkdir()
        rows.append(exercise(row,leaf,label,gui,{"identity":identity},support))
    common.put(root/"RESULT.json",{"source":identity,"plan":common.pin(plan),"results":rows,
                   "qualified":all(x["status"]=="pass" for x in rows),"model_calls":0})
    print([(r["case"],r["status"]) for r in rows],flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--plan",type=Path,default=ROOT/"impact_fixtures_001/VISUAL_INPUTS.json")
    cli.add_argument("--source",type=Path,default=HERE.parents[1])
    args=cli.parse_args()
    main(args.generation,args.source,args.plan)
