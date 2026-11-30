"""Verify the frozen 020 intake and rebind the exact 019 formal fixture bytes."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess


HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020").resolve()
RUNTIME = RAW / "runtime"
PRIOR = RAW.parent / "M6-PLUGIN-EYE-FIRST-REPLY-019"
HISTORICAL_PLAN = PRIOR / "runtime" / "FORMAL_PLAN.json"
PLANNING_COMMIT = "da0f8d9d0dbecd2f68e9a46a09dc8abdea6ae91d"
IMPLEMENTATION_PARENT = "0fc457269c0d2fc1667906b598997f69cbe94b71"
CONTRACT_PATH = "docs/M6_PLUGIN_EYE_SUMMARY_ORDER_020_TASK.md"
FROZEN_DIR = "verification/m6_plugin_eye_summary_order_020_review"
ROLES = {"mixed", "geometry", "normals", "light", "normal", "hidden"}
FAMILIES = {"richie", "yunhex"}
PIN_KEYS = ("current_blend", "reference_blend")


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(contents):
    return sha256(contents).hexdigest()


def file_digest(path):
    with Path(path).open("rb") as stream:
        return __import__("hashlib").file_digest(stream, "sha256").hexdigest()


def pinned(path):
    obj = Path(path).resolve(strict=True)
    return {"path": str(obj), "sha256": file_digest(obj), "bytes": obj.stat().st_size}


def check(stamp, root=None):
    actual = pinned(stamp["path"])
    path = Path(actual["path"])
    need(actual == stamp, f"Frozen file changed: {path}")
    if root is not None:
        need(path.is_relative_to(root), f"Unexpected source scope: {path}")
    return path


def git_blob(relative):
    return subprocess.run(["git", "show", f"{PLANNING_COMMIT}:{relative}"], cwd=WORKTREE,
                          check=True, stdout=subprocess.PIPE).stdout


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def unpinned(registration):
    return {key: {k: v for k, v in item.items() if k != "path"} if key in PIN_KEYS else item
            for key, item in registration.items()}


def from_json(path):
    return json.loads(Path(path).read_bytes())


def write_bytes(path, data):
    with path.open("xb") as stream:
        stream.write(data)
    return pinned(path)


def save(path, doc):
    return write_bytes(path, (json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def rebind(stamp, dest):
    orig = check(stamp, PRIOR / "fixtures")
    with orig.open("rb") as src, dest.open("xb") as output:
        shutil.copyfileobj(src, output)
    new = pinned(dest)
    need(new["sha256"] == stamp["sha256"] and new["bytes"] == stamp["bytes"],
         f"Copy did not preserve the exact input: {dest}")
    return new


def verify_intake(intake, old_control_slots, geometric_files):
    need(intake["distinct_files_checked"] == len(geometric_files) == 16
         and intake["input_sha256_by_path"] == geometric_files,
         "The asset set differs from the 16 historical physical inputs")
    history = intake["old_candidate_sessions"]
    need(set(history) == old_control_slots and len(history) == 12, "Historical traffic scope drift")
    totals = Counter()
    for slot, row in history.items():
        path = PRIOR / "runtime" / "formal_001" / slot / "app_protocol" / "RX.jsonl"
        need(file_digest(path) == row["original_log_sha256"], f"Historical wire bytes changed: {slot}")
        totals.update(row["counts"])
    need(totals == intake["totals"] == {"replies": 52, "untouched_replies": 40, "pngs": 36},
         "Historical intake receipt counts changed")
    return {"distinct_blend_sources": len(geometric_files), "historical_logs": len(history), **totals}


def source_public_rows(old):
    rows = {}
    for family, sources in old["source_families"].items():
        pub = from_json(check(sources["public"], PRIOR / "fixtures"))
        check(sources["private"], PRIOR / "fixtures")
        check(sources["light_detail"], PRIOR / "fixtures")
        need(pub["family_id"] == family, "Historical published family identity changed")
        rows[family] = {item["id"]: item for item in pub.get("slots", pub.get("states", []))}
    need(set(rows) == FAMILIES and all(len(rows[family]) == 6 for family in rows),
         "Expected six approved public records per character")
    return rows


def verify(old, frozen, intake):
    settings = dict(model=frozen["model"], effort=frozen["effort"], session_seconds=frozen["seconds_per_session"],
                    tool_cap=frozen["tool_limit_per_session"])
    need(frozen["implementation_parent"] == IMPLEMENTATION_PARENT and frozen["cycle"] == RAW.name
         and frozen["first_turns"] == 28 and frozen["followups"] == 0 and old["cycle_id"] == PRIOR.name
         and all(old[key] == value for key, value in settings.items()),
         "Frozen contract, model, or budget mismatch")
    schedule = frozen["pairs"]
    need(len(schedule) == 14 and [pair["pair"] for pair in schedule] == list(range(1, 15))
         and Counter(pair["run_order"] for pair in schedule) == {"AB": 7, "BA": 7},
         "Expected the consecutive frozen 14 pairs and seven AB / seven BA")
    need({(p["character"], p["condition_private"]) for p in schedule} == {
            (family, role) for family in FAMILIES for role in ROLES}, "Case families or physical roles changed")

    publication = source_public_rows(old)
    old_slots = {slot["id"]: slot for slot in old["slots"]}
    need(len(old_slots) == len(old["slots"]) == 24, "Original 019 formal denominator drift")
    # Both archived arms must originally have received the same geometry, registration, and prompt.
    compare_keys = ("case", "family", "public", "asset", "goal", "prompt")
    geo, comparisons, grouped, control_ids = {}, {}, Counter(), set()
    for row in schedule:
        family, role, case = (row[key] for key in ("character", "condition_private", "case"))
        historical = old_slots[row["old_control_slot_019"]]
        pair = [w for w in old_slots.values() if w["case"] == case and w["family"] == family]
        need(historical["arm"] == "B" and len(pair) == 2 and {p["arm"] for p in pair} == {"A", "B"}
             and all(all(peer[k] == historical[k] for k in compare_keys) for peer in pair)
             and old["condition_by_case_private"][case] == role and historical["goal"] == row["goal"],
             f"Physical pair or treatment input drift: {row['pair']}")
        need(digest(historical["prompt"].encode("utf-8")) == row["prompt_utf8_sha256"],
             f"Historical natural prompt changed: {case}")
        public = historical["public"]
        need(digest(compact(public)) == row["registration_sha256"] and public["current_blend"] == historical["asset"],
             f"Historical registration or current asset binding drift: {case}")
        orig_public = publication[family][case]
        for key, expected in (("current_blend","current_sha256"), ("reference_blend","reference_sha256")):
            stamp = public[key]
            check(stamp, PRIOR / "fixtures")
            need(row[expected] == stamp["sha256"] and stamp == orig_public[key],
                 f"Historical published asset differs from freeze: {case}, {key}")
            geo[stamp["path"]] = stamp["sha256"]
        for key in ("subject_name", "reference_subject_name", "camera", "pixels"):
            need(public[key] == orig_public[key], f"Public registration metadata changed: {case}, {key}")
        grouped[family, role] += 1
        need(grouped[family, role] == row["repeat_of_same_geometry"], "Repetition ordinal changed")
        if case in comparisons:
            need(role == "mixed" and historical == comparisons[case], "Mixed repeat is not the same source")
        comparisons[case] = historical
        control_ids.add(row["old_control_slot_019"])
    for family in FAMILIES:
        mixed = [row for row in schedule if row["character"] == family and row["condition_private"] == "mixed"]
        need(len(mixed) == 2 and {m["run_order"] for m in mixed} == {"AB", "BA"} and
             all(grouped[family, role] == (2 if role == "mixed" else 1) for role in ROLES),
             "Fixed mixed repetitions or control distribution changed")
    need(len(comparisons) == 12, "Expected 12 independent historical case identities")
    return comparisons, settings, verify_intake(intake, control_ids, geo)


def build_slots(frozen, preserved):
    slots, groups = [], []
    for pair in frozen["pairs"]:
        case = pair["case"]
        history, rebound = preserved[case]
        current_ids = []
        for arm in pair["run_order"]:
            ident = f"s{len(slots)+1:02}"
            current_ids.append(ident)
            slots.append(dict(id=ident, pair=pair["pair"], arm=arm, order=pair["run_order"],
                              case=case, family=pair["character"], public=rebound,
                              asset=rebound["current_blend"], goal=history["goal"], prompt=history["prompt"],
                              followup=None, repeat_of_same_geometry=pair["repeat_of_same_geometry"]))
        groups.append(dict(pair=pair["pair"], case=case, family=pair["character"],
                           run_order=pair["run_order"], slot_ids=current_ids,
                           repeat_of_same_geometry=pair["repeat_of_same_geometry"]))
    return slots, groups


def qualification(frozen, preserved):
    mixed = {p["character"]: p["case"] for p in frozen["pairs"] if p["condition_private"] == "mixed"}
    arm_order = (("richie","A","sequence"), ("richie","B","sequence"), ("richie","B","short"),
                 ("yunhex","A","short"), ("yunhex","B","short"))
    slots = []
    for i, (family, arm, mode) in enumerate(arm_order, 1):
        case = mixed[family]
        history, public = preserved[case]
        slots.append(dict(id=f"q{i:02}", case=case, family=family, arm=arm, mode=mode,
                          public=public, asset=public["current_blend"], goal=history["goal"], followup=None))
    return slots


def main():
    contract = git_blob(CONTRACT_PATH)
    frozen_bytes = git_blob(f"{FROZEN_DIR}/FROZEN_PAIRS.json")
    intake_bytes = git_blob(f"{FROZEN_DIR}/INTAKE.json")
    frozen, intake = json.loads(frozen_bytes), json.loads(intake_bytes)
    old_plan = pinned(HISTORICAL_PLAN)
    need(old_plan["sha256"] == frozen["historical_plan_sha256"], "Historical formal plan digest mismatch")
    old = from_json(HISTORICAL_PLAN)
    comparisons, settings, original_verification = verify(old, frozen, intake)
    private = RUNTIME / "plan_private"
    for claimed in (private, RAW / "inputs", RUNTIME / "PLAN_CANDIDATES.json", RUNTIME / "QUALIFICATION_INPUTS.json"):
        need(not claimed.exists(), f"Owned plan generation already exists: {claimed}")
    private.mkdir(parents=True)
    contract_pin = write_bytes(private / "CONTRACT.md", contract)
    freeze_pin = write_bytes(private / "FROZEN_PAIRS.json", frozen_bytes)
    intake_pin = write_bytes(private / "INTAKE.json", intake_bytes)

    histories, registrations = {}, {}
    for case, baseline in comparisons.items():
        current = dict(baseline["public"])
        folder = RAW / "inputs" / case
        folder.mkdir(parents=True)
        for key, filename in zip(PIN_KEYS, ("current.blend", "reference.blend"), strict=True):
            current[key] = rebind(current[key], folder / filename)
        need(unpinned(current) == unpinned(baseline["public"]), f"Only path rebinding allowed: {case}")
        histories[case] = (baseline, current)
        registrations[case] = dict(historical_slot=baseline["id"], historical_registration=baseline["public"],
                                   original_registration_sha256=digest(compact(baseline["public"])),
                                   rebound_registration_sha256=digest(compact(current)),
                                   equal_without_two_path_fields=True, rebound=current)
    slots, groups = build_slots(frozen, histories)
    private_groups = [{**pair, "slot_ids": group["slot_ids"]}
                      for pair, group in zip(frozen["pairs"], groups, strict=True)]
    private_pin = save(private / "PRIVATE_MANIFEST.json",
         dict(status="verified", planning_commit=PLANNING_COMMIT, implementation_parent=IMPLEMENTATION_PARENT,
              old_plan=old_plan, verification=original_verification, contract=contract_pin, freeze=freeze_pin,
              intake=intake_pin, source_families=old["source_families"], registration_by_case=registrations,
              groups=private_groups, condition_by_case_private=old["condition_by_case_private"]))
    common = dict(cycle_id=RAW.name, contract=f"{PLANNING_COMMIT}:{CONTRACT_PATH}", implementation_parent=IMPLEMENTATION_PARENT,
                  **settings, sources=[pinned(__file__)], historical_formal_plan=old_plan,
                  replay=intake_pin, **{"006": old["006"]})
    candidates = save(RUNTIME / "PLAN_CANDIDATES.json",
                       dict(**common, role="frozen_schedule_pending_ordinary_admission", first_turns=28, followups=0,
                            groups=groups, slots=slots))
    controls = save(RUNTIME / "QUALIFICATION_INPUTS.json",
                     dict(**common, role="ordinary_zero_model_qualification", slots=qualification(frozen, histories)))
    print(json.dumps(dict(formal_candidates=candidates, qualification=controls, private_manifest=private_pin,
                          verified_sources=original_verification), ensure_ascii=False))


if __name__ == "__main__":
    main()
