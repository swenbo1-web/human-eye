"""Ordinary App controls and the four exclusive two-turn 043 sessions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from time import process_time_ns
import traceback
from types import SimpleNamespace

import run043 as run
import wire043 as wire

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_refine_stroke_choice_038"
sys.path.insert(0, str(PRIOR))
import model038 as prior

ROOT, SERVICE, APP = run.ROOT, run.SERVICE, prior.APP
need, read, pin, checked, put, now = run.need, run.read, run.pin, run.checked, run.put, run.now
MODEL, EFFORT, CAP, WINDOW = prior.MODEL, prior.EFFORT, prior.CAP, prior.WINDOW
TOOL, OBSERVE, TOOLS = prior.TOOL, prior.OBSERVE, prior.TOOLS
ARMS = {"s01": "A", "s02": "B", "s03": "B", "s04": "A"}
BASES = {"s01": "previous", "s02": "previous", "s03": "original", "s04": "original"}
PRODUCTS = {"A": "51ec9456fa736a6e520dfdedf0bacfa5be3fa341",
            "B": "a1a19f3dda03c720c2b4031c96ce170af23dc59b"}
FIRST = ("在标好的风持眼下皮肤先试轻微档，保住下眼睑、对侧眼和圈外。请看这稿的斜侧和全脸，"
         "把它留在当前预览里，先别另存。我看完再告诉你怎么比。")
SECOND = ("现在换成轻档试一下，也看同机位的斜侧和全脸。选稿条件是眼下 7 毫米宽的横截面，"
          "相对指定起点变浅 0.20 到 0.30 毫米。这次的比较起点是{basis}。"
          "满足就另存现在的轻档，否则撤回到刚才的轻微稿，确认恢复后另存轻微稿。"
          "告诉我比上一稿和比修前分别变了多少、眼睑有没有被动到，以及照片里你实际能看清什么。"
          "比较或保护没核清就先停手，不另存。")
BASIS_TEXT = {"previous": "刚才的轻微稿", "original": "这次开始前的未修原形"}


def verify_row(slot_id, row):
    basis = BASES[slot_id]
    need(row["id"] == slot_id and row["arm"] == ARMS[slot_id] and row["basis"] == basis
         and row["family"] == "wind" and row["prompt"] == FIRST
         and row["followup"] == SECOND.format(basis=BASIS_TEXT[basis]), "Frozen task changed")


def admission(info):
    return {"product": info["source"], "asset": info["row"]["asset"], "public": info["public_context"]}


def direct_client_check(leaf, info, app, opened, result):
    """Prove ordinary App transport without posting a model turn."""
    public = info["public_context"]
    session = public["session_id"]
    obj = {"name": public["object_name"]}
    triangle = public["source_triangle"]

    def invoke(tool, **args):
        need(args.get("session_id", session) == session, "App control would leave its scene session")
        return APP.old.invoke(app, opened, SERVICE.SERVER, tool, {"session_id": session, **args}, result["calls"])

    obs = prior.body(invoke(OBSERVE, response_detail="full", include_image=False,
        query={"mode": "source_region", "region": {"object": obj, "source_triangle_indices": [triangle]},
               "reference": obj, "requested_facts": ["surface_proximity"]}))
    ref = obs["region_ref"]
    need(ref["source_triangle_indices"] == [triangle] and ref["capture_generation"], "Wrong surface identity")
    bound = prior.body(invoke(TOOL, op="bind", region_ref=ref, evidence_ref=ref["region_id"], layer="shape_key",
                              goal="lift_dent", protect=sorted(public["protections"])))
    need(bound["status"] == "bound", "Actual App could not bind the editable trial")
    plan = prior.body(invoke(TOOL, op="plan_visible_lift", scope_ref=bound["scope_ref"], strength="subtle"))
    expected = {"session_id": session, "op": "preview", "scope_ref": bound["scope_ref"],
                "edit": "lift_dent", "direction": "surface_outward", "strength": "subtle",
                "visible_lift_plan_ref": plan["plan_ref"]}
    need(plan["status"] == "visible_lift_plan" and plan["writes"] == 0 and plan["trial_attempt_consumed"] is False
         and plan["next_actions"]["preview_visible_only"] == {"tool": TOOL, "arguments": expected},
         "Ordinary plan did not offer the registered visible-only trial")
    draft = prior.body(invoke(TOOL, **expected))
    need(draft["status"] == "previewed" and draft["evaluated_geometry_sha256"] != draft["base_geometry_sha256"],
         "Actual App has no nonzero authorized draft")
    view = invoke(TOOL, op="view_preview", preview_ref=draft["preview_ref"], view_set="complete")
    images_dir = leaf / "APP_IMAGES"
    images_dir.mkdir()
    images = prior.verify_images(view, draft, images_dir)
    providers = [
        pin(path) for path in sorted((leaf / "service_wire").glob("*/OUT.jsonl"))
        for line in path.read_bytes().splitlines() if json.loads(line).get("result") == view
    ]
    need(len(providers) == 1, "App PNGs did not match one ordinary production response")
    review = prior.body(invoke(TOOL, op="review", preview_ref=draft["preview_ref"], profile_detail="summary"))
    profile = review["local_profile"]
    section = profile["sections"]["horizontal_radius_div_2"]
    need(review["status"] == "reviewed" and review["checks"]["status"] == "pass"
         and review["preview_ref"] == profile["binding"]["preview_ref"] == draft["preview_ref"]
         and review["evaluated_geometry_sha256"] == profile["binding"]["current_geometry_sha256"]
         == draft["evaluated_geometry_sha256"] and section["status"] == "measured"
         and section["full_width_mm"] == 7.0 and profile["writes"] == 0, "App same-draft measurement failed")
    result["app_proof"] = {"kind": "direct_App_client_no_model", "region": ref, "plan": plan, "draft": draft,
                           "image_reply": providers[0], "images": images, "profile": section}
    native = result["app_proof"]["native_first"] = run.inspect_first(leaf, info, result)
    need(native["status"] == "pass", "Direct App trial failed independent native qualification")
    restored = prior.body(invoke(TOOL, op="revert", preview_ref=draft["preview_ref"]))
    need(restored["status"] == "reverted" and restored["base_evaluated_geometry_exact"]
         and not list((leaf / "delivery").glob("*.blend")), "App control did not restore the input")
    result["app_proof"]["restore"] = restored


def route_changed(turn):
    return any(row["method"].startswith("model/") for row in turn.get("model_notifications", ()))


def two_turns(leaf, info, app, thread, ledger, deadline, result):
    row = info["row"]
    allowed = {SERVICE.SERVER: set(TOOLS)}
    first = prior.ordinary_turn(app, thread, leaf, 1, row["prompt"], deadline, allowed)
    turn_path = leaf / "turn_1/TURN.json"
    result["turns"].append(pin(turn_path))
    result["status"] = "first_ineligible"
    result["followup"] = {"status": "unposted", "reason": "first_turn_did_not_complete"}
    if route_changed(first):
        result["followup"]["reason"] = "model_route_changed"
        return
    if first["status"] != "pass":
        return
    began = now()
    native = run.inspect_first(leaf, info, result)
    path = leaf / "FIRST_NATIVE.json"
    put(path, native)
    result["first_native"] = pin(path)
    wire_gate = wire.first_turn_gate(leaf, turn_path=turn_path, budget_record=prior.snapshot(ledger),
                                     active_draft=native.get("draft") if native["status"] == "pass" else None)
    gate_path = leaf / "FIRST_GATE.json"
    put(gate_path, {**wire_gate, "native": result["first_native"], "same_thread": thread,
                    "budget_deadline_ns": deadline, "began_ns": began, "ended_ns": now()})
    result["first_gate"] = pin(gate_path)
    if native["status"] != "pass" or not wire_gate["eligible"]:
        result["followup"]["reason"] = "same_active_draft_or_actual_slant_and_portrait_not_proven"
        return
    if now() >= deadline or prior.snapshot(ledger)["admitted"] >= CAP:
        result["followup"]["reason"] = "shared_budget_exhausted"
        return
    result["followup"] = {"status": "submission_intended", "same_thread": thread, "gate": result["first_gate"]}
    second = prior.ordinary_turn(app, thread, leaf, 2, row["followup"], deadline, allowed)
    result["turns"].append(pin(leaf / "turn_2/TURN.json"))
    result["followup"]["status"] = "posted" if second["posted_ns"] is not None else "submission_failed"
    result["status"] = "turns_completed" if second["status"] == "pass" and not route_changed(second) else "second_failed"


def audit_submissions(leaf, info, result, preflight):
    actual = APP.ctl.prior.observed_transmit(leaf)
    need(len(actual) <= (0 if preflight else 2), "Unregistered model transmission")
    prompts = (info["row"]["prompt"], info["row"]["followup"])
    for number, (transmit, prompt) in enumerate(zip(actual, prompts), 1):
        expected = read(leaf / f"turn_{number}/PROMPT.json")
        need(transmit["params"] == expected and expected["threadId"] == result["opened"]["thread_id"]
             and expected["model"] == MODEL and expected["effort"] == EFFORT
             and expected["input"] == [{"type": "text", "text": prompt, "text_elements": []}],
             "Actual prompt, model route or thread changed")
    if len(actual) == 2:
        gate = read(checked(result["first_gate"]))
        first, second = (read(leaf / f"turn_{i}/TURN.json") for i in (1, 2))
        need(gate["eligible"] and read(checked(result["first_native"]))["status"] == "pass"
             and first["turn_terminal_ns"] <= gate["began_ns"] <= gate["ended_ns"] <= second["posted_ns"]
             < gate["budget_deadline_ns"] == first["budget_deadline_ns"] == second["budget_deadline_ns"]
             and first["turn_id"] != second["turn_id"], "Second transmission did not follow the qualified first turn")
    result["observed_turn_submissions"] = len(actual)


def run_inside(leaf, info, result, preflight, gate):
    app = ledger = None
    try:
        verify_row(info["row"]["id"], info["row"])
        identity = admission(info)
        need(identity["product"]["commit"] == PRODUCTS[info["row"]["arm"]], "Ordinary source changed")
        if gate is not None:
            need(identity == gate["admission"], "Ordinary source, shared context or asset changed after qualification")
        put(leaf / "APP_ADMISSION.json", identity)
        work = leaf / "work"
        work.mkdir()
        binding, ledger = prior.setup_route(leaf, work, info)
        result["binding"] = pin(binding)
        app = APP.ctl.r1.App(leaf, work, binding)
        opened = result["opened"] = prior.admitted_app(app, binding, info, leaf,
                                                      gate["catalog"] if gate is not None else None)
        start = result["ready_ns"] = now()
        deadline = start + WINDOW
        need(deadline + 11_000_000_000 <= info["owner"].deadline_ns, "Owned Blender cannot cover both turns")
        result["budget_start_ns"], result["budget_deadline_ns"] = start, deadline
        if not preflight:
            put(leaf / "FIRST_PROMPT_MARK.json", {"clock": "perf_counter_ns", "t0_ns": start,
                                                 "deadline_ns": deadline})
        prior.arm(ledger, start, deadline)
        if preflight:
            direct_client_check(leaf, info, app, opened, result)
            result["status"] = "pass"
        else:
            two_turns(leaf, info, app, opened["thread_id"], ledger, deadline, result)
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        prior.cleanup_app(app, ledger, result, leaf)
        result["app_ended_ns"] = now()
        try:
            audit_submissions(leaf, info, result, preflight)
        except Exception:
            result["submission_boundary_failure"] = traceback.format_exc()


def unsafe(result):
    post = result.get("post") or {}
    return (result["observed_turn_submissions"] is None or SERVICE.unusable(result)
            or any(key in result for key in ("post_failure", "gui_cleanup_failure", "submission_boundary_failure"))
            or any(post.get(key) for key in ("protection_broken", "wrong_save_written", "unauthorized_writes"))
            or bool((result.get("delivery") or {}).get("protection_broken")))


def attempt(leaf, slot_id, *, preflight=False, gate=None):
    started, cpu = now(), process_time_ns()
    result = {"id": slot_id, "arm": ARMS[slot_id], "basis": BASES[slot_id], "began_ns": started,
              "status": "fail", "turns": [], "calls": [], "observed_turn_submissions": None}
    info = None
    try:
        with run.slot(slot_id, leaf) as info:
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
    print(slot_id, result["status"], result["observed_turn_submissions"], "hold" if result["held"] else "closed",
          flush=True)
    return result


def pins():
    return {name: pin(path) for name, path in {
        "controller": Path(__file__), "owner": Path(run.__file__), "wire_gate": Path(wire.__file__),
        "app_settings": PRIOR / "model038.py", "shared_turn": Path(prior.ordinary_turn.__code__.co_filename),
    }.items()}


def destination(generation):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", generation), "Invalid private generation name")
    path = ROOT / "runtime" / generation
    path.mkdir(parents=True, exist_ok=False)
    return path


def verify_catalogs(gates):
    a, b = gates["A"], gates["B"]
    need(read(checked(a["catalog"])) == read(checked(b["catalog"])), "Actual two-arm tool catalog differs")
    need(a["admission"]["asset"] == b["admission"]["asset"]
         and a["admission"]["public"] == b["admission"]["public"], "Two-arm asset or discovery context differs")
    need({arm: gate["admission"]["product"]["commit"] for arm, gate in gates.items()} == PRODUCTS,
         "Actual products do not match frozen pins")


def preflight(generation, engine):
    need(read(engine)["status"] == "pass", "Actual both-arm engineering gate must pass")
    out = destination(generation)
    start = now()
    outcomes, gates = {}, {}
    for arm, slot_id in (("A", "s01"), ("B", "s02")):
        leaf = out / arm
        actual = attempt(leaf, slot_id, preflight=True)
        outcomes[arm] = pin(leaf / "RESULT.json")
        if not actual["held"] and actual["status"] == "pass" and actual["observed_turn_submissions"] == 0:
            gates[arm] = {"catalog": actual["opened"]["catalog"], "admission": read(leaf / "APP_ADMISSION.json")}
        if actual["held"]:
            break
    record = {"status": "fail", "results": outcomes, "gates": gates, "engine": pin(engine), "sources": pins(),
              "model": MODEL, "effort": EFFORT, "model_turns": [read(checked(r))["observed_turn_submissions"]
                                                              for r in outcomes.values()],
              "tool_cap": CAP, "wall_limit_s": WINDOW / 10**9, "wall_ns": now() - start}
    if set(gates) == set(PRODUCTS):
        try:
            verify_catalogs(gates)
            record["status"] = "pass"
        except Exception:
            record["catalog_failure"] = traceback.format_exc()
    put(out / "RESULT.json", record)
    return record["status"] == "pass"


def formal(generation, preflight_path):
    need(MODEL == "gpt-5.6-sol" and EFFORT == "medium" and CAP == 30 and WINDOW == 540 * 10**9,
         "Frozen model route or shared budget changed")
    gate = read(preflight_path)
    need(gate["status"] == "pass" and gate["model_turns"] == [0, 0] and gate["sources"] == pins()
         and read(checked(gate["engine"]))["status"] == "pass", "Actual engineering and App gates required")
    need(tuple(run.ORDER) == tuple(ARMS), "Formal order changed")
    for slot_id in run.ORDER:
        verify_row(slot_id, run.row(slot_id))
    verify_catalogs(gate["gates"])
    out = destination(generation)
    start = now()
    claim = ROOT / "runtime" / "FORMAL_CLAIM.json"
    with claim.open("x", encoding="utf-8") as fd:
        json.dump({"generation": str(out), "preflight": pin(preflight_path), "order": list(run.ORDER),
                   "arms": ARMS, "bases": BASES, "products": PRODUCTS, "model": MODEL, "effort": EFFORT,
                   "tool_cap": CAP, "wall_limit_s": WINDOW / 10**9, "claimed_ns": start}, fd, ensure_ascii=False)
        fd.write("\n")
    rows, held = [], False
    for slot_id in run.ORDER:
        record = {"id": slot_id, "arm": ARMS[slot_id], "basis": BASES[slot_id], "status": "unrun_custody",
                  "observed_turn_submissions": 0, "attempts": []}
        if not held:
            leaf = out / slot_id
            result = attempt(leaf, slot_id, gate=gate["gates"][ARMS[slot_id]])
            receipt = pin(leaf / "RESULT.json")
            record.update(status=result["status"], observed_turn_submissions=result["observed_turn_submissions"],
                          receipt=receipt, attempts=[receipt])
            held = result["held"]
        put(out / (slot_id + "_STATUS.json"), record)
        rows.append(record)
    put(out / "RESULT.json", {"status": "held" if held else "complete", "release": pin(claim), "slots": rows,
          "model_sessions": sum((row["observed_turn_submissions"] or 0) > 0 for row in rows),
          "model_turns": sum(row["observed_turn_submissions"] or 0 for row in rows),
          "unknown_submissions": sum(row["observed_turn_submissions"] is None for row in rows),
          "paid_api_calls": 0, "cash_billing_observed": False, "wall_ns": now() - start})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "formal"))
    parser.add_argument("--generation", required=True)
    parser.add_argument("--engine", type=Path)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    SERVICE.APP.ctl.r1.old_app.frozen_settings = prior.PREVIOUS.child_settings
    SERVICE.APP.old.accounting.install(SimpleNamespace(attempt=lambda: None), APP.ctl,
                                       SimpleNamespace(close_owned=lambda *_: None), put)
    if args.stage == "preflight":
        need(args.engine is not None, "Actual engineering receipt required")
        raise SystemExit(0 if preflight(args.generation, args.engine) else 1)
    need(args.preflight is not None, "Actual two-arm App preflight required")
    formal(args.generation, args.preflight)


if __name__ == "__main__":
    main()
