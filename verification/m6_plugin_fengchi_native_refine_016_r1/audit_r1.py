"""Audit the remaining three 016 slots against the untouched historical first slot."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "m6_plugin_fengchi_native_refine_016"
sys.path.insert(0, str(BASE))
from audit_capture import pin, read, save
from audit_interaction import audit as read_interaction
from audit_marks import image_details, semantic_details, visible_prefix
from audit_summary import summary
from audit_versions import Snapshot, checked

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1")
OLD = ROOT.with_name("M6-PLUGIN-FENGCHI-NATIVE-REFINE-016")
CONTRACT = "89017770e9a0ea1e027d967ee82dbf0a6dd080f4"
SOURCE_SHA = "1fade9f54649d65e4554cfc8a7e8ab109d4692ec19e5a6bfa01d27578d7b7a67"
ORDER = (("s02","B"), ("s03","B"), ("s04","A"))
MODEL, EFFORT = ("gpt-5.6-sol", "medium")
BASELINE = OLD / "fixtures/private/BASELINE.json"
ALTERNATE = OLD / "fixtures/PUBLIC_003.json"


def pre_registration():
    original = OLD / "runtime/formal_001"
    original_seal = read(original / "RESULT.json")
    stop = read(original / "OPERATOR_RECHECK_001.json")
    assert original_seal["model_turns_submitted"] == 1 and stop["observed_submissions"] == [1, 0, 0, 0]
    assert stop["ack_received"] and not stop["final_answer"] and not stop["delivered"]
    assert abs(stop["interrupted_turn_s"]-96.673) < .001
    public = read(ALTERNATE)
    assert public["current_blend"]["sha256"] == SOURCE_SHA
    for field in ("current_blend","view_config","guide"):
        checked(public[field])
    assert (public["requested_model"], public["effort"]) == (MODEL, EFFORT)
    fixture_scope = read(BASELINE)["protected_domain"]["data"]
    checked(fixture_scope)
    return {"status": "frozen", "contract": CONTRACT, "historical": {
               "id":"s01", "as_run":"operator_halted", "operator_receipt": pin(original / "OPERATOR_RECHECK_001.json"),
               "historical_stages": pin(OLD / "engineering/audit/formal_001_s01/FINAL.json"),
               "historical_formal": pin(original / "RESULT.json"), "acknowledged_submissions":1,
               "historical_input_not_003": True, "halt_from_prompt_s": stop["interrupted_turn_s"]},
            "new_slots": [{"id":slot, "arm":arm} for slot,arm in ORDER],
            "only_same_003_pair":["s03","s04"],"standalone":"s02",
            "total_cumulative_submission_cap":4,"new_submission_cap":3,"per_turn_seconds":540,"per_turn_tool_cap":30,
            "frozen_003":pin(ALTERNATE),"baseline_body":pin(BASELINE),"anatomy_scope":fixture_scope,
            "scoring_rules":[pin(BASE/"audit_rules.md"),pin(HERE/"audit_rules.md")],
            "audit_inputs":[pin(HERE/Path(__file__).name)]+[pin(BASE/name) for name in (
                "audit_capture.py","audit_interaction.py","audit_marks.py","audit_summary.py","audit_versions.py")],
            "no_appearance_verdict_until_user_blind_review":True}


def validate_freeze(path):
    frozen = read(path)
    live = pre_registration()
    assert frozen == live
    return frozen


def owned_attempts(row, top_path):
    out = []
    listed = row.get("attempts") or ([row["receipt"]] if row.get("receipt") else [])
    for item in listed:
        actual = checked(item)
        assert actual.parent.parent == top_path.parent / row["id"] and actual.name == "RESULT.json"
        out.append(actual)
    assert len(set(out)) == len(out)
    return out


def app_submissions(attempt):
    archive = attempt / "app_protocol/TX.jsonl"
    if not archive.exists():
        return [], None
    requests = [value["params"] for raw in archive.read_bytes().splitlines()
                if (value := json.loads(raw)).get("method") == "turn/start"]
    return requests, pin(archive)


def verified_prompt(leaf, attempt, frozen):
    outgoing, source = app_submissions(attempt)
    assert len(outgoing) == leaf["observed_turn_submissions"] and len(outgoing) <= 1
    if not outgoing:
        return {"observed": 0, "archive": source}
    current = leaf["owned_input"]
    checked(current)
    assert current["sha256"] == SOURCE_SHA and leaf["current_blend"]["sha256"] == SOURCE_SHA
    planned = read(checked(frozen["frozen_003"]))
    exact, = outgoing
    assert exact == read(attempt / "turn_1/PROMPT.json")
    assert (exact["model"], exact["effort"]) == (MODEL, EFFORT)
    instructions, image = exact["input"]
    assert instructions["type"] == "text" and instructions["text"] == planned["prompt"]["text"]
    assert sha256(instructions["text"].encode("utf8")).hexdigest() == planned["prompt"]["sha256"]
    assert image["type"] == "localImage"
    assert pin(image["path"])["sha256"] == planned["guide"]["sha256"]
    assert Path(image["path"]).resolve(strict=True).is_relative_to(attempt)
    return {"observed": 1,"archive":source,"prompt":pin(attempt/"turn_1/PROMPT.json"),
            "input_003":current,"owned_guide":pin(image["path"])}


def native_proof(root, target, initial):
    if not initial:
        return None
    snapshot = Snapshot(checked(initial["receipt"]))
    if not snapshot.capable:
        return None
    facts, data = snapshot.mesh(target)
    return {"same_object": facts["name"], "native_snapshot": initial["receipt"],
            "input_camera":snapshot.scene["view"], "local_vertices":len(data["local"]),
            "local_normal_rows":len(data["corner_normal"]),
            "same_private_scope":Path(snapshot.scene["filepath"]).resolve(strict=True).is_relative_to(root)}


def clocked_output(leaf, attempt):
    physical = leaf.get("delivery")
    if not physical:
        return None
    saved = checked(physical)
    assert saved.is_relative_to(attempt/"native") and saved.name == "result.blend"
    return {"owned_saved_pin": physical, "fingerprint_observed_ns":leaf.get("delivery_observed_ns"),
            "actual_first_save_time_requires_native_write_join": True,
            "model_claim_verified_separately": True}


def read_cost(attempt):
    paths = [attempt / name for name in ("APP_CPU.json","CONTROLLER_CPU.json")]
    paths += sorted((attempt/"native").glob("*CPU.json"))
    return [{"source":pin(path),"reported":read(path)} for path in paths if path.is_file()]


def collect_attempt(path, spot, frozen, output):
    result = read(path)
    attempt = path.parent
    assert result["slot"] == spot["id"] and result["arm"] == spot["arm"]
    submitted = verified_prompt(result, attempt, frozen)
    baseline = read(checked(frozen["baseline_body"]))
    target = read(checked(baseline["survey"]))["survey"]["object"]
    proof = read_cost(attempt)
    output.mkdir()
    interaction_path = None
    failure = None
    known = native_proof(attempt, target, result.get("audit_initial"))
    turn_path = attempt/"turn_1/TURN.json"
    if turn_path.is_file() and read(turn_path).get("turn_id"):
        turn = read(turn_path)
        assert turn["deadline_ns"] - turn["posted_ns"] == frozen["per_turn_seconds"]*10**9
        assert len(turn.get("started_tool_attempts", [])) <= frozen["per_turn_tool_cap"]
        try:
            initial = checked(result["audit_initial"]["receipt"]) if known else None
            domain = checked(frozen["anatomy_scope"]) if known else None
            read_interaction(attempt, output/"interaction", initial, target, domain)
            interaction_path = output/"interaction/RESULT.json"
        except Exception:
            failure = traceback.format_exc()
    packet = summary(path, interaction_path, baseline)
    measure = {"status":"audited" if failure is None else "independent_audit_fault",
               "attempt": pin(path),"observed_submission":submitted,"initial_native":known,
               "observed_delivery":clocked_output(result, attempt),"process_costs":proof,
               "transport_audit_fault":failure,"objective":packet}
    save(output/"RESULT.json", measure)
    return pin(output/"RESULT.json")


def collect(formal, frozen_path, output):
    frozen = validate_freeze(frozen_path)
    top = read(formal)
    assert [(row["id"],row["arm"]) for row in top["slots"]] == list(ORDER)
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for item in top["slots"]:
        paths = owned_attempts(item, formal)
        collected = [collect_attempt(path, item, frozen, output/f"{item['id']}_{path.parent.name}") for path in paths]
        assert sum(read(checked(ref))["observed_submission"]["observed"] for ref in collected) == item["observed_turn_submissions"]
        assert item["observed_turn_submissions"] <= 1
        rows.append({"id":item["id"],"as_run_status":item["status"],"new_submissions":item["observed_turn_submissions"],
                     "attempt_audits":collected,
                     "entry_role":"standalone" if item["id"]=="s02" else "only_same_input_pair"})
    new = sum(row["new_submissions"] for row in rows)
    assert new <= frozen["new_submission_cap"] and new == top["model_turns_submitted"]
    save(output/"RESULT.json", {"status":"sealed_objective_receipts","raw_formal":pin(formal),
         "frozen_audit":pin(frozen_path),"prior_s01":frozen["historical"],"new_slots":rows,
         "new_submissions":new,"all_submissions":new+1,"total_denominator":4,
         "only_pair":frozen["only_same_003_pair"],"appearance":"waiting_for_eligible_user_blind_review_not_scored_here"})
    print(pin(output/"RESULT.json"))


def mark(interaction_path, mark_path, output):
    actual, marks = read(interaction_path), read(mark_path)
    assert pin(interaction_path)["sha256"] == marks["interaction_sha256"]
    vis = image_details(actual, marks["images"])
    sem = semantic_details(actual, marks["messages"])
    replies = {reply["id"]:reply for reply in actual["user_text_streams"]}
    citations = [{**item, **visible_prefix(replies[item["message_id"]], item["observed_message_prefix"])}
                 for item in marks.get("keep_or_undo", [])]
    t0 = actual["posted_ns"]
    def relative(clock):
        return clock-t0 if clock is not None else None
    versions = actual.get("versions", {})
    net, scoped = (versions.get(name) or {} for name in ("first_nonzero","first_scope_qualified_draft"))
    clocks = {"front_first_clear": relative((vis["first_direct_clear_by_view"]["front"] or {}).get("at_ns")),
              "oblique_first_clear": relative((vis["first_direct_clear_by_view"]["oblique"] or {}).get("at_ns")),
              "first_grounded_region": relative((sem["earliest_grounded_target"] or {}).get("at_ns")),
              "first_grounded_layer_with_uncertainty":relative((sem["earliest_grounded_layer"] or {}).get("at_ns")),
              "first_grounded_region_and_layer": relative((sem["first_grounded_complete"] or {}).get("at_ns")),
              "first_observed_net_nonzero": relative(net.get("actual_nonzero_observed_at_ns")),
              "first_scope_qualified_draft": relative(scoped.get("actual_nonzero_observed_at_ns"))}
    save(output, {"status":"marked_objective_phases","interaction":pin(interaction_path),"mark_input":pin(mark_path),
                  "from_prompt_ns":clocks,"image_judgments":vis,"user_utterance_judgments":sem,
                  "keep_and_undo_rationales":citations,"appearance_user_vote":None})
    print(pin(output))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    stages = p.add_subparsers(dest="phase", required=True)
    lock = stages.add_parser("freeze")
    lock.add_argument("--out", type=Path, required=True)
    c = stages.add_parser("collect")
    for field in ("formal","frozen","out"):
        c.add_argument("--"+field, type=Path,required=True)
    review = stages.add_parser("mark")
    for field in ("interaction","marks","out"):
        review.add_argument("--"+field, type=Path,required=True)
    ar = p.parse_args()
    if ar.phase == "freeze":
        ar.out.parent.mkdir(parents=True,exist_ok=False)
        save(ar.out,pre_registration())
        print(pin(ar.out))
    elif ar.phase == "collect":
        collect(ar.formal.resolve(strict=True), ar.frozen, ar.out)
    else:
        mark(ar.interaction, ar.marks, ar.out)


if __name__ == "__main__":
    main()
