"""One more dedicated control on a copy. An actual owner load_post event revokes old answers.

The standard fixture exits its listener after FINISH. The same Blender then
reopens the input file before process exit. No new scene RPC can be issued
during the post-reload cache checks.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"m4_m6_current_point_113"
sys.path[:0] = [str(HERE),str(BASE)]
import joint_fixture
from joint_fixture import need, put, checked


def read(path):
    return json.loads(path.read_bytes())


def child(root):
    import bpy
    from bpy.app.handlers import persistent
    plan = read(root/"PLAN.json")
    checked(plan["original_fixture"])
    joint_fixture.main(root)
    old = read(root/"AFTER.json")
    events = []

    @persistent
    def loaded(*_):
        scene = bpy.context.scene
        obj = scene.objects[plan["spec"]["current_reference"]["object_name"]]
        events.append(dict(pid=os.getpid(), file=bpy.data.filepath, scene=scene.session_uid,
                           obj=obj.session_uid, mesh=obj.data.session_uid))

    bpy.app.handlers.load_post.append(loaded)
    try:
        checked(plan["current"])
        bpy.ops.wm.open_mainfile(filepath=old["file"], load_ui=False, use_scripts=False)
        checked(plan["current"])
        need(len(events)==1 and bpy.data.filepath==old["file"] and not bpy.data.is_dirty,
             "failed_same_file_reopen")
        put(root/"LOAD.tmp", events[0])
        (root/"LOAD.tmp").rename(root/"LOAD.json")
        stop = time.monotonic()+12
        while not (root/"ACK").exists():
            need(time.monotonic()<stop,"owner_ack_expired")
            time.sleep(.02)
    finally:
        bpy.app.handlers.load_post.remove(loaded)


def wait(root, name, proc):
    limit = time.monotonic()+45.
    while not (root/name).is_file():
        need(proc.poll() is None and time.monotonic()<limit, "host_exit_or_timeout")
        time.sleep(.03)
    need(read(root/name)["pid"]==proc.pid, "wrong_pid")


def parent(bundle, previous, root):
    from kit_acceptance import pin, templates, check_kit
    manifest = read(bundle/"PACKAGE.json")
    kit = bundle/"kit"
    check_kit(kit,manifest["kit_sha256"])
    registration = read(previous/"PLAN.json")
    binding = registration["owner"]
    config = json.loads(checked(binding))
    installed = json.loads(checked(config["installation"]))
    need(installed["kit_sha256"] == manifest["kit_sha256"], "wrong_install")
    site = Path(installed["installation"])
    sys.path[:0] = [str(site),str(kit)]
    import owner_session, joint, reader
    from joint_acceptance import stop, FLAGS
    from human_eye_plugin.observation_session import open_observation, Unproved
    from human_eye_plugin.prepared_review import prepare_review
    from human_eye_plugin.reference_brief import review_brief
    for mod in (owner_session, joint, reader):
        need(Path(mod.__file__).resolve().parent==kit,"shadowed_kit")
    root.mkdir()
    work = root/"workspace"
    source = owner_session.stage_workspace(binding,work)
    spec = dict(registration["spec"])
    spec.update(armed_input=source["path"], output_root=str(work/"delivery"),
                session_id="reload-control")
    current = json.loads(checked(config["registration"]))["current"]
    cfg = owner_session._configuration(work, current, installed,
            spec["current_reference"]["region_xyxy_px"], 12345, spec["session_id"])
    spec["current_reference"] = cfg["local_refine"]["current_reference"]
    need(spec["expected_input_sha256"] == source["sha256"],"wrong_source")
    fixture = pin(Path(__file__))
    binary = read(previous.parent/"ACCEPTANCE.json")["blender"]
    checked(binary)
    plan = dict(current=source, owner=binding, spec=spec, launcher=fixture, fixture=fixture,
                original_fixture=pin(BASE/"joint_fixture.py"),example=pin(kit/"joint.py"),
                entrypoint=pin(kit/"owner_session.py"), templates=templates(site,root,source,spec))
    put(root/"PLAN.json",plan)
    opts = dict(binding_pin=binding, region_xyxy_px=spec["current_reference"]["region_xyxy_px"],
                intent="measure current only")
    pending = prepare_review(owner_session=owner_session, ask=lambda q:q.answer(dict(choice="C3")),
                             preview="region", format="mcp", **opts)
    args = [binary["path"],"--background","--factory-startup","--disable-autoexec",
            "--python-exit-code","17","--python",fixture["path"],"--",str(root)]
    generations = [object(),object()]

    def generation():
        # This private host is the only actor that may change the file.
        # No reading during reload. The new token is driven by load_post.
        return generations[int((root/"LOAD.json").exists())]

    def reject(fn):
        try:
            fn()
        except Unproved as exc:
            return str(exc)
        raise ValueError("unexpected_success")

    with (root/"BLENDER.log").open("xb") as log:
        started = time.perf_counter()
        proc = subprocess.Popen(args,cwd=root,creationflags=FLAGS,stdin=subprocess.DEVNULL,
                                stdout=log,stderr=subprocess.STDOUT)
        try:
            wait(root,"READY.json",proc)
            port = read(root/"READY.json")["port"]
            with open_observation(pending, generation=generation, workspace=work, host_port=port,
                                  session_id=spec["session_id"], **opts) as obs:
                brief = review_brief(**obs.owner_args())
                need(brief.summary()["status"]=="measured","no_observation")
                initial = obs.facts(check_line=True)
                need(initial["line"]["status"]=="visible" and obs.facts(check_line=True)==initial,
                     "missing_line")
                (root/"FINISH").touch(exist_ok=False)
                wait(root,"LOAD.json",proc)
                errors = [reject(fn) for fn in (obs.facts, obs.model_input, obs.owner_args)]
                need(proc.poll() is None and errors==["observation_expired"]*3,"not_invalidated")
        finally:
            (root/"FINISH").touch()
            (root/"ACK").touch(exist_ok=False)
            stop(proc,root/"BLENDER_CLOSED.json")
    old,new = read(root/"AFTER.json"),read(root/"LOAD.json")
    need(old["file"]==new["file"]==source["path"] and old["pid"]==new["pid"]==proc.pid and
         old["requests"]==15 and len(list(root.glob("[0-9][0-9]/SENT.json")))==15, "not_same_process")
    checked(source)
    put(root/"RESULT.json",dict(mode="profile", calls=[2,10], host_calls=15, installed=installed["source_sha256"],
            writes=0,response=pin(work/"PROFILE.json"), closed=read(root/"BLENDER_CLOSED.json"),
            context=pin(work/"CONTEXT.json"),region=pin(work/"REGION.json"),expect_empty=False))
    from check_kit_run import audit_kit
    report = audit_kit(root,"profile")
    summary = dict(status="passed", original_calls=[report["m4_calls"],report["m6_calls"]],
                   before=old, reload=new, denials=errors, seconds=time.perf_counter()-started)
    put(root/"INVALIDATION.json",summary)
    print(json.dumps(dict(status=summary["status"], same_pid=True, same_path=True, denials=errors,
                       changed_ids=[k for k in ("scene","obj","mesh") if old[k]!=new[k]])))


if __name__ == "__main__":
    if "--" in sys.argv:
        child(Path(sys.argv[sys.argv.index("--")+1]))
    else:
        need(sys.flags.isolated and sys.dont_write_bytecode, "isolation")
        parent(*(Path(s).resolve() for s in sys.argv[1:]))
