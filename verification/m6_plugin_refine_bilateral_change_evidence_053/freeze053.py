"""Register the four real independently opened drafts without numerical answer data."""
import json
from hashlib import file_digest
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from human_eye_plugin.local_refine_opposite_eye_registration import geometry_digest, shape_key_digest, settings

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
INTAKE = ROOT / "intake"
GEOMETRY = ("local", "native_base", "triangles", "triangle_loops", "polygons", "material_slots", "matrix")


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as handle:
        return {"path": str(path), "bytes": path.stat().st_size, "sha256": file_digest(handle, "sha256").hexdigest()}


def checked(value):
    if pin(value["path"]) != value:
        raise ValueError("Frozen source file differs")
    return Path(value["path"])


def read(path):
    return json.loads(path.read_bytes())


def write(path, body):
    with path.open("x", encoding="utf8", newline="\n") as sink:
        json.dump(body, sink, ensure_ascii=False, allow_nan=False, indent=2)
        sink.write("\n")


def freeze():
    input_path = INTAKE / "INPUTS.json"
    intake = read(input_path)
    dossier = read(checked(intake["original_dossier"]))
    closed = read(checked(intake["source_052_saved_receipts"]))
    if closed["status"] != "saved_verified" or closed["delivery"]["source"] != intake["inputs"]["balanced"]["source"]:
        raise ValueError("The delivered balanced draft has no verified saved identity")
    stages = {}
    for stage, package in intake["inputs"].items():
        source = checked(package["source"])
        native = read(checked(package["native"]))
        array = checked(package["array"])
        if (native["status"] != "captured" or native["source"] != pin(source) or native["array_file"] != pin(array)
                or native["uncaptured_surface_reasons"] or native["frame"] != dossier["frame"]
                or native["scene"] != dossier["scene"] or native["object"] != dossier["object_name"]
                or native["mesh"] != dossier["mesh_name"] or native["material_binding"] != dossier["material_binding"]):
            raise ValueError(f"Wrong native endpoint in {stage}")
        with np.load(array, allow_pickle=False) as data:
            model = geometry_digest(*(data[name] for name in GEOMETRY))
            if not np.array_equal(data["world"], data["local"] @ data["matrix"][:3, :3].T + data["matrix"][:3, 3]):
                raise ValueError(f"Stored world/local mapping changed in {stage}")
        stages[stage] = {"input_sha256": native["source"]["sha256"], "geometry_sha256": model,
                         "shape_keys_sha256": shape_key_digest(
                             native["shape_keys"], native["active_shape_key_index"], native["shape_keys_relative"])}
        if stage in dossier["stages"] and stages[stage] != dossier["stages"][stage]:
            raise ValueError(f"Earlier registered stage changed in {stage}")
    dossier.update(schema=3, stages=stages)
    destination = INTAKE / "DOSSIER.json"
    write(destination, dossier)
    registration = read(checked(intake["registration"]))
    identity = pin(destination)
    for label, stage in stages.items():
        verified = settings({"dossier_path": identity["path"], "dossier_sha256": identity["sha256"]},
                            INTAKE, checked(intake["inputs"][label]["source"]), ROOT/"delivery",
                            registration, stage["input_sha256"])
        if verified["stage"] != label:
            raise ValueError("Saved stage is not uniquely registered")
    write(INTAKE / "DOSSIER_SOURCE.json", {
        "status": "frozen", "dossier": identity, "sources": pin(input_path),
        "geometry_identity_only": True, "candidate_reading_or_selected_point_in_dossier": False})
    print(identity)


if __name__ == "__main__":
    freeze()
