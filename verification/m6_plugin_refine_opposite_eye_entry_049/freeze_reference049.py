"""Freeze 049's anatomical registration and native identity from earlier readbacks."""

from hashlib import file_digest
import json
from pathlib import Path

import numpy as np

from human_eye_plugin.local_refine_opposite_eye_registration import (geometry_digest, settings, shape_key_digest,
                                                                     target_registration_digest)


HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "m6_plugin_refine_opposite_eye_048"
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
OUTPUT = RAW.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049") / "registration"
STAGES = ("base", "subtle", "light")


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(value, out, ensure_ascii=False, allow_nan=False, indent=2)
        out.write("\n")


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as data:
        return {"path": str(path), "bytes": path.stat().st_size, "sha256": file_digest(data, "sha256").hexdigest()}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def main():
    archived = read(PREVIOUS / "EVIDENCE.json")["inventory"]
    inventory = RAW / "RAW_INVENTORY.json"
    require(pin(inventory) == archived, "048 sealed inventory changed")
    raw_files = {row["relative"]: row for row in read(inventory)["files"]}
    provenance = {}

    def source(relative):
        path = RAW / relative
        record = pin(path)
        require({**record, "relative": relative} == raw_files[relative], f"048 sealed source changed: {relative}")
        provenance[relative] = record
        return path

    input_data = read(source("INPUTS.json"))
    registered = read(source("registration/FROZEN.json"))
    native_layer = read(source("native_layer_continuity/RESULT.json"))
    original_cameras = Path(registered["provenance"]["baseline_cameras"])
    cameras = read(original_cameras)
    front = {key: cameras["front"][key] for key in ("world_camera", "scale", "resolution")}
    require(all(front[key] == input_data["registered_front_camera"][key] for key in front), "Original front camera changed")
    angles = {side: [row[2] for row in cameras[side + "_angle"]["world_camera"][:3]] for side in ("reference", "target")}
    original = input_data["registration"]
    require(read(Path(input_data["registration_source"]["path"])) == original
            and pin(input_data["registration_source"]["path"]) == input_data["registration_source"], "Original target registration changed")
    current_stages = {}
    shared = None
    for stage in STAGES:
        native = read(source(f"native/{stage}/NATIVE.json"))
        close = read(source(f"native/{stage}/CLOSED.json"))
        geometry = source(f"native/{stage}/NATIVE.npz")
        require(close["pid"] == native["pid"] and close["completed"] and close["exit_code"] == 0
                and close["source_unchanged"] and native["source"] == pin(input_data["inputs"][stage]["path"])
                and native["source"] == input_data["inputs"][stage] and native["array_file"] == pin(geometry)
                and native["status"] == "captured" and not native["uncaptured_surface_reasons"], "Missing exact native readback")
        subject = {key: native[key] for key in ("scene", "view_layer", "frame", "units_m", "material_binding")}
        subject.update(object_name=native["object"], mesh_name=native["mesh"])
        if shared is None:
            shared = subject
        require(shared == subject, "The frozen drafts use different native subjects or poses")
        with np.load(geometry, allow_pickle=False) as values:
            fields = ("local", "native_base", "triangles", "triangle_loops", "polygons", "material_slots", "matrix")
            geom_sha = geometry_digest(*(values[key] for key in fields))
            require(int(values["material_slots"][16734]) == 0 and int(values["material_slots"][50570]) == 4,
                    "Frozen reference or target material changed")
        current_stages[stage] = {"input_sha256": native["source"]["sha256"], "geometry_sha256": geom_sha,
                                 "shape_keys_sha256": shape_key_digest(native["shape_keys"], native["active_shape_key_index"],
                                                                      native["shape_keys_relative"])}

    dossier = {"schema": 1, "reference_id": "fengchi-v21-under-eye-048", **shared,
               "target_registered_triangle": original["source_triangle"],
               "target_registration_sha256": target_registration_digest(original),
               "reference_coarse_triangle": input_data["coarse_faces"]["reference"], "reference_registered_triangle": 16734,
               "reference_coarse_pixel": input_data["coarse_search_pixels"]["reference"],
               "reference_material_slot": 0, "target_material_slot": 4,
               "native_skin_path": native_layer["same_edge_native_path"],
               "camera": front, "angle_world": angles, "anchors": registered["anchors"],
               "holdout_lower_rim": registered["holdout_lower_rim"], "stages": current_stages}
    OUTPUT.mkdir(exist_ok=False)
    path = OUTPUT / "DOSSIER.json"
    write(path, dossier)
    dossier_pin = pin(path)
    config = {"dossier_path": dossier_pin["path"], "dossier_sha256": dossier_pin["sha256"]}
    for stage in STAGES:
        actual = settings(config, OUTPUT, Path(input_data["inputs"][stage]["path"]), OUTPUT / "delivery", original,
                          current_stages[stage]["input_sha256"])
        require(actual["stage"] == stage, "Dossier does not uniquely bind the expected stage")
    write(OUTPUT / "DOSSIER_SOURCE.json", {"fixed_inventory": archived, "raw_geometry_sources": provenance,
          "target_registration": input_data["registration_source"], "original_cameras": pin(original_cameras),
          "dossier": dossier_pin, "contents": "Native identities, camera registration, anatomical landmarks and layer path"})
    print(json.dumps(dossier_pin))


if __name__ == "__main__":
    main()
