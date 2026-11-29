"""Read-only audit of the actual App, stdio, native geometry and eye crops for 018."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from verify import audit_pair, first_depth, orientation, pin, project, read, rgb

SERVER="eye_observation"
EYE="observe_eye_region"
ATOMS=("appearance","lighting","surface","normals")
IMAGE_ATOMS={"appearance":("current_current","reference_reference"),
             "lighting":("current_reference","reference_current")}
OCCLUDED={"foreground_surface_blocks_or_replaces_registered_subject_view",
          "front_surface_identity_tied","visible_separate_layer_before_or_instead_of_main_surface"}


def qualified(path):
    actual=Path(path["path"]).resolve(strict=True)
    digest=pin(actual)
    assert all(digest[key]==path[key] for key in ("sha256","bytes"))
    return actual


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def replies(leaf):
    folder=leaf/"app_protocol"
    raw=(folder/"RX.jsonl").read_bytes()
    wanted={}
    for row in rows(folder/"RX_TIMES.jsonl"):
        frame=json.loads(raw[row["offset"]:row["offset"]+row["bytes"]])
        if "id" in frame:
            wanted[frame["id"]]=(frame,row)
    return wanted


def catalog_check(a,b):
    assert set(a)==set(b)=={"human_eye",SERVER}
    assert a["human_eye"]==b["human_eye"]
    assert set(a["human_eye"])=={"human_eye_surface_nearest","human_eye_connection_status"}
    aeye,beye=(c[SERVER][EYE] for c in (a,b))
    assert beye["description"].startswith(aeye["description"])
    control=beye["inputSchema"]["properties"].copy()
    intent=control.pop("intent")
    assert set(intent["enum"])=={"skin_surface","final_appearance"}
    assert control==aeye["inputSchema"]["properties"]
    assert not aeye["inputSchema"]["additionalProperties"] and not beye["inputSchema"]["additionalProperties"]


def leaf_base(path):
    leaf=path.parent
    result=read(path)
    assert result["status"]=="pass"
    assert not result["turns"] and result["observed_turn_submissions"]==0
    view=read(qualified(result["opened"]["catalog"]))
    asset=qualified(result["owned_input"])
    source=qualified(result["source"])
    assert pin(asset)["sha256"]==pin(source)["sha256"]
    app_close=result["app_close"]
    close=result["gui_close"]
    assert app_close["exit_code"]==0 and app_close["readers_joined"] and not app_close["forced"] and not app_close["pids"]
    assert close["process_reaped"] and close["exit_code"]==0 and not close["released_port"]["any_listener"]
    assert all(close[field] for field in ("source_unchanged","owned_copy_unchanged","original_addon_unchanged"))
    budget=read(qualified(result["budget"]))
    assert budget["budget_rejects"]==0
    tx=rows(leaf/"app_protocol/TX.jsonl")
    assert not any(q.get("method")=="turn/start" for q in tx)
    calls=[q for q in tx if q.get("method")=="mcpServer/tool/call"]
    assert len(calls)==len(result["calls"])==budget["admitted"]==budget["forwarded"]==budget["returned"]
    return result,view,asset,budget,calls


def matched_app_transport(path):
    leaf=path.parent
    result,catalog,asset,budget,calls=leaf_base(path)
    incoming=replies(leaf)
    routed=[]
    bindings={}
    for request, clock_pin, booking in zip(calls,result["calls"],budget["requests"],strict=True):
        action=read(qualified(clock_pin))
        assert all(action[key]==request["params"][key] for key in ("server","tool","arguments"))
        app,wire_clock=incoming[request["id"]]
        assert app["result"]==action["reply"] and not action["reply"].get("isError")
        assert action["begin_ns"]<=booking["wire_sent_ns"]<=booking["wire_returned_ns"]<=action["end_ns"]
        assert action["begin_ns"]<=wire_clock["at_ns"]<=action["end_ns"]
        namespace=booking["namespace"]
        runner=leaf/f"{namespace}_wire"/str(booking["wrapper_pid"])
        tx=(runner/"IN.jsonl").read_bytes()
        rx=(runner/"OUT.jsonl").read_bytes()
        admitted,=[r for r in rows(runner/"ROUTE.jsonl") if r["request"]==booking["sequence"] and r["routing"]=="admitted"]
        payload=tx[admitted["offset"]:admitted["offset"]+admitted["bytes"]]
        assert sha256(payload).hexdigest()==booking["sha256"]
        call=json.loads(payload)
        assert call["params"]["name"]==action["tool"] and call["params"]["arguments"]==action["arguments"]
        assert call["params"]["_meta"]["threadId"]==request["params"]["threadId"]
        returned,=[chunk for chunk in rx.splitlines(keepends=True) if json.loads(chunk).get("id")==call["id"]]
        response=json.loads(returned)["result"]
        assert all(response[k]==action["reply"][k] for k in action["reply"])
        physical={"tool":action["tool"],"args":action["arguments"],"clock":booking,
                  "client_ns":action["end_ns"]-action["begin_ns"],"app_wire_bytes":wire_clock["bytes"],
                  "relay_tx_bytes":len(payload),"relay_rx_bytes":len(returned),"receipt":clock_pin,
                  "app_reply":action["reply"]}
        if namespace==SERVER:
            assert action["tool"]==EYE
            if runner not in bindings:
                launch=read(runner/"SPAWN.json")
                argv=launch["argv"]
                assert Path(argv[argv.index("--config")-1]).resolve()==HERE/"service.py"
                config=read(Path(argv[-1]))
                assert Path(config["input_blend"]).resolve()==asset
                possible=[p for p in Path(config["root"]).glob("*/WIRE.jsonl")
                          if (p.parent/"MCP_IN.bin").read_bytes()==tx]
                account,=possible
                assert (account.parent/"MCP_OUT.bin").read_bytes()==rx
                assert read(account.parent/"INSTANCE.json")["native_pid"]==config["blender_pid"]
                assert config["blender_pid"]==result["gui_close"]["pid"]
                bindings[runner]=(config,account.parent,{r["id"]:r for r in rows(account) if r["method"]=="tools/call"})
            config,owner,measured=bindings[runner]
            frame=measured[call["id"]]
            assert frame["input_bytes"]==len(payload) and frame["output_bytes"]==len(returned)
            assert booking["wire_sent_ns"]<=frame["received_ns"]<=frame["before_reply_ns"]<=booking["wire_returned_ns"]
            index=1+sorted(measured,key=lambda k:measured[k]["input_offset"]).index(call["id"])
            job=owner/f"{index:03d}"
            assert read(job/"MCP_REQUEST.json")==call
            physical.update({"job":job,"worker_ns":frame["before_reply_ns"]-frame["received_ns"],
                             "config":config,"reply_body":read(job/"PUBLIC_RESULT.json")})
            block,*_=response["content"]
            assert block["type"]=="text"
            assert (block["text"]+"\n").encode("utf8")== (job/"PUBLIC_RESULT.json").read_bytes()
        routed.append(physical)
    costs={"slot_ns":result["ended_ns"]-result["began_ns"],
           "app_job_cpu":read(leaf/"APP_CPU.json") if (leaf/"APP_CPU.json").is_file() else None,
           "gui_cpu":read(leaf/"native/GUI_CPU.json") if (leaf/"native/GUI_CPU.json").is_file() else None,
           "app_tx_bytes":(leaf/"app_protocol/TX.jsonl").stat().st_size,
           "app_rx_bytes":(leaf/"app_protocol/RX.jsonl").stat().st_size}
    return {"path":path,"catalog":catalog,"asset":asset,"calls":routed,"cost":costs}


def audit_png(stage, atom, record, typed, visible):
    first, sealed=stage["job"], record["file"]
    role=f'{record["surface"]}_{record["lighting"]}'
    original=first/sealed
    crop=first/f"CROP_{role.upper()}.png"
    assert typed["type"]=="image" and typed["mimeType"]=="image/png"
    raw=b64decode(typed["data"],validate=True)
    assert raw==crop.read_bytes()
    full=rgb(original)
    x0,y0,x1,y1=atom["crop_xyxy"]
    rebased=full[y0:y1,x0:x1]
    with Image.open(BytesIO(raw)) as frame:
        assert frame.format=="PNG" and frame.mode=="RGB" and not frame.info
        assert np.array_equal(np.asarray(frame),rebased)
    assert atom["paired_visible_pixels"]==len(visible)
    if visible:
        calibrated=np.asarray([full[y,x] for x,y in visible],dtype=float) @ np.array([.2126,.7152,.0722]) / 255
        assert abs(atom["median_display_luma_0_to_1"]-float(np.median(calibrated)))<=1e-12
        assert np.max(np.abs(np.asarray(atom["min_max_display_luma_0_to_1"])-[min(calibrated),max(calibrated)]))<=1e-12
    else:
        assert atom["median_display_luma_0_to_1"] is None and atom["min_max_display_luma_0_to_1"] is None
    return {"geometry":record["surface"],"lighting":record["lighting"],"native":pin(original),"crop":pin(crop),
            "decoded_rgb_sha256":sha256(rebased.tobytes()).hexdigest(),
            "application_decoded_bytes":len(raw)}


def evidence(stage, references):
    job=stage["job"]
    body=stage["reply_body"]
    processing=read(job/"MEASURED_PROCESSING.json")
    blocks=stage["app_reply"]["content"]
    native=None
    crops=[]
    if processing["new_capture"]:
        native=read(job/"NATIVE.json")
        config=stage["config"]
        native_input=read(job/"COMMAND.json")
        assert all(native_input[k]==config[k] for k in ("registration","reference_blend","input_blend","blender_pid"))
        assert native["pid"]==config["blender_pid"] and native["read_case_owned"] and native["current_scene_restored"]
        tx,rx=(job/"NATIVE_TX.bin").read_bytes(),(job/"NATIVE_RX.bin").read_bytes()
        native_clock=read(job/"NATIVE_CLOCK.json")
        assert native_clock["request_bytes"]==len(tx) and native_clock["reply_bytes"]==len(rx)
        assert json.loads(rx)["status"]=="success" and json.loads(rx)["result"]["executed"]
        actual_command=json.loads(tx)
        assert actual_command["type"]=="execute_code" and all(repr(str(p)) in actual_command["params"]["code"]
                    for p in (HERE/"native.py",job/"COMMAND.json"))
        assert stage["clock"]["wire_sent_ns"]<=native_clock["begin_ns"]<=native_clock["end_ns"]<=stage["clock"]["wire_returned_ns"]
        assert native["camera"]==config["registration"]["camera"] and native["render_count"]==processing["native_render_count"]
        assert [r["pixel"] for r in native["native_witnesses"]]==config["registration"]["pixels"]
        for row in native["native_witnesses"]:
            if row["status"]=="unknown":
                assert not ({"current","reference"} & row.keys())
        frame_list=[]
        visible=[r["pixel"] for r in native["native_witnesses"] if r["status"]=="paired_visible_main_surface"]
        for section in body.get("sections",[body]):
            token=section["evidence_ref"]
            assert token not in references
            references[token]=stage,section,native
            if section["evidence"] not in IMAGE_ATOMS:
                continue
            for frame in section["facts"]["frames"]:
                role=f'{frame["surface"]}_{frame["lighting"]}'
                scanned=native["frames"][role]
                assert frame["surface"]==scanned["geometry"] and frame["lighting"]==scanned["lighting"]
                frame_list.append((frame,{"surface":scanned["geometry"],"lighting":scanned["lighting"],"file":scanned["file"]}))
        if stage["args"].get("include_images",True):
            for (frame, origin), typed in zip(frame_list,blocks[1:],strict=True):
                crops.append(audit_png(stage,frame,origin,typed,visible))
        else:
            assert len(blocks)==1
        if native["approved_reference_image_withheld_for_visibility"]:
            assert not any(x["geometry"]=="reference" for x in crops)
    else:
        assert body["status"]=="snapshot_detail" and "evidence_ref" in stage["args"]
        assert processing["native_render_count"]==0 and not (job/"NATIVE_TX.bin").exists()
        key=stage["args"]["evidence_ref"]
        earlier,section,captured=references[key]
        assert processing["reused"]==body["evidence_ref"]==key
        assert section["evidence"]==body["evidence"] and section["facts"]==body["facts"]
        if section["evidence"] in IMAGE_ATOMS:
            assert body["visible_source_samples"] is None
            if stage["args"].get("include_images",False):
                visible=[r["pixel"] for r in captured["native_witnesses"] if r["status"]=="paired_visible_main_surface"]
                for frame,typed in zip(body["facts"]["frames"],blocks[1:],strict=True):
                    role=f'{frame["surface"]}_{frame["lighting"]}'
                    saved={**frame,"file":captured["frames"][role]["file"]}
                    crops.append(audit_png(earlier,frame,saved,typed,visible))
        else:
            assert len(blocks)==1
            for proof,raw in zip(body["visible_source_samples"],captured["native_witnesses"],strict=True):
                if proof["status"]=="unknown":
                    assert proof==raw and not ({"current","reference"} & proof.keys())
                else:
                    for field,value in proof.items():
                        if field in ("current","reference"):
                            assert all(raw[field][k]==v for k,v in value.items())
                        else:
                            assert raw[field]==value
    return {"processing":pin(job/"MEASURED_PROCESSING.json"),"capture":pin(job/"NATIVE.json") if native else None,
            "native_ns":native["wall_ns"] if native else 0,"native_cpu_ns":native["cpu_ns"] if native else 0,
            "tcp_round_trip_ns":native_clock["end_ns"]-native_clock["begin_ns"] if native else 0,
            "native_renders":processing["native_render_count"],"client_ns":stage["client_ns"],
            "worker_ns":stage["worker_ns"],"text_bytes":len(blocks[0]["text"].encode("utf8")),
            "application_png_bytes":sum(len(b64decode(row["data"],validate=True)) for row in blocks[1:]),
            "client_output_envelope_bytes":stage["app_wire_bytes"],"raw_relay_tx_bytes":stage["relay_tx_bytes"],
            "raw_relay_rx_bytes":stage["relay_rx_bytes"],"crops":crops}


def verify_hidden(group):
    native=read(group/"NATIVE.json")
    unknown=[r for r in native["native_witnesses"] if r["status"]=="unknown"]
    facts=[]
    for asset in native["native_archives"]:
        with np.load(group/asset["file"],allow_pickle=False) as packet:
            arr={k:packet[k] for k in packet.files}
        for row in unknown:
            if row["reason"] not in OCCLUDED:
                continue
            side="current" if row["current_status"]=="unknown" else "reference"
            if side!=asset["role"]:
                continue
            origin,direction=project(native["camera"],row["pixel"])
            near=[]
            for i in range(asset["mesh_count"]):
                hit=first_depth(arr,f"{i:02d}_",origin,direction)
                if len(hit) and np.isfinite(hit).any():
                    near.append((float(hit.min()),i))
            near.sort()
            assert near, (row,"recorded_occlusion_lacks_visible_mesh_hit")
            note="nearest_scene_surface_observed"
            if row["reason"]=="foreground_surface_blocks_or_replaces_registered_subject_view":
                assert near[0][1]!=asset["subject_archive_index"],row
                note="independent_first_hit_belongs_to_a_foreground_mesh"
            elif row["reason"]=="front_surface_identity_tied":
                assert len(near)>1 and near[1][0]-near[0][0]<=1.0e-5,row
                note="independent_first_hit_tie"
            facts.append({"pixel":row["pixel"],"blocked_side":side,"reason":row["reason"],"independent":note})
    return {"registered_unknown":len(unknown),"registered_occlusion":len(facts),
            "true_foreground_first_hit_count":sum(r["independent"]=="independent_first_hit_belongs_to_a_foreground_mesh" for r in facts),
            "approved_images_withheld":native["approved_reference_image_withheld_for_visibility"],"proof":facts}


def union_domain(faces,count,anchor_vertex):
    # Use an independent union-find over real triangle corner vertex IDs.
    owner=list(range(count))
    def root(i):
        while i!=owner[i]:
            owner[i]=owner[owner[i]]
            i=owner[i]
        return i
    for i,j,k in faces.tolist():
        x,y,z=(root(v) for v in (i,j,k))
        highest=max(x,y,z)
        owner[x]=owner[y]=owner[z]=highest
    label=root(anchor_vertex)
    return np.asarray([root(i)==label for i in range(count)])


def verify_anchor(group,registration):
    native=read(group/"NATIVE.json")
    expected=registration.get("principal_anchor")
    proof=native.get("principal_anchor_check")
    if not expected:
        assert proof is None and not native.get("stable_same_first_hit_secondary_pixels")
        return None
    assert proof and proof["status"]=="confirmed_public_approved_anchor"
    assert proof["pixel"]==expected["pixel"]
    unsafe_layer=any(row.get("reason") in OCCLUDED for row in native["native_witnesses"])
    assert native["approved_reference_image_withheld_for_visibility"]==unsafe_layer
    assert all(proof["reference"][k]==expected["reference"][k] for k in
               ("source_triangle","source_polygon","source_vertices","source_corner_loops"))
    assert np.linalg.norm(np.asarray(proof["reference"]["point_world"])-expected["reference"]["point_world"])<=8e-6
    recorded=native["stable_same_first_hit_secondary_pixels"]
    assert recorded==[r["pixel"] for r in native["native_witnesses"] if r.get("reason")==
                      "same_visible_secondary_layer_main_surface_unobserved"]
    all_domains=[]
    keys=[]
    adjacencies=[]
    cases=[]
    for side in native["native_archives"]:
        with np.load(group/side["file"],allow_pickle=False) as zipped:
            arrays={key:zipped[key] for key in zipped.files}
        role=side["role"]
        subject=side["subject_archive_index"]
        prefix=f"{subject:02d}_"
        uv=arrays[prefix+"triangles"]
        vertices=arrays[prefix+"world"]
        first=proof[role]
        local=union_domain(uv,len(vertices),first["source_vertices"][0])
        assert int(np.count_nonzero(local))==proof["component_source_vertex_count"]
        assert orientation(first,arrays,prefix)<=4e-6
        all_domains.append(local)
        adjacencies.append([arrays[prefix+k] for k in ("native_loop_vertices","native_polygon_loop_totals")])
        for row in native["native_witnesses"]:
            if row["status"]=="paired_visible_main_surface":
                assert bool(np.all(local[row[role]["source_vertices"]]))
        secondary=[]
        for pixel in [expected["pixel"],*recorded]:
            origin,direction=project(native["camera"],pixel)
            closest=[]
            for j in range(side["mesh_count"]):
                hit=first_depth(arrays,f"{j:02d}_",origin,direction)
                if len(hit) and np.isfinite(hit).any():
                    closest.append((float(hit.min()),j,int(hit.argmin())))
            closest.sort()
            distance,owner,tri=closest[0]
            assert owner==subject and (len(closest)==1 or closest[1][0]-distance>2e-6)
            if pixel==expected["pixel"]:
                assert tri==first["source_triangle"] and abs(distance-first["depth_world"])<=1e-5
            else:
                assert not np.any(local[uv[tri]])
                secondary.append([int(arrays[prefix+"polygons"][tri]),uv[tri].tolist(),
                                  arrays[prefix+"loops"][tri].tolist(),vertices[uv[tri]].tolist()])
        keys.append(secondary)
        cases.append({"role":role,"paired_source_vertex_component_size":int(np.count_nonzero(local)),
                      "recomputed_first_hits":1+len(secondary)})
    assert np.array_equal(*all_domains) and keys[0]==keys[1]
    assert all(np.array_equal(x,y) for x,y in zip(*adjacencies,strict=True))
    return {"public_anchor_used":True,"world_first_hit_reconstructed":True,
            "secondary_same_first_hits":len(recorded),"main_surface_at_secondary_stays_unknown":True,
            "approved_comparison_images_withheld_due_to_unmatched_or_foreground_support":unsafe_layer,
            "independent_archives":cases}


def audit_case(a_result: Path,b_result: Path,registration=None):
    start=perf_counter_ns()
    a,b=(matched_app_transport(slot) for slot in (a_result,b_result))
    catalog_check(a["catalog"],b["catalog"])
    assert pin(a["asset"])["sha256"]==pin(b["asset"])["sha256"]
    a_eye=[row for row in a["calls"] if row["tool"]==EYE]
    b_eye=[row for row in b["calls"] if row["tool"]==EYE]
    a_atoms={row["args"]["evidence"]:row for row in a_eye if "evidence" in row["args"]}
    b_group,=[row for row in b_eye if "intent" in row["args"]]
    assert set(a_atoms)==set(ATOMS)
    assert all(row["config"]["variant"]=="A" for row in a_eye) and all(row["config"]["variant"]=="B" for row in b_eye)
    a_config=a_eye[0]["config"]
    b_config=b_group["config"]
    assert a_config["registration"]==b_config["registration"]
    assert pin(Path(a_config["reference_blend"]))==pin(Path(b_config["reference_blend"]))
    if registration:
        assert all(a_config["registration"][key]==registration[key] for key in
                   ("camera","pixels","subject_name","reference_subject_name"))
    assert b_group["reply_body"]["status"]=="organized_observation"
    sections={r["evidence"]:r for r in b_group["reply_body"]["sections"]}
    assert set(sections)==set(a_atoms)
    for key,b_section in sections.items():
        assert b_section["facts"]==a_atoms[key]["reply_body"]["facts"],key
    ar,br={},{}
    a_stats=[evidence(row,ar) for row in a_eye]
    b_stats=[evidence(row,br) for row in b_eye]
    seen_frames={f'{r["geometry"]}_{r["lighting"]}':r for s in a_stats if s["capture"] for r in s["crops"]}
    group_stats=b_stats[b_eye.index(b_group)]
    assert len(group_stats["crops"])==len(seen_frames)
    for crop in group_stats["crops"]:
        key=f'{crop["geometry"]}_{crop["lighting"]}'
        assert crop["crop"]["sha256"]==seen_frames[key]["crop"]["sha256"]
    raw=audit_pair(b_group["job"],{atom:row["job"] for atom,row in a_atoms.items()})
    hidden=verify_hidden(b_group["job"])
    anchor=verify_anchor(b_group["job"],b_config["registration"])
    if hidden["registered_occlusion"]:
        assert hidden["approved_images_withheld"]
    assert sum(leaf["native_renders"] for leaf in a_stats)==sum(leaf["native_renders"] for leaf in b_stats)
    return {"status":"pass","A":pin(a_result),"B":pin(b_result),"asset":pin(a["asset"]),
            "declared_equal_atoms":list(ATOMS),"real_native_equivalence":raw,"occlusion_privacy":hidden,
            "principal_anchor":anchor,
            "neutral_facts":{name:section["facts"] for name,section in sections.items()},
            "actual_app_evidence":{"A":a_stats,"B":b_stats},"process_cost":{"A":a["cost"],"B":b["cost"]},
            "audit_wall_ns":perf_counter_ns()-start,"model_submissions":0}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--index",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    options=cli.parse_args()
    src=read(options.index)
    if "cases" in src:
        cases=src["cases"]
    else:
        arms=defaultdict(dict)
        for row in src["slots"]:
            arms[row["case"]][row["arm"]]=row["receipt"]
        cases=[{"id":key,**refs} for key,refs in arms.items()]
    verified=[]
    for case in cases:
        try:
            row=audit_case(qualified(case["A"]),qualified(case["B"]),case.get("registration"))
        except Exception:
            row={"status":"fail","audit_error":traceback.format_exc(),"A":case.get("A"),"B":case.get("B")}
        verified.append({"id":case["id"],**row})
    qualified_ids=[row["id"] for row in verified if row["status"]=="pass"]
    with options.out.open("x",encoding="utf8",newline="\n") as stream:
        json.dump({"status":"pass" if len(qualified_ids)==len(cases) else "partial",
                   "input":pin(options.index),"cases":verified,"qualifying_pairs":qualified_ids,
                   "model_submissions":0},stream,ensure_ascii=False,allow_nan=False)
        stream.write("\n")
    print(f"{len(qualified_ids)}/{len(cases)} observer evidence pairs.")


if __name__=="__main__":
    main()
