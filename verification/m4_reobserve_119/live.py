"""Open one fresh synthetic registration. No supplied target coordinates or host code."""
import argparse
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"m4_m6_current_point_113"
sys.path[:0] = [str(HERE),str(BASE)]
from fixture import decode_batch
from kit_acceptance import check_kit, templates, pin
from joint_fixture import checked, encode, need, path_hash, put, sha, MEASURE


def load(path):
    return json.loads(path.read_bytes())


def extra_template(site, root, current):
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost
    connector = BlenderMCPHost(site,port=12345)
    try:
        params = dict(deadline_ns=1,document_path_sha256=path_hash(current["path"]),
                      binding_sha256="a"*64,rays=[[0.,0.,.1,0.,0.,-1.,.2]]*8)
        text = connector._code("reobserve_registered_trace",params,"a"*32)
        lines = text.split("\n")
        lines[1] = "_request = _owner_request"
        template = "\n".join(lines).encode()
        need(b"exec(" not in template and b"zlib" not in template and b"reobserve_registered_trace" in template,
             "not_warm_only")
        compile(template,"<fixed-read>","exec",dont_inherit=True)
        decode_batch(encode(dict(type="execute_code",params=dict(code=text))),sha(template),current["path"])
        loc = root/"template-16.txt"
        with loc.open("xb") as fp:
            fp.write(template)
        return pin(loc)
    finally:
        connector.close()


def count(root):
    return len(list(root.glob("*/SENT.json")))


def run(args):
    bundle,root = args.bundle,args.directory
    before_open = time.perf_counter()
    cases = pin(args.cases)
    need(cases["sha256"]==args.sha and root.is_absolute(), "input_lock")
    manifest = load(bundle/"PACKAGE.json")
    kit = bundle/"kit"
    check_kit(kit,manifest["kit_sha256"])
    cert = load(bundle/"INSTALL_PIN.json")
    install = json.loads(checked(cert))
    need(install["kit_sha256"]==manifest["kit_sha256"],"wrong_install")
    site = Path(install["installation"]).resolve(strict=True)
    sys.path[:0] = [str(site),str(kit)]
    import owner_session, commission_current, reader, joint
    from joint_acceptance import blender
    from human_eye_plugin import observation_session
    from human_eye_plugin._strip_geometry import Unproved
    from human_eye_plugin.prepared_review import prepare_review
    from human_eye_plugin.reference_brief import review_brief
    from human_eye_plugin.blender_mcp_host import HostRemoteError
    for mod in (owner_session,commission_current,reader,joint):
        need(Path(mod.__file__).resolve().parent==kit,"shadowed_operator")
    need(Path(observation_session.__file__).resolve().parents[1]==site,"shadowed_install")
    row = json.loads(checked(cases))[args.name]
    binary = json.loads(checked(row["closed"]))["binary"]
    source = json.loads(checked(row["source"]))
    region = [0,0,32,32] if args.choice=="empty" else [144,144,496,496]
    root.mkdir()
    binding = commission_current.commission(root/"registration",source,
            capture=row["capture"],closed=row["closed"],installation=cert,
            focus_policy="assisted_grid",region_xyxy_px=region)
    work = root/"workspace"
    current = owner_session.stage_workspace(binding,work)
    session = "m4-only-119"
    cfg = owner_session._configuration(work,source,install,region,12345,session)
    spec = dict(session_id=session, registration={}, output_root=str(work/"delivery"),
                armed_input=current["path"],expected_input_sha256=current["sha256"],
                op=MEASURE,current_reference=cfg["local_refine"]["current_reference"])
    fixture = pin(HERE/"fixture.py")
    plan = dict(owner=binding,spec=spec,current=current,source_pin=cases,
                launcher=pin(Path(__file__)),fixture=fixture,base_fixture=pin(BASE/"joint_fixture.py"),
                entrypoint=pin(kit/"owner_session.py"),example=pin(kit/"joint.py"),
                templates=templates(site,root,current,spec), extra=extra_template(site,root,current),
                binary=binary, reload=args.reload, preset=args.choice, name=args.name)
    put(root/"PLAN.json",plan)

    setup = dict(binding_pin=binding,region_xyxy_px=region,intent="Check the selected current trace.")
    label = "C3" if args.choice=="empty" else args.choice
    prepared = prepare_review(owner_session=owner_session,**setup,format="mcp",preview="region",
                ask=lambda q:q.answer(dict(choice=label)),max_bytes=800000)
    put(root/"PREPARED.json",prepared.receipt())
    token = [object()]
    data = {}
    start = time.perf_counter()
    with blender(root,binary,fixture) as port:
        with observation_session.open_observation(prepared, **setup, workspace=work,
                host_port=port,session_id=session,generation=lambda:token[0]) as obs:
            value = review_brief(**obs.owner_args()).summary()
            need(value["read_only"] and value["writes"]==0 and not value["geometry_edit_authorized"],
                 "unexpected_write")
            original = obs.model_input(check_line=True, format="mcp")
            payload = json.loads(original.content[0]["text"])
            data.update(count_before=count(root), before=payload, calls=value["calls"],
                        base_bytes=original.input_bytes)
            put(root/"INITIAL.json",data)
            then = time.perf_counter()
            try:
                result = obs.reobserve()
            except HostRemoteError as exc:
                need(args.reload and "registered_trace_unavailable" in str(exc), "unexpected_rejection")
                data["rejected"] = "registered_trace_unavailable"
            else:
                need(not args.reload,"missed_reload")
                data.update(elapsed=time.perf_counter()-then, extra=result, after=count(root))
                expanded = obs.model_input(check_line=True,include_recheck=True,format="mcp",max_bytes=1024)
                data["full_bytes"] = expanded.input_bytes
                need(expanded.image_pixels==0 and expanded.input_bytes==len(encode(expanded.messages))
                     and json.loads(expanded.content[0]["text"]) == dict(payload,recheck=result),
                     "different_input")
                for _ in range(3):
                    need(obs.reobserve()==result and original.messages==obs.model_input(check_line=True).messages
                         and expanded.messages==obs.model_input(check_line=True,include_recheck=True).messages,
                         "changed_cached_reply")
                need(count(root)==data["after"]==data["count_before"]+result["host_requests"],
                     "extra_call")
                token[0] = object()
            for fn in (obs.reobserve,obs.facts,obs.model_input):
                try:
                    fn()
                except Unproved as error:
                    need(str(error)=="observation_expired","wrong_revocation")
                else:
                    raise ValueError("unrevoked")
    after = load(root/"AFTER.json")
    closed = load(root/"BLENDER_CLOSED.json")
    checked(current)
    data.update(seconds=time.perf_counter()-start, total_seconds=time.perf_counter()-before_open,
                host_calls=count(root), source=install["source_sha256"],writes=0)
    need(closed["exit_code"]==0 and not closed["forced"] and closed["pid"]==after["pid"]
         and after["requests"]==count(root)<=16 and not after["dirty"] and not after["auto_save"]
         and not (work/"STATE.json").exists() and not any((work/"delivery").iterdir()),"bad_exit")
    put(root/"RESULT.json",data)
    print(args.name, args.choice, data["host_calls"], data.get("extra",data.get("rejected")))


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode, "python_-IB_required")
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("bundle",type=Path)
    parser.add_argument("cases",type=Path)
    parser.add_argument("sha")
    parser.add_argument("name")
    parser.add_argument("choice",choices=("C3","A2","skip","empty"))
    parser.add_argument("directory",type=Path)
    parser.add_argument("--reload",action="store_true")
    run(parser.parse_args())
