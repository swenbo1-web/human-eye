"""Plan 081 from sealed 080 requests and responses. Does not start a host or a model."""
import hashlib
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parent / "m6_refine_concise_reference_review_080_review"
OLD = runpy.run_path(str(REVIEW / "recheck.py"))
ROOT = OLD["ROOT"]
READ = OLD["read"]
STAGES = ("EXPLICIT_POINT_SELECTION", "LOCATE_SELECTED_CURRENT_MATERIAL", "ORDINARY_SOURCE_PERMISSION",
          "BIND_SELECTED_CURRENT_SCOPE", "RECOMPARE_AFTER_BIND_SAME_POINTS", "ASSESS_SELECTED_REFERENCE_IN_CURRENT_SCOPE")


def engineering(root, model):
    requests = OLD["wire_dict"](root / "stdio/TX.jsonl")
    responses = OLD["wire_dict"](root / "stdio/RX.jsonl")
    def raw(name):
        path = root / (name + ".json")
        checked = READ(path)
        rpc = checked["rpc_id"]
        args = requests[rpc]["params"]["arguments"]
        contents = responses[rpc]["result"]["content"]
        value = json.loads(contents[0]["text"])
        assert value == checked["value"] and args == checked["request"]
        assert not responses[rpc]["result"]["isError"]
        return args, value, {"rpc":rpc, "op":args.get("op", requests[rpc]["params"]["name"]),
                             "utf8":len(contents[0]["text"].encode()), "ns":checked["wall_ns"]}

    steps = [raw(name) for name in STAGES]
    point, locate, region, binding, rebound, assessment = steps
    assert model[12]["args"] == point[0] == rebound[0] == model[17]["args"]
    assert point[1]["next_actions"]["locate"]["arguments"] == locate[0]
    assert locate[1]["next_read"]["arguments"] == region[0]
    assert region[1]["next_actions"]["bind_reconstruct_eye"]["arguments"] == binding[0]
    assert binding[1]["next_actions"]["recompare_selected_points"]["arguments"] == rebound[0]
    assert rebound[1]["next_actions"]["assess"]["arguments"] == assessment[0]
    assert set(model[16]["args"]["protect"]) == set(binding[0]["protect"])
    assert model[16]["args"]["goal"] == binding[0]["goal"] and model[16]["args"]["layer"] == binding[0]["layer"]
    assert model[18]["args"]["strength"] == assessment[0]["strength"] and not model[18]["returned"]
    assert locate[1]["source_triangle"] == binding[1]["source_triangle"] == assessment[1]["native_source_triangle"]
    assert point[1]["relation_phase"] == "locate_only" and rebound[1]["relation_phase"] == "bound_assessment"
    assert rebound[1]["relation_ref"] != point[1]["relation_ref"] and rebound[1]["relation_ref"] == assessment[0]["relation_ref"]
    readiness = assessment[1]["trial_readiness"]
    assert readiness["reference_basis"] == "selected_comparison" and readiness["can_start_reversible_preview"]
    assert readiness["trial_attempts_remaining"] == 1 and readiness["moved_vertex_count"] == 0
    assert model[17]["body"]["relation_ref"] != rebound[1]["relation_ref"]
    draft_request, draft, _ = raw("TRIAL_VIA_EXACT_RETURNED_ACTION")
    assert assessment[1]["next_actions"]["preview"]["arguments"] == draft_request
    end = ["SAME_DRAFT_NEUTRAL_ORIGINALS","ACTUAL_PROTECTION_AND_REVIEW"]
    saving = root.name == "B_save"
    end.extend(["ACTUAL_SELECT_AND_SAVE","VERIFY_DELIVERY"] if saving else ["ACTUAL_ROLLBACK"])
    tail = [raw(n) for n in end]
    assert tail[0][0]["preview_ref"] == tail[1][0]["preview_ref"] == draft["preview_ref"]
    assert {"closeup_before","closeup_preview","portrait_before","portrait_preview"} <= {r["role"] for r in tail[0][1]["images"]}
    assert tail[-1][1]["status"] == ("verified" if saving else "reverted")
    settings = READ(root/"ARMED.json")
    return {"prep_stages":[r[2] for r in steps], "before_preview_text_bytes":sum(r[2]["utf8"] for r in steps),
            "before_preview_sum_RTT_s":round(sum(r[2]["ns"] for r in steps)/1e9,3),
            "service_request_s":settings["request_budget_s"], "host_timeout_s":settings["blender"]["timeout_s"],
            "native_target_face":locate[1]["source_triangle"], "measured_trial_slots_left":readiness["trial_attempts_remaining"],
            "raw_model_chosen_pair_matches":True, "independent_relation_credentials":True,
            "tail_including_preview":[draft_request["op"],*(r[0]["op"] for r in tail)],
            "formal_calls_if_one_preparation_were_implemented":2+len(tail), "last_engineering_status":tail[-1][1]["status"]}


def main():
    assert OLD["sha"](ROOT/"RAW_INVENTORY.json") == OLD["INVENTORY_SHA"]
    previous = READ(REVIEW/"RESULT.json")
    formal = ROOT/"consumer/formal_001"
    model = OLD["wire"](formal/"artec_B")
    actual_a = OLD["wire"](formal/"artec_A")
    assert len(model)==19 and model[-1]["operation"]=="assess_eye_damage" and not model[-1]["returned"]
    assert len(actual_a)==19 and actual_a[-1]["operation"]=="preview" and not actual_a[-1]["returned"]
    assert actual_a[-2]["body"]["trial_readiness"]["reference_basis"]=="registered_scope_history"
    plan=READ(formal/"PLAN.json")
    window=plan["budget"]
    prompts={}
    for slot,row in previous["formal"].items():
        texts=[READ(formal/slot/f"turn_{i}/PROMPT.json")["input"][0]["text"] for i in (1,2)]
        hashes=[hashlib.sha256(s.encode()).hexdigest() for s in texts]
        assert hashes==row["prompt_sha256"]
        prompts[slot]=hashes
    assert prompts["artec_A"]==prompts["artec_B"]
    cases={name:engineering(ROOT/"engineering/b02"/name,model) for name in ("B_artec","B_save")}
    wind=READ(ROOT/"engineering/b02/B_wind/COLD_REF_ALIASES.json")["value"]
    assert not wind["next_actions"] and wind["repair_direction"]["status"]=="unknown"
    wind_pairs={k:wind[k]["coverage"]["paired_same_material_location"] for k in ("target","reference")}
    assert wind_pairs=={"target":0,"reference":0}
    print(json.dumps({"basis":"Sealed 080 ordinary services, not an 081 outcome", "source_inventory":OLD["INVENTORY_SHA"],
                      "prior_formal_calls_by_question":{slot:r["returned_by_turn"] for slot,r in previous["formal"].items()},
                      "formal_prompt_sha256":prompts,"unchanged_budget":window,"engineering":cases,
                      "wind_matched_locations_out_of_81":wind_pairs,
                      "formal_strength_only_at_denied_request":19,
                      "A_assessment_used_registered_history":True},indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
