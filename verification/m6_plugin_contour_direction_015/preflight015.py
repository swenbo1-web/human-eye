"""Exercise the real read-only App Server, broker and Blender path without turns."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import secrets
import traceback

from runtime015 import (BROKER, CONTRACT, CYCLE, HERE, MODE, PUBLIC, RUNTIME, TOOLS, check, client, configure,
                        core, ctl, load, need, now, pin, prepare_gui, public_schedule, read, save)


CONTOUR = "find_reference_contour"
REVERSE = {"p03", "p04"}
AUDIT = load("contour_direction_015_use_013_evidence", core.EVIDENCE)
exact = client.verify_numeric.__globals__["exact_service"]


def call(state, label, tool, args):
    app, thread, records = state
    reply = client.invoke(app, thread, tool, args, records)
    instance = AUDIT.owned_instance(app.folder / "server")
    job, body, pngs, text_bytes = exact(instance, records[-1])
    index = len(records)
    packet = {"label": label, "name": tool, "index": index, "arguments": args,
              "error": bool(reply.get("isError")), "status": body.get("status"), "reason": body.get("reason"),
              "job": str(job), "app": pin(app.folder / f"CLIENT_ACTION_{index:02}.json"),
              "request": pin(job / "MCP_REQUEST.json"), "reply": pin(job / "MCP_REPLY_META.json"),
              "text_bytes": text_bytes, "image_bytes": [len(raw) for raw in pngs],
              "images": [{"sha256": sha256(raw).hexdigest(), "bytes": len(raw)} for raw in pngs],
              "wall_ns": records[-1]["end_ns"] - records[-1]["begin_ns"]}
    return packet, body


def observe(state, case, arm, owner):
    initial, brief = call(state, "initial", CONTOUR, {})
    target = "unknown" if case in {"occlusion", *REVERSE} else (
        "no_change" if case == "normal" else "local_deviation")
    need(not initial["error"] and brief["status"] == target and not initial["images"]
         and "proposal" not in brief and brief.get("source") and brief.get("evidence_ref"),
         f"Initial status or source differs from the fixed {case} check")
    if case == "occlusion":
        need("occluded" in brief["reason"], "Occlusion does not explain the actual unknown")
    if case in REVERSE:
        need(brief["reason"] == "single_front_view_does_not_support_recess_reconstruction" and not brief.get("focus"),
             "Existing geometry reconstruction unknown did not stay intact")
    want_images = case not in {"occlusion", *REVERSE}
    detail, full = call(state, "detail", CONTOUR,
                        {"evidence_ref": brief["evidence_ref"], "include_images": want_images})
    need(not detail["error"] and full["status"] == target and full["source"] == brief["source"]
         and full["evidence_ref"] == brief["evidence_ref"]
         and full.get("evidence_context") == "snapshot_at_the_recorded_version"
         and full.get("version", {}).get("scope") == "initial_scene_snapshot"
         and len(detail["images"]) == (4 if case == "normal" else 2 * want_images),
         "Explicit evidence must resolve to the same original observation and image scope")
    location = Path(initial["job"]) / "contour"
    native = pin(location / "BLENDER_RESULT.json")
    scene = read(check(native))
    need(scene["owned_blender_pid"] == owner.pid and scene["source_sha256"] == brief["source"]["source_sha256"]
         and scene["status"] == target, "Direction was not generated from this live Blender source")
    measured = location / "DIRECTION.json"
    facts = {"initial": initial, "detail": detail, "brief": brief, "detail_focus": full.get("focus"),
             "native_result": native, "direction": pin(measured) if measured.is_file() else None,
             "initial_scope": full["version"], "initial_camera": full["camera"]}
    if case not in {"normal", "occlusion"}:
        expected = read(check(facts["direction"]))
        need(expected["measurement"]["status"] == "observed"
             and all(expected[key] == 0 for key in ("extra_scene_reads", "extra_geometry_expansions", "extra_renders")),
             "Direction facts are unqualified or use extra native work")
        if arm == "A":
            if case in REVERSE:
                need(all("correction_sign" in item["ranked_candidate_regions"][0] for item in (brief, full)),
                     "Original ranked output did not retain the old direction field")
            else:
                need(all("direction" in item["focus"] and "horizontal_comparison" not in item["focus"]
                         for item in (brief, full)), "Old focus output was not retained")
        else:
            scopes = [item["ranked_candidate_regions"][0] if case in REVERSE else item["focus"]
                      for item in (brief, full)]
            need(all(row.get("horizontal_comparison") == expected["measurement"]
                     and "direction" not in row and "correction_sign" not in row for row in scopes),
                 "First read and same-ref detail do not report the same observed relationship")
    else:
        need(not measured.exists() and not brief.get("focus") and not full.get("focus"),
             "Normal or occluded evidence synthesized a direction")
    return facts


def numeric(state, camera, pid, fixture):
    """Same real full RGBA and native arrays as the actual programmable model route."""
    import numpy as np

    offset = len(state[2])
    reference, _ = call(state, "shared_reference", "blender_reference", {})
    current, inventory = call(state, "shared_render", "blender_scene", {"image": True})
    mesh = max(inventory["current_meshes"], key=lambda row: row["vertices"])["name"]
    program, _ = call(state, "shared_rgba_numeric", "blender_compute", {"mesh": mesh, "code": client.CODE})
    instance = AUDIT.owned_instance(state[0].folder / "server")
    raw = [exact(instance, item) for item in state[2][offset:]]
    (ref_job, ref_body, ref_png, _), (_, scene_body, cur_png, _), (job, outcome, extra, _) = raw
    need(len(ref_png) == len(cur_png) == 1 and not extra and outcome["status"] == "completed"
         and outcome["error"] is None and sha256(ref_png[0]).hexdigest() == fixture["reference"]["sha256"],
         "Actual registered reference PNG or the bounded geometry reply changed")
    view = ref_body["camera"]
    stdout = json.loads(outcome["stdout"])
    need(scene_body["camera"] == view and view["camera_world"] == camera["matrix_world"]
         and [view["width"], view["height"]] == camera["resolution"]
         and stdout["camera"] == {"reference": view, "current": view}, "Real camera identity drifted")
    render = [p for p in (instance / "business").glob("*/*/CURRENT.png")
              if pin(p)["sha256"] == sha256(cur_png[0]).hexdigest()]
    need(len(render) == 1 and not (Path(current["job"]) / "render").exists(),
         "The full current PNG should reuse the original local detail's render")
    need(all(read(path)["owned_blender_pid"] == pid for path in (
        render[0].with_name("BLENDER_RESULT.json"), ref_job / "inventory/BLENDER_RESULT.json",
        job / "capture/BLENDER_RESULT.json")), "Actual reference, render and capture are not from the owned Blender")
    packet = job / "capture/MESH.npz"
    with np.load(packet, allow_pickle=False) as nps:
        vertices, faces, ids = nps["vertices"], nps["faces"], nps["source_ids"]
        need(stdout["geometry"] == {"vertex_count": len(vertices), "triangle_count": len(faces),
             "edge_rows": faces[[0, -1]].tolist(), "selected_vertices": vertices[[0, -1]].tolist(),
             "source_ids": ids[[0, -1]].tolist()}, "The bounded geometry reply did not bind the native mesh")
    capture = read(job / "capture/BLENDER_RESULT.json")
    need(outcome["capture"]["source_sha256"] == capture["source_sha256"], "Mesh source hash mismatch")
    executor = job / "executor/COMPLETE_RESULT.json"
    pixels = read(executor)["image_pixel_reads"]
    decode_rgba = client.verify_numeric.__globals__["read_rgba"]
    for role, png in (("reference", ref_png[0]), ("current", cur_png[0])):
        array = decode_rgba(png)
        rgb = array[..., :3]
        facts = stdout["pixels"][role]
        need(facts["rgb_agreement"] and facts["rgb_read_only"] and facts["rgba_read_only"]
             and facts["sums"] == array.sum(axis=(0,1)).tolist(), "Underlying RGB/RGBA numeric reply mismatch")
        expected = {"RGB": sha256(rgb.tobytes()).hexdigest(), "RGBA": sha256(array.tobytes()).hexdigest()}
        actual = {row["mode"]: row["decoded_sha256"] for row in pixels
                  if row["role"] == role and row["sha256"] == sha256(png).hexdigest()}
        need(actual == expected, "Full RGB or RGBA pixel bytes differ from the actual packets")
    return {"calls": [reference, current, program], "mesh_packet": pin(packet), "registered_camera": view,
            "actual_current_render_producer": pin(render[0]), "numeric_executor": pin(executor)}


def once(folder, case, inp, plan, arm, gui, support):
    folder.mkdir(parents=True, exist_ok=False)
    work = (folder / "work").resolve()
    work.mkdir()
    owner = app = None
    calls = []
    result = {"status": "fail", "case": case, "variant": arm, "mode": MODE, "fixture": inp, "began_ns": now()}
    try:
        owner = gui.Owned(folder / "native", inp["input_blend"], support,
                          {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)})
        result["owner_pid"] = owner.pid
        result["guard"] = client.prepare_owned(owner, MODE)
        link, owned = configure(folder, owner, plan, {**inp, "arm": arm})
        app = ctl.r1.App(folder, work, link)
        live = client.open_app(app, link, arm, MODE)
        result.update(owned=owned, app_bound=live, catalog=live["catalog"], ready_ns=now())
        state = app, live["thread"], calls
        facts = result["observation"] = observe(state, case, arm, owner)
        result["stages"] = [facts["initial"], facts["detail"]]
        if case == "p01":
            result["numeric_control"] = numeric(state, plan["camera"], owner.pid, inp)
        if case == "normal":
            config = read(check(read(link)["config"]))
            result["forced_write_denial"] = client.forced_wire(folder, config)
        result["status"] = "pass"
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        if app:
            try:
                closed = result["app_close"] = app.close()
                need(not closed["forced"] and not closed["pids"] and closed["exit_code"] == 0 and closed["readers_joined"],
                     "App Job or reader did not close")
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner:
            try:
                closed = result["gui_close"] = client.close_owned(owner, MODE)
                need(closed["process_reaped"] and not closed["released_port"]["any_listener"] and closed["exit_code"] == 0
                     and closed["source_unchanged"] and closed["owned_copy_unchanged"], "Private source or GUI not released")
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        elif (folder / "native").exists():
            recovered = core.recovered_gui_startup(folder / "native", gui, support)
            if recovered:
                result["known_reaped_startup_failure"] = recovered
            else:
                result["gui_cleanup_failure"] = "Missing owned GUI constructor cleanup"
        permitted = set()
        if owner:
            permitted.add(owner.workspace / "input.blend")
        lifecycle = result.get("gui_close", {}).get("exit_cache")
        if lifecycle:
            archive = read(check(lifecycle))["archived"]
            if archive:
                permitted.add(check(archive))
        written = [p for p in folder.rglob("*.blend*") if p.is_file() and p.resolve() not in permitted]
        result["unexpected_blends"] = [pin(p) for p in written]
        result["actions"] = [pin(p) for p in sorted(folder.glob("CLIENT_ACTION_*.json"))]
        result["model_submissions"] = len(ctl.prior.observed_transmit(folder))
        if written or result["model_submissions"] or (folder / "SUBMISSION_INTENT.json").exists():
            result["status"] = "fail"
        result["end_ns"] = now()
        save(folder / "RESULT.json", result)
        print(case, arm, result["status"], result.get("error", ""), flush=True)
    return result


def source_pins():
    return [pin(p) for p in (Path(__file__), HERE / "runtime015.py", BROKER, HERE / "native015.py", HERE / "direction.py")]


def preflight(public, generation):
    need(generation.startswith("preflight_") and generation[10:].isdigit(), "Use a fresh named generation")
    path = RUNTIME / generation
    path.mkdir(parents=True, exist_ok=False)
    start = now()
    source = source_pins()
    published, fixtures, _ = public_schedule(public)
    gui, support = prepare_gui(fixtures.values())
    receipts, catalogs = {}, {}
    halted = False
    submissions = 0
    for case, fixture in fixtures.items():
        receipts[case] = {}
        for arm in "AB":
            folder = path / case / arm
            outcome = once(folder, case, fixture, published, arm, gui, support)
            receipts[case][arm] = pin(folder / "RESULT.json")
            submissions += outcome["model_submissions"]
            if "catalog" in outcome:
                catalogs[arm] = outcome["catalog"]
            if outcome.get("app_cleanup_failure") or outcome.get("gui_cleanup_failure") or submissions:
                halted = True
                break
        if halted:
            break
    same_catalog = set(catalogs) == {"A", "B"} and all(set(read(check(ref))) == TOOLS for ref in catalogs.values())
    same_catalog = same_catalog and read(check(catalogs["A"])) == read(check(catalogs["B"]))
    complete = len(receipts) == len(fixtures) and all(set(pair) == {"A", "B"} and all(
        read(check(ref))["status"] == "pass" for ref in pair.values()) for pair in receipts.values())
    receipts_are_current = source_pins() == source
    result = {"status": "pass" if complete and same_catalog and receipts_are_current and not halted else "fail",
              "contract": CONTRACT, "mode": MODE, "public_fixture": pin(public), "catalogs": catalogs, "cases": receipts,
              "source_files": source, "sources_unchanged": receipts_are_current, "gui_support": support,
              "model_submissions": submissions, "halted": halted, "catalog_equal": same_catalog,
              "began_ns": start, "end_ns": now()}
    save(path / "RESULT.json", result)
    print(result["status"], pin(path / "RESULT.json"), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fixture", type=Path, default=PUBLIC)
    cli.add_argument("--generation", required=True)
    args = cli.parse_args()
    preflight(args.fixture, args.generation)
