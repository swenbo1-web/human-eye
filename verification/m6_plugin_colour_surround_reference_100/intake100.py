"""Freeze the acknowledged 099 sources before scoring the new product."""

from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess


RUNS = Path("D:/HumanEye/runs")
OLD = RUNS / "M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099"
ROOT = RUNS / "M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100"
CYCLE = ROOT.name
PARENT = "39b0bf7175af30f7be5191077efa88edf26398ca"
A = "a20664757b2740b70b387228abd7a1b0e401e943"
PLAN = "8fa9dc9d19d294a7c1a2d836b596af7e75b9f98b"
CONTRACT = "docs/M6_PLUGIN_COLOUR_SURROUND_REFERENCE_100_TASK.md"
PRECHECK = "verification/m6_colour_surround_reference_100/REFERENCE.json"


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def checked(row):
    actual = pin(Path(row["path"]))
    assert (actual["sha256"], actual["bytes"]) == (row["sha256"], row["bytes"])
    return actual


def git_object(path):
    git_path = f"{PLAN}:{path}"
    value = subprocess.check_output(["git", "show", git_path])
    return {"git": git_path, "sha256": sha256(value).hexdigest(), "bytes": len(value)}


def fixture(path, name):
    spec = read(path)["cases"][name]
    source = spec["colour_source"]
    return {
        "manifest": pin(path),
        "original_scene": checked(spec["blend"]),
        "current_atlas": checked(source["current"]["image"]),
        "registered_reference_atlas": checked(source["reference"]["image"]),
        "current_photos": {role: checked(row["file"]) for role, row in spec["views"].items()},
        "uv_map": spec["uv_map"],
        "material_slot": spec["material_slot"],
        "frame": spec["frame"],
        "writable_native_face_count": len(spec["writable_faces"]),
        "protected_native_face_count": len(spec["protected_faces"]),
    }


def history(slot):
    leaf = OLD / "consumer/formal004" / slot
    prompt = leaf / "turn_1/PROMPT.json"
    score = leaf / "NATURAL_099_SCORE_LITERAL_LINKS.json"
    actual = read(score)
    requests = [row["request"] for row in actual["selections_optics_and_actual_model_text"]]
    assert requests[0]["op"] == "assess_skin_appearance"
    assert requests[0]["preserve_outside_photo_pixels"] is True
    assert requests[1]["op"] == "preview_skin_colour"
    return {
        "transmitted_prompt": pin(prompt),
        "score": pin(score),
        "ordinary_client_final": pin(leaf / "turn_1/FINAL.txt"),
        "model": read(prompt)["model"],
        "effort": read(prompt)["effort"],
        "first_actual_box": requests[0]["box"],
        "explicit_strict_argument": requests[0]["preserve_outside_photo_pixels"],
        "registered_reference_id": requests[0]["reference_id"],
        "original_photo_attachments": [checked(row) for row in actual["actual_initial_attachments_in_model"]["attachments"]],
        "literal_original_links": [actual["user_links_correct"], actual["user_links_total"]],
        "actual_budget_limit": {"scene_calls": 18, "seconds": 480},
    }


def intake():
    path = OLD / "fixture/reused_001/PUBLIC.json"
    holdout = OLD / "fixture/holdout_001_corrected/PUBLIC.json"
    return {
        "cycle_id": CYCLE,
        "implementation_parent": PARENT,
        "arm_A": A,
        "contract": git_object(CONTRACT),
        "planning_precheck_scoring_only": git_object(PRECHECK),
        "studio_source": fixture(path, "texture"),
        "independent_patch": fixture(holdout, "holdout"),
        "history_s01": history("s01"),
        "history_s02": history("s02"),
        "agent_learning_binding": "rebind_required; no registered current task handle from host",
    }


if __name__ == "__main__":
    target = ROOT / "intake/INPUTS.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    record = intake()
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(pin(target))
