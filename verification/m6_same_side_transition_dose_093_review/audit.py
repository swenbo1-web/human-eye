"""Check the frozen 093 files against the independent cold scores and ordinary receipts."""
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
RUN = Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093")
OLD = Path("D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
MANIFEST_SHA = "6627e7c3f285618f256730bbabb75790bae9a897125c956a2ff2cc86cb713381"


def load(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified(entry):
    path = Path(entry["path"])
    assert path.stat().st_size == entry["bytes"] and digest(path) == entry["sha256"], path
    return path


def receipts(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from receipts(value)
    if isinstance(obj, list):
        for value in obj:
            yield from receipts(value)


def inventory():
    path = RUN / "RAW_INVENTORY.json"
    assert digest(path) == MANIFEST_SHA
    manifest = load(path)
    files = manifest["files"]
    paths = set()
    for entry in files:
        target = verified(entry).resolve()
        assert target == (RUN / entry["relative"]).resolve()
        assert target.is_relative_to(RUN.resolve()) and target not in paths
        paths.add(target)
    assert len(paths) == manifest["entries"] == 1821
    assert sum(f["bytes"] for f in files) == manifest["file_bytes"]
    return dict(files=len(paths), bytes=manifest["file_bytes"], sha256=MANIFEST_SHA)


def check_lee():
    engine = load(RUN / "ENGINEERING_LEE_093.json")
    gates = load(RUN / "scoring/FINAL_DOSE_AND_TRANSITION_093.json")
    result = {}
    for name, arm in (("OLD", "A"), ("MATCHED_PEAK", "B_peak"), ("ORIGINAL_CAP", "B_total")):
        submission = load(verified(gates["files"][name]))
        draft = verified(submission["openable_research_copy"])
        readback = load(HERE / (name + ".json"))
        assert Path(readback["cold_reads"]["trial"]["path"]).samefile(draft)
        assert all(r["exit"] == 0 for r in readback["cold_reads"].values())
        measurement = readback["shape"]
        evidence = engine["actual_arms"][arm]
        originals = evidence["same_draft_four_originals"]
        images = {}
        for view in ("closeup", "portrait"):
            pixels = []
            for state in ("before", "preview"):
                with Image.open(verified(originals[view + "_" + state])) as im:
                    im.load()
                    pixels.append(np.asarray(im.convert("RGB"), dtype=np.int16))
            diff = np.abs(pixels[0] - pixels[1]).max(axis=2)
            images[view] = dict(dimensions=list(diff.shape[::-1]), max_DN=int(diff.max()),
                                changed_pixels=int(np.count_nonzero(diff)), at_least_4_DN=int((diff >= 4).sum()))
        stages = evidence["phases"]
        review = load(verified(stages["ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION"]["receipt"]))["value"]
        pairs, = [d for d in receipts(review) if "new_penetration_count" in d]
        assert pairs["status"] == "pass" and pairs["completed"]
        assert not any(pairs[k] for k in ("new_penetration_count", "new_boundary_touch_count", "unknown_pair_count"))
        save = load(verified(stages["ACTUAL_RETAIN_AND_VERIFY"]["receipt"]))["value"]
        assert save["saved_file"]["sha256"] == digest(draft)
        preview = load(verified(stages["ORDINARY_MEDIUM_PREVIEW"]["receipt"]))["value"]
        assert int(preview["affected_control_vertices"]) == measurement["moving"]
        fold = []
        line_difference = None
        if name != "OLD":
            attempts = evidence["continuous_stroke_before_and_after_native"]["attempts"]
            assert any(d.get("attempts") == attempts for d in receipts(preview))
            fold = [{k: a[k] for k in ("scale", "status", "max_increase_deg", "limit_deg")} for a in attempts]
            reported = gates["actual_contenders"][name]
            assert abs(reported["actual_cold_area_gain_U"] - measurement["area_gain_U"]) < 1e-12
            independent = [p["slope_gain"] for p in measurement["lines"]["line_p"]["variants"]]
            original = submission["strict_geometry_gate"]["full_line_evidence"]["line_p"]
            for native, archived in zip(measurement["lines"]["line_p"]["variants"], original, strict=True):
                assert native["offset_U"] == archived["shift_uv_U"] and native["known_stations"] == archived["known_sites"] == 17
                assert native["slope_gain"] < 0.056 and archived["gain"] < 0.056
            line_difference = float(np.max(np.abs(np.array(independent) - reported["five_frozen_transition_gains"])))
        assert not measurement["checks"]["shape_domain"] and not measurement["checks"]["transition"]
        assert measurement["unmarked_faces"] == 67 and measurement["checks"]["center"]
        assert measurement["normal_moved"] == measurement["outside_moved"] == 0
        result[name] = dict(actual_file=str(draft), native=measurement, photos=images, fold_attempts=fold,
                            maximum_independent_vs_archived_slope_gain_difference=line_difference,
                            ordinary_endpoint_contact_check=pairs["status"])
    return result


def controls():
    domain = load(OLD / "scoring/INDEPENDENT_DOMAIN.json")["artec"]
    directory = RUN / "engineering/artec_001/A_main"
    def native(which):
        with np.load(directory / ("ACTUAL_NATIVE_" + which + ".npz"), allow_pickle=False) as arr:
            return arr["world_mm"], arr["faces"]
    before, faces = native("BEFORE")
    after, trial_faces = native("PREVIEW")
    restored, final_faces = native("RESTORED")
    assert np.array_equal(before, restored) and np.array_equal(faces, trial_faces) and np.array_equal(faces, final_faces)
    prior = domain["native_arrays_prior"]
    with np.load(verified(prior), allow_pickle=False) as arr:
        assert np.array_equal(before, arr["zero_mm"]) and np.array_equal(after, arr["world_mm"])
        assert np.array_equal(faces, arr["faces"])
    rehearsal = load(HERE.parent / "m6_same_side_transition_dose_093/REHEARSAL_ARTEC_092.json")
    assert rehearsal["exact_prior_coordinates_and_topology"]
    motion = np.linalg.norm(after - before, axis=1)
    wind = load(RUN / "engineering/wind_001/B_wind/ORDINARY_CHANGED.json")["value"]
    pair = wind["shape_evidence"]["cross_draft_same_material"]
    assert all(v == {"paired_same_material_location": 0, "attempted": 81} for v in pair["coverage"].values())
    assert pair["repair_direction"] is None and not wind["geometry_edit_authorized"]
    engine = load(RUN / "ENGINEERING_LEE_093.json")
    negative = {}
    for group in [*engine["negatives"].values(), engine["actual_foreground_wrong_pair_session"]]:
        for key, detail in group["refusals"].items():
            raw = load(verified(detail["receipt"]))
            value = raw["value"]
            assert int(value.get("writes", 0)) == 0 and not value.get("geometry_moved_this_request", False)
            assert not value.get("moved_vertex_count", 0) and detail["physical_writes"] == 0
            assert detail["reason"] in json.dumps(value), key
            negative[key] = dict(rpc_id=raw["rpc_id"], reason=detail["reason"], remaining=detail["remaining_stock"])
    external = engine["post_review_external_change"]
    save = load(verified(external["real_save_refused"]["receipt"]))
    assert external["no_file_written"] and not save["value"].get("wrote", False)
    app = load(RUN / "consumer/APP_PREFLIGHT_FINAL.json")
    attempts = []
    for key, entry in app["actual_app_qualification"].items():
        raw = load(verified(entry["result"]))
        assert raw["native_before"] == raw["native_after"] and entry["native_unchanged"]
        attempts.append(len(entry["actual_app_calls"]))
    n = sum(attempts) + sum(len(e["actual_app_calls"]) for e in app["preserved_qualification_failures"])
    assert n == app["actual_scene_business"] == 20 and app["model_questions"] == 0
    return dict(artec=dict(points=len(after), moved=int(np.count_nonzero(motion)), total_mm=float(motion.sum()),
                           exact_match_prior_and_exact_revert=True, fixed_domain=rehearsal["original_areas_and_axial_rms"]["all"]),
                wind=pair, refusals=negative, external_save_refused_rpc=save["rpc_id"],
                app_success_slot_calls=attempts, app_calls_including_first_failure=n,
                formal_positive_deliveries=app["model_questions"])


def cleanup():
    folder = RUN / "cleanup_093_receipts"
    entries = [json.loads(s)["file"] for s in (folder / "ACTUAL_DELETIONS.jsonl").read_bytes().splitlines()]
    paths = [(RUN / x["relative"]).resolve() for x in entries]
    assert len(set(paths)) == len(paths) and all(p.is_relative_to(RUN.resolve()) and not p.exists() for p in paths)
    data = load(folder / "CLEANUP_RESULT.json")
    count, size = len(paths), sum(x["bytes"] for x in entries)
    assert (count, size) == (data["counts"]["removed_files"], data["counts"]["removed_bytes"])
    totals = {}
    for k in ("reopened", "reopened_shared_read_only_links"):
        pngs = blends = 0
        for entry in data[k]:
            spec = dict(entry["receipt"], path=entry["path"])
            p = verified(spec)
            if p.suffix.lower() == ".png":
                with Image.open(p) as im:
                    im.load()
                    assert im.format == "PNG"
                pngs += 1
            elif p.suffix.lower() == ".blend":
                blends += 1
        totals[k] = dict(pngs_redecoded=pngs, blend_hashes_verified=blends)
    assert not data["final_process_check"]["listeners"] and not data["final_process_check"]["processes"]
    return dict(removed_files=count, removed_logical_bytes=size, files=totals)


if __name__ == "__main__":
    report = dict(inventory=inventory(), lee=check_lee(), controls=controls(), cleanup=cleanup())
    (HERE / "RESULT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                      encoding="utf-8", newline="\n")
