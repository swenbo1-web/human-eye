"""Run one 116 development review in a new private Blender and relocated kit."""
import base64
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / "m4_m6_current_point_113"
sys.path.insert(0, str(KIT))
from kit_acceptance import checked, check_kit, need, pin, put, sha, templates, MEASURE


def packed(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf8")


def pages(view):
    return {"summary": view.summary(), **{k: view.detail(k) for k in ("stations", "reference", "limits")}}


def run(raw, key, out):
    started = time.perf_counter()
    need(sha(raw) == key and out.is_absolute(), "untrusted_plan")
    plan = json.loads(raw)
    kit = Path(plan["kit"]).resolve(strict=True)
    meta, _, _ = check_kit(kit, plan["kit_sha256"])
    installed = json.loads(checked(plan["installation"]))
    site = Path(installed["installation"]).resolve(strict=True)
    need(installed["kit_sha256"] == plan["kit_sha256"]
         and installed["source_sha256"] == meta["source_sha256"], "invalid_build")
    sys.path[:0] = [str(kit), str(site)]
    import commission_current
    import owner_session
    import joint
    import reader
    from joint_acceptance import blender
    from human_eye_plugin import reference_brief, reference_owner
    from human_eye_plugin.reference_footprint import Scope
    from human_eye_plugin.surface_reference import ReferenceIntent
    for mod in (commission_current, owner_session, joint, reader):
        need(Path(mod.__file__).resolve().parent == kit, "wrong_kit")
    for mod in (reference_owner, reference_brief):
        need(Path(mod.__file__).resolve().parent.parent == site, "wrong_runtime")

    out.mkdir()
    reg = json.loads(checked(plan["current"]))
    cur, box, mode = reg["current"], plan["region"], plan["mode"]
    assisted = mode in ("assisted_horizontal", "assisted_grid")

    if mode == "assisted_grid":
        from human_eye_plugin.photo_choice import photo_choice

        def answer(q):
            # Deterministic verification callback. No external provider receives this photo.
            text, image = q.content
            raw = base64.b64decode(image["data"], validate=True)
            need(raw == checked(cur["views"]["front"]["file"]), "changed_question_photo")
            value = {"choice": {"center": "C3", "skip": "skip", "offset": "C5"}[plan["selection"]]}
            put(out/"QUESTION.json", dict(prompt=json.loads(text["text"]), schema=q.output_schema,
                   response=value, photo_sha256=sha(raw), model_calls=0))
            return q.answer(value)

        selector = photo_choice(answer, intent="核对指定测线", format="mcp")

    def choose(menu, png):
        need(png == checked(cur["views"]["front"]["file"]), "wrong_photo")
        rows = menu["rows"]
        n = 3 if mode == "assisted_horizontal" else 5
        need(len(rows) == n and all(len(row) == n for row in rows), "wrong_menu")
        pick = plan["selection"]
        cell = "skip" if pick == "skip" else rows[n//2][n-1 if pick == "offset" else n//2]
        expected = {"menu_id": menu["menu_id"], "choice": cell}
        choice = selector(menu, png) if mode == "assisted_grid" else expected
        need(choice == expected, "choice_echo")
        put(out/"CHOICE.json", dict(menu=menu, response=choice, photo_sha256=sha(png)))
        return choice

    owner = owner_session.assisted(choose) if assisted else owner_session
    binding = commission_current.commission(out/"registration", cur, capture=reg["capture"],
                 closed=reg["closed"], installation=plan["installation"],
                 focus_policy=mode, region_xyxy_px=box if assisted else None)
    work, session = out/"workspace", "owner-116"
    copy = owner_session.stage_workspace(binding, work)
    settings = owner_session._configuration(work, cur, installed, box, 12345, session)
    spec = dict(session_id=session, registration={}, output_root=str(work/"delivery"),
                armed_input=copy["path"], expected_input_sha256=copy["sha256"], op=MEASURE,
                current_reference=settings["local_refine"]["current_reference"])
    fixture = pin(KIT/"joint_fixture.py")
    put(out/"PLAN.json", dict(current=copy, owner=binding, spec=spec, launcher=pin(Path(__file__)),
        fixture=fixture, example=pin(kit/"joint.py"), entrypoint=pin(kit/"owner_session.py"),
        templates=templates(site, out, copy, spec), owner_plan_sha256=key))
    paired = plan["reference"]
    if paired is not None:
        paired["intent"] = ReferenceIntent(**paired["intent"])
        paired["scope"] = Scope(**{k: tuple(v) if k in ("region","licensed","held") else v
                                   for k,v in paired["scope"].items()})

    view, sizes = None, {}
    with blender(out, plan["blender"], fixture) as port:
        options = dict(owner_session=owner, binding_pin=binding, workspace=work, host_port=port,
                       region_xyxy_px=box, session_id=session, include_profile=plan["profile"], paired=paired)
        t0 = time.perf_counter()
        if plan["name"] == "default":
            reference_owner.review_region(**options)
        elif plan["name"] == "numbers":
            reference_owner.review_region(include_numbers=True, **options)
        else:
            view = reference_brief.review_brief(**options)
        elapsed = time.perf_counter()-t0
        if view is not None:
            start = time.perf_counter_ns()
            head = view.summary()
            cost = time.perf_counter_ns() - start
            public = pages(view)
            need(head == public["summary"], "changed_summary")
            sizes = {k: len(packed(v)) for k, v in public.items()}
            put(out/"PAGES.json", public)
    checked(copy)
    spent = time.perf_counter() - started
    result = json.loads((work/"REGION.json").read_bytes())
    calls = result["calls"]
    before, after, closed = [json.loads((out/(s+".json")).read_bytes())
                             for s in ("BEFORE", "AFTER", "BLENDER_CLOSED")]
    need(calls["m4"] == 2 and calls["m6"] in (0, 2, 10), "unexpected_count")
    n = 4 if plan["selection"] == "skip" else 5
    need(closed["exit_code"] == 0 and not closed["forced"] and before["pid"] == closed["pid"]
         and after == dict(before, requests=n+calls["m6"]), "changed_scene_or_unclean_exit")
    need(not result["writes"] and not result["geometry_edit_authorized"]
         and not (work/"STATE.json").exists() and not any((work/"delivery").iterdir()), "unexpected_write")
    need(("numbers" in result) == (plan["name"] != "default"), "default_changed")
    record = dict(calls=calls, requests=after["requests"], elapsed_s=spent, review_s=elapsed,
                  closed=closed, bytes=sizes, response=pin(work/"REGION.json"), writes=result["writes"])
    if "numbers" in result:
        record["bytes"]["numbers"] = len(packed(result["numbers"]))
    if view is not None:
        need(pages(view) == public and head["calls"] == calls, "inconsistent_snapshot")
        record["summary_ns"] = cost
        for name, action in (("head", view.summary), ("all_pages", lambda: pages(view))):
            t0 = time.perf_counter_ns()
            for _ in range(100):
                action()
            record[name + "_ns_per_call"] = (time.perf_counter_ns()-t0)/100
    put(out/"RESULT.json", record)
    print(plan["name"], calls, sizes)


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) == 4,
         "python -IB live.py PLAN PLAN_SHA NEW_OUTPUT")
    run(Path(sys.argv[1]).read_bytes(), sys.argv[2], Path(sys.argv[3]))
