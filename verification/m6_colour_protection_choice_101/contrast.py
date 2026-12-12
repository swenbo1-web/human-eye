"""Cross-check the two user-selected boxes on one physical draft, without issuing any edit."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parent / "m6_colour_surround_reference_100_review"
sys.path.insert(0, str(REVIEW))
sys.dont_write_bytecode = True
from receipts import app_transactions
from native import ROOT, blender, box_mask, checked, digest, pixels, read, rgb
from cold_evidence import PILOT
from check_optics import score_images


def array_id(data):
    return sha256(data.tobytes()).hexdigest()


def facts(views):
    """Only compare observable predicates. No implicit human intent or trial eligibility."""
    front = views["front"]["regions"]
    side = views["oblique"]["regions"]["whole"]
    both = (front["whole"], side)
    return dict(
        any_gain_both_views=all(v["closer_only"] > 0 for v in both),
        no_channel_worse_both_views=all(v["max_error_increase_dn"] == 0 for v in both),
        previously_matching_unchanged=all(v["previously_equal_now_different"] == 0 for v in both),
        front_exterior_equal=front["outside_box"]["changed_pixels"] == 0,
        exterior_front=front["outside_box"],
        oblique_mixed_pixels=side["mixed_channels"],
        oblique_remaining=side["remaining_off_reference"],
    )


def rendered_pairs(case, snapshots):
    image_dir = ROOT / "fixture/native_compare_full_001/OUTPUT"
    paths = {}
    negatives = {}
    for role in ("front", "oblique"):
        arrays = {}
        for tag, stem in (("source", "before"), ("candidate", "eligible_prediction"),
                          ("registered_reference", "registered_same_studio_reference"),
                          ("adverse", "adverse")):
            path = image_dir / (stem + "_" + role + ".png")
            paths[path.name] = digest(path)
            arrays[tag] = rgb(path)
            if tag != "adverse":
                assert case["views"][role]["rgb_sha256"][tag] == array_id(arrays[tag])
        a, b, target = (arrays[tag] for tag in ("source", "adverse", "registered_reference"))
        negatives[role] = a, b, target
    results = {}
    for label, snapshot in snapshots.items():
        rev = {}
        for role, (a, b, ref) in negatives.items():
            whole = np.ones(a.shape[:2], dtype=bool)
            masks = dict(whole=whole)
            if role == "front":
                inside = box_mask(a.shape[:2], snapshot["box"])
                masks.update(outside_box=~inside, inside_box=inside)
            rev[role] = dict(regions={key: pixels(a, b, ref, mask) for key, mask in masks.items()})
        results[label] = facts(rev)
    return dict(match_before_candidate_and_reference_both_angles=True, hashes=paths,
                opposite_colour_is_engineering_control_only=results)


def witness(case, snapshots, tmp):
    spec = read(ROOT / "fixture/release_001/PUBLIC.json")["cases"]["texture"]
    path = Path(case["path"])
    assert not case["saved"] and digest(path) == case["sha256"]
    job = dict(file=str(path), camera=spec["views"]["front"], object=spec["object_name"],
               owners=case["face_ids"])
    blender(PILOT / "optics.py", job, tmp)
    probe = read(tmp / "optics.json")
    assert digest(path) == case["sha256"]
    result = {}
    for mode in ("studio", "zero_bounces", "visible_colour"):
        off, on = [rgb(tmp / f"{mode}_{s}.png") for s in ("source", "restored")]
        assert off.shape == on.shape == (1440, 1440, 3)
        ids = dict(source=array_id(off), candidate=array_id(on))
        if mode == "studio":
            assert all(case["views"]["front"]["rgb_sha256"][k] == val for k, val in ids.items())
        scores = {}
        for key, item in snapshots.items():
            changes = score_images(off, on, box_mask(off.shape[:2], item["box"]))
            assert changes["inside"]["changed"] > 0
            expected = item["evidence"]["exterior_front"]["changed_pixels"] if mode == "studio" else 0
            assert changes["outside"]["changed"] == expected
            scores[key] = changes
        result[mode] = dict(rgb=ids, boxes=scores, applies_to_original_photo=mode == "studio")
    return dict(original_sha256=case["sha256"], physical=probe, controls=result)


def run():
    wire = read(REVIEW / "RECEIPTS.json")
    cold = read(REVIEW / "COLD.json")
    full = cold["full"]
    original = read(ROOT / "engineering/b_f_005/texture/FORECAST.json")["value"]
    confirmed = original["footprint"]["proposed"]
    assert len(confirmed) == full["changed_texels"] == 195
    assert sorted(set(i for c in confirmed for i in c["native_faces"])) == full["face_ids"]
    snapshots = dict(engineering=dict(box=full["box"], evidence=facts(full["views"])))
    for key in ("s01", "s02"):
        raw = app_transactions(ROOT / "consumer/formal005" / key)
        _, params, output = raw[-1]
        row = wire[key]["formal"]
        call = row["calls"][-1]
        body = json.loads(output["content"][0]["text"])
        assert body["classification"] == "base_colour"
        assert body["identity"] == original["identity"] and body["reference"] == original["reference"]
        assert body["footprint"]["proposed"] == confirmed
        assert body["footprint"]["retained"] == original["footprint"]["retained"]
        material = body["surround_reference"]["material"]
        assert material["live_material_writes"] == material["verified_outside_selection_texel_writes_in_candidate"] == 0
        assert all(row["measures"][v]["rgb_sha256"] == ref["rgb_sha256"] for v, ref in full["views"].items())
        assert body["strict_photo_constraint"] and params["arguments"]["preserve_outside_photo_pixels"]
        assert not body.get("next_requests") and not body["colour_edit_authorized"]
        assert call["submitted_seconds"] < call["model_received_seconds"]
        assert call["box"] == body["selection"]["box"] == params["arguments"]["box"]
        for edge in ("x1", "y1", "x2", "y2"):
            assert (full["box"][edge] - call["box"][edge]) * (1 if edge.endswith("1") else -1) >= 0
        snapshots[key] = dict(
            box=call["box"], evidence=facts(row["measures"]), material=material,
            original_user_explicit_pixel_equality=row["explicitly_requires_identical_pixels"],
            strict_already_bound=True, trial_in_recorded_session=False,
            strict_requested_seconds=call["submitted_seconds"], evidence_received_seconds=call["model_received_seconds"],
        )
    opposite = rendered_pairs(full, snapshots)
    for name, item in snapshots.items():
        positive = item["evidence"]
        negative = opposite["opposite_colour_is_engineering_control_only"][name]
        source = positive["exterior_front"]
        adverse = negative["exterior_front"]
        assert positive["any_gain_both_views"] and positive["no_channel_worse_both_views"]
        assert positive["previously_matching_unchanged"] and not positive["front_exterior_equal"]
        assert not negative["no_channel_worse_both_views"]
        assert source["changed_pixels"] == source["closer_only"] == adverse["changed_pixels"] == adverse["farther_only"]
    assert snapshots["s01"]["evidence"]["exterior_front"]["changed_pixels"] == 361
    half = facts(cold["half"]["views"])
    assert half["oblique_mixed_pixels"] and not half["no_channel_worse_both_views"]
    with TemporaryDirectory(prefix="m6-101-colour-preflight-") as tmp:
        optics = witness(full, snapshots, Path(tmp))
    return dict(
        reviewed_inputs={key: digest(REVIEW / key) for key in ("RECEIPTS.json", "COLD.json")},
        case="Lee base colour, physical preview from 100 b_f_005, withdrawn by operator",
        same_registered_source=original["reference"], same_texels_and_native_owners=True,
        texels_and_owners_sha256=sha256(json.dumps(confirmed, sort_keys=True).encode()).hexdigest(),
        original_and_model_boxes=snapshots, adverse=opposite, half_box_separate=half, independent_reopen=optics,
        new_model_calls=0, new_product_trials=0, user_preference_inferred=False,
    )


if __name__ == "__main__":
    result = run()
    (HERE / "QUALIFICATION.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
