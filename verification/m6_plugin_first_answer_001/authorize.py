"""Pin the tested permissions, source, and identical input before model submission."""
from __future__ import annotations

import argparse
from pathlib import Path

from analyze import has_atoms, raw_sufficient, selected_turn
from study import RAW, RUNS, COMMON, SHORT, SOURCE, pin, read, save, verify

OLD_FIXTURE = RUNS / "M6-R3-NEAREST-ANSWER-002-R1/fixture/FREEZE.json"


def need(condition, finding):
    if not condition:
        raise ValueError(finding)


def optional_plan():
    old = read(OLD_FIXTURE)
    pub = read(verify(old["public_spec"])["path"])
    asset = verify(old["asset"])
    native = verify(old["native_readback"])
    prompt = (f"当前 Blender 场景中，哪些对象的表面距离离 {pub['focal']} 最近？"
              "请列出全部并列最近的对象，并报告最小表面距离，精确到 0.001 毫米。")
    scope = read(RAW / "SCOPE.json")
    return save(RAW / "PREFLIGHT_PLAN.json", {
        "case_scope": "one existing independent tiny scene; separate from all ten formal cases",
        "cases": [{"case_id": "P", "family": "preflight", "kind": "named",
                   "asset": asset, "native": native, "target": pub["focal"], "prompt": prompt}],
        "slots": [{"slot": "p01", "case_id": "P", "arm": "A"},
                  {"slot": "p02", "case_id": "P", "arm": "B"}],
        "model": scope["model"], "effort": scope["effort"],
        "session_seconds": scope["session_seconds"], "tool_limit": scope["tool_limit"],
        "truth_fingerprint": verify(old["driver_truth"])["sha256"], "model_visible_answer": False,
    })


def read_qualification(path):
    q = read(path)
    need(q["status"] == "pass" and q["model_turns"] == q["blender_started"] == 0, "actual app catalog not qualified")
    need(set(q["variants"]) == {"A", "B"}, "expected A and B")
    verify(q["source"])
    verify(q["relay"])
    verify(q["installed"])
    catalogs = read(verify(q["catalogs"])["path"])
    for role, reference in q["variants"].items():
        r = read(verify(reference)["path"])
        effective = r["effective"]
        expected = {*COMMON, *([SHORT] if role == "B" else [])}
        need(r["status"] == "pass" and effective["approval_policy"] == "never"
             and effective["sandbox_mode"] == "read-only", "effective sandbox or approval drift")
        names = effective.get("enabled_tools", effective.get("tools", {}))
        need(set(names) == expected, "wrong actual exposed tools")
        approved = effective.get("exact_approved_tools", effective.get("approved_tools", effective.get("tools")))
        need(isinstance(approved, dict) and approved == {n: "approve" for n in expected},
             "wrong effective per-tool grants")
        records = r.get("links", r.get("installed_services", r.get("identity", [])))
        need(records and all(x["identity"]["source_sha256"] == SOURCE for x in records),
             "installed source not independently pinned")
        verify(effective["managed"])
        need(not r["cleanup"]["forced"] and not r["cleanup"]["pids"], "qualification process did not close")
    need(set(catalogs["A"]) == set(COMMON) and set(catalogs["B"]) == {*COMMON, SHORT}
         and all(catalogs["A"][name] == catalogs["B"][name] for name in COMMON),
         "actual model-facing common tool descriptors differ")
    return q


def finish_preflights():
    folder = RAW / "runtime/preflight_002"
    path = folder / "SEALED_ANSWERS.json"
    d = read(path)
    need(d["phase"] == "preflight" and d["status"] == "all_slots_recorded"
         and d.get("stop_reason") is None and d["model_sessions_started"] == d["model_turn_requests"] == 2
         and [x["slot"] for x in d["slots"]] == ["p01", "p02"], "expected closed optional pair without blocker")
    expected = dict(read(verify(read(OLD_FIXTURE)["driver_truth"])["path"]), kind="named")
    p = read(RAW / "PREFLIGHT_PLAN.json")["cases"][0]["prompt"]
    out = []
    for arm, slot in zip(("A", "B"), d["slots"]):
        f = Path(verify(slot["result"])["path"])
        r = read(f)
        t = selected_turn(f.parent, r)
        need(t and r["geometry_unchanged"] and not r["app_closed"]["pids"] and
             r["GUI_closed"]["status"] == "pass", "preflight live geometry or process inconsistent")
        need(read(f.parent / "turn_1/PROMPT.json")["input"][0]["text"] == p, "preflight question drift")
        validated = [c for c in t["relay"] if raw_sufficient(c, expected)
                     and t["final_ns"] is not None and c["app"]["delivered_ns"] <= t["final_ns"]]
        correct = bool(t["final"] and has_atoms(t["final"], expected))
        out.append({"arm": arm, "result": pin(f), "natural_answer_matches": correct,
                    "live_supported_measurement": bool(validated), "used_short": any(c["tool"] == SHORT for c in validated),
                    "wall_ns": t["final_ns"]-t["posted_ns"] if t["final_ns"] is not None else None,
                    "tool_wait_ns": t["tool_wait_ns"], "usage": t["usage"]})
    return save(RAW / "PREFLIGHT_ASSESSMENT.json", {"stage": pin(path), "slots": out, "hard_infrastructure_blocker": False})


def gate(phase, qualification, relay_check, trial):
    read_qualification(qualification)
    q = read(relay_check)
    need(q["status"] == "pass", "original read-only mapped tool or controls did not pass")
    plan = trial if phase == "formal" else RAW / "PREFLIGHT_PLAN.json"
    evidence = {"status": "pass", "phase": phase, "trial": pin(plan),
                "qualification": pin(qualification), "relay_check": pin(relay_check),
                "scope": pin(RAW / "SCOPE.json"), "scoring_rules": pin(RAW / "SCORING_RULES.json")}
    if phase == "formal":
        fixed = read(RAW / "TRIAL_RECOVERY_CHECK.json")
        need(fixed["status"] == "pass" and verify(fixed["formal_trial"]) == pin(plan),
             "recovered local control was not locked to the final trial")
        evidence["pre_model_fixture_recovery"] = pin(RAW / "TRIAL_RECOVERY_CHECK.json")
        evidence["optional_pro_preflight"] = finish_preflights()
    name = "FORMAL_RUN_GATE.json" if phase == "formal" else "PREFLIGHT_RUN_GATE_002.json"
    return save(RAW / name, evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("plan", "preflight", "formal"))
    parser.add_argument("--qualification", type=Path, default=RAW / "runtime/qualification_003/RESULT.json")
    parser.add_argument("--relay", type=Path)
    parser.add_argument("--trial", type=Path, default=RAW / "TRIAL_PLAN_002.json")
    args = parser.parse_args()
    print(optional_plan() if args.phase == "plan" else gate(args.phase, args.qualification, args.relay, args.trial))

