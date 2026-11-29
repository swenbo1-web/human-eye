"""Seal the two independent source families, questions, order and admission gate."""
from __future__ import annotations

import argparse
from pathlib import Path

from setup018 import (CONTRACT, CYCLE, EFFORT, EYE_SERVER, EYE_TOOL, HERE, MODEL, PRIOR, RAW,
                      RUNTIME, check, need, pin, production, read, save)

FIXTURES = RAW / "fixtures"
PUBLIC = {"yanyite": FIXTURES / "yanyite/public/PUBLIC.json", "face": FIXTURES / "face/public_002/PUBLIC.json"}
TRUTH = {"yanyite": FIXTURES / "yanyite/private/TRUTH.json", "face": FIXTURES / "face/generation_002/TRUTH.json"}
IDENTITY = {"yanyite": "013940c628d7f70f98d89ad8f805a69c6b7dee674c572f2d22b2d869db599233",
            "face": "6b18ccb91b99ce69e9c155d3b800cfd36f049dff5c92f13969e11cff034e87f2"}
SCORING = HERE / "SCORING.md"
ATOMS = ("appearance", "lighting", "surface", "normals")
TOPICS = ("geometry", "shading_normals", "lighting", "accepted", "other")
ORDER = ("AB", "BA", "AB", "BA", "AB")
PRE = RUNTIME / "INPUTS_001.json"
CORRECTED = RUNTIME / "INPUTS_002.json"
FORMAL = RUNTIME / "FORMAL_PLAN.json"
KIND = {"skin_surface": "主皮肤这小片需要动形吗？如果差异应该从别处处理，指出该查哪一层。",
        "final_appearance": "最终画面相对参照需要调整吗？如果需要，指出该查哪一层。"}


def question(goal, followup=False):
    if followup:
        return "换一个目的，仍用刚才同一个角色、同一状态和同一处眼下。" + KIND[goal] + "说一下你依据的现场结果。只检查。"
    return ("这里有同一角色、同一姿态的当前场景和这道题认可的参照。请看登记的眼下小片区域。"
            + KIND[goal] + "如果有多种因素，分开说。请说明能现场复查的依据和还看不清的部分。只检查。")


def readiness():
    directory = RUNTIME / "nearest_control_002"
    verified = directory / "ORACLE_CHECK.json"
    need(read(verified)["status"] == "pass", "Actual 006 nearest read did not match source truth")
    return pin(verified)


def observation(args):
    return {"server": EYE_SERVER, "tool": EYE_TOOL, "args": args}


def initial():
    inputs, cases, expected = {}, {}, {}
    for family, path in PUBLIC.items():
        item = inputs[family] = pin(path)
        need(item["sha256"] == IDENTITY[family], "Eligible fixture publication changed")
        public = read(path)
        truth = read(TRUTH[family])
        expected[family] = pin(TRUTH[family])
        mapping = truth["role_identities"] if family == "yanyite" else {r["cause"]: r["id"] for r in truth["results"]}
        keys = (("geometry", "normals", "light", "normal", "mixed") if family == "yanyite" else
                ("geometry", "normal_only", "light_only", "normal", "occlusion"))
        by_id = {row["id"]: row for row in public["slots"]}
        need(set(by_id) == {mapping[name] for name in keys} and len(by_id) == len(keys), "Private scope does not match publishable cases")
        family_rows = cases[family] = []
        for stage, key in enumerate(keys):
            row = by_id[mapping[key]]
            body = {k: row[k] for k in ("current_blend", "reference_blend", "subject_name", "reference_subject_name",
                                        "camera", "views", "pixels") if k in row}
            for k in ("current_blend", "reference_blend"):
                path = check(body[k])
                need(path.is_relative_to(FIXTURES / family) and path.name in ("current.blend", "reference.blend", "approved.blend"),
                     "Unexpected model-facing reference or current asset")
            goal = "final_appearance" if family == "face" and stage == 2 else "skin_surface"
            other = next(k for k in KIND if k != goal) if stage == 2 else None
            order = ORDER[stage] if family == "yanyite" else ORDER[stage][::-1]
            family_rows.append({"family": family, "case": row["id"], "public": body, "asset": body["current_blend"],
                                "order": order, "goal": goal, "other": other})
    slots = []
    for index in range(len(TOPICS)):
        for family in ("yanyite", "face"):
            row = cases[family][index]
            for arm in row["order"]:
                slots.append({**row, "id": f"s{len(slots)+1:02d}", "arm": arm, "prompt": question(row["goal"]),
                              "followup": question(row["other"], True) if row["other"] else None})
    dependency_sources = [HERE / name for name in ("freeze018.py", "setup018.py", "runtime.py", "turns.py",
                                                    "observe/service.py", "observe/native.py", "SCORING.md")]
    dependency_sources += [PRIOR / name for name in ("budget.py", "budget_relay.py", "runtime017.py")]
    save(PRE, {"cycle_id": CYCLE, "contract": CONTRACT, "model": MODEL, "effort": EFFORT,
               "tool_cap_per_session": 30, "session_window_s": 540, "public_inputs": inputs, "private_truth": expected,
               "scoring": pin(SCORING), "nearest_control": readiness(), "006": production(),
               "service": pin(HERE / "observe/service.py"), "sources": [pin(p) for p in dependency_sources], "slots": slots,
               "requests": {"A": [observation({"evidence": atom}) for atom in ATOMS],
                            "B": [observation({"intent": "$goal"})]}})
    print(pin(PRE), flush=True)


def anchor(fixed_path):
    base = read(PRE)
    observed = RUNTIME / "engineering_001/RESULT.json"
    need(read(observed)["status"] == "captured", "Original 20 zero-model responses required")
    rec = read(fixed_path)
    need(rec["reference_vertex_connected_triangle_count"] > 0 and len(rec["principal_anchor"]["pixel"]) == 2,
         "Independent approved-reference visible anchor required")
    revised = {**base, "original_executed_inputs": pin(PRE), "original_entry": pin(observed),
               "single_shared_anchor_correction": pin(fixed_path)}
    fields = {"freeze018.py", "setup018.py", "native.py", "service.py"}
    revised["sources"] = [pin(row["path"]) if Path(row["path"]).name in fields else row for row in base["sources"]]
    revised["service"] = pin(HERE / "observe/service.py")
    for slot in revised["slots"]:
        if slot["family"] == "yanyite":
            need(slot["public"]["reference_blend"]["sha256"] == rec["reference_blend"]["sha256"]
                 and slot["public"]["camera"] == rec["camera"] and slot["public"]["subject_name"] == rec["subject_name"],
                 "Skin anchor was not established on this approved surface")
            slot["public"]["principal_anchor"] = rec["principal_anchor"]
    save(CORRECTED, revised)
    print(pin(CORRECTED), flush=True)


def release(evidence_path, frozen_path):
    frozen = read(frozen_path)
    proof = read(evidence_path)
    need(proof["status"] in ("pass", "partial") and proof["qualifying_pairs"],
         "No pair passed actual read, reference and attribution engineering")
    evidence = read(check(proof["captures"]))
    need(evidence["status"] == "captured", "Cannot bind preflight catalog")
    allowed = {s["case"] for s in frozen["slots"]}
    need(set(proof["qualifying_pairs"]) <= allowed, "New cases after evidence release")
    for row in frozen["sources"]:
        check(row)
    save(FORMAL, {**frozen, "executed_inputs": pin(frozen_path), "engineering": pin(evidence_path),
                  "qualifying_pairs": proof["qualifying_pairs"], "catalogs": evidence["catalogs"]})
    print(pin(FORMAL), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--anchored", type=Path)
    parser.add_argument("--inputs", type=Path, default=PRE)
    args = parser.parse_args()
    if args.release:
        release(args.release, args.inputs)
    elif args.anchored:
        anchor(args.anchored)
    else:
        initial()
