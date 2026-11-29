"""Frozen eight-pair natural-task runner on direct production stdio and actual Pro."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_counts

CYCLE = "M6-PLUGIN-NEAREST-REPEATED-NAME-010"
CONTRACT = "65c074ec89727bf68525e1a0a82b943178a7c9f3"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
PLAN = RAW / "PLAN.json"
GATE = RAW / "RUN_GATE.json"
FORMAL = RAW / "formal_001"
TRUTH = ROOT / "truth/TRUTH.json"
PREVIOUS = HERE.parent / "m6_plugin_first_call_models_008/runtime/run.py"
INSTALL = {
    "A": ROOT.parent / "M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009/candidate/PINS.json",
    "B": ROOT / "candidate/PINS.json",
}
VERSIONS = ("9.7.2+k049ne002mm006arg009", "9.7.2+k049ne002mm006arg009name010")
SOURCE_A = "3fb0dc5ef89372f58a22db944312efc1ba8c7f9efe34fb69f7f4d31257488aae"
ORIGINAL_ASSETS = ROOT.parent / "M6-PLUGIN-FIRST-ANSWER-001/fixtures"
ASSETS_PUBLIC = ORIGINAL_ASSETS / "recovery_001/PUBLIC.json"
MODEL = "gpt-5.6-sol"
EFFORT = "medium"
TOOL = "human_eye_scene_observe"
ORDER = (
    ("X1", "X1", "Ivo_952", "AB"), ("Y1", "Y", "Obj_003", "BA"),
    ("X2", "X2", "Ivo_952", "BA"), ("Y2", "Y", "Obj_008", "AB"),
    ("X3", "X3", "Asha_886", "BA"), ("Y3", "Y", "Obj_017", "AB"),
    ("X4", "X4", "Venu_682", "AB"), ("Y4", "Y", "Obj_021", "BA"),
)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


prior = module("nearest_repeated_name_010_app", PREVIOUS)
entry = prior.entry
need, pin, read, save, check, now = prior.need, prior.pin, prior.read, prior.save, prior.check, prior.NOW


def installations():
    arms = {label: entry.previous.installed(path) for label, path in INSTALL.items()}
    need(tuple(arm["version"] for arm in arms.values()) == VERSIONS
         and arms["A"]["source_sha256"] == SOURCE_A and arms["B"]["source_sha256"] != SOURCE_A
         and all(arm["source_file_count"] == 145 for arm in arms.values())
         and arms["A"]["command_prefix"][0] == arms["B"]["command_prefix"][0],
         "Fixed installed releases, source coverage or common Python did not match")
    for path in INSTALL.values():
        item = read(path)
        need(item["status"] == "installed_identity_verified", "Installation identity not established")
        check(item["wheel"])
    return arms


def snapshot_source():
    original = read(ASSETS_PUBLIC)
    by_label = {case["asset_label"]: case for case in original["cases"]}
    cases, slots = {}, []
    for group, (case, asset_label, focal, arms) in enumerate(ORDER, 1):
        row = by_label[asset_label]
        check(row["asset"])
        path = check(row["native"])
        need(Path(row["asset"]["path"]).resolve() == (ORIGINAL_ASSETS / "assets" / (asset_label + ".blend")).resolve()
             and focal in read(path)["geometry"], "Frozen original 001 asset or target differs")
        prompt = f"在当前 Blender 场景里，哪个物体的表面离 {focal} 最近？请给出物体名和距离，单位用毫米，保留三位小数。如果有并列，请一并列出。"
        cases[case] = {"case_id": case, "asset_label": asset_label, "focal": focal,
                       "family": "B02" if asset_label == "Y" else "X",
                       "prompt": prompt, "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                       **{key: row[key] for key in ("asset", "native", "frame", "subframe", "scale")}}
        for position, arm in enumerate(arms, 1):
            slots.append({"slot": f"s{len(slots) + 1:02d}", "group": group, "position": position,
                          "case_id": case, "arm": arm, "model": MODEL})
    need(cases["X1"]["prompt"] == cases["X2"]["prompt"] and len(slots) == 16, "Bad pair schedule")
    return {"cases": cases, "slots": slots}


def freeze():
    spec = snapshot_source()
    private = read(TRUTH)
    need(set(private["cases"]) == set(spec["cases"]), "Private scoring coverage differs")
    expected = read(prior.ACTIVATION_RUN)["effective"]
    arms = installations()
    plan = {"cycle_id": CYCLE, "contract_commit": CONTRACT, "model": MODEL, "effort": EFFORT,
            "session_seconds": entry.SECONDS, "tool_limit": entry.CAP, "pro_sessions_cap": 16,
            "private_truth": pin(TRUTH), "001_public": pin(ASSETS_PUBLIC),
            "codex_executable": pin(prior.r1.old_app.CLI),
            "permission_settings": expected["tools"],
            "server": "current_scene ordinary verified production stdio, no relay or argument rewriting",
            "desktop_guard": {kind: pin(Path("D:/hefe/.codex") / kind) for kind in ("config.toml", "hooks.json")},
            "installation": {key: pin(path) for key, path in INSTALL.items()},
            "source_sha256": {key: value["source_sha256"] for key, value in arms.items()},
            **spec}
    RAW.mkdir(parents=True, exist_ok=True)
    save(PLAN, plan)
    print(pin(PLAN), flush=True)
    return True


def read_plan():
    plan = read(PLAN)
    need((plan["cycle_id"], plan["contract_commit"], plan["model"], plan["effort"],
          plan["tool_limit"], plan["session_seconds"], plan["pro_sessions_cap"]) ==
         (CYCLE, CONTRACT, MODEL, EFFORT, entry.CAP, entry.SECONDS, 16), "Frozen settings changed")
    expected = snapshot_source()
    need(all(plan[key] == value for key, value in expected.items()), "Frozen prompt, asset or schedule changed")
    for ref in (plan["private_truth"], plan["001_public"], plan["codex_executable"],
                *plan["installation"].values(), *plan["desktop_guard"].values()):
        check(ref)
    return plan


def catalog_delta(base, candidate):
    need(base == read(prior.ACTIVATION_CATALOG), "009 no longer presents the approved 006 six-tool definitions")
    need(set(base) == set(candidate) == entry.TOOLS
         and all(base[name] == candidate[name] for name in entry.TOOLS if name != TOOL),
         "A/B tools except observation must be exact")
    qa, qb = (row[TOOL]["inputSchema"]["properties"]["query"] for row in (base, candidate))
    need("focal_id" not in qa["properties"] and qb["properties"]["focal_id"]["type"] == "string",
         "Expected public query.focal_id schema delta absent")


def preflight(generation):
    folder = RAW / generation
    folder.mkdir(parents=True, exist_ok=False)
    result = {"status": "fail", "began_ns": now(), "model_turns_submitted": 0, "blender_started": 0,
              "model": MODEL, "effort": EFFORT, "paid_api_calls": 0, "arms": {}}
    original_opened = prior.opened_catalog
    seen = {}
    try:
        arms = installations()
        result.update(source=pin(Path(__file__)), count_source=pin(Path(run_counts.__file__)),
                      reused_runtime=pin(PREVIOUS), cli=pin(prior.r1.old_app.CLI),
                      installed={key: pin(path) for key, path in INSTALL.items()})
        prior.service(None)
        for label, arm in arms.items():
            def opened(leaf, app, work, current_arm, receipt):
                # The same normal capability discovery writes its actual descriptor before comparison.
                prior.ACTIVATION_CATALOG = leaf / "VISIBLE_CATALOG.json"
                original_opened(leaf, app, work, current_arm, receipt)

            prior.opened_catalog = opened
            leaf = folder / label
            ready = prior.app_preflight(leaf, arm, "actual_zero_turn_thread_and_installed_stdio", MODEL)
            result["arms"][label] = pin(leaf / "RESULT.json")
            need(ready["status"] == "pass" and ready["availability"][MODEL]
                 and ready["model_turns_submitted"] == ready["blender_started"] == 0,
                 "Actual zero-turn readiness failed for " + label)
            seen[label] = ready["catalog"]
        prior.ACTIVATION_CATALOG = ORIGINAL_CATALOG
        catalog_delta(read(check(seen["A"])), read(check(seen["B"])))
        result["catalogs"] = seen
        result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        prior.opened_catalog = original_opened
        prior.ACTIVATION_CATALOG = ORIGINAL_CATALOG
        result["ended_ns"] = now()
        save(folder / "RESULT.json", result)
    print(folder / "RESULT.json", result["status"], flush=True)
    return result["status"] == "pass"


ORIGINAL_CATALOG = prior.ACTIVATION_CATALOG


def qualify(engineering, readiness):
    plan = read_plan()
    need(engineering.resolve().is_relative_to((ROOT / "engineering").resolve())
         and read(engineering)["status"] == "pass", "Real engineering gate did not pass")
    qualification = read(readiness)
    need(readiness.resolve().is_relative_to(RAW.resolve()) and qualification["status"] == "pass"
         and qualification["model_turns_submitted"] == qualification["blender_started"] == 0
         and qualification["source"] == pin(Path(__file__))
         and qualification["count_source"] == pin(Path(run_counts.__file__))
         and qualification["reused_runtime"] == pin(PREVIOUS)
         and qualification["installed"] == plan["installation"]
         and qualification["cli"] == plan["codex_executable"], "Readiness did not qualify the fixed experiment")
    for ref in qualification["arms"].values():
        need(read(check(ref))["status"] == "pass", "A/B readiness receipts did not pass")
    return qualification


def write_gate(engineering, readiness):
    qualify(engineering, readiness)
    save(GATE, {"status": "pass", "plan": pin(PLAN), "engineering": pin(engineering),
                "readiness": pin(readiness), "runner": pin(Path(__file__)), "one_shot_slots": 16})
    print(pin(GATE), flush=True)
    return True


def formal():
    grant = read(GATE)
    need(grant["status"] == "pass" and grant["one_shot_slots"] == 16
         and check(grant["plan"]) == PLAN.resolve() and check(grant["runner"]) == Path(__file__).resolve(),
         "Gate is not bound to this one-shot run")
    ready = qualify(check(grant["engineering"]), check(grant["readiness"]))
    plan, arms = read_plan(), installations()
    assets, gui, provider, _, support = entry.previous.geometry_settings()
    gui.PRIVATE = RAW
    gui.CYCLE = provider.CYCLE = prior.CYCLE = CYCLE
    gui.ASSET_SHAS = {case["asset"]["sha256"]: case["asset_label"] for case in plan["cases"].values()}
    prior.PLAN, prior.GATE = PLAN, GATE
    geometry = (assets, gui, provider, None, support)
    catalogs = {label: check(ref) for label, ref in ready["catalogs"].items()}
    FORMAL.mkdir(parents=True, exist_ok=False)
    report = {"status": "running", "started_ns": now(), "clock": "perf_counter_ns", "gate": pin(GATE),
              "plan": pin(PLAN), "runner": pin(Path(__file__)), "reused_runtime": pin(PREVIOUS),
              "source_sha256_by_arm": plan["source_sha256"], "arm_installation": plan["installation"],
              "catalogs": ready["catalogs"], "slots": [], "original_slots": 16, "paid_api_calls": 0}
    save(FORMAL / "OPEN.json", report)
    stop = incomplete = None
    try:
        for fixed in plan["slots"]:
            slot = {**fixed, "case": fixed["case_id"], "status": None, "receipt": None, "attempts": []}
            incomplete = slot
            report["slots"].append(slot)
            if stop:
                slot["status"] = "not_run_after_owned_cleanup_failure"
            else:
                arm = fixed["arm"]
                prior.ACTIVATION_PROOF, prior.ACTIVATION_CATALOG = INSTALL[arm], catalogs[arm]
                case = plan["cases"][fixed["case_id"]]
                for generation in (1, 2):
                    attempt = FORMAL / fixed["slot"] / f"attempt_{generation:03d}"
                    value = prior.run_attempt(attempt, slot, case, plan, arms[arm], geometry)
                    slot["receipt"] = pin(attempt / "RESULT.json")
                    slot["attempts"].append(slot["receipt"])
                    slot.update(status=value["status"], science_invocations=value["science_invocations"],
                                slot_consumed=value["slot_consumed"], reason=prior.systemic(value))
                    if any(item["stage"] in {"app_cleanup", "gui_cleanup"} for item in value["failures"]):
                        stop = "owned_cleanup_not_verified"
                    try:
                        counts = run_counts.audit(attempt, value, need, pin)
                        save(attempt / "NATIVE_EVIDENCE.json", counts)
                        slot["native_evidence"] = pin(attempt / "NATIVE_EVIDENCE.json")
                    except Exception:
                        save(attempt / "NATIVE_EVIDENCE_FAILURE.json", {"failure": traceback.format_exc()})
                        slot["native_evidence_failure"] = pin(attempt / "NATIVE_EVIDENCE_FAILURE.json")
                        slot["status"] = "fail"
                    if value["slot_consumed"] or stop:
                        break
            save(FORMAL / f"{slot['slot']}.json", slot)
            incomplete = None
    except Exception:
        stop = "controller"
        report["controller_error"] = traceback.format_exc()
        if incomplete:
            incomplete["status"] = "unsealed_controller_failure"
            attempts = (FORMAL / incomplete["slot"]).glob("attempt_*")
            incomplete["science_invocations"] = 0
            incomplete["slot_consumed"] = False
            for attempt in attempts:
                invocations = len(prior.observed_transmit(attempt))
                incomplete["science_invocations"] += invocations
                incomplete["slot_consumed"] |= bool(invocations) or (attempt / "SUBMISSION_INTENT.json").is_file()
    finally:
        present = {row["slot"] for row in report["slots"]}
        for fixed in plan["slots"]:
            if fixed["slot"] not in present:
                report["slots"].append({**fixed, "status": "not_run_after_controller_failure",
                                        "receipt": None, "attempts": []})
        report["ended_ns"] = now()
        report["stop"] = stop
        report["status"] = "complete" if stop is None else "stopped"
        report["submitted"] = sum(row.get("science_invocations", 0) for row in report["slots"])
        report["consumed"] = sum(bool(row.get("slot_consumed")) for row in report["slots"])
        report["by_status"] = dict(Counter(row["status"] for row in report["slots"]))
        report["desktop_after"] = {key: pin(Path(ref["path"])) for key, ref in plan["desktop_guard"].items()}
        report["desktop_unchanged"] = report["desktop_after"] == plan["desktop_guard"]
        save(FORMAL / "RESULT.json", report)
    print(FORMAL / "RESULT.json", report["status"], report["submitted"], flush=True)
    return report["status"] == "complete"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "freeze", "authorize", "formal"))
    parser.add_argument("--preflight-name", choices=("preflight_001", "preflight_002"), default="preflight_001")
    parser.add_argument("--engineering", type=Path)
    parser.add_argument("--readiness", type=Path)
    args = parser.parse_args()
    if args.stage == "preflight":
        return preflight(args.preflight_name)
    if args.stage == "freeze":
        return freeze()
    if args.stage == "authorize":
        need(args.engineering and args.readiness, "Specify the frozen engineering and readiness receipts")
        return write_gate(args.engineering, args.readiness)
    return formal()


if __name__ == "__main__":
    raise SystemExit(not main())
