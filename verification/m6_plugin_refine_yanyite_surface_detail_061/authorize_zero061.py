"""Bind one isolated activation to the reviewed zero, repeats and foreground."""
from hashlib import file_digest
import json
from pathlib import Path
import sys


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as data:
        return {"path": str(path.resolve()), "sha256": file_digest(data, "sha256").hexdigest(),
                "bytes": path.stat().st_size}


def authorize(root, output):
    planned = root / "planning/PUBLIC_PLAN_001.json"
    qualification = root / "research/zero_001/ZERO_EVIDENCE.json"
    independent = root / "audit/ACTUAL_ZERO_NATIVE_001.json"
    outliers = root / "audit/ACTUAL_ZERO_OUTLIERS_001.json"
    repeat = root / "research/original_repeat_001/RGB_REPEAT_002.json"
    obstruction = root / "audit/ACTUAL_ZERO_FOREGROUND_001.json"
    ordinary = root / "audit/ACTUAL_ORDINARY_REFUSAL_001.json"
    zero_path = root / "research/zero_001/zero.blend"
    zero_result = read(root / "research/zero_001/RESULT.json")
    numbers = read(qualification)
    assert read(planned)["status"] == "public_frozen_for_zero"
    assert zero_result["actual_key_value"] == 0 and zero_result["source_unchanged"]
    assert numbers["status"] == "geometry_pass_visual_requires_assessment"
    assert numbers["geometry"]["original_coords_bit_exact"]
    assert all(numbers["photos"][role]["difference_at_least_4_of_255_pixels"] == 0 for role in ("front", "target_angle"))
    assert numbers["photos"]["portrait"]["difference_at_least_4_of_255_pixels"] == 2
    assert read(independent)["status"] == "audited_zero_lineage_and_full_endpoint_geometry"
    assert all(row["different_rgb_pixels"] == 0 for row in read(repeat)["comparisons"].values())
    assert read(obstruction)["status"] == "actual_native_small_foreground_strict_occlusion"
    assert pin(zero_path)["sha256"] == zero_result["zero_sha256"]
    receipt = {"status": "authorize_one_isolated_trial", "zero_sha256": zero_result["zero_sha256"],
               "plan": pin(planned), "zero_native_and_photos": pin(qualification), "true_repeat": pin(repeat),
               "independent_initial_geometry": pin(independent), "independent_remote_pixels": pin(outliers),
               "actual_zero_foreground": pin(obstruction), "old_product_ordinary_bind": pin(ordinary),
               "visual_judgement": ("Fixed local views show no channel difference reaching four. Two isolated whole "
                                    "portrait differences are outside the region, on unchanged native polygons. "
                                    "They are above exact original-repeat noise and are retained as representation "
                                    "differences. There is no new contiguous tonal seam. This qualifies one research trial."),
               "trial": "the single already frozen dose; active measurements and independent clearance required before save"}
    with output.open("x", encoding="utf8") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(pin(output))


if __name__ == "__main__":
    authorize(Path(sys.argv[1]), Path(sys.argv[2]))
