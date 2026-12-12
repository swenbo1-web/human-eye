"""Re-score immutable native 100 images and the actual two original service boxes. No writes in Blender."""
import sys
import time

from oracle101 import A, B, FIX, PREV, app, cold, pin, read, exact, region, rgb, save, arithmetic


def check(code, value, predicted):
    answer = code.protection_options(value, "front")
    rows = tuple(answer[k]["met"] for k in ("material_and_improvement", "exact_photo"))
    assert rows == predicted, (rows, predicted, answer)
    return answer


def old_cases(code, ledger):
    cases = {}
    for key, run in (("full", "b_f_005/texture"), ("half", "b_h_003/texture"),
                     ("holdout", "b_t_005/holdout"), ("shared", "b_sh_003/shared")):
        file = PREV / "engineering" / run / "FORECAST.json"
        body = read(file)["value"]
        real = body["surround_reference"]
        assert not body["writes"] and real["status"] == "measured"
        expected = (key != "half", False)
        choice = check(code, real, expected)
        previous_oracle = next((PREV / "fixture").glob(
            "native_B_" + key + ("_003" if key in ("half","shared") else "_005") + "/COLD_CHECK.json"))
        summary = read(previous_oracle)
        cold.stamp(summary["active_or_saved_file"])
        for view, data in real["views"].items():
            for sector, result in data["regions"].items():
                reference = summary["camera_readback"][view]["cold_recomputed_deviations"][sector]
                arithmetic.exact_stats(reference["readback"], result)
        if key == "shared":
            assert summary["shared"]["packed_shared_original_rgb_unchanged"]
            assert all(not row["actual_same_lighting_photographic_comparison"]["changed"]
                       for row in summary["shared"]["original_photo_comparison"].values())
        cases[key] = {"evidence": pin(file), "original_cold_open": pin(previous_oracle),
                      "material": real["material"], "choice": choice, "lighting_mismatch_and_reverse": {}}
        if key == "shared":
            cases[key]["other_user"] = summary["shared"]
            continue
        examples = ledger[key]
        if key == "half":
            witness = examples["oblique"]["whole"]["actual_eligible_with_valid_reference"]["original_examples"]["mixed"]
            assert witness["absolute_error_delta_RGB"] == [1, -11, -9]
            cases[key]["refuse_mixed"] = witness
        for reverse in ("adverse_with_valid_reference", "actual_eligible_with_misaligned_wrong_light_reference"):
            views = {v: {"regions": {k: details[reverse]["actual_B"] for k, details in rows.items()}}
                     for v, rows in examples.items()}
            cases[key]["lighting_mismatch_and_reverse"][reverse] = {
                "diagnostic_scores_only": True,
                "choice": check(code, {**real, "views": views}, (False, False))}
    other = [*sorted((PREV / "engineering/bg4").glob("*/FORECAST.json")),
             PREV / "engineering/bm5/texture/FORECAST.json"]
    assert len(other) == 7
    for file in other:
        tag = "missing_reference" if file.parent.name == "texture" else file.parent.name
        record = read(file)["value"]
        comparison = record["surround_reference"]
        assert comparison["status"] == "unknown" and not record["writes"] and not record["colour_edit_authorized"]
        cases[tag] = {"evidence": pin(file), "classification": record["classification"],
                      "original_unavailable_reason": comparison["reason"],
                      "choice": check(code, comparison, (None, None))}
    return cases


def actual_boxes(code):
    prior = read(arithmetic.SCORE)["tabs"]["full"]
    controls = prior["views"]
    base = read(PREV / "engineering/b_f_005/texture/FORECAST.json")["value"]
    record = {}
    root = PREV / "fixture/native_B_full_005/OUTPUT/NATIVE.json"
    renders = read(root)["original_photographs"]
    diagnostic = {mode: [rgb(exact(renders[mode + "_" + stage]["front"]["file"])) for stage in ("off","on")]
                  for mode in ("zero_bounces", "base_only")}
    for tag in ("s01", "s02", "engineering"):
        if tag == "engineering":
            source = {"original": pin(PREV / "engineering/b_f_005/texture/FORECAST.json")}
            body = base
        else:
            before, reply = app.responses(PREV / "consumer/formal005" / tag)
            assert "picture_ref" not in before["request"] and reply["request"]["preserve_outside_photo_pixels"] is True
            source = {k:v for k,v in reply.items() if k!="body"}
            body = reply["body"]
            assert body["strict_photo_constraint"] and not body["writes"] and not body["colour_edit_authorized"]
        measured = body["surround_reference"]
        box = measured["selected_photo_box"]
        assert body["footprint"]["proposed"] == base["footprint"]["proposed"]
        combinations = {}
        for study, phase in (("eligible", "eligible_prediction"), ("reverse", "adverse")):
            views = {}
            for view, control in controls.items():
                paths = control["time_rendered_native"]
                arrays = [rgb(exact(paths[k])) for k in ("before", phase, "registered_same_studio_reference")]
                scores = {}
                for key, mask in cold.masks(arrays[0].shape[:2], box, view=="front").items():
                    numbers, witness = region(*arrays, mask)
                    stats = arithmetic.exact_stats(numbers, code.compare_arrays(*arrays, mask))
                    if study == "eligible":
                        assert stats == measured["views"][view]["regions"][key]
                    scores[key] = stats
                views[view] = {"regions": scores}
            combinations[study] = {"views": views,
                  "options_before_any_choice": check(code, {**measured, "views":views}, (study=="eligible", False))}
        outside = [row["views"]["front"]["regions"]["outside_box"] for row in combinations.values()]
        assert outside[0]["changed_pixels"] == outside[0]["closer_only"] == outside[1]["changed_pixels"] == outside[1]["farther_only"]
        ambient = {}
        for mode, (off, on) in diagnostic.items():
            mask = cold.masks(off.shape[:2], box, True)["outside_box"]
            ambient[mode] = int(((off != on).any(2) & mask).sum())
            assert ambient[mode] == 0
        record[tag] = {"original":source,"actual_box":box,"reference":pin(arithmetic.SCORE),"native_inputs":pin(root),
                       "strict_on_initial_request":body["strict_photo_constraint"],
                       "material":measured["material"],"diagnostic_outside_pixels":ambient,"comparison":combinations}
        print(tag, outside[0]["closer_only"], outside[1]["farther_only"], ambient, flush=True)
    return record


if __name__ == "__main__":
    sha = sys.argv[1] if len(sys.argv)>1 else B
    suffix = sys.argv[2] if len(sys.argv)>2 else "001"
    start = time.perf_counter()
    code, product = arithmetic.candidate(sha)
    manifests = {}
    for label, revision in (("A", A), ("B", sha)):
        p = FIX / (label + "_RGB_" + suffix + ".json")
        if not p.is_file():
            arithmetic.score(revision, p)
        assert read(p)["product"]["product_commit"] == revision
        manifests[label] = pin(p)
    table = read(exact(manifests["B"]))["cases"]
    old = old_cases(code,table)
    photos = actual_boxes(code)
    result = FIX / ("SIGNED_POLICY_" + suffix + ".json")
    save(result, {"product":product, "archived_arithmetic":manifests, "archived_controls":old,
                  "original_boxes":photos, "elapsed_s":time.perf_counter()-start,
                  "scope":"Offline replay of 100 real camera and scene evidence. No host activation, trial or new consent inferred."})
    print(pin(result))
