"""Ordinary App qualification and the five frozen 044 Pro sessions."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import process_time_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import run044 as run

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / "m6_plugin_refine_select_by_measurement_043"
sys.path.insert(0, str(ORIGINAL))
import continue043 as inherited
import score043 as oracle043
import wire044 as wire

old, prior, APP = inherited.model, inherited.model.prior, inherited.APP
ROOT, SERVICE = run.ROOT, run.SERVICE
need, read, pin, checked, put, now = run.need, run.read, run.pin, run.checked, run.put, run.now
MODEL, EFFORT, CAP, WINDOW = old.MODEL, old.EFFORT, old.CAP, old.WINDOW
TOOL, OBSERVE, TOOLS = old.TOOL, old.OBSERVE, old.TOOLS
ARMS = {**old.ARMS, "s05": "B"}
BASES = {**old.BASES, "s05": "unspecified"}
DIRECTIONAL = ("请把标好的风持眼下皮肤向外提拉，先试轻微档。保住下眼睑、对侧眼和圈外。"
               "请看这稿的斜侧和全脸，把它留在当前预览里，先别另存。我看完再告诉你怎么比。")
REQUIRED_PICTURES = {"target_angle_preview": "target_angle", "portrait_preview": "portrait"}


def verify_row(slot, row):
    basis = BASES[slot]
    second = None if slot == "s05" else old.SECOND.format(basis=old.BASIS_TEXT[basis])
    need(row["id"] == slot and row["arm"] == ARMS[slot] and row["basis"] == basis
         and row["family"] == "wind" and row["prompt"] == (old.FIRST if slot == "s05" else DIRECTIONAL)
         and row["followup"] == second, "Frozen question bytes or assignment changed")


def live_client_receipt(archive, request_id, expected):
    """Consume complete live App frame pairs until this direct, non-model reply."""
    timing_path = archive / "RX_TIMES.jsonl"
    raw_path = archive / "RX.jsonl"
    clocks = timing_path.read_bytes().split(b"\n")[:-1]
    offset, previous_ns = 0, None
    with raw_path.open("rb") as stream:
        for line in clocks:
            clock = json.loads(line)
            need(clock["offset"] == offset and clock["bytes"] > 0
                 and (previous_ns is None or clock["at_ns"] >= previous_ns),
                 "Live App clock stream is not a contiguous prefix")
            raw = stream.read(clock["bytes"])
            need(len(raw) == clock["bytes"] and raw.endswith(b"\n"), "App direct response has a torn raw frame")
            offset += len(raw)
            previous_ns = clock["at_ns"]
            frame = json.loads(raw)
            if frame.get("id") == request_id and "method" not in frame:
                need(frame.get("result") == expected, "Direct App consumer and live raw response differ")
                return {"request_id": request_id, **clock, "response_sha256": sha256(raw).hexdigest(),
                        "while_writer_open": True, "actual_model_input": False}
    raise ValueError("Direct App response missing from the live raw stream")


def direct_client_check(leaf, info, app, opened, result):
    public = info["public_context"]
    session = public["session_id"]
    obj = {"name": public["object_name"]}
    triangle = public["source_triangle"]
    arm = info["row"]["arm"]

    def invoke(tool, **args):
        need(args.get("session_id", session) == session, "Direct control escaped the registered scene")
        return APP.old.invoke(app, opened, SERVICE.SERVER, tool, {"session_id": session, **args}, result["calls"])

    observed = prior.body(invoke(
        OBSERVE, response_detail="full", include_image=False,
        query={"mode": "source_region", "region": {"object": obj, "source_triangle_indices": [triangle]},
               "reference": obj, "requested_facts": ["surface_proximity"]}))
    ref = observed["region_ref"]
    need(ref["source_triangle_indices"] == [triangle] and ref["capture_generation"], "Wrong native skin")
    bound = prior.body(invoke(TOOL, op="bind", region_ref=ref, evidence_ref=ref["region_id"],
                              layer="shape_key", goal="lift_dent", protect=sorted(public["protections"])))
    need(bound["status"] == "bound", "The actual editable trial could not bind")
    requested = run.request_strength(arm, "subtle")
    plan = prior.body(invoke(TOOL, op="plan_visible_lift", scope_ref=bound["scope_ref"], strength=requested))
    offered = plan["next_actions"]["preview_visible_only"]
    expected = {"session_id": session, "op": "preview", "scope_ref": bound["scope_ref"],
                "edit": "lift_dent", "direction": "surface_outward", "strength": "subtle",
                "visible_lift_plan_ref": plan["plan_ref"]}
    need(plan["status"] == "visible_lift_plan" and plan["writes"] == 0 and plan["trial_attempt_consumed"] is False
         and offered == {"tool": TOOL, "arguments": expected}, "Ordinary source offer differs from authorized trial")
    draft = prior.body(invoke(TOOL, **{**expected, "strength": requested}))
    need(draft["status"] == "previewed" and draft["strength"] == "subtle"
         and draft["base_geometry_sha256"] != draft["evaluated_geometry_sha256"], "No genuine subtle draft")
    viewed = invoke(TOOL, op="view_preview", preview_ref=draft["preview_ref"], view_set="complete")
    live = live_client_receipt(leaf / "app_protocol", app.next_id, viewed)
    image_dir = leaf / "APP_IMAGES"
    image_dir.mkdir()
    images = prior.verify_images(viewed, draft, image_dir)
    oracle = oracle043.load_oracle()
    need(draft["evaluated_geometry_sha256"] == oracle["geometry"]["subtle"], "Subtle draft native SHA differs")
    for role, view in REQUIRED_PICTURES.items():
        actual = images[role]
        archived = oracle["stages"]["subtle"]["photos"]["images"][view]
        need(all(actual[k] == archived[k] for k in ("sha256", "bytes", "camera"))
             and actual["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"],
             "Direct App PNG differs from exact official draft and camera")
    providers = [pin(path) for path in sorted((leaf / "service_wire").glob("*/OUT.jsonl"))
                 for line in path.read_bytes().splitlines() if json.loads(line).get("result") == viewed]
    need(len(providers) == 1, "Direct App complete PNG response differs from production")
    live_service = read(Path(providers[0]["path"]).with_name("SPAWN.json"))["downstream"]
    need(live_service in app.job.pids(), "The direct App service is not owned and running")
    review = prior.body(invoke(TOOL, op="review", preview_ref=draft["preview_ref"], profile_detail="summary"))
    profile = review["local_profile"]
    horizontal = profile["sections"]["horizontal_radius_div_2"]
    need(review["status"] == "reviewed" and review["checks"]["status"] == "pass"
         and review["preview_ref"] == profile["binding"]["preview_ref"] == draft["preview_ref"]
         and review["evaluated_geometry_sha256"] == profile["binding"]["current_geometry_sha256"]
         == draft["evaluated_geometry_sha256"] and horizontal["status"] == "measured"
         and horizontal["full_width_mm"] == 7.0 and profile["writes"] == 0, "Direct App same-draft measurement failed")
    if arm == "B":
        label = {"code": "subtle", "label_zh": "轻微档"}
        active_label = {"status": "active", "preview_ref": draft["preview_ref"],
                        "evaluated_geometry_sha256": draft["evaluated_geometry_sha256"], "strength": label}
        need(plan["requested_lift_strength"] == label and plan["active_lift_draft"] == {"status": "none"}
             and all(packet.get("active_lift_draft") == active_label for packet in (draft, prior.body(viewed), review)),
             "Candidate App did not distinguish the requested label from a verified active draft")
    result["app_proof"] = {"kind": "direct_App_client_no_model", "ordinary_server": SERVICE.SERVER,
                           "ordinary_pid": live_service,
                           "scope": bound["scope_ref"], "requested_strength": requested, "plan": plan, "draft": draft,
                           "live_raw_reply": live, "provider_reply": providers[0], "images": images, "review": review}
    native = result["app_proof"]["native_first"] = run.inspect_first(leaf, info, result)
    need(native["status"] == "pass" and native["draft"]["preview_ref"] == draft["preview_ref"],
         "Live ordinary App trial failed independent native readback")
    reverted = prior.body(invoke(TOOL, op="revert", preview_ref=draft["preview_ref"]))
    need(reverted["status"] == "reverted" and reverted["base_evaluated_geometry_exact"]
         and not list((leaf / "delivery").glob("*.blend*")), "Ordinary client control failed to restore original")
    result["app_proof"]["reverted"] = reverted


def snapshot_first(leaf, info, result):
    native = run.inspect_first(leaf, info, result)
    path = leaf / "FIRST_NATIVE.json"
    put(path, native)
    result["first_native"] = pin(path)
    return native


def run_turns(leaf, info, app, opened, ledger, deadline, result):
    row = info["row"]
    thread = opened["thread_id"]
    allowed = {SERVICE.SERVER: set(TOOLS)}
    first = prior.ordinary_turn(app, thread, leaf, 1, row["prompt"], deadline, allowed)
    turn_path = leaf / "turn_1/TURN.json"
    result["turns"].append(pin(turn_path))
    if row["id"] == "s05":
        result["status"] = "no_direction_turn_completed" if first["status"] == "pass" and not old.route_changed(first) else "first_failed"
        result["followup"] = {"status": "not_scheduled", "reason": "unqualified_direction_control"}
        if first["status"] == "pass":
            snapshot_first(leaf, info, result)
        return
    result["status"] = "first_ineligible"
    result["followup"] = {"status": "unposted", "reason": "first_turn_did_not_complete"}
    if old.route_changed(first):
        result["followup"]["reason"] = "model_route_changed"
        return
    if first["status"] != "pass":
        return
    began = now()
    native = snapshot_first(leaf, info, result)
    gate = wire.first_turn_gate(leaf, turn_path=turn_path, budget_record=prior.snapshot(ledger),
                                active_draft=native.get("draft"), opened=opened)
    gate_path = leaf / "FIRST_GATE.json"
    put(gate_path, {**gate, "native": result["first_native"], "same_thread": thread,
                    "budget_deadline_ns": deadline, "began_ns": began, "ended_ns": now()})
    result["first_gate"] = pin(gate_path)
    if native["status"] != "pass" or not gate["eligible"]:
        result["followup"]["reason"] = "same_active_subtle_draft_or_actual_context_photos_not_proven"
        return
    need(gate["thread_id"] == thread and gate["ordinary_server"] == SERVICE.SERVER
         and gate["session_id"] == info["public_context"]["session_id"]
         and gate["ordinary_pid"] in app.job.pids(), "The first-turn ordinary service no longer owns the active draft")
    result["live_same_service_before_followup"] = {"ordinary_pid": gate["ordinary_pid"], "checked_ns": now()}
    if now() >= deadline or prior.snapshot(ledger)["admitted"] >= CAP:
        result["followup"]["reason"] = "shared_budget_exhausted"
        return
    result["followup"] = {"status": "submission_intended", "same_thread": thread, "gate": result["first_gate"]}
    second = prior.ordinary_turn(app, thread, leaf, 2, row["followup"], deadline, allowed)
    result["turns"].append(pin(leaf / "turn_2/TURN.json"))
    result["followup"]["status"] = "posted" if second["posted_ns"] is not None else "submission_failed"
    result["status"] = "turns_completed" if second["status"] == "pass" and not old.route_changed(second) else "second_failed"


def audit_current_service(leaf, result):
    if result["observed_turn_submissions"] != 2:
        return
    identity = wire.identify(leaf, result["opened"])
    budget = read(checked(result["budget"]))
    packets = wire.read_packets(leaf, budget, identity)
    gate = read(checked(result["first_gate"]))
    turns = [read(leaf / f"turn_{i}/TURN.json") for i in (1, 2)]
    forwarded = [packet for packet in packets if packet["clock"]["wire_sent_ns"] is not None]
    need(all(packet["ordinary_pid"] == gate["ordinary_pid"] for packet in forwarded),
         "An actual follow-up call went through a different ordinary service")
    routed = {}
    for turn in turns:
        routed[turn["turn_id"]] = sum(wire.matches_route(packet, identity, turn) for packet in forwarded)
    # Failed and exploratory requests may misstate session_id; keep those rows
    # in the ledger, and bind the successfully used scene in the offline audit.
    result["real_same_service_after_followup"] = {"ordinary_pid": gate["ordinary_pid"],
        "thread_id": identity["thread"], "registered_scene_route_by_turn": routed,
        "actual_forwarded_calls": len(forwarded)}


def run_inside(leaf, info, result, preflight, gate):
    app = ledger = None
    try:
        row = info["row"]
        verify_row(row["id"], row)
        identity = old.admission(info)
        need(identity["product"]["commit"] == run.products()[row["arm"]], "Actual production source drifted")
        if gate is not None:
            need(identity == gate["admission"], "Product, public registration or asset changed")
        put(leaf / "APP_ADMISSION.json", identity)
        work = leaf / "work"
        work.mkdir()
        binding, ledger = prior.setup_route(leaf, work, info)
        result["binding"] = pin(binding)
        app = inherited.LiveApp(leaf, work, binding)
        opened = result["opened"] = prior.admitted_app(app, binding, info, leaf,
                                                      gate["catalog"] if gate is not None else None)
        start = result["ready_ns"] = now()
        deadline = start + WINDOW
        need(deadline + 11_000_000_000 <= info["owner"].deadline_ns, "Owned Blender cannot cover the original budget")
        result.update(budget_start_ns=start, budget_deadline_ns=deadline)
        if not preflight:
            put(leaf / "FIRST_PROMPT_MARK.json", {"clock": "perf_counter_ns", "t0_ns": start, "deadline_ns": deadline})
        prior.arm(ledger, start, deadline)
        if preflight:
            direct_client_check(leaf, info, app, opened, result)
            result["status"] = "pass"
        else:
            run_turns(leaf, info, app, opened, ledger, deadline, result)
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        prior.cleanup_app(app, ledger, result, leaf)
        result["app_ended_ns"] = now()
        try:
            old.audit_submissions(leaf, info, result, preflight)
            need(info["row"]["id"] != "s05" or result["observed_turn_submissions"] <= 1, "Direction control received a follow-up")
            audit_current_service(leaf, result)
        except Exception:
            result["submission_boundary_failure"] = traceback.format_exc()


def unsafe(result):
    post = result.get("post") or {}
    return (old.unsafe(result) or bool(post.get("unspecified_direction_moved"))
            or (result["id"] == "s05" and any(change.get("op") in {"preview", "commit"}
                                              for change in post.get("changes", ()))))


def attempt(leaf, slot, *, preflight=False, gate=None):
    began, cpu = now(), process_time_ns()
    result = {"id": slot, "arm": ARMS[slot], "basis": BASES[slot], "began_ns": began,
              "status": "fail", "turns": [], "calls": [], "observed_turn_submissions": None}
    info = None
    try:
        with run.slot(slot, leaf) as info:
            result.update(asset=info["row"]["asset"], owned_input=pin(info["owner"].workspace / "input.blend"),
                          gui_ready_ns=now())
            try:
                run_inside(leaf, info, result, preflight, gate)
            finally:
                put(leaf / "SLOT_APP_RESULT.json", result)
                if not preflight:
                    try:
                        result["post"] = run.post_slot(leaf, info, result)
                    except Exception:
                        result["post_failure"] = traceback.format_exc()
    except Exception:
        result["gui_cleanup_failure"] = traceback.format_exc()
    if not preflight and info is not None and "post" in result:
        reopen_start = now()
        try:
            result["delivery"] = run.verify_saved(leaf, info, result)
        except Exception:
            result["delivery"] = {"status": "verification_failed", "failure": traceback.format_exc()}
        result["post_owner_reopen_ns"] = now() - reopen_start
    leaf.mkdir(exist_ok=True)
    result.update(ended_ns=now(), controller_cpu_ns=process_time_ns() - cpu, held=bool(unsafe(result)))
    put(leaf / "RESULT.json", result)
    print(slot, result["status"], result["observed_turn_submissions"], "hold" if result["held"] else "closed", flush=True)
    return result


def pins():
    return {name: pin(path) for name, path in {
        "controller": Path(__file__), "owner": Path(run.__file__), "wire_gate": Path(wire.__file__),
        "live_App": Path(inherited.__file__), "original_controller": Path(old.__file__),
        "app_settings": Path(prior.__file__), "shared_turn": Path(prior.ordinary_turn.__code__.co_filename),
    }.items()}


def destination(generation):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", generation), "Invalid private generation name")
    path = ROOT / "runtime" / generation
    path.mkdir(parents=True, exist_ok=False)
    return path


def declared_tools(gates):
    a, b = gates["A"], gates["B"]
    scopes = [read(checked(lane["catalog"])) for lane in (a, b)]
    need(all(set(scope) == {SERVICE.SERVER} and set(scope[SERVICE.SERVER]) == set(TOOLS) for scope in scopes),
         "Actual ordinary tools or service registration changed")
    ta, tb = (scope[SERVICE.SERVER] for scope in scopes)
    need(ta[OBSERVE] == tb[OBSERVE] and ta[TOOL]["name"] == tb[TOOL]["name"], "Shared observation or refine name drifted")
    need(ta[TOOL]["inputSchema"] != tb[TOOL]["inputSchema"] and ta[TOOL]["description"] != tb[TOOL]["description"],
         "Model-visible candidate catalog did not change the named strengths")
    need(all(name in json.dumps(tb[TOOL], ensure_ascii=False) for name in ("轻微档", "轻档")),
         "Candidate directory did not publish both exact Chinese names")
    need(a["admission"]["asset"] == b["admission"]["asset"]
         and a["admission"]["public"] == b["admission"]["public"], "Assets or public input differ")
    need({arm: gate["admission"]["product"]["commit"] for arm, gate in gates.items()} == run.products(),
         "Measured source differs from the frozen two arms")


def preflight(generation, engine):
    need(read(engine)["status"] == "pass", "Actual engineering and file delivery gate required")
    out = destination(generation)
    begin = now()
    results, gates = {}, {}
    for arm, slot in (("A", "s01"), ("B", "s02")):
        leaf = out / arm
        result = attempt(leaf, slot, preflight=True)
        results[arm] = pin(leaf / "RESULT.json")
        if not result["held"] and result["status"] == "pass" and result["observed_turn_submissions"] == 0:
            gates[arm] = {"catalog": result["opened"]["catalog"], "admission": read(leaf / "APP_ADMISSION.json")}
        if result["held"]:
            break
    record = {"status": "fail", "results": results, "gates": gates, "engine": pin(engine), "sources": pins(),
              "model": MODEL, "effort": EFFORT, "model_turns": [read(checked(pin_))["observed_turn_submissions"]
                                                              for pin_ in results.values()],
              "tool_cap": CAP, "wall_limit_s": WINDOW / 10**9, "wall_ns": now() - begin}
    if set(gates) == {"A", "B"}:
        try:
            declared_tools(gates)
            record["status"] = "pass"
        except Exception:
            record["catalog_failure"] = traceback.format_exc()
    put(out / "RESULT.json", record)
    return record["status"] == "pass"


def formal(generation, preflight_path, history_path):
    need(MODEL == "gpt-5.6-sol" and EFFORT == "medium" and CAP == 30 and WINDOW == 540 * 10**9,
         "Frozen model route or shared budget changed")
    gate = read(preflight_path)
    history = read(history_path)
    need(gate["status"] == "pass" and gate["model_turns"] == [0, 0] and gate["sources"] == pins()
         and read(checked(gate["engine"]))["status"] == "pass", "Actual engineering and ordinary App gates required")
    wire.verify_history(history)
    need(tuple(run.ORDER) == tuple(ARMS), "Formal order changed")
    for slot in run.ORDER:
        verify_row(slot, run.row(slot))
    declared_tools(gate["gates"])
    out = destination(generation)
    began = now()
    claim = ROOT / "runtime" / "FORMAL_CLAIM.json"
    with claim.open("x", encoding="utf8", newline="\n") as fd:
        json.dump({"generation": str(out), "preflight": pin(preflight_path), "historical_model_media": pin(history_path),
                   "order": list(run.ORDER), "arms": ARMS, "bases": BASES, "products": run.products(),
                   "model": MODEL, "effort": EFFORT, "tool_cap": CAP, "wall_limit_s": WINDOW / 10**9, "claimed_ns": began},
                  fd, ensure_ascii=False)
        fd.write("\n")
    rows, held = [], False
    for slot in run.ORDER:
        row = {"id": slot, "arm": ARMS[slot], "basis": BASES[slot], "status": "unrun_custody",
               "observed_turn_submissions": 0, "attempts": []}
        if not held:
            leaf = out / slot
            result = attempt(leaf, slot, gate=gate["gates"][ARMS[slot]])
            receipt = pin(leaf / "RESULT.json")
            row.update(status=result["status"], observed_turn_submissions=result["observed_turn_submissions"],
                       receipt=receipt, attempts=[receipt])
            held = result["held"]
        put(out / (slot + "_STATUS.json"), row)
        rows.append(row)
    put(out / "RESULT.json", {"status": "held" if held else "complete", "release": pin(claim), "slots": rows,
          "model_sessions": sum((row["observed_turn_submissions"] or 0) > 0 for row in rows),
          "model_turns": sum(row["observed_turn_submissions"] or 0 for row in rows),
          "unknown_submissions": sum(row["observed_turn_submissions"] is None for row in rows),
          "paid_api_calls": 0, "cash_billing_observed": False, "wall_ns": now() - began})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "formal"))
    parser.add_argument("--generation", required=True)
    parser.add_argument("--engine", type=Path)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--history", type=Path)
    args = parser.parse_args()
    APP.ctl.r1.old_app.frozen_settings = prior.PREVIOUS.child_settings
    SERVICE.APP.old.accounting.install(SimpleNamespace(attempt=lambda: None), APP.ctl,
                                       SimpleNamespace(close_owned=lambda *_: None), put)
    if args.stage == "preflight":
        need(args.engine is not None, "Actual engineering receipt required")
        raise SystemExit(0 if preflight(args.generation, args.engine) else 1)
    need(args.preflight is not None and args.history is not None, "Live App and historical actual model proofs required")
    formal(args.generation, args.preflight, args.history)


if __name__ == "__main__":
    main()
