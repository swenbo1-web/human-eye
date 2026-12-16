"""No-primary development control. Use only the analytic surface and a clear margin.

The operator still provides a valid historical source. The ordinary current
reader must do no handoff, issue no M6 point query and create no history study.
"""
from pathlib import Path
from io import BytesIO
from hashlib import sha256
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/"m4_m6_current_point_113")]
from kit_acceptance import checked, check_kit, need, pin, put, templates, MEASURE
from check_acceptance import no_authority, read, unpack, verify_host


def run(parent, output):
    parent = parent.resolve(strict=True)
    lock = read(parent/"PLAN_LOCK.json")
    approved = lock["plans"]["toward"]
    job = unpack(approved)
    box = [0,0,32,32]
    source = unpack(job["current"])
    current = source["current"]
    view = current["views"]["front"]
    matrix = np.asarray(view["world_camera"])
    with np.load(BytesIO(checked(current["native"])), allow_pickle=False) as f:
        camera = (f["world"]-matrix[:3,3])@matrix[:3,:3]
    width, height = view["full_resolution"]
    min_pixel_y = height/2 - max(camera[:,1])*height/view["scale"]
    need(min_pixel_y > box[3] and width == height == 640 and not view["crop"], "margin_not_empty")
    bundle = Path(job["kit"]).resolve(strict=True)
    checked(job["blender"])
    meta, _, _ = check_kit(bundle, job["kit_sha256"])
    install = unpack(job["installation"])
    site = Path(install["installation"]).resolve(strict=True)
    need(install["kit_sha256"] == job["kit_sha256"]
         and install["source_sha256"] == meta["source_sha256"], "wrong_kit")
    sys.path[:0] = [str(bundle), str(site)]
    import commission_current
    import owner_session
    import reader
    import joint
    for module in (commission_current, owner_session, joint, reader):
        need(Path(module.__file__).resolve().parent == bundle, "wrong_module")
    from joint_acceptance import blender
    from human_eye_plugin.reference_owner import review_region
    from human_eye_plugin.reference_footprint import Scope
    from human_eye_plugin.surface_reference import ReferenceIntent

    output.mkdir(exist_ok=False)
    ref = job["reference"]
    scope = dict(ref["scope"], region=box)
    key = sha256(json.dumps(scope,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()
    put(output/"LOCK.json", dict(script=pin(Path(__file__)), source=approved, box=box,
            policy="horizontal_center", expected="no_dispatch", min_y=float(min_pixel_y),
            reference=ref["registration"], scope=scope, scope_sha256=key))
    paired = dict(registration=ref["registration"], intent=ReferenceIntent(**ref["intent"]),
                  scope_sha256=key, scope=Scope(**{k:tuple(v) if isinstance(v,list) else v
                                                 for k,v in scope.items()}))
    binding = commission_current.commission(output/"registration", current, capture=source["capture"],
            closed=source["closed"], installation=job["installation"],focus_policy="horizontal_center")
    workspace = output/"workspace"
    copy = owner_session.stage_workspace(binding, workspace)
    session = "empty-control-114"
    settings = owner_session._configuration(workspace,current,install,box,12345,session)
    spec = dict(session_id=session, registration={}, output_root=str(workspace/"delivery"),
                armed_input=copy["path"], expected_input_sha256=copy["sha256"], op=MEASURE,
                current_reference=settings["local_refine"]["current_reference"])
    fixture = pin(HERE.parent/"m4_m6_current_point_113/joint_fixture.py")
    plan = dict(current=copy, owner=binding, spec=spec, fixture=fixture,
                templates=templates(site,output,copy,spec))
    put(output/"PLAN.json", plan)
    with blender(output,job["blender"],fixture) as port:
        result = review_region(owner_session=owner_session,binding_pin=binding,workspace=workspace,
            host_port=port,region_xyxy_px=box,session_id=session,include_profile=True,paired=paired)
    checked(copy)
    audit(output)


def audit(output):
    plan = read(output/"PLAN.json")
    root = output/"workspace"
    real = root/"m4_actual"
    lock = read(output/"LOCK.json")
    method = unpack(plan["owner"])
    reg = unpack(method["registration"])
    need(reg["schema"]=="m4.current_registration.v2"
         and reg["focus_policy"]==lock["policy"]=="horizontal_center","wrong_policy")
    checked(plan["current"])
    pins = read(real/"OWNER_STDOUT.json")
    seal = unpack(pins["seal"])
    live = unpack(pins["live"])
    obs = unpack(pins["observation"])
    need(seal["method"]==plan["owner"] and all(pins[k]==seal[k] for k in ("observation","live"))
         and obs["status"]=="unknown" and obs["point"] is None
         and obs["current"]==reg["current"] and live["selection"]==lock["box"]
         and live["tool_calls"]==2 and live["binding"] is None and live["evidence_sha256"] is None
         and live["elapsed_ns"]["handoff"]==0,"unexpected_primary")
    for rpc in live["rpc"]:
        checked(rpc)
    before,after = [read(output/f) for f in ("BEFORE.json","AFTER.json")]
    host = json.loads(json.loads((output/"01/RX.bin").read_bytes())["result"]["result"]
                      .removeprefix("HUMAN_EYE_BLENDER_MCP:"))["result"]
    need(0<after["requests"]<5 and not before["dirty"] and
         after==dict(before,requests=after["requests"]), "unexpected_host")
    verify_host(output, plan, host, {}, expected=after["requests"])
    close = read(output/"BLENDER_CLOSED.json")
    need(close["pid"]==before["pid"] and not close["forced"] and close["exit_code"]==0, "host_exit")
    result = read(root/"REGION.json")
    wire = read(root/"M6.json")
    for item in (live, obs, seal, result, read(root/"PROFILE.json"), read(root/"CONTEXT.json")):
        no_authority(item)
    need(result["calls"]==dict(m4=2,m6=0) and result["reference"] is None and
         result["current"]["status"]=="unknown" and not result["current"]["stations"]
         and wire["calls"]==0 and not wire["records"] and not (root/"STUDY.json").exists()
         and not (root/"STATE.json").exists() and not any((root/"delivery").iterdir()),"dispatch")
    outcome=dict(calls=result["calls"], m4=obs["reason"],m6=result["current"]["reason"],
                 host=after["requests"], history_study=False, writes=0,
                 min_projected_y=lock["min_y"], box=lock["box"])
    put(output/"CHECKED.json",outcome)
    print(json.dumps(outcome))


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode,"isolated_python")
    run(Path(sys.argv[1]),Path(sys.argv[2]).resolve())
