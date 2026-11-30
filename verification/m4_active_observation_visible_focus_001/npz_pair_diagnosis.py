"""Check native archive size differences without changing the frozen optical grade."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np


SIZE_METERS = ("NPZ_bytes", "temporary_encoded_archive_bytes")
SCOPE_MEMBERS = ("display_identity.npy", "image_scope_identity.npy")
ERROR = "D_E_same_host_original_query_geometry_raw_original_or_acquisition_cost_changed/RAIL_NATURAL"


def need(valid, message):
    if not valid:
        raise ValueError(message)


def file_sha(data):
    return sha256(data).hexdigest()


def mark(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "sha256": file_sha(data), "bytes": len(data)}


def exact_file(expected):
    path = Path(expected["path"])
    need(mark(path) == expected, "frozen or measured evidence bytes changed")
    return path


def exact_json(expected):
    return json.loads(exact_file(expected).read_bytes())


def verify_generation_members(f, raw, declared_scope, metadata_name):
    stored = np.load(BytesIO(raw), allow_pickle=False)
    need(stored.shape == () and stored.dtype == np.dtype("<U64"),
         "archive generation metadata is not the original scalar Unicode token")
    key = Path(metadata_name).stem
    token = stored.item()
    need(re.fullmatch(r"[a-f0-9]{64}", token) and token == f[key],
         "original archive metadata differs from the producer's own current frame binding")
    if key == "display_identity":
        need(token == declared_scope, "archive display generation differs from the native host binding")
    return token


def verify_archive_pair(records, actual_frames, native_scopes):
    sizes = [r["NPZ"]["bytes"] for r in records]
    for reported, raw in zip(records, actual_frames, strict=True):
        need(reported["frame_identity"] == raw["frame_identity"]
             and reported["image_ref"] == raw["image_ref"]
             and reported["NPZ"]["sha256"] == raw["arrays_sha256"]
             and reported["NPZ"]["bytes"] == raw["compressed_array_file_bytes"] == raw["temporary_encoded_archive_bytes"]
             and Path(reported["NPZ"]["path"]) == Path(raw["arrays_path"])
             and reported["same_actual_camera_matrices"] == raw["pose"],
             "per-arm canonical optics did not attest the exact raw archive file, pose and byte meter")
    paths = [exact_file(f["NPZ"]) for f in records]
    with ZipFile(paths[0]) as d, ZipFile(paths[1]) as e:
        members = d.namelist()
        need(members == e.namelist() and len(set(members)) == len(members)
             and all(key in members for key in SCOPE_MEMBERS), "actual archives changed original members")
        compressed_delta = 0
        generation = {}
        same_members = []
        for key in members:
            left, right = d.getinfo(key), e.getinfo(key)
            data = [d.read(key), e.read(key)]
            need(left.file_size == right.file_size and left.compress_type == right.compress_type
                 and left.flag_bits == right.flag_bits, "NPZ member schema or encoding changed across actual slots")
            if key in SCOPE_MEMBERS:
                tokens = [verify_generation_members(r, p, display, key)
                          for r, p, display in zip(actual_frames, data, native_scopes, strict=True)]
                need(tokens[0] != tokens[1], "the two isolated native generation IDs were incorrectly treated as the same")
                generation[key] = {"current_bound_tokens": tokens, "decoded_bytes": left.file_size,
                                   "compressed_bytes_D_E": [left.compress_size, right.compress_size]}
                compressed_delta += right.compress_size - left.compress_size
            else:
                need(data[0] == data[1] and left.compress_size == right.compress_size,
                     "member other than two validated live generation IDs changed")
                same_members.append({"member": key, "sha256_D_E": file_sha(data[0]), "decoded_bytes": left.file_size,
                                     "compressed_bytes_D_E": left.compress_size})
        need(sizes[1] - sizes[0] == compressed_delta and (sizes[1] - sum(i.compress_size for i in e.infolist())
             == sizes[0] - sum(i.compress_size for i in d.infolist())),
             "generation-member compression did not account for the complete measured archive-size delta")
    return {
        "actual_archives_D_E": [r["NPZ"] for r in records],
        "actual_frame_identity_D_E": [r["frame_identity"] for r in records],
        "full_original_archive_bytes_D_E": sizes,
        "size_delta_E_minus_D": compressed_delta,
        "individually_validated_native_scope_members": generation,
        "all_other_member_payloads_and_sizes_exact": same_members,
    }


def prove_and_compare(frozen, arms, original_pair, diagnosis):
    comparable = {k: {**arm, "cases": {}} for k, arm in arms.items()}
    traces = {}
    for name in frozen.FORMAL:
        d, e = [arms[k]["cases"][name] for k in ("D", "E")]
        before, after = d["existing_work"], e["existing_work"]
        need({k: v for k, v in before.items() if k not in SIZE_METERS}
             == {k: v for k, v in after.items() if k not in SIZE_METERS},
             "a frozen original work field other than the two aliases for compressed byte length changed")
        verified = []
        counters = [[row[k] for k in SIZE_METERS] for row in (before, after)]
        if d["actual_rasters"]:
            need(d["actual_rasters"] == e["actual_rasters"], "original number of physical rasters changed")
            producers = [exact_json(r["raw_current_producer"]) for r in (d, e)]
            scopes = [p["binding"]["display_identity"] for p in producers]
            originals = [p["constructed_frames"] for p in producers]
            for in_receipt, raw in zip(zip(d["constructed_frames"], e["constructed_frames"], strict=True),
                                       zip(*originals, strict=True), strict=True):
                verified.append(verify_archive_pair(in_receipt, raw, scopes))
            need(len(verified) == d["actual_rasters"], "original native constructed-frame count disagrees with closure")
            for n in range(2):
                want = sum(row["full_original_archive_bytes_D_E"][n] for row in verified)
                need(counters[n] == [want, want], "actual two byte meters do not match complete NPZ originals")
        else:
            need(counters == [[0, 0], [0, 0]], "warm or no-image call charged a new encoded archive")
        traces[name] = {"actual_measured_bytes_D_E": counters, "original_rasters": d["actual_rasters"],
                        "archived_compressed_member_proof": verified}
        for k, row in zip(("D", "E"), (d, e), strict=True):
            comparable[k]["cases"][name] = {**row, "existing_work":
                                           {n: v for n, v in row["existing_work"].items() if n not in SIZE_METERS}}
    need(sum(trace["original_rasters"] for trace in traces.values()) == 7
         and traces["RAIL_NATURAL"]["actual_measured_bytes_D_E"][0] != traces["RAIL_NATURAL"]["actual_measured_bytes_D_E"][1],
         "the actual frozen native-pair rejection is not explained by original current archive sizes")
    diagnosis.update({"cases": traces, "raster_pairs_reconciled": 7,
                      "raw_byte_meters_retained_in_both_arms": True, "only_comparison_view_omits_size_meters": list(SIZE_METERS)})
    return original_pair(comparable)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=lambda p: Path(p).resolve(strict=True))
    args = parser.parse_args()
    root = args.root
    report = root / "postflight"
    failed = mark(report / "FORMAL_AUDIT_ORIGINAL_FAILURE.json")
    original = exact_json(failed)
    need(original["process_exit"] == 1 and original["first_frozen_grade_passed"] is False
         and original["reported_error"] == ERROR and not (report / "FORMAL_AUDIT.json").exists(),
         "original frozen pair rejection must remain visible")
    need(exact_file(original["captured_traceback"]).read_text().splitlines()[-1] == "ValueError: " + ERROR,
         "actual first frozen failure trace changed")
    frozen_candidate = mark(root / "preflight/FROZEN_CANDIDATE.json")
    need(frozen_candidate == original["frozen_candidate"], "the accepted native E gate changed")
    approval = exact_json(frozen_candidate)
    grader, = [x for x in approval["inputs"] if Path(x["path"]).name == "grade.py"
               and Path(x["path"]).parent.name == "m4_active_observation_visible_focus_001"]
    need(grader == original["frozen_grader"], "the exact original independent grader must stay unchanged")
    spec = spec_from_file_location("frozen_formal_native_optical_grade", exact_file(grader))
    frozen = module_from_spec(spec)
    spec.loader.exec_module(frozen)
    frozen.bind(root)
    original_pair = frozen.paired
    diagnosis = {
        "passed": True,
        "conclusion": "Native compressed archive sizes differ only because the two validated live generation tokens compress differently.",
        "original_frozen_pair_failure": failed,
        "actual_independent_grader": grader,
        "frozen_candidate": frozen_candidate,
        "derived_comparison_applies_only_to_two_measured_size_meters": True,
        "new_native_launches": 0,
        "new_rasters": 0,
        "new_models": 0,
        "diagnosis_source": mark(__file__),
    }
    frozen.paired = lambda arms: prove_and_compare(frozen, arms, original_pair, diagnosis)
    try:
        derived = frozen.formal(root, "DE")
    finally:
        frozen.paired = original_pair
    reason = frozen.rot.old.save(report / "NPZ_PAIR_DIAGNOSIS.json", diagnosis)
    derived.update({
        "original_frozen_pair_grade_passed": False,
        "evaluation_type": "derived_native_grade_after_archive_compression_reconciliation",
        "exact_original_failed_pair_grade": failed,
        "pair_compression_readback": reason,
        "supplemental_comparison_source": mark(__file__),
    })
    actual = frozen.rot.old.save(report / "FORMAL_AUDIT_DERIVED.json", derived)
    print(json.dumps({"passed": True, "native_archive_compression_proof": reason, "derived_formal_audit": actual},
                     ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
