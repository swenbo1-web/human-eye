"""Exercise optional numeric delivery in a fresh private 115 session using the 114 owner protocol."""
from pathlib import Path
import json
import sys
import time

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / "m4_m6_current_point_113"
sys.path.insert(0, str(KIT))
from kit_acceptance import checked, check_kit, need, pin, put, sha, templates, MEASURE


def check_close(output, measured):
    closed = json.loads((output/"BLENDER_CLOSED.json").read_bytes())
    before = json.loads((output/"BEFORE.json").read_bytes())
    after = json.loads((output/"AFTER.json").read_bytes())
    obs = json.loads((output/"workspace"/"m4_actual"/"OBSERVATION.json").read_bytes())
    calls = measured["calls"]
    need(calls["m4"] == 2 and calls["m6"] in (0, 2, 10), "unexpected_business_count")
    # A result with no point cannot trigger a private point handoff.
    empty = obs["status"] == "unknown"
    need(not empty or (obs["point"] is None and calls["m6"] == 0), "unexpected_fallback")
    expected = (4 if empty else 5) + calls["m6"]
    need(closed["exit_code"] == 0 and not closed["forced"] and before["pid"] == closed["pid"]
         and after == dict(before, requests=expected), "changed_scene_or_unclean_exit")
    need(not measured["writes"] and not measured["geometry_edit_authorized"], "unexpected_authority")
    return closed, after, calls


def run(raw, key, output):
    need(sha(raw) == key and output.is_absolute(), "untrusted_plan")
    plan = json.loads(raw)
    bundle = Path(plan["kit"]).resolve(strict=True)
    meta, _, _ = check_kit(bundle, plan["kit_sha256"])
    installed = json.loads(checked(plan["installation"]))
    need(installed["kit_sha256"] == plan["kit_sha256"]
         and installed["source_sha256"] == meta["source_sha256"], "invalid_build")
    site = Path(installed["installation"]).resolve(strict=True)
    sys.path[:0] = [str(bundle), str(site)]
    import commission_current
    import owner_session
    import joint
    import reader
    for module in (commission_current, owner_session, joint, reader):
        need(Path(module.__file__).resolve().parent == bundle, "wrong_kit")
    from joint_acceptance import blender
    from human_eye_plugin.reference_owner import review_region
    from human_eye_plugin.reference_footprint import Scope
    from human_eye_plugin.surface_reference import ReferenceIntent

    source = json.loads(checked(plan["current"]))
    current = source["current"]
    output.mkdir(exist_ok=False)
    started = time.perf_counter()
    region = plan["region"]
    provider = owner_session
    commissioning = {}
    if plan["mode"] == "assisted_horizontal":
        commissioning["region_xyxy_px"] = region

        def choose(menu, png_bytes):
            need(png_bytes == checked(current["views"]["front"]["file"]), "wrong_input_photo")
            cells = menu["rows"]
            need(len(cells) == 3 and all(len(row) == 3 for row in cells), "invalid_menu")
            cell = plan["selection"]
            choice = "skip" if cell == "skip" else cells[cell[0]][cell[1]]
            decision = {"menu_id": menu["menu_id"], "choice": choice}
            put(output/"CHOICE.json", dict(menu=menu, response=decision, photo_sha256=sha(png_bytes)))
            return decision

        provider = owner_session.assisted(choose)
    binding = commission_current.commission(output/"registration", current,
        capture=source["capture"], closed=source["closed"], installation=plan["installation"],
        focus_policy=plan["mode"], **commissioning)
    work = output/"workspace"
    copy = owner_session.stage_workspace(binding, work)
    session = "owner-115"
    settings = owner_session._configuration(work,current,installed,region,12345,session)
    spec = dict(session_id=session, registration={}, output_root=str(work/"delivery"),
                armed_input=copy["path"], expected_input_sha256=copy["sha256"], op=MEASURE,
                current_reference=settings["local_refine"]["current_reference"])
    fixture = pin(KIT/"joint_fixture.py")
    put(output/"PLAN.json", dict(current=copy, owner=binding, spec=spec, launcher=pin(Path(__file__)),
        fixture=fixture, example=pin(bundle/"joint.py"), entrypoint=pin(bundle/"owner_session.py"),
        templates=templates(site, output, copy, spec), owner_plan_sha256=key))
    paired = None
    if plan.get("reference") is not None:
        paired = dict(plan["reference"])
        paired["intent"] = ReferenceIntent(**paired["intent"])
        obj = paired["scope"]
        paired["scope"] = Scope(**{k:tuple(v) if k in ("region","licensed","held") else v
                                   for k,v in obj.items()})
    options = {"include_numbers": True} if plan["numbers"] else {}
    with blender(output,plan["blender"],fixture) as port:
        measured = review_region(owner_session=provider,binding_pin=binding,workspace=work,
                                 host_port=port,region_xyxy_px=region,session_id=session,
                                 include_profile=plan["profile"], paired=paired, **options)
    checked(copy)
    closed, after, calls = check_close(output, measured)
    result = dict(kit_sha256=plan["kit_sha256"], source_sha256=installed["source_sha256"],
                  installed=installed["installed"], calls=calls, requests=after["requests"],
                  elapsed_s=time.perf_counter()-started, closed=closed, response=pin(work/"REGION.json"),
                  context=measured["current"]["status"], measurement=measured["current"].get("measured"),
                  comparison=(measured["reference"] or {}).get("status"),
                  reason=(measured["reference"] or {}).get("reason"), writes=measured["writes"])
    need(("numbers" in measured) == plan["numbers"], "wrong_numeric_delivery")
    if plan["numbers"]:
        payload = measured["numbers"]
        need(payload["read_only"] and not payload["trial_authorized"] and
             not payload["geometry_edit_authorized"] and payload["writes"] == 0, "capabilities")
        put(output/"NUMBERS.json", payload)
        result["numbers"] = pin(output/"NUMBERS.json")
        result["number_status"] = payload["status"]
    put(output/"RESULT.json",result)
    print(json.dumps(result))


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==4,
         "python -IB live_numbers.py PLAN PLAN_SHA256 NEW_ABSOLUTE_OUTPUT")
    run(Path(sys.argv[1]).read_bytes(),sys.argv[2],Path(sys.argv[3]))
