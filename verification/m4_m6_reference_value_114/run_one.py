"""Launch one operator-owned Blender and both installed, read-only MCP services."""
from pathlib import Path
import sys
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab import BOX, P113, load, save, pin, checked, require, check_install
sys.path.insert(0, str(P113))
from commission_current import commission
from joint_acceptance import blender
from joint_fixture import MEASURE
from kit_acceptance import templates
import owner_session


def run(request):
    started = time.perf_counter_ns()
    root = Path(request["out"])
    require(root.resolve(strict=True)==root and sys.flags.isolated and sys.dont_write_bytecode, "isolation")
    row = request["current"]
    current = load(row["source"])
    installation = request["installation"]
    site = check_install(installation)
    installed = load(installation)
    method = commission(root/"owner", current, capture=row["capture"], closed=row["closed"],
                        installation=installation,
                        focus_policy=None if request["policy"] == "chord" else request["policy"])
    folder = root/"workspace"
    work = owner_session.stage_workspace(method, folder)
    session = "current-recheck-114"
    spec = dict(session_id=session, registration={}, output_root=str(folder/"delivery"),
                armed_input=work["path"], expected_input_sha256=work["sha256"], op=MEASURE,
                current_reference=owner_session._configuration(folder, current, installed, BOX, 12345,
                                                               session)["local_refine"]["current_reference"])
    fixture = pin(P113/"joint_fixture.py")
    if "templates" not in request:
        sys.path.insert(0, str(site))
        fixed = templates(site, root, work, spec)
    else:
        fixed = request["templates"]
        for item in fixed:
            checked(item["pin"])
    save(root/"PLAN.json", dict(current=work,owner=method,spec=spec,launcher=pin(Path(__file__)),
            fixture=fixture,example=pin(P113/"joint.py"),entrypoint=pin(P113/"owner_session.py"),
            templates=fixed))
    with blender(root, request["binary"], fixture) as port:
        opened = time.perf_counter_ns()
        value = owner_session.review(binding_pin=method, workspace=folder, host_port=port,
                    region_xyxy_px=BOX, session_id=session, include_profile=True)
        measured = time.perf_counter_ns()-opened
    elapsed = time.perf_counter_ns()-started
    checked(work)
    closed = load(root/"BLENDER_CLOSED.json")
    start = load(root/"BEFORE.json")
    end = load(root/"AFTER.json")
    n = end.pop("requests")
    require(closed["pid"]==start["pid"]==load(root/"READY.json")["pid"] and
            closed["exit_code"]==0 and not closed["forced"] and start==end and
            not start["dirty"] and not start["auto_save"] and
            b"Blender quit" in (root/"BLENDER.log").read_bytes(),"unclean")
    wire=load(folder/"M6.json")
    m4=folder/"m4_actual"
    obs=load(m4/"OBSERVATION.json")
    live=load(m4/"LIVE.json")
    require(live["tool_calls"]==2 and live["selection"]==BOX and live["host_port"]==port,"wrong_live")
    require(wire["calls"]<=10 and len(wire["records"])==(wire["calls"]+2 if wire["calls"] else 0)
            and n<=15 and value["writes"]==0 and not value["geometry_edit_authorized"],"budget")
    if obs["status"]=="unknown":
        require(not wire["calls"] and value["status"]=="unknown" and
                obs["point"] is None and live["binding"] is None,"unexpected_fallback")
    else:
        require(obs["status"]=="observed" and n==5+wire["calls"] and
                obs["work"].get("policy","chord")==request["policy"], "missing_call")
        if value["status"]=="confirmed_current_point":
            require(len(value["profile"]["stations"])==5 and wire["calls"]==10,
                    "incomplete_profile")
    summary=dict(mode="profile", calls=[2,wire["calls"]], host_calls=n, writes=0, status=value["status"],
               m4=obs["status"],reason=value.get("reason"), m4_reason=obs.get("reason"),
               response=pin(folder/"PROFILE.json"), order=pin(root/"PLAN.json"),
               source=installed["source_sha256"], policy=request["policy"], pid=closed["pid"],
               port=port, review_ns=measured, elapsed_ns=elapsed)
    save(root/"RESULT.json",summary)
    print(summary["m4"], summary["status"], "host", n, "s", round(elapsed*1e-9,2),flush=True)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve(strict=True)
    req=load(path)
    require(pin(path)["sha256"]==sys.argv[2],"different_authorization")
    place=Path(req["out"])
    place.mkdir(exist_ok=False)
    try:
        run(req)
    except Exception as exc:
        save(place/"FAILURE.json",dict(error=str(exc),trace=traceback.format_exc()))
        raise
