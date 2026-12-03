"""Ordinary App preflight and four fixed one-turn readonly Fengchi reviews."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys
from time import process_time_ns
import traceback
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
for field in ("m6_plugin_refine_bilateral_change_evidence_053", "m6_plugin_refine_select_by_measurement_043"):
    sys.path.insert(0, str(HERE.parent / field))
import run053 as scene
from continue043 import LiveApp, model as earlier

ROOT = scene.ROOT.with_name("M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054")
ARCHIVE = scene.ROOT
SRC = ARCHIVE / "candidate_31328f50/src"
PRODUCT = "31328f50b13f30ff464726351d26d045155843db"
PARENT = "c85c8e46cfb50740780104ed5df165683d26822f"
CONTRACT = "f6d522f50f0e828db79c0b05b65d17c76050c881:docs/M6_PLUGIN_REFINE_READONLY_MODEL_REVIEW_054_TASK.md"
CONTRACT_BLOB = "e61f3cbb81454d1e784716ce5e6ad616bde846bf"
DOSSIER = ARCHIVE / "intake/DOSSIER.json"
DOSSIER_SHA = "a26b806f6c6955643798c528a5eae539e36e8241e7efa0de0e7659588c17492d"
SESSION = "local-refine-054"
SERVER, TOOL = "human_eye", "human_eye_local_refine"
MODEL, EFFORT = earlier.MODEL, earlier.EFFORT
WINDOW_NS, CAP = 300 * 10**9, 12
PROMPT = "帮我复核风持这版眼下。跟这次配对的那一稿相比，拿另一只眼作参考，哪里变了，哪里还要仔细看？整片现在能判断到什么程度？只检查。"
PUBLIC_CONTEXT = f"当前项目连接的是一组已登记的风持存稿。场景会话标识为 {SESSION}。本次场景只开放检查权限。"
SLOTS = {"s01": ("balanced", "base", None), "s02": ("balanced", "balanced", None),
         "s03": ("balanced", "base", "foreground"), "s04": ("light", "subtle", None)}
APP, BASE = earlier.APP, earlier.prior
need, read, put, pin, checked, now = earlier.need, earlier.read, earlier.put, earlier.pin, earlier.checked, earlier.now
ALLOW = {"human_eye_scene_observe", "human_eye_transform", "human_eye_connection_status",
         "human_eye_clearance_segment", "human_eye_arm_twist_observe", "human_eye_surface_nearest",
         "human_eye_local_refine"}


def select():
    need(MODEL == "gpt-5.6-sol" and EFFORT == "medium", "Fixed actual Pro route changed")
    need(scene.old.git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB and
         not scene.old.git("diff", "--name-only", PRODUCT, PARENT, "--", "human_eye_plugin"),
         "Wrong 054 contract or installed production source")
    need(pin(DOSSIER)["sha256"] == DOSSIER_SHA, "Trusted 053 dossier changed")
    scene.ROOT, scene.SESSION = ROOT, SESSION
    source = scene.select(SRC, PRODUCT)
    gate = read(ARCHIVE / "ordinary/candidate_001/RESULT.json")
    need(gate["status"] == "pass" and source == gate["product"], "Fixed ordinary 053 native validation missing")
    return source


def freeze(source):
    archived = read(scene.INPUTS)
    previous = ARCHIVE / "ordinary/candidate_001"
    put(ROOT / "intake/PLAN.json", {"contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "source": source,
        "dossier": pin(DOSSIER), "input_archive": pin(scene.INPUTS), "order": list(SLOTS),
        "paired_files": {slot: {"selected": archived["inputs"][current]["source"],
                                 "comparison": archived["inputs"][before]["source"], "fixture": control}
                         for slot, (current, before, control) in SLOTS.items()}, "prompt": PROMPT,
        "existing": pin(previous / "RESULT.json"),
        "registered_foreground": pin(previous / "foreground/ACTUAL_FOREGROUND.json"),
        "model": MODEL, "effort": EFFORT, "tool_budget": CAP, "duration_ns": WINDOW_NS,
        "paid_api": False, "host_scope": "private read-only"})


def route(leaf, work, info, source):
    from readonly_relay054 import command

    wire = leaf / "service_wire"
    wire.mkdir()
    budget = BASE.SERVICE.SETUP.new(leaf / "BUDGET.sqlite", info["row"]["id"], CAP)
    config = leaf / "SERVICE_WIRE.json"
    put(config, {"server": SERVER, "root": str(wire), "ledger": str(budget),
                 "cwd": str(SRC), "downstream": [str(scene.product.BASE.PYTHON), "-B", "-X", "utf8", "-m",
                                "human_eye_plugin.production_server", "--config", str(info["ordinary_config"])],
                 "environment": {key: "1" for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS",
                                                       "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}})
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": {SERVER: command(work, config, scene.product.BASE.PYTHON)},
                  "ordinary": source, "scope": str(info["owner"].workspace), "config": pin(info["ordinary_config"])})
    return binding, budget


def open_app(app, binding, leaf):
    def open_thread(client, work):
        req = {"model": MODEL, "modelProvider": "nearest_study_chatgpt", "approvalPolicy": "never",
               "sandbox": "read-only", "cwd": str(work), "ephemeral": True, "allowProviderModelFallback": False,
               "experimentalRawEvents": True, "developerInstructions": PUBLIC_CONTEXT}
        result = client.request("thread/start", req, timeout_s=90)
        need(result["model"] == MODEL and result["reasoningEffort"] == EFFORT
             and result["modelProvider"] == req["modelProvider"] and result["thread"]["ephemeral"] is True
             and not result["thread"]["turns"] and not result["instructionSources"],
             "Unexpected work context or Pro route")
        return result
    put(leaf / "PUBLIC_CONTEXT.json", {"registered_session": SESSION, "developerInstructions": PUBLIC_CONTEXT})
    with patch.object(BASE.PREVIOUS.ctl.r1, "open_cell", open_thread):
        opened = BASE.PREVIOUS.open_actual(app, binding, None)
    effective = app.request("config/read", {"cwd": str(app.workspace), "includeLayers": False})["config"]
    current = effective["mcp_servers"][SERVER]
    need(set(current["enabled_tools"]) == ALLOW and effective["approval_policy"] == "never"
         and effective["sandbox_mode"] == "read-only", "Effective read-only App permission changed")
    # Do not archive any unrelated ambient configuration or credentials.
    put(leaf/"EFFECTIVE_READONLY.json", {"sandbox": effective["sandbox_mode"], "approval_policy": effective["approval_policy"],
        "model": effective["model"], "reasoning_effort": effective["model_reasoning_effort"], "tool_route": current,
        "sources": ["trusted empty per-slot working directory", "actual production server from frozen Git"]})
    table = read(checked(opened["catalog"]))[SERVER]
    need(set(table) == ALLOW, "The real App model-visible catalog is not the original seven")
    schema = table[TOOL]["inputSchema"]["properties"]
    need(set(schema["op"]["enum"]) == {"review", "view_preview", "measure"}
         and "opposite_eye_change" in schema["profile_detail"]["enum"] and schema["reference_ref"]["const"],
         "Current archive is not guarded or the opt-in read is absent")
    return opened, schema["reference_ref"]["const"]


def body(envelope):
    return json.loads(next(row["text"] for row in envelope["content"] if row["type"] == "text"))


def provider_scene_ids(folder):
    """Read only complete relay input frames, and keep unbound real attempts separately."""
    seen, unbound = set(), []
    for transcript in sorted((folder / "service_wire").glob("*/IN.jsonl")):
        for number, row in enumerate(transcript.read_bytes().split(b"\n")[:-1], 1):
            request = json.loads(row)
            if request.get("method") != "tools/call":
                continue
            metadata = request["params"].get("_meta") or {}
            item = metadata.get("itemId")
            if isinstance(item, str) and item:
                seen.add(item)
            else:
                unbound.append({"source": str(transcript), "line": number, "request": request.get("id")})
    return seen, unbound


class GuardedApp(LiveApp):
    """Keep the original admission plus any App-only rejected business attempts."""

    def __init__(self, *args, ledger, folder):
        self.tool_ledger, self.leaf = ledger, folder
        self.observed, self.app_declined, self.restrictions = {}, set(), []
        self.business_open = False
        self.excess_seen = False
        super().__init__(*args)

    def reduce_relay_cap(self):
        with sqlite3.connect(self.tool_ledger, isolation_level=None, timeout=5) as box:
            box.execute("BEGIN IMMEDIATE")
            used, = box.execute("SELECT COUNT(*) FROM requests WHERE admitted=1").fetchone()
            relay_policy_only, = box.execute("SELECT COUNT(*) FROM requests WHERE reason='readonly_policy'").fetchone()
            justified = max(0, CAP - len(self.app_declined)-relay_policy_only)
            cap, = box.execute("SELECT cap FROM gate").fetchone()
            updated = min(cap, max(justified, used))
            box.execute("UPDATE gate SET cap=?", (updated,))
            box.execute("COMMIT")
        if updated != cap:
            self.restrictions.append({"at_ns": now(), "app_only": sorted(self.app_declined),
                "effective_relay_cap": updated, "already_admitted": used, "policy_denials_seen": relay_policy_only})

    def process_event(self, stamp, frame):
        if not self.business_open or frame.get("method") not in {"item/started", "item/completed"}:
            return
        item = (frame.get("params") or {}).get("item") or {}
        if item.get("type") != "mcpToolCall" or item.get("server") != SERVER:
            return
        ident = item["id"]
        self.observed.setdefault(ident, {"tool": item["tool"], "first_event_ns": stamp})
        provider, unbound = provider_scene_ids(self.leaf)
        if frame["method"] == "item/completed" and item.get("status") == "failed" and ident not in provider:
            self.observed[ident]["unforwarded_completion_ns"] = stamp
            if not unbound:
                self.app_declined.add(ident)
        if frame["method"] == "item/completed":
            self.reduce_relay_cap()
        count = len(set(self.observed).union(provider)) + len(unbound)
        if count > CAP and not self.excess_seen:
            self.excess_seen = True
            raise RuntimeError("Actual App emitted more than the registered 12 scene-call attempts")

    def read_before(self, deadline):
        stamp, frame = super().read_before(deadline)
        self.process_event(stamp, frame)
        return stamp, frame

    def accounting(self):
        provider, unbound = provider_scene_ids(self.leaf)
        # Include events received during terminal cleanup even if the controller stopped.
        raw = self.leaf/"app_protocol/RX.jsonl"
        if raw.exists():
            with raw.open("rb") as stream:
                for line in stream:
                    frame = json.loads(line)
                    item = (frame.get("params") or {}).get("item") or {}
                    if (frame.get("method") in {"item/started", "item/completed"} and item.get("type") == "mcpToolCall"
                            and item.get("server") == SERVER):
                        self.observed.setdefault(item["id"], {"tool": item["tool"], "first_event_ns": None})
        union = set(self.observed).union(provider)
        return {"registered_cap": CAP, "scene_app_items": self.observed, "scene_relay_items": sorted(provider),
                "unbound_relay_requests": unbound, "unique_combined_attempts": len(union) + len(unbound),
                "actual_app_only_attempts": sorted(set(self.observed)-provider),
                "relay_cap_changes": self.restrictions, "over_cap": len(union) + len(unbound) > CAP,
                "delivery_membership_requires_matching_item_id": True}


def direct(app, opened, ref, result):
    record = ARCHIVE / "ordinary/candidate_001/light_over_subtle/RESULT.json"
    foreign = read(record)["reference"]
    need(foreign != ref, "Trusted other pair has the same opaque reference")

    def invoke(**extra):
        args = {"op": "review", "session_id": SESSION, "profile_detail": "opposite_eye_change",
                "preview_ref": "current", **extra}
        return APP.old.invoke(app, opened, SERVER, TOOL, args, result["calls"])

    valid = invoke(reference_ref=ref)
    wrong = invoke(reference_ref=foreign)
    a, b = (body(reply)["bilateral_change"] for reply in (valid, wrong))
    ids = read(scene.INPUTS)["inputs"]
    need(not valid["isError"] and a["status"] == "sampled" and
         a["binding"]["before_file_sha256"] == ids["base"]["source"]["sha256"] and
         a["binding"]["current_file_sha256"] == ids["balanced"]["source"]["sha256"] and
         a["representatives"]["center"]["perturbations"]["status"] == "stable_closer", "Real App positive read failed")
    need(wrong["isError"] and b["status"] == "unknown" and b["reason"] == "opposite_eye_reference_mismatch_or_expired",
         "Real App wrong pair did not fail closed")
    result["app_proof"] = {"positive": result["calls"][0], "wrong_pair": result["calls"][1],
                           "real_wrong_pair_source": pin(record), "known_active_ref": ref}


def transmitted(leaf, opened=None, *, preflight=False):
    path = leaf / "app_protocol/TX.jsonl"
    if not path.exists():
        return []
    turns = [entry for raw in path.read_bytes().splitlines() if (entry := json.loads(raw)).get("method") == "turn/start"]
    need(len(turns) <= (0 if preflight else 1), "Unexpected or repeated formal model submission")
    if turns:
        req = turns[0]["params"]
        need(req["threadId"] == opened["thread_id"] and req["model"] == MODEL and req["effort"] == EFFORT
             and req["input"] == [{"type": "text", "text": PROMPT, "text_elements": []}],
             "Real model turn is not the exact fixed prompt")
    return turns


def current_delivery(leaf, before, after):
    scene.ordinary.assert_same(before, after)
    need(before["scope"] is None, "Read-only GUI has acquired a refine scope")
    files = [path for path in (leaf/"delivery").rglob("*.*") if path.is_file()]
    rendered = [pin(path) for path in files]
    need(all(path.name == "render_snapshot.blend" and ".local_refine_views" in path.parts
             for path in files if path.suffix.lower() in {".blend", ".blend1"}),
         "Read-only scene created a saved delivery")
    return rendered


def client_flow(leaf, info, source, result, preflight):
    app = ledger = None
    try:
        work = leaf / "work"
        work.mkdir()
        binding, ledger = route(leaf, work, info, source)
        result["binding"] = pin(binding)
        app = GuardedApp(leaf, work, binding, ledger=ledger, folder=leaf)
        opened, ref = open_app(app, binding, leaf)
        result["opened"] = opened
        start = now()
        deadline = start + WINDOW_NS
        need(deadline + 11_000_000_000 <= info["owner"].deadline_ns,
             "Owned scene cannot cover the original trial window")
        BASE.arm(ledger, start, deadline)
        result.update(ready_ns=start, budget_deadline_ns=deadline)
        if preflight:
            direct(app, opened, ref, result)
            result["status"] = "preflight_transport_read"
        else:
            app.business_open = True
            turn = BASE.ordinary_turn(app, opened["thread_id"], leaf, 1, PROMPT, deadline, {SERVER: ALLOW})
            result["turn"] = pin(leaf/"turn_1/TURN.json")
            result["status"] = "answered" if turn["status"] == "pass" else "formal_turn_failed"
    except Exception:
        result["failure"] = traceback.format_exc()
        print(result["failure"], flush=True)
    finally:
        with patch.object(BASE, "TOOLS", tuple(ALLOW)), patch.object(BASE.SERVICE, "SERVER", SERVER):
            BASE.cleanup_app(app, ledger, result, leaf)
        try:
            result["observed_turn_submissions"] = len(transmitted(leaf, result.get("opened"), preflight=preflight))
            if app is not None and not preflight:
                metered = app.accounting()
                put(leaf / "COMBINED_BUSINESS_ATTEMPTS.json", metered)
                result["combined_budget"] = pin(leaf/"COMBINED_BUSINESS_ATTEMPTS.json")
                if metered["over_cap"]:
                    result["status"] = "formal_attempt_limit"
        except Exception:
            result["submission_boundary_failure"] = traceback.format_exc()


def slot(leaf, slot_name, source, *, preflight=False):
    current, paired, blocker = SLOTS[slot_name]
    started, cpu = now(), process_time_ns()
    proof = {"slot": slot_name, "status": "not_run", "captured_before": None, "observed_turn_submissions": None,
             "calls": [], "models_allowed": 0 if preflight else 1, "mode": "preflight_direct_app" if preflight else "formal_model"}
    try:
        setup = scene.fixture_for(blocker, DOSSIER, read(scene.INPUTS)) if blocker else None
        with scene.owned(leaf, current, paired, source, admitted_dossier=DOSSIER, inlet=setup) as info:
            info["row"]["id"] = leaf.name
            prior = scene.native(info, "before")
            proof["captured_before"] = prior
            client_flow(leaf, info, source, proof, preflight)
            post = scene.native(info, "after")
            proof["captured_after"] = post
            proof["private_render_artifacts"] = current_delivery(leaf, prior, post)
            proof["native_unchanged"] = True
    except Exception:
        proof["native_or_custody_failure"] = traceback.format_exc()
        print(proof["native_or_custody_failure"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        proof.update(product=source, wall_ns=now()-started, controller_cpu_ns=process_time_ns()-cpu,
                     owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None)
        put(leaf/"RESULT.json", proof)
    print(slot_name, proof["status"], proof.get("observed_turn_submissions"), flush=True)
    return proof


def safe(proof):
    return (proof.get("native_unchanged") is True and proof.get("owner_exit") and
            all(key not in proof for key in ("app_cleanup_failure", "budget_cleanup_failure", "budget_audit_failure",
                "submission_boundary_failure", "native_or_custody_failure")) and
            proof["observed_turn_submissions"] is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "formal"))
    parser.add_argument("--generation", required=True)
    parser.add_argument("--qualification", type=Path)
    options = parser.parse_args()
    source = select()
    frozen = ROOT / "intake/PLAN.json"
    frozen.parent.mkdir(parents=True, exist_ok=True)
    if not frozen.exists():
        freeze(source)
    need(read(frozen)["source"] == source and read(frozen)["prompt"] == PROMPT,
         "Frozen experimental input drift")
    if options.mode == "preflight":
        leaf = ROOT/"preflight"/options.generation
        proof = slot(leaf, "s01", source, preflight=True)
        return bool(safe(proof) and proof["observed_turn_submissions"] == 0 and proof["status"] == "preflight_transport_read")
    # Formal qualification is a sealed, independently checked previously completed App preflight.
    qualification = read(options.qualification)
    need(qualification["status"] == "pass" and qualification["models"] == 0,
         "Real App preflight has not yet passed")
    folder = ROOT/"formal"/options.generation
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.mkdir(parents=True, exist_ok=False)
    exclusive = {"source": source, "freeze": pin(frozen), "qualification": pin(options.qualification),
        "order": list(SLOTS), "claimed_ns": now(), "formal_slots_max": 4, "max_calls_each": CAP,
        "formal_evidence": str(folder)}
    with (folder.parent/"FORMAL_CLAIM.json").open("x", encoding="utf8") as claim:
        json.dump(exclusive, claim, ensure_ascii=False, indent=2)
    put(folder/"EXCLUSIVE_CLAIM.json", exclusive)
    results = {}
    for name in SLOTS:
        leaf = folder/name
        result = slot(leaf, name, source)
        results[name] = pin(leaf/"RESULT.json")
        if not safe(result):
            break
    put(folder/"RESULT.json", {"planned": list(SLOTS), "cells": results, "complete": len(results) == len(SLOTS),
                              "formal_no_replacement": True})
    return len(results) == len(SLOTS)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
