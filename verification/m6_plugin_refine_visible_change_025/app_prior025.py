"""Independently bind the 025 App engineering fits to raw service and render bytes."""
from __future__ import annotations

import argparse
from base64 import b64decode
import json
from pathlib import Path
from time import perf_counter_ns

from prior025 import RAW, check, checked, image_record, locate_render, pin, put, read, read_frames

NORMAL_ROLES = ("front_before", "front_preview", "target_angle_before", "target_angle_preview")
EXPECTED = {
    "g01": ("same_in_registered_studio_views", ("portrait_shared", "front_shared", "target_angle_shared")),
    "g02": ("outside_local_frames_witnessed", ("impact_before", "impact_preview", "front_shared", "target_angle_shared")),
    "g03": ("source_motion_witnessed_in_local_frames", NORMAL_ROLES),
}


def frames(path):
    return [json.loads(raw) for raw in path.read_bytes().splitlines()]


def endpoint(leaf, qualified, row):
    names = ("saved_state", "base_geometry_sha256", "evaluated_geometry_sha256", "camera_registration_sha256",
             "render_appearance_sha256", "base_render_state_sha256", "preview_render_state_sha256", "side_guide")
    audit = read(leaf/"RESULT.json")
    catalog = read(leaf/"VISIBLE_CATALOG.json")
    check(audit["status"] == "pass" and audit["observed_turn_submissions"] == 0, "Expected clean zero-model App probe")
    check(audit["app_close"]["exit_code"] == audit["gui_close"]["exit_code"] == 0
          and audit["app_close"]["readers_joined"] and not audit["app_close"]["pids"]
          and audit["gui_close"]["owned_copy_unchanged"] and audit["gui_close"]["source_unchanged"]
          and not audit["gui_close"]["released_port"]["any_listener"], "Unresolved scene or cleanup state")
    requests = [f for f in frames(leaf/"app_protocol/TX.jsonl") if f.get("method")=="mcpServer/tool/call"]
    replies = {f["id"]:(clock, f["result"]) for clock, f in read_frames(leaf) if "id" in f and "result" in f}
    ledger = read(leaf/"BUDGET.json")["requests"]
    check(len(requests)==len(ledger)==3, "Unexpected forwarded archive action count")
    normal = locate_render(leaf)
    group = []
    bodies = []
    for index, (ask, log) in enumerate(zip(requests,ledger,strict=True),1):
        record=read(leaf/f"CLIENT_ACTION_{index:02d}.json")
        meta, actual=replies[ask["id"]]
        check(ask["params"]["arguments"]==record["arguments"] and actual==record["reply"] and not actual["isError"],
              "Actual App reply or arguments differ")
        root=leaf/"service_wire"/str(log["wrapper_pid"])
        wire, = [w["result"] for w in frames(root/"OUT.jsonl") if str(w.get("id"))==log["request_id"]]
        check(wire==actual, "Owned service returned different data from actual App client")
        envelope=json.loads(actual["content"][0]["text"])
        check(len(actual["content"])==len(envelope["images"])+1, "Actual App response image count differs")
        check(envelope["preview_ref"] == ask["params"]["arguments"]["preview_ref"], "Reply changed active draft")
        decoded=[]
        for position, img in enumerate(envelope["images"],1):
            packet=actual["content"][position]
            check(img["content_index"]==position and packet["type"]=="image" and packet["mimeType"]=="image/png",
                  "Actual App PNG order or encoding changed")
            raw=b64decode(packet["data"], validate=True)
            if img["state"]=="shared":
                check(img["states"]==["before","preview"], "Shared photo lacks explicit two-state source")
                states={}
                for state, binding in img["state_bindings"].items():
                    source={**img,"state":state,"sha256":img["sha256"],"bytes":img["bytes"],
                            "evaluated_geometry_sha256":binding["evaluated_geometry_sha256"],
                            "native_full_render":binding["native_full_render"]}
                    states[state]=image_record(raw, source,envelope,normal)
                check(set(states)=={"before","preview"}, "Shared photo target missing a native render")
                decoded.append({"physical":states["preview"],"both":states,"bindings":img["state_bindings"]})
            else:
                decoded.append({"physical":image_record(raw,img,envelope,normal)})
        bodies.append(envelope)
        cost=envelope["work"]
        group.append({
            "reply":pin(leaf/f"CLIENT_ACTION_{index:02d}.json"),"raw_frame":meta,
            "effective_view_set":envelope["view_set"],"roles":[p["physical"]["role"] for p in decoded],
            "png_bytes":sum(p["physical"]["bytes"] for p in decoded),"pictures":decoded,
            "wire_ms":(log["wire_returned_ns"]-log["wire_sent_ns"])/1_000_000,
            "elapsed_app_ms":(record["end_ns"]-record["begin_ns"])/1_000_000,
            "rendered_now":[cost["baseline_renders_this_request"],cost["preview_renders_this_request"]],
            "reused":cost["image_reuses"],"work_ms":cost["wall_ns"]/1_000_000,
            "impact":envelope.get("impact"),"visible_change":envelope.get("visible_change"),
            "scope_ref":envelope["scope_ref"],
        })
    check(group[0]["scope_ref"]==group[1]["scope_ref"]==group[2]["scope_ref"], "Review request changed scope")
    check(all({k:b[k] for k in names}=={k:bodies[0][k] for k in names} for b in bodies),
          "Review request changed saved state, render context or camera")
    check(group[1]["roles"]==[*NORMAL_ROLES,"portrait_before","portrait_preview"], "Explicit complete view was reduced")
    complete={p["physical"]["role"]:p["physical"] for p in group[1]["pictures"]}
    for px in group[0]["pictures"]:
        if both := px.get("both"):
            for state, src in both.items():
                stem=src["role"].removesuffix("_shared")
                direct=complete[f"{stem}_{state}"]
                check(px["bindings"][state]["sha256"]==direct["png_sha256"] and
                      [src[k] for k in ("camera","rgb_sha256","png_color_chunks","native_full")] ==
                      [direct[k] for k in ("camera","rgb_sha256","png_color_chunks","native_full")],
                      "Both-state share does not correspond to explicit exact source reload")
    if group[0]["roles"][:2]==["impact_before","impact_preview"]:
        same = lambda images: [p["physical"]["png_sha256"] for p in images[:2]]
        check(same(group[0]["pictures"]) == same(group[2]["pictures"]), "Reopening impact selected another crop")
    product=qualified["product"]
    if isinstance(product,dict) and {"path","sha256"} <= product.keys():
        product=pin(checked(product))
    return {"slot":leaf.name,"product":product,"source":{k:bodies[0][k] for k in names},
            "receipt":pin(leaf/"RESULT.json"),"catalog":catalog,"calls":group,
            "whole_elapsed_ms":(audit["ended_ns"]-audit["began_ns"])/1_000_000}


def audit(data, output):
    started = perf_counter_ns()
    raw = read(data/"RESULT.json")
    by_id={r["id"]:r for r in raw["rows"]}
    result={}
    for code, (classification, expected_roles) in EXPECTED.items():
        try:
            a,b=(endpoint(data/(code+side),read(data/(code+side)/"QUALIFICATION.json"),by_id[code+side])
                 for side in ("a","b"))
            check(a["source"]==b["source"] and a["catalog"]==b["catalog"], f"A/B changed file or view identity for {code}")
            first,last = a["calls"][0],b["calls"][0]
            check(first["roles"]==list(NORMAL_ROLES) and last["roles"]==list(expected_roles), "Unexpected initial role ordering")
            check(last["visible_change"]["classification"]==classification, "Incorrect candidate visible geometry cause")
            check(first["rendered_now"]==[2,2] and last["rendered_now"]==[3,3], "Unexpected capture or render count")
            check(a["calls"][1]["rendered_now"]==[1,1] and b["calls"][1]["rendered_now"]==[0,0],
                  "Actual explicit complete render path changed")
            for av,bv in zip(a["calls"][1:],b["calls"][1:],strict=True):
                apt = lambda call: [
                    [p["physical"][k] for k in ("role","dimensions","camera","png_sha256","rgb_sha256","png_color_chunks")]
                    for p in call["pictures"]]
                check(apt(av)==apt(bv),"Explicit image output changed across arms")
            if code=="g02":
                independent=read(RAW/"prior025/HELDOUT_NATIVE.json")
                win=last["impact"]["window"]
                check(win["outside_both_local_frames"] and win["crop_xyxy"]==independent["top_left_impact_crop_xyxy"]
                      and win["visible_source_triangles"]==len(independent["first_hit_both_source_triangles"]),
                      "Initial ROI does not match independent heldout evidence")
            if code=="g01":
                check(last["impact"]["status"]=="zero_source_displacement" and last["impact"]["portrait_rgb_exact"]
                      and bool(last["visible_change"]["scope_limits"]),
                      "Global same claim lacks matching whole view and scope limits")
            result[code]={"A":a,"B":b,"first_png_delta_B_minus_A":last["png_bytes"]-first["png_bytes"],
                          "first_client_ms_delta_B_minus_A":last["elapsed_app_ms"]-first["elapsed_app_ms"]}
        except (OSError,ValueError,KeyError,AssertionError) as exc:
            raise ValueError(f"{code} qualification: {exc}") from exc
    put(output,{"status":"pass","source":pin(data/"RESULT.json"),"rows":result,
                "scope":"zero-model ordinary App and independent native PNG/geometry check",
                "elapsed_ns":perf_counter_ns()-started})
    for code,row in result.items():
        a,b=row["A"]["calls"][0],row["B"]["calls"][0]
        print(code,a["png_bytes"],b["png_bytes"],a["elapsed_app_ms"],b["elapsed_app_ms"])
    print(pin(output))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    opt=p.parse_args()
    audit(opt.source,opt.output)
