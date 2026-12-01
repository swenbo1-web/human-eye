"""Run the 021-R1 feedback gates through unmodified ordinary BlenderMCP and product stdio."""
from __future__ import annotations

import argparse
from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
from struct import unpack
import sys
from time import perf_counter_ns
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_local_refine_entry_021"))
import run021 as base

PRIOR = base.ROOT
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1").resolve()
SOURCE = ROOT / "candidate/src"
SESSION, TOOL = "local-refine-021-r1", base.TOOL
base.ROOT, base.SOURCE, base.SESSION = ROOT, SOURCE, SESSION
require, read, put, pin = base.require, base.read, base.put, base.pin
ARCHIVE_SHA = "9806b75b43225d2c93309490f207c1442379681addff4274a5437062a6f38ec5"
BODY_FIELDS = ("layer", "strength", "maximum_displacement_mm", "affected_control_vertices",
               "shape_key_coordinate_sha256", "evaluated_geometry_sha256", "max_edge_gradient",
               "base_geometry_sha256", "outward_world")


def fixture():
    inventory = PRIOR / "RAW_INVENTORY.json"
    require(pin(inventory)["sha256"] == ARCHIVE_SHA, "Parent fixture seal changed")
    def parent(name):
        known = source_rows[name]
        path = PRIOR / name
        require(pin(path)["sha256"] == known["sha256"], f"Archived input changed: {name}")
        return path

    source_rows = {row["relative"]: row for row in read(inventory)["files"]}
    output = ROOT / "fixture"
    output.mkdir(exist_ok=True)
    local = {}
    for name in ("before.blend", "REGISTRATION.json"):
        key = f"fixture/{name}"
        origin = parent(key)
        copied = output / name
        if not copied.exists():
            with copied.open("xb") as stream:
                stream.write(origin.read_bytes())
        local[name] = pin(copied)
        require(local[name]["sha256"] == source_rows[key]["sha256"], "R1 fixture differs from frozen 021 input")
    expected = {}
    for name in ("LIGHT", "SUBTLE", "SELECTED", "TOOLS"):
        old = parent(f"runtime/primary_003/{name}.json")
        expected[name] = read(old)
    for case in ("fail","unknown"):
        expected[case] = parent(f"contact_controls/owned_{case}_fixture.py")
    return local, expected


def config(folder, owner, registration, identity, support, *, enable):
    name = "LIVE_EDITABLE.json" if enable else "LIVE_BASELINE.json"
    output = folder / "delivery"
    output.mkdir(exist_ok=True)
    args = {"schema_version":"1.0", "enabled":True, "observe_on_prompt":False,
            "project_root":str(SOURCE), "state_file":str(folder / "LIVE_STATE.json"),
            "audit_file":str(folder / "LIVE_AUDIT.jsonl"), "quad_size":128, "max_sessions":4,
            "request_budget_s":95.0, "expected_identity":{"source_sha256":identity["source_sha256"]},
            "blender":{"host":owner.host, "port":owner.port, "timeout_s":90.0}}
    if enable:
        source = pin(owner.workspace / "input.blend")
        args["local_refine"] = {"session_id":SESSION, "workspace":str(folder), "input_blend":source["path"],
            "input_sha256":source["sha256"], "output_root":str(output), "registration":registration,
            "visual":read(ROOT / "fixture/VISUAL.json"),
            "reopen":{"blender_path":support["blender"]["path"],"blender_sha256":support["blender"]["sha256"]}}
    path = folder / name
    put(path, args)
    return path


@contextmanager
def client(folder, cfg, identity):
    rpc = base.Client(folder, cfg, SOURCE)
    try:
        hello = rpc.initialize()
        claimed = hello["_meta"]["human_eye"]["source_sha256"]
        require(claimed == identity["source_sha256"], "Ordinary process did not load the frozen candidate")
        put(folder / "IDENTITY.json", hello)
        yield rpc
    finally:
        rpc.close()


def raw_call(client, op, **arguments):
    out = client.rpc("tools/call", {"name":TOOL, "arguments":{"op":op,"session_id":SESSION,**arguments}})
    content = out["content"]
    require(content[0]["type"] == "text", "First content was not the normal result description")
    return json.loads(content[0]["text"]), out


def read_dimensions(raw):
    require(raw.startswith(b"\x89PNG\r\n\x1a\n") and raw[12:16] == b"IHDR", "Invalid client PNG header")
    return list(unpack(">II", raw[16:24]))


def image_view(rpc, folder, label, trial, expected_previews, *, group="detail", followup=None):
    profile = read(ROOT / "fixture/VISUAL.json")
    if followup is not None:
        require(followup=={"op":"view_preview","session_id":SESSION,
                           "preview_ref":trial["preview_ref"],"view_set":group},
                "Numeric review supplied an invalid visual follow-up")
        request = followup
    else:
        request = {"op":"view_preview","preview_ref":trial["preview_ref"]}
        if group != "detail":
            request["view_set"] = group
    body, out = raw_call(rpc, **request)
    require(not out["isError"] and body["status"] == "preview_view", f"{label}: unexpected visual status {body}")
    require(body["preview_ref"] == trial["preview_ref"] and
            all(body[key] == trial[key] for key in ("base_geometry_sha256","evaluated_geometry_sha256")),
            f"{label}: images refer to the wrong preview")
    work = body["work"]
    require(work["preview_renders_this_request"] == expected_previews and work["baseline_renders_this_request"] == 0,
            f"{label}: actual render and reuse behavior changed: {work}")
    if expected_previews:
        check_render_process(work["worker"])
    else:
        require(work["worker"] is None,"A cached view launched an unnecessary renderer")
    views = ("front","target_angle") if group == "detail" else ("portrait",)
    planned = [(view,state) for view in views for state in ("before","preview")]
    roles = [f"{view}_{state}" for view,state in planned]
    visible = {i for i, block in enumerate(out["content"]) if block["type"] == "image"}
    require(len(body["images"]) == len(visible) == len(roles) and
            [image["role"] for image in body["images"]] == roles, f"{label}: incomplete actual image delivery")
    images = {}
    for (view,state), metadata in zip(planned, body["images"], strict=True):
        idx = metadata["content_index"]
        require(type(idx) is int and idx in visible and "path" not in metadata, "Unset/duplicate image wire binding")
        visible.remove(idx)
        block = out["content"][idx]
        raw = b64decode(block["data"], validate=True)
        require(block["mimeType"] == "image/png" and metadata["bytes"] == len(raw) and
                metadata["sha256"] == sha256(raw).hexdigest(), f"{label}: body hash disagrees with PNG received")
        crop = profile["views"][view]["crop"]
        dims = [crop[2]-crop[0],crop[3]-crop[1]] if crop else [profile["size"]]*2
        expected_source = trial["base_geometry_sha256"] if state == "before" else trial["evaluated_geometry_sha256"]
        require(metadata["evaluated_geometry_sha256"] == expected_source and metadata["view"] == view and
                metadata["state"] == state and read_dimensions(raw) == dims, f"{label}: image state/source or crop changed")
        camera = metadata["camera"]
        require(camera["full_resolution"] == [profile["size"]]*2 and camera["crop"] == crop
                and camera["scale"] == profile["views"][view]["scale"], f"{label}: unfrozen camera")
        p = folder / f"{label}-{metadata['role']}.png"
        with p.open("xb") as handle:
            handle.write(raw)
        images[metadata["role"]] = {"state":state,"camera":camera,"source_digest":expected_source,
                                   "png":pin(p),"dimensions":dims}
    require(not visible, f"{label}: unmatched client image")
    for view in views:
        a,b = (images[f"{view}_{state}"] for state in ("before","preview"))
        require(a["camera"]==b["camera"] and a["png"]["sha256"]!=b["png"]["sha256"],
                f"{label}: camera drift or no actual preview image difference for {view}")
    clock = read(rpc.folder / f"{rpc.sequence:03}_CLOCK.json")
    result = {"preview_ref":trial["preview_ref"],"scope_ref":body["scope_ref"],
              "camera_registration_sha256":body["camera_registration_sha256"],
              "base_render_state_sha256":body["base_render_state_sha256"],
              "preview_render_state_sha256":body["preview_render_state_sha256"],"images":images,"native_work":work,
              "request_wall_ns":clock["received_ns"]-clock["start_ns"],"wire_bytes":clock["rx_bytes"],
              "image_bytes":sum(entry["png"]["bytes"] for entry in images.values()),"mcp_id":rpc.sequence}
    put(folder / f"{label}.json", result)
    return result


def parts(receipt, state):
    return {role:(value["png"]["sha256"], value["camera"], value["source_digest"])
            for role,value in receipt["images"].items() if value["state"] == state}


def review(rpc, draft, historical):
    actual = base.edit(rpc,"review",preview_ref=draft["preview_ref"])
    old_checks, checks = historical["review"]["checks"], actual["checks"]
    expected_old = ("status","actual_changed_vertices","hard_position_changes","outside_support_changes",
                    "actual_max_mm","transition_max_mm","authored_corner_normals_unchanged")
    require(all(checks[k] == old_checks[k] for k in expected_old) and checks["status"]=="pass",
            "R1 changed geometry or the original hard protection checks")
    old_contact, current_contact = (data["contact_and_face_orientation"] for data in (old_checks, checks))
    unchanged_contacts = {k:v for k,v in old_contact.items() if k!="wall_ns"} == {
                          k:v for k,v in current_contact.items() if k!="wall_ns"}
    require(unchanged_contacts and actual["preview_ref"]==draft["preview_ref"] and
            actual["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"], "Numeric review mismatched")
    return actual


def compare_trial(trial, archived):
    require(all(trial[k]==archived["preview"][k] for k in BODY_FIELDS),
            "R1 altered origination shape, magnitude, or point/direction digests")


def check_render_process(proof):
    require(proof["pid"] > 0 and proof["exit_code"] == 0 and not proof["timed_out"]
            and proof["reaped"] and proof["profile_removed"], "One independent drawable worker did not cleanly exit")


def capture_light_for_independent_render(owner, folder, trial, visual):
    proof = visual["native_work"]["worker"]
    require(proof["pid"] != owner.pid, "Visual renderer used the live work process")
    parent = folder / "delivery/.local_refine_views"
    peers = []
    for record in parent.rglob("RENDER_PROCESS.json"):
        one = read(record)
        if one["pid"] == proof["pid"] and one["snapshot_sha256"] == proof["snapshot_sha256"]:
            peers.append(record)
    require(len(peers)==1, "One actual light snapshot was not found by immutable worker identity")
    (record,) = peers
    snapshot = pin(record.parent / "render_snapshot.blend")
    request = read(record.parent / "RENDER_REQUEST.json")
    require(request["snapshot"]["sha256"] == snapshot["sha256"] == proof["snapshot_sha256"]
            and request["expected_geometry_sha256"] == trial["evaluated_geometry_sha256"]
            and request["source_gui_pid"] == owner.pid, "Independent light evidence has a foreign source")
    result = {"file":snapshot,"preview_ref":trial["preview_ref"],
              "evaluated_geometry_sha256":trial["evaluated_geometry_sha256"],
              "render_request":pin(record.parent / "RENDER_REQUEST.json"), "process":pin(record)}
    put(folder / "LIGHT_EVIDENCE_COPY.json",result)
    return result


def stage(rpc, owner, folder, reg, expected):
    original = base.probe(owner,folder,"BEFORE",reg["object_name"])
    region = base.observe(rpc, reg)
    put(folder / "REGION_REF.json",region)
    scope = base.edit(rpc, "bind", **base.scope_request(region,reg))
    put(folder / "BOUND.json",scope)
    p1 = base.preview(rpc,scope,"light")
    compare_trial(p1, expected["LIGHT"])
    captured = p1["visual_before"]
    check_render_process(captured["worker"])
    require(captured["worker"]["pid"]!=owner.pid,"Baseline rendered inside editable scene")
    require(captured["new_renders"] == 3 and captured["base_geometry_sha256"] == p1["base_geometry_sha256"],
            "First stroke has no matching actual frozen baseline renders")
    pre_pose = base.probe(owner,folder,"LIGHT_BEFORE_VIEW",reg["object_name"])
    light = image_view(rpc,folder,"LIGHT_VIEW-01",p1,2)
    v1 = review(rpc,p1,expected["LIGHT"])
    repeat_light = image_view(rpc,folder,"LIGHT_VIEW-02",p1,0)
    require(base.probe(owner,folder,"LIGHT_AFTER_VIEW",reg["object_name"])==pre_pose,
            "Visual receipt changed the original actual current light pose")
    require(all(parts(light,s)==parts(repeat_light,s) for s in ("before","preview")), "Light PNG reuse changed encoded bytes")
    put(folder / "LIGHT.json",{"preview":p1,"review":v1})
    light_evidence = capture_light_for_independent_render(owner,folder,p1,light)

    p2 = base.preview(rpc,scope,"subtle")
    compare_trial(p2, expected["SUBTLE"])
    base.bad(rpc,folder,"REFUSED_HISTORICAL_LIGHT","view_preview","preview_reference_expired",
             preview_ref=p1["preview_ref"])
    v2 = review(rpc,p2,expected["SUBTLE"])
    subtle = image_view(rpc,folder,"SUBTLE_VIEW-01",p2,2,followup=v2["visual"])
    second = image_view(rpc,folder,"SUBTLE_VIEW-02",p2,0)
    require(parts(light,"before")==parts(subtle,"before") and all(
        parts(light,"preview")[role][0]!=item[0] for role,item in parts(subtle,"preview").items()),
        "Reduction did not preserve the cameras and baseline while changing current pixels")
    require(all(parts(subtle,s)==parts(second,s) for s in ("before","preview")),"Subtle PNG reuse changed encoded bytes")
    put(folder / "SUBTLE.json",{"preview":p2,"review":v2})

    base.bad(rpc,folder,"REFUSED_WRONG_REVIEW","commit","review_is_not_for_this_preview",
             **base.commit_request(p2,v1,"wrong-review-r1"))
    base.gui_qa(owner,"EXTERNAL_FRAME","import bpy\nbpy.context.scene.frame_set(1)\nprint(bpy.context.scene.frame_current)\n",folder)
    base.bad(rpc,folder,"REFUSED_VIEW_EXTERNAL_FRAME","view_preview","external_edit",preview_ref=p2["preview_ref"])
    base.bad(rpc,folder,"REFUSED_SAVE_EXTERNAL_FRAME","commit","external_edit",**base.commit_request(p2,v2,"wrong-frame-r1"))
    base.gui_qa(owner,"RESTORE_FRAME","import bpy\nbpy.context.scene.frame_set(0)\nprint(bpy.context.scene.frame_current)\n",folder)
    reverted = base.edit(rpc,"revert",preview_ref=p2["preview_ref"])
    put(folder / "REVERT.json",reverted)
    require(reverted["base_evaluated_geometry_exact"] and
            base.probe(owner,folder,"AFTER_REVERT",reg["object_name"])==original, "Revert detached from original pose")
    base.bad(rpc,folder,"REFUSED_REVERTED_VIEW","view_preview","preview_reference_expired",preview_ref=p2["preview_ref"])

    p3 = base.preview(rpc,scope,"subtle")
    compare_trial(p3, expected["SELECTED"])
    selected = image_view(rpc,folder,"SELECTED_DETAIL",p3,0)
    require(p2["preview_ref"]!=p3["preview_ref"] and all(parts(selected,s)==parts(subtle,s) for s in ("before","preview")),
            "Rendered image cache cannot safely rebind the new but geometrically equivalent preview")
    portrait = image_view(rpc,folder,"SELECTED_PORTRAIT",p3,1,group="portrait")
    v3 = review(rpc,p3,expected["SELECTED"])
    put(folder / "SELECTED.json",{"preview":p3,"review":v3})
    require(not list((folder / "delivery").glob("*.blend")), "Looking at candidate auto-saved before commit")
    current = base.probe(owner,folder,"SELECTED_LIVE_PROBE",reg["object_name"])
    operation = "r1-keep-001"
    args = base.commit_request(p3,v3,operation)
    rpc.call(TOOL,{"op":"commit","session_id":SESSION,**args},discard=True)
    saved = folder / "delivery" / f"lift-{operation}.blend"
    committed = pin(saved)
    reply = json.loads((rpc.folder / "RX.jsonl").read_bytes().splitlines()[-1])["result"]
    forensic = json.loads(reply["content"][0]["text"])
    require(not reply["isError"] and forensic["status"]=="saved" and forensic["saved_sha256"]==committed["sha256"]
            and forensic["preview_ref"]==p3["preview_ref"] and forensic["review_ref"]==v3["review_ref"]
            and forensic["reopen"]=="verification_pending",
            "Discarded original response has no actual selected durable result")
    put(folder / "DISCARDED_COMMIT_FORENSIC.json", forensic)
    require(base.probe(owner,folder,"AFTER_SAVE_LIVE_PROBE",reg["object_name"])==current,"Save changed evaluated scene")
    require([p for p in (folder / "delivery").glob("*.blend")]==[saved],"Unexpected extra delivery")
    return args, committed, light_evidence, {"light":light,"light_reuse":repeat_light,"subtle":subtle,
                                             "subtle_reuse":second,"selected":selected,"portrait":portrait}


def verify_result(client, folder, label, operation):
    body, envelope = raw_call(client,"verify_delivery",operation_id=operation)
    put(folder / f"VERIFICATION_{label}.json",{"body":body,"actual_tool_error":envelope["isError"],
        "mcp_id":client.sequence,"clock":read(client.folder / f"{client.sequence:03}_CLOCK.json")})
    return body


def tamper_control(rpc, folder, args, source):
    path = Path(source["path"]).resolve(strict=True)
    require(path.parent == folder / "delivery" and pin(path) == source,"Fault control exceeds its own delivery")
    original = path.stat()
    try:
        with path.open("r+b") as handle:
            handle.seek(-1,2)
            offset = handle.tell()
            one = handle.read(1)
            handle.seek(offset)
            handle.write(bytes((one[0]^1,)))
            handle.flush()
            try:
                damaged = pin(path)
                require(damaged["sha256"] != source["sha256"],"Fault control changed no bytes")
                result = verify_result(rpc,folder,"TAMPERED",args["operation_id"])
                require(result["status"]=="verification_failed" and result["saved"] is False
                        and result["verified"] is False and result["reason"]=="delivery_saved_file_content_changed",
                        "Cached verification trusted a modified delivered file")
            finally:
                handle.seek(offset)
                handle.write(one)
                handle.flush()
    finally:
        os.utime(path,ns=(original.st_atime_ns,original.st_mtime_ns))
    require(pin(path)==source and path.stat().st_mtime_ns==original.st_mtime_ns,"Fault isolation failed to restore owned result")
    put(folder / "QA_FILE_FAULT.json",{"path":str(path),"offset":offset,"altered":damaged,"restored":pin(path),
        "restored_mtime_ns":path.stat().st_mtime_ns,"purpose":"Recoverably changed the owned file to test stale verification; no product write was requested"})
    return result


def check_binding(body, args, saved, selected, reg, owner_pid, *, reused):
    require(body["status"] == "verified" and body["saved"] is True and body["verified"] is True,
            f"Independent reopen did not verify: {body}")
    receipt, actual = body["save_receipt"], body["saved_file"]
    require(body["operation_id"] == args["operation_id"] and
            all(receipt[key]==args[key] for key in ("preview_ref","operation_id","review_ref")) and
            receipt["saved_sha256"]==actual["sha256"]==saved["sha256"] and
            actual["bytes"]==saved["bytes"] and not body["save_reapplied"]
            and body["verification_cache_hit"] is reused, "Verified result does not bind to the exact saved draft")
    process, readback = (body["verification"][key] for key in ("process","readback"))
    require(process["pid"]==readback["pid"]!=owner_pid and process["exit_code"]==0 and process["process_reaped"]
            and process["private_profile_removed"] and not process["forced"], "Independent Blender lifecycle not proven")
    require(readback["object"]==reg["object_name"] and readback["layer"]==selected["layer"]
            and readback["frame"]==reg["frame"] and readback["units_m"]==reg["units_m"]
            and readback["evaluated_point_count"]==28318 and all(readback["checks"].values()) and
            readback["evaluated_geometry_sha256"]==readback["restored_geometry_sha256"]==selected["evaluated_geometry_sha256"]
            and readback["base_geometry_sha256_from_zero_weight"]==selected["base_geometry_sha256"]
            and readback["shape_key_coordinate_sha256"]==selected["shape_key_coordinate_sha256"],
            "Reopen verified the wrong object, layer, or evaluated coordinates")


def post_save(rpc, folder, args, source, reg, owner_pid):
    path = Path(source["path"])
    selection = read(folder/"SELECTED.json")["preview"]
    mtime = path.stat().st_mtime_ns
    first = verify_result(rpc,folder,"FIRST",args["operation_id"])
    check_binding(first,args,source,selection,reg,owner_pid,reused=False)
    second = verify_result(rpc,folder,"REPEAT",args["operation_id"])
    check_binding(second,args,source,selection,reg,owner_pid,reused=True)
    require(first["verification"]==second["verification"] and first["operation_binding"]==second["operation_binding"],
            "Same logical delivery returned a different independent verification proof")
    missing = verify_result(rpc,folder,"UNWRITTEN","never-committed-r1")
    require(missing["status"]=="unknown" and missing["saved"] is False
            and missing["verified"] is False and missing["reason"]=="delivery_operation_receipt_unavailable",
            "Unknown operation implied a saved result")
    failed = tamper_control(rpc,folder,args,source)
    restored = verify_result(rpc,folder,"RESTORED",args["operation_id"])
    check_binding(restored,args,source,selection,reg,owner_pid,reused=True)
    require(pin(path)==source and path.stat().st_mtime_ns==mtime and list(path.parent.glob("*.blend"))==[path],
            "Readback created or resaved a delivery")
    return first,second,failed,restored


def closed_owner(owner):
    proof = owner.close()
    require(proof["process_reaped"] and not proof["forced"] and proof["owned_copy_unchanged"] and
            not proof["released_port"]["any_listener"], "Owned normal Blender shutdown unverified")
    return proof


def neutral(owner, folder):
    sys.path.insert(0, str(HERE.parent / "m6_plugin_scene_find_local_pull_017/wind"))
    from wind_setup import prime_object_mode
    put(folder/"PRIME.json",prime_object_mode(owner))
    base.gui_qa(owner,"UNSAVED_NOTE",
        "import bpy,json\nprefs=bpy.context.preferences.filepaths\n"
        "prior=prefs.use_auto_save_temporary_files\nprefs.use_auto_save_temporary_files=False\n"
        "bpy.context.scene['he_021_unsaved_note']='retain-unrelated-work'\n"
        "print(json.dumps({'scene':bpy.data.filepath,'autosave_before':prior,"
        "'autosave_after':prefs.use_auto_save_temporary_files}))\n",folder)


def physical_control(rpc, owner, folder, reg, case):
    original = base.probe(owner,folder,"CONTROL_BEFORE",reg["object_name"])
    region = base.observe(rpc,reg)
    scope = base.edit(rpc,"bind",**base.scope_request(region,reg))
    draft = base.preview(rpc,scope,"light")
    require(draft["visual_before"]["new_renders"]==3,"Physical negative did not use actual prereview visual preparation")
    shown = image_view(rpc,folder,"NEGATIVE_VIEW",draft,2)
    result = base.edit(rpc,"review",preview_ref=draft["preview_ref"])
    evidence = result["checks"]["contact_and_face_orientation"]
    require(result["checks"]["status"]==evidence["status"]==case,"R1 lost the prior geometry refusal")
    expect = {"fail":("new_penetration_count",1),"unknown":("unknown_pair_count",2)}
    key,count = expect[case]
    require(evidence["contacts"][key]==count,"Physical control failed for an unrelated reason")
    put(folder/"NEGATIVE_REVIEW.json",result)
    base.bad(rpc,folder,"REFUSED_PHYSICAL_SAVE","commit","required_checks_"+case,
             **base.commit_request(draft,result,"r1-contact-control"))
    rolled = base.edit(rpc,"revert",preview_ref=draft["preview_ref"])
    put(folder/"NEGATIVE_REVERT.json",rolled)
    require(rolled["base_evaluated_geometry_exact"] and
            base.probe(owner,folder,"AFTER_NEGATIVE_REVERT",reg["object_name"])==original and
            not list((folder/"delivery").glob("*.blend")), "Physical refusal did not preserve the original")
    return {"preview":draft,"view":shown,"review":result,"revert":rolled}


def costs(folder):
    calls = []
    for client_name in ("ordinary_disabled","ordinary","ordinary_reconnect"):
        directory = folder/client_name
        tx = directory/"TX.jsonl"
        if not tx.exists():
            continue
        for raw in tx.read_bytes().splitlines():
            req = json.loads(raw)
            index = req["id"]
            source = directory/f"{index:03}_CLOCK.json"
            timings = read(source) if source.exists() else {}
            phase = req["method"]
            if phase == "tools/call":
                arguments = req["params"]["arguments"]
                phase = arguments.get("op",req["params"]["name"])
            calls.append({"client":client_name,"id":index,"phase":phase,**timings})
    return calls


def run(generation, case="primary"):
    require(generation and (generation.replace("_","").isalnum()),"Use a simple fresh generation identifier")
    folder = ROOT / "runtime" / generation
    folder.mkdir(parents=True,exist_ok=False)
    started = perf_counter_ns()
    result, owner = {"status":"fail","case":case,"started_ns":started}, None
    try:
        local,expected = fixture()
        reg = read(Path(local["REGISTRATION.json"]["path"]))
        gui = base.load_owner()
        gui.ASSET_SHAS = {local["before.blend"]["sha256"]:"Fengchi-v21-archived"}
        support = gui.prepare()
        identity = base.get_identity()
        put(folder / "SOURCE_IDENTITY.json",identity)
        owner = gui.Owned(folder / "native",local["before.blend"],support,
                          {"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        neutral(owner,folder)
        if case != "primary":
            test_scene = expected[case].read_text(encoding="utf8")
            base.gui_qa(owner,"PHYSICAL_CONTROL_FIXTURE",test_scene,folder)
            result["physical_fixture"] = pin(expected[case])
        result["fixture_ready_ns"] = perf_counter_ns()
        off = config(folder,owner,reg,identity,support,enable=False)
        with client(folder/"ordinary_disabled",off,identity) as unarmed:
            disabled = unarmed.rpc("tools/list",{})["tools"]
            require(disabled == expected["TOOLS"]["baseline"],"Unarmed ordinary tool catalog changed")
        cfg = config(folder,owner,reg,identity,support,enable=True)
        with client(folder/"ordinary",cfg,identity) as rpc:
            tools = rpc.rpc("tools/list",{})["tools"]
            (tool,) = [row for row in tools if row["name"]==TOOL]
            require([item for item in tools if item["name"]!=TOOL]==disabled and
                    {"view_preview","verify_delivery"} <= set(tool["inputSchema"]["properties"]["op"]["enum"]),
                    "R1 feedback is not discoverable through ordinary catalogue")
            put(folder/"TOOLS.json",{"normal":tools,"unarmed":disabled})
            if case == "primary":
                args, selected, light_evidence, images = stage(rpc,owner,folder,reg,expected)
            else:
                result["contact_control"] = physical_control(rpc,owner,folder,reg,case)
        owner_pid = owner.pid
        result["gui_closed"] = closed_owner(owner)
        owner = None
        phases = ["ordinary_disabled","ordinary"]
        if case == "primary":
            result["gui_closed_before_verification_ns"] = perf_counter_ns()
            with client(folder/"ordinary_reconnect",cfg,identity) as again:
                first, repeated, failed, restored = post_save(again,folder,args,selected,reg,owner_pid)
            result.update(saved=selected,first_verification=first,repeated_verification=repeated,
                          actual_failure_control=failed,restored_verification=restored,visuals=images,
                          light_evidence=light_evidence)
            phases.append("ordinary_reconnect")
        result.update(status="pass",asset=local,model_sessions=0,
                      client_sessions={k:pin(folder/k/"CLOSED.json") for k in phases})
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            try:
                result["gui_closed"] = closed_owner(owner)
            except Exception:
                result["gui_cleanup_failure"] = traceback.format_exc()
        result["ended_ns"] = perf_counter_ns()
        put(folder/"CALL_COSTS.json",{"calls":costs(folder),"full_wall_ns":result["ended_ns"]-started})
        put(folder/"RESULT.json",result)
    print(result["status"],flush=True)
    return result["status"]=="pass"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--case",choices=("primary","fail","unknown"),default="primary")
    cli = parser.parse_args()
    raise SystemExit(0 if run(cli.generation,cli.case) else 1)

