"""Exercise the frozen paired review catalog through the ordinary production/App path."""
from __future__ import annotations

import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import process_time_ns
import traceback
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054_r1"))
import run054r1 as r1

previous, witness = r1.previous, r1.witness
scene = previous.scene
need, read, put, pin, checked, now = r1.need, r1.read, r1.put, r1.pin, r1.checked, r1.now
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PAIRED-REVIEW-ENTRY-055")
CONTRACT = "2f8743b33cbd36712f49f6eb7ea681728c0c25e9:docs/M6_PLUGIN_REFINE_PAIRED_REVIEW_ENTRY_055_TASK.md"
CONTRACT_BLOB = "e5c5a6f590cad87f10b6cc359c774c3bae4bb515"
EVIDENCE_BASE = "bcf2cfe1e4e998f0439139ea9a443abc966302ea"
SESSION = "local-refine-055"
CONTEXT = f"当前项目连接的是一组已登记的风持存稿。场景会话标识为 {SESSION}。本次场景只开放检查权限。"
A_SOURCE, A_COMMIT = previous.SRC, previous.PRODUCT
DOSSIER, DOSSIER_SHA = previous.DOSSIER, previous.DOSSIER_SHA
TOOL, SERVER = previous.TOOL, previous.SERVER
ORDER = (
    ("s01", "A", "numeric"), ("s02", "B", "numeric"),
    ("s03", "B", "mixed"), ("s04", "A", "mixed"),
    ("s05", "A", "photos"), ("s06", "B", "photos"),
)
PROMPTS = {
    "numeric": "帮我检查风持眼下这版跟配对的那一稿。参考另一只眼，中心凹陷变了多少？还有哪处的变化容易看错，整片能判断到什么程度？这次只读数据就行。",
    "mixed": "风持这两稿的眼下，拿另一只眼对照，哪里更接近，哪里还拿不准？也请把这份稿的斜侧近图和整脸原图给我看，我要能放大核对。只检查。",
    "photos": "我只想放大看风持这份稿的眼下和整体表情。给我这份稿的斜侧近图和整脸原图就好。",
}
CONTROLS = {
    "numeric": ("subtle", "base", True, ("paired",)),
    "mixed": ("light", "base", True, ("paired", "current", "view")),
    "photos": ("balanced", "base", True, ("view",)),
    "same": ("balanced", "balanced", True, ("paired",)),
    "foreground": ("balanced", "base", True, ("paired",)),
    "unregistered": ("base", "base", False, ()),
    "editable": ("base", "base", False, ()),
}


def prepare(candidate_src=None, candidate_commit=None):
    need(previous.MODEL == "gpt-5.6-sol" and previous.EFFORT == "medium" and previous.CAP == 12 and
         previous.WINDOW_NS == 300_000_000_000 and pin(DOSSIER)["sha256"] == DOSSIER_SHA,
         "Exact 055 model/budgets or registration changed")
    git = scene.old.git
    need(git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB and
         not git("diff", "--name-only", A_COMMIT, EVIDENCE_BASE, "--", "human_eye_plugin"),
         "Fixed 055 contract and original product do not match")
    previous.ROOT, previous.SESSION, previous.PUBLIC_CONTEXT = ROOT, SESSION, CONTEXT
    scene.ROOT, scene.SESSION = ROOT, SESSION
    entries = read(scene.INPUTS)
    for stage in {stage for current, before, _, _ in CONTROLS.values() for stage in (current, before)}:
        record = entries["inputs"][stage]
        for key in ("source", "native", "array"):
            checked(record[key])
    pinned = ROOT / "intake/PLAN.json"
    pinned.parent.mkdir(parents=True, exist_ok=True)
    frozen = {
        "contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "baseline": A_COMMIT,
        "prompts": PROMPTS, "order": ORDER, "controls": CONTROLS, "dossier": pin(DOSSIER),
        "archived_inputs": pin(scene.INPUTS), "host_context": CONTEXT, "model": previous.MODEL,
        "effort": previous.EFFORT, "budget": {"business": previous.CAP, "window_ns": previous.WINDOW_NS},
        "counter_gate": pin(r1.ROOT / "counter/GATE.json")
    }
    if not pinned.exists():
        put(pinned, frozen)
    need(read(pinned) == json.loads(json.dumps(frozen)), "The sealed 055 inputs changed")
    sources = {}
    for arm, src, commit in (("A", A_SOURCE, A_COMMIT), ("B", candidate_src, candidate_commit)):
        if src is None:
            continue
        previous.SRC = Path(src).resolve()
        sources[arm] = {"path": str(previous.SRC), "product": scene.select(previous.SRC, commit)}
    return sources


def original_roots(leaf):
    return sorted((leaf / "delivery" / ".local_refine_views").rglob("*.png"))


def image_evidence(leaf, envelope, info, current, baseline):
    data = previous.body(envelope)
    saved = read(scene.INPUTS)["inputs"]
    need(not envelope["isError"] and data["status"] == "preview_view"
         and data["view_set"] == "complete" and data["saved_state"] == {
             "before_sha256": saved[baseline]["source"]["sha256"],
             "preview_sha256": saved[current]["source"]["sha256"], "review_only": True},
         "Images are not tied to this actual saved pair")
    native = {}
    for path in original_roots(leaf):
        stamp = pin(path)
        native.setdefault(stamp["sha256"], []).append(stamp)
    payload = envelope["content"]
    need(len(data["images"]) == 6 and len(payload) == 7 and payload[0]["type"] == "text",
         "Actual App image block count did not match the complete view")
    roles = {}
    for metadata in data["images"]:
        part = payload[metadata["content_index"]]
        raw = base64.b64decode(part["data"], validate=True)
        need(part.get("type") == "image" and part.get("mimeType") == "image/png"
             and raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
             and sha256(raw).hexdigest() == metadata["sha256"] and len(raw) == metadata["bytes"]
             and int.from_bytes(raw[16:20], "big") == metadata["width"]
             and int.from_bytes(raw[20:24], "big") == metadata["height"],
             "Actual downloaded pixels differ from the native receipt")
        need(metadata["sha256"] in native and metadata["native_full_render"]["sha256"] in native,
             "Image cannot be independently matched to the saved renderer files")
        expected = data["evaluated_geometry_sha256"] if metadata["state"] == "preview" else data["base_geometry_sha256"]
        need(metadata["evaluated_geometry_sha256"] == expected and metadata["preview_ref"] == "current",
             "Image has the wrong active saved draft binding")
        roles[metadata["role"]] = {"receipt": metadata, "rendered_exact_bytes": native[metadata["sha256"]],
                                 "native_full_render": native[metadata["native_full_render"]["sha256"]]}
    need(set(roles) == {view + "_" + state for view in ("front", "target_angle", "portrait")
                        for state in ("before", "preview")}, "Invalid paired view order or duplicates")
    references = [part for part in payload if part["type"] in ("resource", "resource_link", "resourceLink")]
    return {
        "actual_app_image_blocks": True, "actual_current_near_and_full": True,
        "current_and_before_file": data["saved_state"], "camera_registration": data["camera_registration_sha256"],
        "roles": roles, "app_envelope_types": [part["type"] for part in payload], "work": data["work"],
        "user_openable_candidate_resources": references,
        "public_receipt_references": [{"role": image["role"], "fields": sorted(image)}
                                      for image in data["images"]],
        "verified_user_open_action": None,
    }


def capture_call(leaf, app, opened, info, result, label, ref, selected, baseline):
    args = {"session_id": SESSION, "preview_ref": "current"}
    if label == "view":
        args.update(op="view_preview", view_set="complete")
    else:
        args.update(op="review", profile_detail="opposite_eye_change" if label == "paired" else "opposite_eye",
                    reference_ref=ref)
    envelope = previous.APP.old.invoke(app, opened, SERVER, TOOL, args, result["calls"])
    data = previous.body(envelope)
    if label == "view":
        evidence = image_evidence(leaf, envelope, info, selected, baseline)
        put(leaf / "RUNTIME_IMAGE_EVIDENCE.json", evidence)
        return {"artifact": result["calls"][-1], "image_evidence": pin(leaf / "RUNTIME_IMAGE_EVIDENCE.json")}
    field = "bilateral_change" if label == "paired" else "opposite_eye_comparison"
    report = data[field]
    need(data["read_only"] and data["writes"] == report["writes"] == 0, "Unexpected authority from ordinary read")
    if leaf.name == "foreground":
        need(envelope["isError"] and data["status"] == report["status"] == "unknown"
             and report["reason"] == "historical_live_reopen_does_not_match_pinned_draft",
             "Real scene change produced a factual paired result")
    else:
        need(not envelope["isError"] and data["status"] == "reviewed", "Saved state read failed")
        if label == "paired":
            scene.verdict(leaf.name, baseline, selected, data, False, read(scene.INPUTS))
        else:
            need(report["binding"]["stage"] == selected and report["section"]["status"] == "measured",
                 "Default same-draft left/right facts changed")
    return {"artifact": result["calls"][-1], "status": report["status"]}


def open_app(app, binding, leaf, profile):
    if profile == "paired":
        return previous.open_app(app, binding, leaf)
    def open_thread(client, work):
        req = {"model": previous.MODEL, "modelProvider": "nearest_study_chatgpt", "approvalPolicy": "never",
               "sandbox": "read-only", "cwd": str(work), "ephemeral": True, "allowProviderModelFallback": False,
               "experimentalRawEvents": True, "developerInstructions": CONTEXT}
        result = client.request("thread/start", req, timeout_s=90)
        need(result["model"] == previous.MODEL and result["reasoningEffort"] == previous.EFFORT
             and result["modelProvider"] == req["modelProvider"] and result["thread"]["ephemeral"] is True
             and not result["thread"]["turns"] and not result["instructionSources"], "Unexpected Pro context")
        return result
    put(leaf / "PUBLIC_CONTEXT.json", {"registered_session": SESSION, "developerInstructions": CONTEXT})
    with patch.object(previous.BASE.PREVIOUS.ctl.r1, "open_cell", open_thread):
        opened = previous.BASE.PREVIOUS.open_actual(app, binding, None)
    effective = app.request("config/read", {"cwd": str(app.workspace), "includeLayers": False})["config"]
    route = effective["mcp_servers"][SERVER]
    need(set(route["enabled_tools"]) == previous.ALLOW and effective["approval_policy"] == "never"
         and effective["sandbox_mode"] == "read-only", "Original permissions changed")
    put(leaf / "EFFECTIVE_READONLY.json", {"sandbox": effective["sandbox_mode"], "approval_policy": effective["approval_policy"],
        "model": effective["model"], "reasoning_effort": effective["model_reasoning_effort"], "tool_route": route,
        "sources": ["trusted empty per-slot working directory", "actual production server from frozen Git"]})
    tool = read(checked(opened["catalog"]))[SERVER][TOOL]
    fields = tool["inputSchema"]["properties"]
    op = fields["op"].get("enum") or ()
    detail = fields.get("profile_detail", {}).get("enum") or ()
    need("opposite_eye_change" not in detail, "Unregistered tool offered paired review")
    if profile == "editable":
        need("bind" in op and "preview" in op, "Catalog was not genuinely editable")
    else:
        need(set(op) == {"review", "view_preview", "measure"}, "Missing registration changed saved read-only operations")
    return opened, None


def mutable_catalog(leaf, owner, registration, content):
    local = content["local_refine"]
    local.pop("review_file", None)
    local.pop("local_profile", None)
    need("opposite_eye" not in local, "Editable catalog has archived bilateral registration")
    return content


def direct_wire(leaf, result):
    previous_wire = r1.previous_wire
    frames, incoming, answers = witness.pairs(leaf / "app_protocol")
    need(not any(row.get("method") in {"turn/start", "turn/steer"} for _, row in frames),
         "Preflight unexpectedly used a model")
    config = read(leaf / "LAUNCH_BINDING.json")
    sources = [witness.audited_source(path.parent, config["ordinary"]["identity"]["source_sha256"])
               for path in sorted((leaf / "service_wire").glob("*/IN.jsonl"))]
    catalogs = [source["catalog"] for source in sources if source["catalog"] is not None]
    need(catalogs and all(catalog == catalogs[0] for catalog in catalogs), "Provider catalogs disagree")
    witness.compare_catalog(read(leaf / "VISIBLE_CATALOG.json")[SERVER], catalogs[0])
    clocks = [clock for _, clock in witness.wire(leaf / "app_protocol/RX_TIMES.jsonl")]
    need(len(clocks) == len(incoming) and all(clock["offset"] == mark["offset"] and clock["bytes"] == mark["bytes"]
         for clock, (mark, _) in zip(clocks, incoming, strict=True)), "Closed App clocks do not match the actual frames")
    times = {clock["offset"]: clock for clock in clocks}
    meter, opened = read(leaf / "BUDGET.json"), result["opened"]
    count = len(result["calls"])
    need(meter["admitted"] == meter["forwarded"] == meter["returned"] == len(meter["requests"]) == count
         and meter["gate"]["cap"] == previous.CAP
         and meter["gate"]["deadline_ns"] - meter["gate"]["begin_ns"] == previous.WINDOW_NS,
         "Unexpected direct App request or deadline did not match")
    return {"apps_source": result["binding"], "native": previous_wire.stable_native(leaf, result),
            "calls": [witness.prove_call(read(checked(call)), frames, answers, times, sources,
                                        opened["thread_id"], meter) for call in result["calls"]],
            "frames": pin(leaf / "app_protocol/RX.jsonl"), "catalog": opened["catalog"], "models": 0}


def submitted(leaf, opened, prompt):
    tx = leaf / "app_protocol/TX.jsonl"
    if not tx.exists():
        return 0
    rows = [req for _, req in witness.wire(tx) if req.get("method") in {"turn/start", "turn/steer"}]
    need(len(rows) <= int(prompt is not None), "Prompt repeated or crossed the preflight route")
    if rows:
        method, req = rows[0]["method"], rows[0]["params"]
        need(method == "turn/start" and req["threadId"] == opened["thread_id"]
             and req["model"] == previous.MODEL and req["effort"] == previous.EFFORT
             and req["input"] == [{"type": "text", "text": prompt, "text_elements": []}],
             "Posted bytes differ from the frozen natural task")
    return len(rows)


def inside(leaf, info, source, selected, baseline, tasks, result, *, prompt=None, direct_leaf=None):
    from counter054_r1 import accounting, bind_thread

    app = meter = None
    try:
        work = leaf / "work"
        work.mkdir()
        if prompt is None:
            binding, meter = previous.route(leaf, work, info, source)
            app = previous.LiveApp(leaf, work, binding)
        else:
            binding, meter = r1.formal_route(leaf, work, info, source)
            app = r1.CounterApp(leaf, work, binding, ledger=meter)
        result["binding"] = pin(binding)
        profile = leaf.name if leaf.name in {"unregistered", "editable"} else "paired"
        opened, ref = open_app(app, binding, leaf, profile)
        result["opened"] = opened
        if prompt is not None:
            result["app_config_parity"] = r1.qualify_formal_app(leaf, opened, direct_leaf)
            bind_thread(meter, opened["thread_id"])
            app.counter_bound = True
        start = now()
        deadline = start + previous.WINDOW_NS
        need(deadline + 11_000_000_000 <= info["owner"].deadline_ns, "Host does not cover the original window")
        previous.BASE.arm(meter, start, deadline)
        result.update(ready_ns=start, budget_deadline_ns=deadline)
        if prompt is None:
            for name in tasks:
                result["actual_reads"][name] = capture_call(leaf, app, opened, info, result, name, ref, selected, baseline)
            result["status"] = "preflight_transport_read"
        else:
            turn = previous.BASE.ordinary_turn(app, opened["thread_id"], leaf, 1, prompt, deadline,
                                              {SERVER: previous.ALLOW})
            result["turn"] = pin(leaf / "turn_1/TURN.json")
            result["status"] = "answered" if turn["status"] == "pass" else "formal_turn_failed"
    except Exception:
        result["failure"] = traceback.format_exc()
        print(result["failure"], flush=True)
    finally:
        with (patch.object(previous.BASE, "TOOLS", tuple(previous.ALLOW)),
              patch.object(previous.BASE.SERVICE, "SERVER", SERVER)):
            previous.BASE.cleanup_app(app, meter, result, leaf)
        try:
            result["observed_turn_submissions"] = submitted(leaf, result.get("opened"), prompt)
            if prompt is not None and meter is not None:
                record = leaf / "COMBINED_BUSINESS_ATTEMPTS.json"
                put(record, accounting(meter))
                result["combined_budget"] = pin(record)
                if app.counter_error:
                    result["counter_observer_failure"] = app.counter_error
        except Exception:
            result["submission_boundary_failure"] = traceback.format_exc()


def case(leaf, arm, record, selected_case, *, prompt=None, direct_leaf=None):
    selected, baseline, registered, tasks = CONTROLS[selected_case]
    started, cpu = now(), process_time_ns()
    result = {"slot": leaf.name, "case": selected_case, "arm": arm, "status": "not_run", "captured_before": None,
              "observed_turn_submissions": None, "calls": [], "actual_reads": {}, "models_allowed": int(prompt is not None)}
    try:
        previous.SRC = Path(record["path"])
        source = scene.select(previous.SRC, record["product"]["commit"])
        need(source == record["product"], "Actual runtime package changed after source freeze")
        inlet = scene.fixture_for("foreground", DOSSIER, read(scene.INPUTS)) if selected_case == "foreground" else None
        if selected_case == "editable":
            inlet = mutable_catalog
        with scene.owned(leaf, selected, baseline, source, admitted_dossier=DOSSIER if registered else None, inlet=inlet) as info:
            info["row"]["id"] = leaf.name
            initial = scene.native(info, "before")
            result["captured_before"] = initial
            inside(leaf, info, source, selected, baseline, tasks, result, prompt=prompt, direct_leaf=direct_leaf)
            last = scene.native(info, "after")
            result["captured_after"] = last
            result["private_render_artifacts"] = previous.current_delivery(leaf, initial, last)
            result["native_unchanged"] = True
        if prompt is None and result["status"] == "preflight_transport_read":
            result["direct_wire"] = direct_wire(leaf, result)
    except Exception:
        result["native_or_custody_failure"] = traceback.format_exc()
        print(result["native_or_custody_failure"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        result.update(product=record["product"], wall_ns=now()-started, controller_cpu_ns=process_time_ns()-cpu,
                      owner_exit=pin(leaf / "OWNER_EXIT.json") if (leaf / "OWNER_EXIT.json").exists() else None)
        put(leaf / "RESULT.json", result)
    print(arm, selected_case, result["status"], result.get("observed_turn_submissions"), flush=True)
    return result


def preflight(generation, arm, sources, cases):
    out = ROOT / "preflight" / generation / arm
    out.mkdir(parents=True, exist_ok=False)
    record = sources[arm]
    put(out / "PLAN.json", {"record": record, "cases": cases, "parent_input": pin(ROOT / "intake/PLAN.json")})
    finished = {}
    for name in cases:
        leaf = out / name
        result = case(leaf, arm, record, name)
        if previous.safe(result) and result.get("direct_wire"):
            state = "pass"
        else:
            state = "failed"
        finished[name] = {"status": state, "receipt": pin(leaf / "RESULT.json")}
        if not result.get("owner_exit") or result.get("app_cleanup_failure"):
            break
    ok = set(finished) == set(cases) and all(row["status"] == "pass" for row in finished.values())
    put(out / "RESULT.json", {"status": "pass" if ok else "failed", "cases": finished, "models": 0, "product": record})
    return ok


def formal(generation, sources, gate_file):
    gate = read(gate_file)
    need(gate["status"] == "pass" and gate["sources"] == sources and gate["models"] == 0
         and gate["ordinary_original_image_transport_verified"] and set(gate["preflight"]) == {"A", "B"},
         "Mandatory ordinary numeric/image/client qualification is not sealed")
    counter_file = checked(read(ROOT / "intake/PLAN.json")["counter_gate"])
    counter = read(counter_file)
    need(counter["status"] == "pass" and counter["models"] == 0 and
         checked(counter["counter"]) == r1.HERE / "counter054_r1.py"
         and checked(counter["relay"]) == r1.HERE / "relay054_r1.py", "054-R1 metering source is different")
    evidence = {key: pin(checked(gate[key])) for key in ("geometry", "geometry_inputs", "rubric", "photo_addendum", "independent_app_equivalence")}
    folder = ROOT / "formal" / generation
    folder.mkdir(parents=True, exist_ok=False)
    claim = {"gate": pin(gate_file), "intake": pin(ROOT / "intake/PLAN.json"), "runner": pin(Path(__file__)),
             "order": ORDER, "claimed_ns": now(), "counter": pin(counter_file), "private_evidence": evidence}
    with (folder.parent / "FORMAL_CLAIM.json").open("x", encoding="utf8") as out:
        json.dump(claim, out, ensure_ascii=False, indent=2)
    put(folder / "EXCLUSIVE_CLAIM.json", claim)
    results = {}
    for name, arm, task in ORDER:
        direct_leaf = checked(gate["preflight"][arm][task]).parent
        leaf = folder / name
        result = case(leaf, arm, sources[arm], task, prompt=PROMPTS[task], direct_leaf=direct_leaf)
        results[name] = pin(leaf / "RESULT.json")
        if not previous.safe(result) or result.get("counter_observer_failure") or result["observed_turn_submissions"] != 1:
            break
    complete = len(results) == len(ORDER)
    put(folder / "RESULT.json", {"order": ORDER, "cells": results, "complete": complete, "no_replacement": True})
    return complete


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("preflight", "formal"))
    cli.add_argument("--generation", required=True)
    cli.add_argument("--arm", choices=("A", "B"))
    cli.add_argument("--cases", nargs="+", choices=tuple(CONTROLS))
    cli.add_argument("--candidate-src", type=Path)
    cli.add_argument("--candidate-commit")
    cli.add_argument("--gate", type=Path)
    options = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", options.generation), "Invalid new generation")
    need(bool(options.candidate_src) == bool(options.candidate_commit), "Both frozen B source and commit are required")
    sources = prepare(options.candidate_src, options.candidate_commit)
    if options.mode == "preflight":
        need(options.arm in sources, "The exact selected arm must be available")
        return preflight(options.generation, options.arm, sources, options.cases or list(CONTROLS))
    need(options.gate and set(sources) == {"A", "B"}, "The sealed arms and engineering gate are required")
    return formal(options.generation, sources, options.gate)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

