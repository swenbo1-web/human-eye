"""Freeze the four pair prompts, exact native sources and separate private answers."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
CONTRACT = "e0d2e3190daa8e65bccc052f915873bb8a6e87f8"
PREVIOUS = VERIFY / "m6_plugin_redundant_target_004/fixtures/freeze.py"
spec = importlib.util.spec_from_file_location("_m6_005_historical", PREVIOUS)
history = importlib.util.module_from_spec(spec)
spec.loader.exec_module(history)
checked, read, pin, require, save = history.checked, history.read, history.pin, history.require, history.save
RUNS = history.RUNS
RAW = RUNS / "M6-PLUGIN-PAIR-DISPLAY-005/fixtures"
OLD_004 = RUNS / "M6-PLUGIN-REDUNDANT-TARGET-004/fixtures/FREEZE.json"
OLD_004_SHA = "ac79b035f43b078b36cb7f4cceaa3dff17913f5642412e71ec7ebeb744762001"
GUIDANCE = history.GUIDANCE
REQUESTS = (
    ("X1_pair", ("Jin_421", "Nori_847"), "mm", 3, None),
    ("B02_pair", ("Obj_014", "Obj_002"), "mm", 3, "Obj_014 与 Obj_002 的最近表面相距多少毫米？请保留三位小数。"),
    ("G508_pair", ("Target", "Near_008"), "mm", 3, "Target 和 Near_008 之间的最小表面距离是多少？用毫米回答，保留三位小数。"),
    ("X3_pair", ("Asha_886", "Sima_173"), "m", 6, "Asha_886 与 Sima_173 的最近表面相距多少米？请保留六位小数。"),
)
SOURCE_KEYS = ("asset", "approved_asset", "native", "native_after", "native_config", "frame", "subframe",
               "scale", "geometry", "scene", "layer")


def old_prompts(slot):
    path = slot / "app_protocol/TX.jsonl"
    prompts = []
    for row, ref in history.archived_lines(path):
        if row.get("method") != "turn/start":
            continue
        items = row["params"]["input"]
        require(len(items) == 1 and items[0]["type"] == "text" and not items[0]["text_elements"],
                "archived prompt is not one plain text item")
        text = items[0]["text"]
        prompts.append((text, {"stream": pin(path), "frame": ref, "utf8_prompt_sha256": sha256(text.encode()).hexdigest()}))
    return prompts


def same_native(left, right):
    require(left["asset"]["sha256"] == right["asset"]["sha256"] and
            history.geometry_key(read(checked(left["native"]))) == history.geometry_key(read(checked(right["native"]))),
            "archive copies differ in bytes or native geometry")


def face_pair(oracle, left, right):
    operands = [SimpleNamespace(vertices=row["vertices_world"], faces=row["triangles"]) for row in (left, right)]
    result = oracle.exhaustive(*operands)
    oracle.validate_exact_witness(result, result["input_pair"], result["one_independent_witness"], *operands)
    details = {k: result[k] for k in ("full_pair_count", "exact_feature_pairs", "independent_AABB_proved_pairs", "input_pair")}
    details["world_witness"] = [[str(v) for v in p] for p in result["one_independent_witness"]]
    details["method"] = "Independent native triangulated face-pair oracle with strict exact box bounds."
    return result["distance_squared"], details


def plane_pair(oracle, references, first, second):
    native = read(checked(references["native"]))
    result = oracle.parallel_xy({"target": first}, native["objects"])
    return Fraction(result["all_pair_squared_gaps"][second]), {
        "method": result["truth_method"], "native_reopen": references["native"],
        "native_rows": {name: native["geometry"][name] for name in (first, second)},
    }


def g508_archived_measurement(slot, pair, distance):
    receipt = slot / "RESULT.json"
    turns = read(receipt)["turns"]
    require(len(turns) == 2, "historic follow-up did not run")
    call, = [call for call in turns[1]["relay_calls_this_turn"] if call["tool"] == history.OBSERVE
             and call["arguments"].get("query", {}).get("mode") == "task"]
    tx = checked(call["tx"]).with_name("ORDINARY_TX.bin")
    rx = tx.with_name("ORDINARY_RX.bin")
    request = read(tx)["params"]["arguments"]["query"]
    body = json.loads(read(rx)["result"]["content"][0]["text"])
    fact = body["facts"]["surface_proximity"]
    require(call["trace_bound"] and request["objects"] == [{"name": n} for n in pair]
            and fact["status"] == "measured" and fact["value"]["distance_m"] == distance,
            "prior ordinary pair is not the same exact G508 measurement")
    return {"result": pin(receipt), "request": pin(tx), "reply": pin(rx), "prompt": old_prompts(slot)[1][1]}


def g508_truth(previous, asset, pair, primitive, score):
    archived = history.PARALLEL / "serial/attempt_001/G508"
    bundle_file = archived / "diagnostic/CORRELATED_PAIR_BUNDLE.json"
    bundle = read(bundle_file)
    full_ref = checked(score["sources"][0])
    full = read(full_ref)
    ids = {row["task_id"] for row in full["rows"]}
    tasks = [t for t in bundle["tasks"] if t["task_id"] in ids]
    geometry = read(checked(asset["native"]))
    require(history.geometry_key(geometry) == history.geometry_key(read(archived/"BEFORE.json")),
            "G508 archived proof source differs from follow-up")
    prior_difference = previous["truth"]["ordinary_qa_world_digest_difference_from_audited_arithmetic"]
    meshes = history.g508_meshes(bundle, tasks, geometry, prior_difference)
    cert_path = VERIFY / "m6_r3_pair_parallel_001/certificate/exact_certificate.py"
    cert = history.load_module("_m6_005_witness", cert_path)
    left, right = pair
    task, = [t for t in tasks if t["left"]["name"] == left and t["right"]["name"] == right]
    witness = cert.certify_upper(task, *meshes[left], *meshes[right])
    squared = witness["upper"]
    require(squared == Fraction(score["follow_up"]["exact_squared_m"]), "G508 pair witness differs from pinned exact rank")
    axis = cert.primitive_axis(witness["points"])
    require(axis is not None, "a positive followed pair needs a nonzero witness")
    coverage = history.g508_pair_check(primitive, meshes[left], meshes[right], axis, squared, right)
    require(coverage["equal_distance_face_pairs"] >= 1, "the independent pair check never attained the upper")
    return squared, {"method": "Independent native witness membership, strict exact face bounds and independent feature checks over the complete original face cross-product.",
        "coverage": coverage, "native_pair": witness["native_pair"], "world_witness": witness["exact_world_points"],
        "archive": [pin(bundle_file), bundle["arrays"], pin(full_ref), pin(archived/"BEFORE.json"), pin(cert_path)],
        "ordinary_QA_arithmetic_digest_difference": prior_difference}


def exact_record(case, names, unit, precision, squared, display, proof):
    with localcontext() as ctx:
        ctx.prec = 110
        metres = (Decimal(squared.numerator) / Decimal(squared.denominator)).sqrt()
        display_number = metres * (1000 if unit == "mm" else 1)
        rounded = display_number.quantize(Decimal(10)**(-precision), rounding=ROUND_HALF_UP)
    require(str(rounded) == display and float(metres) > 0, "independent distance or exact rounding disagrees with fixed contract")
    return {"case_id": case, "objects": list(names), "first": names[0], "second": names[1],
            "exact_squared_m": str(squared), "distance_squared_m": str(squared),
            "distance_m": float(metres), "reported_m": float(metres), "display_value": display,
            "display_unit": unit, "decimals": precision, "proof": proof}


def main():
    require(not any((RAW/path).exists() for path in ("FREEZE.json", "TRUTH.json")), "fixture plan already sealed")
    previous_ref = pin(OLD_004)
    require(previous_ref["sha256"] == OLD_004_SHA, "004 historical freeze changed")
    previous = read(checked(previous_ref))
    require(pin(PREVIOUS) == previous["source_code"], "004 verification source changed")
    previous_rows = {c["case_id"]: c for c in previous["cases"]}
    plan = read(checked(previous["source_plan"]))
    source_001 = history.FIRST / "TRIAL_PLAN_002.json"
    prior = {c["case_id"]: c for c in read(source_001)["cases"]}
    source_003 = GUIDANCE / "TRIAL_PLAN.json"
    old_x1 = next(c for c in read(source_003)["cases"] if c["case_id"] == "X1_pair")
    approved_q = old_x1["prompt"]
    old_003_truth = GUIDANCE / "private_score/TRUTH.json"
    old_x1_score = next(c for c in read(old_003_truth)["cases"] if c["case_id"] == "X1_pair")
    fixture_module_path = VERIFY / "m6_plugin_first_answer_001/fixtures/truth.py"
    fixture_module = history.load_module("_m6_005_plane", fixture_module_path)
    primitive = history.load_module("_m6_005_exhaustive", checked(plan["independent_oracle"]))
    score_bytes = history.git_file(history.SCORE_REV, history.SCORE_PATH)
    require(sha256(score_bytes).hexdigest() == history.SCORE_SHA, "exact archive score changed")
    score = json.loads(score_bytes)["cases"]
    contract = history.git_file(CONTRACT, "docs/M6_PLUGIN_PAIR_DISPLAY_005_TASK.md")
    x1_slots = [GUIDANCE/"runtime/formal_001"/s for s in ("s09", "s10")]
    x1_poses = [history.historical_geometry(s) for s in x1_slots]
    same_native(*x1_poses)
    x1_prompt_sources = []
    for slot in x1_slots:
        (posted, source), = old_prompts(slot)
        require(posted.encode("utf8") == approved_q.encode("utf8"), "X1 formal prompt bytes changed")
        x1_prompt_sources.append(source)
    require(pin(checked(old_x1["asset"]))["sha256"] == x1_poses[0]["asset"]["sha256"], "X1 frozen prompt asset differs")
    history.match_reopen(read(checked(x1_poses[0]["native"])), read(checked(old_x1["native"])))
    g508_slots = [history.R2/s for s in ("s07", "s08")]
    g508_poses = [history.historical_geometry(s) for s in g508_slots]
    same_native(*g508_poses)
    same_native(g508_poses[0], previous_rows["G508_Target"])
    locations = (x1_poses[0], previous_rows["B02_Obj014"], g508_poses[0], previous_rows["X3_Asha886"])
    public = []
    private = []
    for (case_id, names, unit, precision, fixed_prompt), location, want in zip(REQUESTS, locations, ("316.406", "0.250", "17.000", "0.038086")):
        first, second = names
        prompt = fixed_prompt or approved_q
        if fixed_prompt:
            require(prompt.encode() in contract, "fixed literal prompt differs from contract")
        require(want.encode() in contract and all(n in prompt for n in names) and want not in prompt,
                "prompt or expected distance differs from contract")
        base = {k: location[k] for k in SOURCE_KEYS}
        for k in ("asset", "native", "native_config", "native_after", "approved_asset"):
            checked(base[k])
        require(all(base["geometry"][n]["visible"] for n in names), "named source object not visible")
        link = {"fixture_004": previous_ref}
        if case_id == "X1_pair":
            squared, proof = plane_pair(fixture_module, old_x1, first, second)
            require(squared == Fraction(old_x1_score["distance_squared_m"]), "X1 private analytic baseline differs")
            link.update(formal_prompt=x1_prompt_sources, original_geometry=[x["native"] for x in x1_poses], trial_003=pin(source_003))
            proof["prior_truth"] = pin(old_003_truth)
        elif case_id == "B02_pair":
            data = read(checked(prior["Y1"]["native"]))
            history.match_reopen(read(checked(base["native"])), data)
            objects = fixture_module.verified_assembly(data, plan)
            squared, proof = face_pair(primitive, objects[first], objects[second])
            require(squared == Fraction(score["B02"]["exact_squared_m"]), "native B02 pair differs from approved exact rank")
            proof["native_reopen"] = prior["Y1"]["native"]
            proof["assembly_original"] = plan["assembly_original_native"]
        elif case_id == "G508_pair":
            squared, proof = g508_truth(previous_rows["G508_Target"], base, names, primitive, score["G508"])
            link.update(original_geometry=[x["native"] for x in g508_poses])
            proof["measured_prior_pair"] = [g508_archived_measurement(slot, names, score["G508"]["follow_up"]["reported_m"]) for slot in g508_slots]
        else:
            reopen = prior["X3"]
            history.match_reopen(read(checked(base["native"])), read(checked(reopen["native"])))
            squared, proof = plane_pair(fixture_module, reopen, first, second)
            require(squared == Fraction(location["truth"]["all_pair_squared_gaps"][second]), "X3 independent named separation drifted")
        public.append({"case_id": case_id, **base, "prompt": prompt, "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                       "objects": list(names), "first": first, "second": second, "requested_unit": unit,
                       "requested_precision": precision, "unit": unit, "precision": precision, "sources": link})
        private.append(exact_record(case_id, names, unit, precision, squared, want, proof))
    truth = save(RAW/"TRUTH.json", {"cycle_id": RAW.parent.name, "cases": private,
        "oracle_sources": [pin(fixture_module_path), plan["independent_oracle"], previous["source_plan"]]})
    fixtures = save(RAW/"FREEZE.json", {"cycle_id": RAW.parent.name, "status": "pass", "cases": public,
        "truth": truth, "truth_values_in_fixture_plan": False,
        "contract": {"commit": CONTRACT, "sha256": sha256(contract).hexdigest()},
        "source": pin(__file__), "historical_trial_001": pin(source_001),
        "private_baseline": previous["base"], "new_blender_launches": 0, "new_model_turns": 0})
    print(json.dumps({"fixtures": fixtures, "truth": truth}))


if __name__ == "__main__":
    main()
