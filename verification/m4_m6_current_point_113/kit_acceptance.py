"""Exercise the relocated operator kit using an owner-provided development plan.

This program never accepts a point. It reads the current registration and
launches the private two-command Blender fixture from this source checkout.
"""
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from setup_owner import check_kit
from joint_fixture import CAPTURE, REFINE, MEASURE, checked, decode, encode, path_hash, put, need, sha


def pin(path):
    raw = path.read_bytes()
    return dict(path=str(path.resolve(strict=True)), bytes=len(raw), sha256=sha(raw))


def templates(site, root, work, spec):
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost

    host = BlenderMCPHost(site, port=12345)
    batches = []
    try:
        host.enable_local_refine(current_reference=True)
        for index in (1, 2, 6, 7):
            warm = index in (2, 7)
            command = CAPTURE if index <= 5 else REFINE
            host._resident_ready = host._local_refine_ready = warm
            deadline = time.perf_counter_ns() + 10_000_000_000
            params = dict(document_path_sha256=path_hash(work["path"]), deadline_ns=deadline)
            if command == REFINE:
                xy = spec["current_reference"]["region_xyxy_px"][:2] if warm else None
                params = dict(spec=dict(spec, pixel=xy, deadline_ns=deadline))
            code = host._code(command, params, "a"*32)
            text = code.split("\n")
            text[1] = "_request = _owner_request"
            raw = "\n".join(text).encode()
            compile(raw, "<verified-host>", "exec", dont_inherit=True)
            target = root/("template-%02d.txt" % index)
            with target.open("xb") as out:
                out.write(raw)
            check = encode(dict(type="execute_code", params=dict(code=code)))
            need(decode(check, spec, {sha(raw): (command, warm)}, index)[0] == sha(raw), "template")
            batches.append(dict(command=command, warm=warm, pin=pin(target)))
    finally:
        host.close()
    return batches


def run(plan_file, plan_sha, kit_root, kit_sha, install_pin, root, mode, *, context=False,
        expect_empty=False, choose=None, numbers=False, read_region=None, before_open=None):
    started = time.perf_counter_ns()
    raw = plan_file.read_bytes()
    need(sha(raw) == plan_sha and mode in ("primary", "profile") and root.is_absolute(), "bad_plan")
    need(not expect_empty or context, "expected_context")
    plan = json.loads(raw)
    owner = json.loads(checked(plan["binding"]))
    registration = json.loads(checked(owner["registration"]))
    legacy = registration.get("schema") == "m4.current_registration.v1" and "focus_policy" not in registration
    fixed = (registration.get("schema") == "m4.current_registration.v2" and
             registration.get("focus_policy") == "horizontal_center")
    guided = ((registration.get("schema"), registration.get("focus_policy")) in
              (("m4.current_registration.v3", "assisted_horizontal"), ("m4.current_registration.v4", "assisted_grid"))
              and registration.get("region_xyxy_px") == plan["region"])
    need((legacy or fixed or guided) and guided == (callable(choose) or callable(before_open)),
         "invalid_owner_policy")
    if before_open is not None:
        need(guided and choose is None and read_region is None and context and numbers and mode == "profile",
             "unexpected_preparation")
    need(not numbers or context, "missing_context")
    current = registration["current"]
    bundle, _, _ = check_kit(kit_root, kit_sha)
    for filename in ("reader.py", "joint.py", "owner_session.py", "commission_current.py"):
        need((kit_root/filename).read_bytes() == (HERE/filename).read_bytes(), "unexpected_kit_code")
    installed = json.loads(checked(install_pin))
    need(installed["kit_sha256"] == kit_sha and installed["source_sha256"] == bundle["source_sha256"],
         "different_installation")
    sys.path.insert(0, str(kit_root))
    import commission_current
    import owner_session
    import joint
    import reader
    for module in (commission_current, owner_session, joint, reader):
        need(Path(module.__file__).resolve().parent == kit_root, "did_not_load_relocated_code")
    from joint_acceptance import blender
    root.mkdir(exist_ok=False)
    method = commission_current.commission(root/"registration", current,
        capture=registration["capture"], closed=registration["closed"], installation=install_pin,
        focus_policy=registration.get("focus_policy"), region_xyxy_px=registration.get("region_xyxy_px"))
    folder = root/"workspace"
    work = owner_session.stage_workspace(method, folder)
    site = Path(installed["installation"]).resolve(strict=True)
    sys.path.insert(0, str(site))
    session = "owner-"+mode
    region = plan["region"]
    spec = dict(session_id=session, registration={}, output_root=str(folder/"delivery"),
                armed_input=work["path"], expected_input_sha256=work["sha256"],
                op=MEASURE, current_reference=owner_session._configuration(
                    folder, current, installed, region, 12345, session)["local_refine"]["current_reference"])
    fixture = pin(HERE/"joint_fixture.py")
    put(root/"PLAN.json", dict(current=work, owner=method, spec=spec, launcher=pin(Path(__file__)),
                               fixture=fixture, example=pin(kit_root/"joint.py"),
                               entrypoint=pin(kit_root/"owner_session.py"),
                               templates=templates(site, root, work, spec)))
    if before_open is not None:
        read_region = before_open(owner_session=owner_session, binding_pin=method, region_xyxy_px=region)
        need(callable(read_region), "missing_preparation")
    before_host = time.perf_counter_ns()
    with blender(root, plan["blender"], fixture) as port:
        opened = time.perf_counter_ns()
        args = dict(binding_pin=method, workspace=folder, host_port=port,
                    region_xyxy_px=region, session_id=session, include_profile=mode == "profile")
        operator = owner_session.assisted(choose) if choose is not None else owner_session
        if context:
            from human_eye_plugin.reference_owner import review_region
            if numbers:
                args["include_numbers"] = True
            read = review_region if read_region is None else read_region
            value = read(owner_session=operator, paired=None, **args)
            need(value["read_only"] and value["writes"] == 0 and not value["geometry_edit_authorized"]
                 and value["reference"] is None and not (folder/"STUDY.json").exists(),
                 "unexpected_history_or_write")
            answer = json.loads((folder/"PROFILE.json").read_bytes())
        else:
            answer = operator.review(**args)
        measured = time.perf_counter_ns()-opened
    closed_at = time.perf_counter_ns()
    elapsed = closed_at-started
    checked(work)
    process = json.loads((root/"BLENDER_CLOSED.json").read_bytes())
    before = json.loads((root/"BEFORE.json").read_bytes())
    after = json.loads((root/"AFTER.json").read_bytes())
    m6 = json.loads((folder/"M6.json").read_bytes())
    m4 = json.loads((folder/"m4_actual"/"LIVE.json").read_bytes())
    if expect_empty is None and context:
        obs = json.loads((folder/"m4_actual"/"OBSERVATION.json").read_bytes())
        expect_empty = obs["status"] == "unknown"
    expected_calls = 0 if expect_empty else (10 if mode == "profile" else 2)
    if numbers:
        report = value["numbers"]
        need(report["schema"] == "m6.surface_numbers.v1" and report["read_only"] is True
             and report["trial_authorized"] is report["geometry_edit_authorized"] is False
             and report["reference"] is report["estimate"] is None and report["writes"] == 0
             and (report["current"] is None) == expect_empty
             and report["status"] == ("unknown" if expect_empty else "measured"), "number_scope")
    if context:
        need(value["calls"] == {"m4": 2, "m6": expected_calls} and
             len(value["current"]["stations"]) == expected_calls // 2, "different_context")
    need(m4["tool_calls"] == 2 and m6["calls"] == expected_calls and
         answer["status"] == ("unknown" if expect_empty else "confirmed_current_point")
         and answer["writes"] == 0 and ("profile" in answer) == (expected_calls == 10), "different_counts")
    need(process["exit_code"] == 0 and not process["forced"] and before["pid"] == process["pid"]
         and after == dict(before, requests=4 if expect_empty else 5+expected_calls), "closing")
    summary = dict(mode=mode, installed=installed["source_sha256"], calls=[2, m6["calls"]],
                   host_calls=after["requests"], review_seconds=measured*1e-9, seconds=elapsed*1e-9,
                   response=pin(folder/"PROFILE.json"), closed=process, writes=answer["writes"])
    if context:
        summary.update(context=pin(folder/"CONTEXT.json"), region=pin(folder/"REGION.json"),
                       expect_empty=expect_empty)
    if before_open is not None:
        summary.update(before_host_seconds=(before_host-started)*1.e-9,
                       host_window_seconds=(closed_at-before_host)*1.e-9)
    put(root/"RESULT.json", summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and sys.argv[9:] in ([], ["context"], ["empty"]),
         "owner_arguments")
    install_receipt = Path(sys.argv[5]).read_bytes()
    need(sha(install_receipt) == sys.argv[6], "untrusted_installation")
    run(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]).resolve(strict=True),
        sys.argv[4], json.loads(install_receipt), Path(sys.argv[7]), sys.argv[8],
        context=len(sys.argv) == 10, expect_empty=sys.argv[9:] == ["empty"])
