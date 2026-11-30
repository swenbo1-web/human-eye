"""Verify the closed real desktop app-server, installed MCP and three original optics."""

import argparse
from base64 import b64decode
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from desktop_boundary import by_id, check, image_blocks, ndjson, need, parse, pin, public_comparison, SOURCE


BATCH="M4-ACTIVE-OBSERVATION-DESKTOP-OBSERVE-001"
PREVIOUS="M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001"
PLAN_SHA="e37aef43ab343ecf502be6591c5b3dd4b87ba71ee54c156f1b70a327f068e12b"
PREVIOUS_AUDIT_SHA="8269f43279f434160d8a785a71fca9a804e104509547cf916e70e6afa4e98377"
PREVIOUS_CHECK_SHA="99cd55d42ab99dcf88a4d724ea16e806cef41734b17109dc01784de8951200c9"
CASES=(("RAIL","RAIL_NATURAL"),("h13","h13"),("h14","h14"))


def read(path):
    return parse(Path(path).read_bytes())


def next_single(rows):
    need(len(rows)==1,"app tool reply's exact producer byte frames must identify one real connection pair")
    return rows[0]


def dump(path, value):
    raw=(json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=2)+"\n").encode()
    need(parse(raw)==value,"complete current independent receipt changed during encode")
    with path.open("xb") as f:
        f.write(raw)
    need(path.read_bytes()==raw and read(path)==value,"complete current independent receipt changed after close")
    return pin(path)


def lineage(root):
    base=root.parent/PREVIOUS
    audit=pin(base/"postflight/INDEPENDENT_IMPLEMENTATION_REVIEW.json")
    source=base/"postflight/independent_implementation_check.py"
    need(audit["sha256"]==PREVIOUS_AUDIT_SHA and pin(source)["sha256"]==PREVIOUS_CHECK_SHA,
         "independently checked prior true native geometry/frame/matrix evidence changed")
    previous=read(check(audit))
    need(previous["passed"] and previous["evidence_checker"]==pin(source),"not the known closed independent prior artifact")
    spec=spec_from_file_location("previous_desktop_physical_validation_only",source)
    oracle=module_from_spec(spec)
    spec.loader.exec_module(oracle)
    old,_,older=oracle.prior_optics(base)
    return oracle,old,previous["arms"]["B"]["active"],audit


def authorized(root,folder,stage):
    docs={key:pin(root/name) for key,name in {"plan":"review/PLAN.md","custody":"preflight/install_custody/RESULT.json",
                      "fixture":"preflight/fixture/ASSET_BINDING.json","tasks":"preflight/fixture/TASK_ARGUMENTS.json"}.items()}
    custody=read(check(docs["custody"]))
    f=read(check(docs["fixture"]))
    tasks=read(check(docs["tasks"]))
    protect=custody["protected_desktop_before"]
    for mark in protect:
        check(mark)
    need(root.name==BATCH and docs["plan"]["sha256"]==PLAN_SHA and custody["plan"]==docs["plan"]
         and custody["passed"] and custody["new_builds"]==custody["new_installations"]==0
         and len(protect)==7 and f["passed"] and tasks["order"]==[long for short,long in CASES]
         and tasks["arguments"]["h13"]==tasks["arguments"]["h14"],
         "wrong authorized previous installation, natural request, or protected shared desktop evidence")
    originals={label:{"TX":read(check(x["TX"])),"RX":read(check(x["RX"]))} for label,x in tasks["actual_previous_desktop"].items()}
    for _,label in CASES:
        a=tasks["arguments"][label]
        need(originals[label]["TX"]["params"]=={"name":"human_eye_scene_observe","arguments":a}
             and set(a)=={"query","task_instruction"} and a["query"]=={"mode":"active_observation"},
             "literal natural entry is not its exact previously admitted public ordinary request")
    registered=read(folder/"native/HOST_REGISTERED.json")
    need(registered["stage"]==stage and registered["binding"]==docs["fixture"]
         and registered["allowed_scopes"]==["RAIL","h13","h14"] and registered["models"]==0
         and registered["blender_reservation"]==(stage=="formal"),"genuine host was not registered for the authorized bounded itinerary")
    if stage=="formal":
        ack=pin(root/"preflight/FROZEN_FORMAL.json")
        need(ack==registered["freeze"],"formal slot acknowledges different immutable stage")
        for mark in read(ack["path"])["inputs"]:
            check(mark)
        docs["exact_formal_authority"]=ack
    else:
        need(registered["freeze"] is None,"software qualification has native authority")
    return docs,custody,f,tasks,originals


def native(root,folder,f,stage,optics):
    n=folder/"native"
    stop=read(n/"HOST_EXIT.json")
    closed=read(check(stop["read_only_close"]))
    ready=read(n/"HOST_READY.json")
    started=read(n/("BLENDER_SPAWN.json" if stage=="formal" else "REPLAY_SPAWN.json"))
    live=stage=="formal"
    need(stop["passed"] and stop["returncode"]==0 and not stop["forced"] and stop["failure"] is None
         and stop["stage"]==started["stage"]==stage and stop["completed_three_scenario_itinerary"]
         and stop["scope_controls"]==["h13","h14","RAIL"] and stop["model_starts"]==0
         and stop["blender_starts"]==int(live) and stop["pid"]==started["pid"]
         and stop["ready_actor_pid"]==ready["pid"] and (not live or stop["pid"]==ready["pid"])
         and ready["initial_scope"]=="RAIL","actual co-host not truly started/switched/restored/shut down as stated")
    controls=closed["scope_controls"] if live else closed["controls"]
    want=[("switch","RAIL","h13"),("switch","h13","h14"),("finish","h14","RAIL")]
    need([(m["operation"],m["before"],m["after"]) for m in controls]==want,
         "actual co-host scope operation order changed")
    stock=read(check(f["stock"]))["scenarios"]
    for order,control in enumerate(controls,1):
        need(read(n/"control"/f"{order:03d}_RX.json")==control,"actual scoped handoff receipt bytes changed")
        if live:
            for side in ("before","after"):
                optics.base.verify_capture(read(check(control[side+"_capture"])),control[side],stock)
            check(control["request"])
    if live:
        need(closed["pid"]==stop["pid"] and closed["raw_host_geometry_unchanged"] and closed["failure"] is None
             and closed["restored_scope"]=="RAIL","real owned Blender not restored to original rail")
        for verified,local,file in (("asset","asset","input.blend"),("ordinary_rail_asset","rail_asset","ordinary_rail.blend")):
            own=pin(n/file)
            need(own==ready[local]==closed[local+"_before"]==closed[local+"_after"]
                 and all(own[k]==f[verified][k] for k in ("sha256","bytes")),"current actual Blender altered asset")
        for k in ("initial","final"):
            optics.base.verify_capture(read(check(closed[k])),"RAIL",stock)
    else:
        need(closed["read_only_replay"] and closed["closure_requested"] and closed["scenario"]=="RAIL"
             and ready["asset"]==f["asset"] and ready["rail_asset"]==f["ordinary_rail_asset"],
             "offline replay claimed independent native production execution")
    wire=optics.flow.stock_tcp(n,closed,pin,read,replay=not live)
    need([(x["event"]["scenario"],x["event"]["command"]) for x in wire]==[(short,"capture") for short,long in CASES],
         "cold three ordinary host reads differ from admitted actual source path")
    for original in wire:
        optics.base.verify_capture(original["actual_stock_capture"],original["event"]["scenario"],stock)
    return wire,pin(n/"HOST_EXIT.json"),stop["closed_ns"]


def inspect_optics(folder, label, raw_body, sent, before_body, old, oracle, optics, host, audit):
    subject,triangle,near=oracle.bound_focus({"body":raw_body},host["actual_stock_capture"],optics)
    focus,old_focus=raw_body["facts"]["focus"],before_body["facts"]["focus"]
    clean=lambda f:{k:x for k,x in f.items() if k not in ("frame_identity","image_ref")}
    need(raw_body["status"]==before_body["status"]==old["status"]
         and raw_body["binding"]["camera_identity"]==before_body["binding"]["camera_identity"]
         and clean(focus["sample"])==clean(old_focus["sample"])
         and raw_body["binding"]["runtime_source_sha256"]==SOURCE,
         "current actual result, selected camera or source witness no longer matches the independently assessed prior app-independent optics")
    # The production audit has the native frame/raster count. The original arrays below identify individual frames.
    binding=raw_body["binding"]["binding_sha256"]
    frame_ref=raw_body["frames"][0]["image_ref"]
    event,=[x for x in audit if x.get("event")=="active_observation_mcp_content" and
            any(f.get("image_ref")==frame_ref for f in x["image_delivery"]["frames"])]
    trace=event["trace_id"]
    rend=[x for x in audit if x.get("event")=="active_observation_render_attempt" and x.get("trace_id")==trace]
    need(len(rend)==old["actual_original_rasters"]<=2 and len({x["binding_digest"] for x in rend})==1,
         "actual new request and original raster trace don't establish one/two raster work")
    measure,=[x for x in audit if x.get("event")=="observe" and x.get("trace_id")==trace]
    count=measure["task_work"]["raster_completed"]
    need(count==len(rend)==measure["task_work"]["raster_attempts"]
         and event["image_delivery"]["native_blocks_constructed"]==len(sent)
         and event["image_delivery"]["frames"][0]["image_ref"]==raw_body["frames"][0]["image_ref"],
         "production byte/raster declaration differs from actual traced MCP result")
    archives=list(Path(sent[0]["file"]["path"]).parent.glob("*.npz"))
    need(len(archives)==count, "new frame archives do not match actual declared construction count")
    views=[]
    for recorded,render in zip(old["physical_rasters"],rend,strict=True):
        matched,=[f for f in archives if oracle.equal_arrays(f,check(recorded["NPZ"]))]
        origin={**recorded,"same_actual_camera_matrices":recorded["actual_unchanged_camera_physically_certified_against_premerge"],
                "winning_source_pixels":recorded["counts"]["visible_source_pixels"]}
        item,owners,colors=oracle.physical(matched,host["actual_stock_capture"],raw_body,optics,origin,owner=subject,source=triangle)
        need(item["view"]==render["view_name"],"actual measured frame order not same physically certified pose")
        views.append((item,owners,colors))
        archives.remove(matched)
    actual_arrays=Path(sent[0]["file"]["path"]).with_suffix(".npz")
    x,=[item for item in views if item[0]["NPZ"]["path"]==str(actual_arrays)]
    original,mask,image=x
    marked=None
    counts=[p[0]["counts"]["visible_source_pixels"] for p in views]
    need(counts==old["view_target_pixels"]==[q["primary_verified_pixels"] for q in focus["views"]]
         and sum(v[0]["NPZ"]["bytes"] for v in views)==measure["task_work"]["NPZ_bytes"]
         and original["counts"]["visible_source_pixels"]==focus["sample"]["primary_surface_pixels"]==focus["sample"]["selected_surface_pixels"],
         "raw original NPZ/depth/source ownership and actual work do not match declared public observation")
    locator=raw_body.get("focus_locator")
    if locator:
        overlay=oracle.rgb(sent[1]["raw"])
        diff=optics.loc.deltas(image,overlay,mask)
        contrast=optics.loc.boundary(mask,overlay)
        need(locator["source_arrays_sha256"]==original["NPZ"]["sha256"]
             and locator["source_image_sha256"]==original["PNG"]["sha256"]
             and locator["source_frame_identity"]==focus["sample"]["frame_identity"]==raw_body["frames"][0]["frame_identity"]
             and locator["source_image_ref"]==focus["sample"]["image_ref"]==raw_body["frames"][0]["image_ref"]
             and locator["source_owner_mapping_identity"]==original["current_archive_scope"]["owner_mapping_identity"]
             and locator["source_host_binding_sha256"]==binding
             and locator["object_index"]==subject and locator["source_triangle_index"]==triangle
             and locator["mask_sha256"]==sha256(np.ascontiguousarray(mask).tobytes()).hexdigest()
             and locator["visible_source_pixels"]==int(mask.sum())==6178
             and original["counts"]["contrasting_target_boundary_pixels"]==0
             and contrast["contrasting_target_boundary_pixels"]>=4
             and diff["modified_non_target_pixels"]==0 and diff["target_support_exactly_equals_changed"],
             "real altered locator does not belong exactly to current visible source triangle")
        marked={"file":sent[1]["file"],"changed_source_pixels":diff["modified_target_pixels"],"changes_outside_source":0,
                "strong_contrast_source_boundary_pixels":contrast["contrasting_target_boundary_pixels"]}
    need((marked is not None)==(label=="h13"),"locator evidence present outside true open/current source, or absent at h13")
    return {"status":raw_body["status"],"actual_render_count":count,"verified_pixels_by_view":counts,
            "same_current_nearest_source":near,"actual_original_rasters":[v[0] for v in views],
            "reported_frame_identity":focus["sample"]["frame_identity"],"actual_delivery_original":original,
            "actual_locator":marked,"actual_trace_id":trace,
            "raw_host_RX":host["event"]["rx"],"owned_original_NPZ_bytes":measure["task_work"]["NPZ_bytes"]}


def closes(folder,custody):
    app=folder/"app"
    relay=folder/"relay"
    dc=read(app/"CLOSE.json")
    registry=read(relay/"CLOSE.json")
    app_launch=read(app/"SPAWN.json")
    command=(folder/"project").resolve(strict=True)
    expected_exec=["-I","-B",str(check(custody["launcher"])),"serve","--config",
                   str(command/".human-eye/live-connector.json")]
    upstream=read(app/"PROJECT_CONFIG.json")
    captured=read(app/"STARTUP.json")
    need(dc["returncode"]==0 and dc["pid"]==app_launch["pid"]
         and dc["EOF"] and dc["reader_joined"] and not dc["forced_termination"] and dc["read_error"] is None
         and Path(app_launch["cwd"])==command
         and app_launch["argv"][-3:]==["app-server","--listen","stdio://"]
         and Path(app_launch["child_only_app_profile"]).is_relative_to(folder)
         and captured["thread_ephemeral"] and captured["model_turns"]==0 and captured["local_project_loaded"]
         and captured["registered_catalogue"]==sorted(["human_eye_scene_observe","human_eye_transform","human_eye_connection_status",
                    "human_eye_clearance_segment","human_eye_arm_twist_observe","human_eye_surface_nearest"])
         and captured["only_launcher_args_overridden"] and upstream["other_active_server_names"]==[],
         "current real app server, exactly configured product child or complete EOF closure was not proven")
    s_args=upstream["selected"]["args"]
    need(Path(upstream["selected"]["cwd"])==command and upstream["selected"]["command"]==custody["identity_argv"][0]
         and s_args[:2]==["-I","-B"] and Path(s_args[2])==folder.parents[1]/"preflight/mcp_stdio_relay.py"
         and s_args[-2:]==["--spec",str(folder/"RELAY_SPEC.json")],"real app configuration did not load only the observational args tap")
    check(dc["stderr"])
    need(check(dc["TX"])==app/"TX.bin","app raw outgoing payload tape not preserved")
    spec=pin(folder/"RELAY_SPEC.json")
    tap=read(check(spec))
    need(tap["batch"]==BATCH and tap["argv"]==[custody["identity_argv"][0],*expected_exec]
         and tap["cwd"]==str(command) and tap["launcher"]==custody["launcher"]
         and tap["broker"]["host"]=="127.0.0.1" and type(tap["broker"]["port"]) is int
         and 0<tap["broker"]["port"]<65536 and len(tap["broker"]["authorization_sha256"])==64
         and registry["passed"] and registry["after_app_exit_ns"]<=registry["closed_ns"]
         and registry["maximum_streams"]==8 and registry["rejected"]==[]
         and registry["private_loopback_only"] and registry["app_and_product_bytes_unmodified"]
         and registry["token_file_removed"]
         and not (folder/"RELAY_SECRET.bin").exists(),"the local broker did not preserve installed product identity or fully close")
    backup=command/".human-eye/setup-backups"
    config_candidates=[]
    for key in ("connector","project_registration"):
        p=tap[key]
        matches=[q for q in backup.glob("*/files/**/*") if q.is_file() and q.name==Path(p["path"]).name
                 and pin(q)["sha256"]==p["sha256"] and pin(q)["bytes"]==p["bytes"]]
        actual,=matches
        config_candidates.append(actual)
    current=read(config_candidates[0])
    frozen_registration=toml_registration(config_candidates[1])
    host=read(folder/"native/HOST_READY.json")
    need(current["blender"]["host"]=="127.0.0.1" and current["blender"]["port"]==host["port"]
         and [frozen_registration["command"],*frozen_registration["args"]]==tap["argv"],
         "actual installed product and current peer controlled by distinct or nonadmitted seed configuration")
    paths=sorted((relay/"connections").iterdir())
    need([x.name for x in paths]==[f"{index:03}" for index in range(1,len(paths)+1)]
         and len(paths)==len(registry["streams"])<=8,"actual separate native connection transcript index is incomplete")
    landed={}
    for lane,entry in zip(paths,registry["streams"],strict=True):
        f=lane/"SPAWN.json"
        rc=read(lane/"CLOSE.json")
        launch=read(f)
        actual_argv=launch["argv"]
        need(entry==rc and rc["returncode"]==0 and rc["passed"] and not rc["forced_termination"] and not rc["faults"]
             and rc["pid"]==launch["pid"] and rc["relay_pid"]==launch["relay_pid"]
             and rc["stream"]==launch["stream"]==lane.name and launch["exact_registered_argv"]
             and rc["connected_ns"]==launch["connected_ns"]<=launch["started_ns"]<=rc["closed_ns"]<=registry["closed_ns"]
             and (rc["owner_disconnect_ns"] is None or rc["owner_disconnect_ns"]>=registry["after_app_exit_ns"])
             and actual_argv==tap["argv"] and Path(launch["cwd"])==command,
             "split real app relay did not each use exact owned installed same-project launcher and preserve EOF")
        streams={}
        for name in ("TX","RX"):
            wire=check(rc[name+".bin"])
            time_wire=check(rc[name+"_INDEX.jsonl"])
            byte=rc["bytes"][name]
            endings=("producer_stdout_eof",) if name=="RX" else ("client_socket_eof","client_socket_reset","owner_socket_shutdown")
            need(wire==lane/(name+".bin") and time_wire==lane/(name+"_INDEX.jsonl") and byte["ending"] in endings
                 and byte["read_bytes"]==byte["forwarded_bytes"]==rc[name+".bin"]["bytes"],
                 "per-client production byte tap was truncated, merged or rewritten")
            streams[name]=timestamps(wire,time_wire,launch["started_ns"],byte["closed_ns"])
        check(rc["PRODUCT_STDERR.bin"])
        p_init,=[x["message"]["id"] for x in streams["TX"] if x["message"].get("method")=="initialize"]
        identity=by_id(streams["RX"],p_init)["message"]["result"]["_meta"]["human_eye"]
        need(identity["source_sha256"]==SOURCE and identity["production_mode"] and identity["source_kind"]=="installed_distribution",
             "at least one actual app connection did not load the pinned production identity")
        key=lane.name
        landed[key]={**streams,"receipt":{"product_launch":pin(f),"product_close":pin(lane/"CLOSE.json"),
                                         "TX":rc["TX.bin"],"RX":rc["RX.bin"],"product_pid":rc["pid"],
                                         "TX_INDEX":rc["TX_INDEX.jsonl"],"RX_INDEX":rc["RX_INDEX.jsonl"]}}
    need(0<len(landed)<=8 and len(set(m["receipt"]["product_pid"] for m in landed.values()))==len(landed),
         "no distinct normal closed product workers involved in actual app request")
    return dc,landed,{"app_close":pin(app/"CLOSE.json"),"product_connections":{k:v["receipt"] for k,v in landed.items()},
                      "app_launch":pin(app/"SPAWN.json"),"isolated_project_selected_launcher":pin(app/"PROJECT_CONFIG.json"),
                      "app_startup":pin(app/"STARTUP.json"),"relay_registry_close":pin(relay/"CLOSE.json"),"relay_spec":spec}


def toml_registration(path):
    import tomllib
    return tomllib.loads(path.read_text(encoding="utf-8-sig"))["mcp_servers"]["human_eye_live"]


def timestamps(wire, side, started, closed):
    out=ndjson(wire)
    lines=[r["message"] for r in ndjson(side)]
    slot=0
    previous=started
    for row in lines:
        need(row["offset"]==slot and row["bytes"]>0 and previous<=row["read_ns"]<=row["forwarded_ns"]<=closed,
             "timestamp sidecar does not cover the exact byte payload in order")
        slot+=row["bytes"]
        previous=row["forwarded_ns"]
    need(slot==wire.stat().st_size,"some original raw transfer bytes are missing from indexed readback")
    cursor=0
    for frame in out:
        end=frame["offset"]+frame["bytes"]
        while lines[cursor]["offset"]+lines[cursor]["bytes"]<end:
            cursor+=1
        at=lines[cursor]
        need(at["offset"]<end,"raw JSON envelope ends outside real byte-span clock")
        frame.update(read_ns=at["read_ns"],forwarded_ns=at["forwarded_ns"])
    return out


def rollback(folder):
    result=read(folder/"ROLLBACK.json")
    need(result["passed"] and result["restored_registered_runtime_sha256"]==
         "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
         and result["restoration_status_calls"]==1 and result["status_host_contact"] is False,
         "isolated project later opened wrong registered rollback runtime")
    clean=result["close"]
    need(clean["returncode"]==0 and clean["EOF"] and clean["reader_joined"] and not clean["forced_termination"]
         and clean["read_error"] is None,"separate rollback status process didn't cleanly close")
    check(clean["TX"])
    check(clean["stderr"])
    restored=folder/"rollback"/"registered_A"/"calls"
    tr=read(restored/"tools/RX.bin")
    sr=read(restored/"status/RX.bin")
    db,_=image_blocks(sr["result"])
    catalogue=[x["name"] for x in tr["result"]["tools"]]
    need(len(catalogue)==6 and sorted(catalogue)==result["restored_catalogue"]
         and db["runtime_identity"]["source_sha256"]==result["restored_registered_runtime_sha256"]
         and db["host_connectivity_checked"] is False,"fresh closing native-independent rollback identity/cataloque changed")
    project=folder/"project"
    files=[]
    for name,v in result["files"].items():
        a,b=(check(v[k]).read_bytes() for k in ("before","after"))
        exact=a==b
        semantic=exact or (name.endswith(".json") and parse(a)==parse(b))
        living=(project/(".codex" if name in ("config.toml","hooks.json") else ".human-eye")/name).read_bytes()
        need(living==b and exact==v["byte_equal"] and semantic==v["semantic_equal"] and semantic
             and (exact or name not in ("config.toml","state.json")),"private project rollback live bytes or parsed config differed")
        files.append({"file":name,"same_bytes":exact,"same_values":semantic,"before":v["before"],"after":v["after"]})
    return {"actual_receipt":pin(folder/"ROLLBACK.json"),"current_restored_runtime":result["restored_registered_runtime_sha256"],
            "status_has_no_host_scope":True,"tool_count":len(catalogue),"files":files,
            "fresh_actual_identity_and_tool_status":pin(restored/"status/RX.bin")}


def raw_call(path):
    value=ndjson(path)
    only,=value
    return only


def first_startup_failure(root):
    initial=root/"preflight/client_qualification"
    summary=read(initial/"RESULT.json")
    app=read(initial/"app/CLOSE.json")
    host=read(initial/"native/HOST_EXIT.json")
    text=check(app["stderr"]).read_bytes().decode("utf8")
    blank=read(check(host["read_only_close"]))
    request=raw_call(check(app["TX"]))["message"]
    need(summary["stage"]=="qualify" and not summary["passed"] and summary["business_scopes"]==[]
         and not summary["actual_blender_requested"] and summary["model_turns"]==0
         and summary["failure"]["message"]=="client EOF before initialize" and request["method"]=="initialize"
         and app["returncode"]==1 and app["EOF"] and app["calls"]==[] and not app["forced_termination"]
         and "invalid transport" in text and "mcp_servers.agent_learning" in text
         and host["passed"] and host["returncode"]==host["blender_starts"]==host["model_starts"]==0 and blank["events"]==[]
         and not (initial/"relay").exists(),"earlier real app startup discrepancy was not retained before any business call")
    return {"root_cause":"An override disabled agent_learning in the fresh isolated profile without supplying any valid transport. The client refused its configuration before returning initialize.",
            "app_process_exit":app["returncode"],"public_business_calls":0,"product_process_created":False,
            "native_blender_starts":0,"native_replay_source_reads":0,"models":0,
            "original_startup_request":app["TX"],"original_app_stderr":app["stderr"],"original_app_close":pin(initial/"app/CLOSE.json"),
            "retained_initial_close":pin(initial/"RESULT.json"),"original_replay_host_close":pin(initial/"native/HOST_EXIT.json")}


def first_relay_failure(root):
    previous=root/"preflight/client_qualification_recovery"
    summary=read(previous/"RESULT.json")
    app=read(previous/"app/CLOSE.json")
    host=read(previous/"native/HOST_EXIT.json")
    source=read(check(host["read_only_close"]))
    actual=ndjson(previous/"relay/TX.bin")
    replies=ndjson(previous/"relay/RX.bin")
    need(summary["stage"]=="qualify" and not summary["passed"] and summary["business_scopes"]==[]
         and not summary["actual_blender_requested"] and summary["model_turns"]==0
         and summary["failure"]["message"]=="real app catalog does not have six fixed tools"
         and app["returncode"]==0 and app["EOF"] and app["reader_joined"]
         and [r["method"] for r in app["calls"]]==["initialize","config/read","thread/start","mcpServerStatus/list"]
         and len(actual)==1 and actual[0]["message"]["method"]=="initialize" and not replies
         and not (previous/"relay/CLOSE.json").exists()
         and host["passed"] and host["returncode"]==host["blender_starts"]==host["model_starts"]==0 and source["events"]==[],
         "actual isolated app's first catalogue exposure mismatch was not preserved before any source read")
    return {"observed_root_stage":"app connected to a passthrough runtime which forwarded initialize but retained no reply before the catalogue failure",
            "library_root_cause_not_inferred_from_early_observation":True,
            "app_completed_initialize_config_and_thread":True,"product_initialize_count":1,"product_initialize_reply_count":0,
            "public_business_calls":0,"native_blender_starts":0,"native_replay_source_reads":0,"models":0,
            "earlier_attempt_close":pin(previous/"RESULT.json"),"app_actual_eof":pin(previous/"app/CLOSE.json"),
            "raw_real_app_stderr":app["stderr"],"underlying_relay_TX":pin(previous/"relay/TX.bin"),
            "underlying_empty_relay_RX":pin(previous/"relay/RX.bin"),"relay_normal_close_receipt_absent":True}


def first_business_startup_failure(root):
    previous=root/"preflight/client_qualification_final"
    summary=read(previous/"RESULT.json")
    app=read(previous/"app/CLOSE.json")
    host=read(previous/"native/HOST_EXIT.json")
    source=read(check(host["read_only_close"]))
    initial=read(previous/"app/STARTUP.json")
    tap=[x["message"] for x in ndjson(previous/"relay/TX.bin")]
    response=ndjson(previous/"relay/RX.bin")
    call=raw_call(previous/"app/calls/RAIL/TX.bin")["message"]
    result=raw_call(previous/"app/calls/RAIL/RX.bin")["message"]
    library_id,=[x["id"] for x in tap if x.get("method")=="initialize"]
    tool_list,=[x["id"] for x in tap if x.get("method")=="tools/list"]
    a=by_id(response,library_id)["message"]["result"]["_meta"]["human_eye"]
    names=[t["name"] for t in by_id(response,tool_list)["message"]["result"]["tools"]]
    need(summary["stage"]=="qualify" and not summary["passed"] and summary["business_scopes"]==[] and
         summary["failure"]["message"]=="desktop/MCP returned RPC error for mcpServer/tool/call"
         and call["id"]==result["id"] and call["method"]=="mcpServer/tool/call"
         and result["error"]["code"]==-32603 and "initialize response" in result["error"]["message"]
         and a["source_sha256"]==SOURCE and sorted(names)==initial["registered_catalogue"] and len(names)==6
         and not any(r.get("method")=="tools/call" for r in tap)
         and app["returncode"]==0 and app["EOF"] and host["passed"] and host["blender_starts"]==host["model_starts"]==0
         and source["events"]==[],"first real desktop invocation failed to preserve its exact scope and side")
    return {"first_requested_scope":"RAIL","public_task_dispatches_to_app_server":1,"exact_product_business_calls":0,
            "desktop_catalogue_loaded_before_business_failure":True,"public_catalogue_count":len(names),
            "observed_client_RPC_error":result["error"],"same_closed_replay_source_reads":0,"native_Blender_starts":0,"models":0,
            "original_actual_client_TX":pin(previous/"app/calls/RAIL/TX.bin"),
            "original_actual_client_RX":pin(previous/"app/calls/RAIL/RX.bin"),
            "first_catalogue_underlying_product_TX":pin(previous/"relay/TX.bin"),
            "first_catalogue_underlying_product_RX":pin(previous/"relay/RX.bin"),
            "retained_qualification_close":pin(previous/"RESULT.json")}


def audit_run(root,folder,stage):
    docs,custody,f,tasks,originals=authorized(root,folder,stage)
    comparison, optics, old, preceding=lineage(root)
    result=read(folder/"RESULT.json")
    need(result["batch"]==BATCH and result["stage"]==stage and result["source_input"]==docs["tasks"]
         and result["product"]==SOURCE and result["actual_blender_requested"]==(stage=="formal")
         and result["model_turns"]==0 and result["desktop_GUI_clicks_measured"]==0,
         "current actual client reports work outside granted desktop task")
    app,lanes,trace=closes(folder,custody)
    host,closed,closed_ns=native(root,folder,f,stage,optics)
    restored=rollback(folder)
    app_tx=ndjson(check(app["TX"]))
    business_app=[x for x in app_tx if x["message"].get("method")=="mcpServer/tool/call"]
    business_by_lane={name:[(m,by_id(v["RX"],m["message"]["id"])) for m in v["TX"] if m["message"].get("method")=="tools/call"]
                      for name,v in lanes.items()}
    thread,=[x["message"]["params"] for x in app_tx if x["message"].get("method")=="thread/start"]
    need(len(business_app)==sum(map(len,business_by_lane.values()))==len(host)==3
         and thread["ephemeral"] and thread["sandbox"]=="read-only"
         and not any(x["message"].get("method","").startswith("turn/") for x in app_tx)
         and len({r["message"]["params"]["threadId"] for r in business_app})==1,
         "actual desktop did not make only three approved one-shot calls on one read-only, non-model session")
    close_reopen=read(folder/"REOPEN.json")
    need(close_reopen["after_app_and_product_EOF"] and close_reopen["after_owned_host_exit"]
         and max(closed_ns,read(folder/"relay/CLOSE.json")["closed_ns"])<=close_reopen["started_ns"]<=close_reopen["closed_ns"],
         "on-disk image pointers were not tested after both app and product processes and owned co-host closed")
    wire_matching_file=folder/"MCP_MATCH.json"
    official_matches=read(wire_matching_file)
    slot_audit_file=folder/"project/.human-eye/audit.jsonl"
    audit=[row["message"] for row in ndjson(slot_audit_file)]
    rows={}
    first=None
    positions={name:[] for name in business_by_lane}
    for (short,label),app_t,stock in zip(CASES,business_app,host,strict=True):
        app_dir=folder/"app/calls"/short
        prod_dir=folder/"relay/calls"/short
        app_x=read(app_dir/"EXCHANGE.json")
        received=raw_call(app_dir/"RX.bin")
        local_tx=raw_call(prod_dir/"TX.bin")
        local_rx=raw_call(prod_dir/"RX.bin")
        same_call=lambda q,r:{k:q[k] for k in ("bytes","sha256","message")}=={k:r[k] for k in ("bytes","sha256","message")}
        group,i,prod_t,call=next_single([(lane,idx,m,q) for lane,frames in business_by_lane.items()
                    for idx,(m,q) in enumerate(frames) if same_call(m,local_tx) and same_call(q,local_rx)])
        positions[group].append(i)
        t,p=app_t["message"],prod_t["message"]
        answer=call["message"]
        req=tasks["arguments"][label]
        app_records=[r for r in app["calls"] if r.get("label")==short]
        need(same_call(raw_call(app_dir/"TX.bin"),app_t)
             and app_records==[app_x] and app_x["id"]==t["id"]==received["message"]["id"]
             and app_x["response_bytes"]==received["bytes"] and app_x["response_sha256"]==received["sha256"]
             and app_x["method"]=="mcpServer/tool/call"
             and app_x["closed_ns"]-app_x["started_ns"]==app_x["wall_ns"]
             and app_x["started_ns"]<=prod_t["read_ns"]<=call["read_ns"]<=app_x["closed_ns"]
             and (stage=="qualify" or app_x["started_ns"]<=stock["event"]["started_ns"]<=stock["event"]["stock_host_done_ns"]<=app_x["closed_ns"])
             and {k:v for k,v in p["params"].items() if k!="_meta"}=={"name":"human_eye_scene_observe","arguments":req}
             and t["params"]=={"threadId":t["params"]["threadId"],"server":"human_eye_live","tool":"human_eye_scene_observe","arguments":req},
             "actual source/current-app correlated call pair differs in argument, time, raw segment or scope")
        app_raw=received["message"]
        upstream=answer["result"]
        downstream=app_raw.get("result",{"error":app_raw.get("error")})
        body,sent,paired=public_comparison(upstream,downstream,folder)
        expected=official_matches["cases"][short]
        need(expected["app_id"]==t["id"] and expected["product_id"]==p["id"]
             and expected["stream"]==group and expected["product_tx_offset"]==prod_t["offset"]
             and expected["product_rx_offset"]==call["offset"]
             and expected["product_tx_read_ns"]==prod_t["read_ns"] and expected["product_rx_read_ns"]==call["read_ns"]
             and expected["exact_arguments"] and expected["exact_content"]==(upstream["content"]==downstream.get("content"))
             and expected["mcp"]==pin(prod_dir/"RX.bin") and expected["app"]==app_x,
             "client-runner match manifest not confirmed by original downstream and producer wire evidence")
        old_body,_=image_blocks(originals[label]["RX"]["result"])
        measured=inspect_optics(folder,short,body,sent,old_body,old[label],comparison,optics,stock,audit)
        reopen_row=close_reopen["by_scope"][short]
        expected_created={r[k]["path"] for r in measured["actual_original_rasters"] for k in ("PNG","NPZ")}
        if measured["actual_locator"]:
            expected_created.add(measured["actual_locator"]["file"]["path"])
        need(reopen_row["frame_identity"]==measured["reported_frame_identity"] and reopen_row["status"]==body["status"]
             and reopen_row["origin_frame"]==body["frames"][0] and reopen_row["locator"]==body.get("focus_locator")
             and len(sent)==len(reopen_row["images"])
             and reopen_row["desktop_boundary"]==paired
             and {str(check(p)) for p in reopen_row["constructed_files"]}==expected_created,
             "ordinary client after-EOF disk reads did not bind all present production images")
        for item,found in zip(sent,reopen_row["images"],strict=True):
            need(found=={"index":item["ordinal"],**item["file"]},"claimed product original was not the actually reopened same-path contents")
        raw={"app_TX":pin(app_dir/"TX.bin"),"app_RX":pin(app_dir/"RX.bin"),"product_TX":pin(prod_dir/"TX.bin"),
             "product_RX":pin(prod_dir/"RX.bin"),"actual_app_rpc_id":t["id"],"actual_product_rpc_id":p["id"],
             "independent_underlying_product_connection":group,
             "app_server_wall_ns":app_x["wall_ns"],"same_exact_authorized_arguments":True,
             "app_exact_content_equals_product_native_blocks":expected["exact_content"]}
        if first is None and not paired["equivalent"]:
            first={"scope":short,"first_insufficient_boundary":paired["actual_first_boundary_difference"],**raw}
        rows[short]={**measured,"actual_client_delivery":paired,"wire":raw}
    need(all(positions[name]==list(range(len(m))) for name,m in business_by_lane.items()),
         "same-product per-connection call sequence was not exactly consumed in actual app itinerary")
    rail,yes,no=[rows[k] for k in ("RAIL","h13","h14")]
    actual_total=sum(q["actual_render_count"] for q in rows.values())
    need(rail["same_current_nearest_source"]["roles"]==["M21","M13"] and rail["same_current_nearest_source"]["gap_world_m"]==.5
         and rail["verified_pixels_by_view"]==[16216] and yes["verified_pixels_by_view"]==[0,6178]
         and no["verified_pixels_by_view"]==[0,0] and no["status"]=="unknown" and no["actual_locator"] is None
         and yes["actual_delivery_original"]["PNG"]["sha256"]==no["actual_delivery_original"]["PNG"]["sha256"]
         and yes["actual_delivery_original"]["NPZ"]["sha256"]!=no["actual_delivery_original"]["NPZ"]["sha256"]
         and yes["reported_frame_identity"]!=no["reported_frame_identity"]
         and yes["same_current_nearest_source"]["current_document_epoch"]!=no["same_current_nearest_source"]["current_document_epoch"]
         and actual_total==5,"new physical rail/open/closed optical evidence or bound work changed")
    passed=first is None
    return {"passed":passed,"status":"READY" if passed else "BLOCKED","stage":stage,"runtime_source_sha256":SOURCE,
            "first_actual_unusable_desktop_boundary":first,"same_current_public_arguments_observed":True,
            "current_installed_production_optics":True,"cases":rows,"exact_process_evidence":trace,"native_close":closed,
            "same_private_project_rollback":restored,
            "actual_app_business_scopes":len(rows),"actual_owned_production_calls":len(rows),"native_tcp_source_reads":len(host),
            "actual_distinct_installed_product_connections":len(lanes),
            "actual_catalogue_only_connections":sum(not m for m in business_by_lane.values()),
            "new_genuine_Blender_processes":int(stage=="formal"),"new_model_turns":0,"actual_rasters":actual_total,
            "wire_original_PNGs_and_locator_delivered":sum(len(r["actual_client_delivery"]["closed_paths"]) for r in rows.values()),
            "prior_exact_independent_physical_optics":preceding,"official_current_close":pin(folder/"RESULT.json"),
            "custody":docs,"client_wire_inventory":pin(wire_matching_file),"product_audit":pin(slot_audit_file),
            "independent_check_sources":{k:pin(Path(__file__).with_name(k)) for k in ("independent_desktop_observe.py","desktop_boundary.py")},
            "actual_human_GUI_read_or_automatic_hook_measured":False,
            "first_app_initialization_failure_retained":first_startup_failure(root),
            "second_qualification_relay_startup_failure_retained":first_relay_failure(root),
            "third_qualification_first_business_startup_failure_retained":first_business_startup_failure(root)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage",choices=("qualify","formal"),required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    folder=root/("preflight/client_qualification_runtime" if args.stage=="qualify" else "slots/main")
    filename=root/("preflight/INDEPENDENT_BOUNDARY.json" if args.stage=="qualify" else "postflight/INDEPENDENT_DESKTOP_OBSERVE.json")
    notice=audit_run(root,folder,args.stage)
    filename.parent.mkdir(exist_ok=True,parents=True)
    print(json.dumps(dump(filename,notice),ensure_ascii=False),flush=True)
    return 0 if notice["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
