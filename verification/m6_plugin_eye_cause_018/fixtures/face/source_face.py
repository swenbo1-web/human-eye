"""Bind the inspected local DATA001 face archive to the study without distribution."""
from __future__ import annotations

from hashlib import file_digest, sha256
import json
from pathlib import Path
import zipfile

import numpy as np


HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "m6_perception_data_001"
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/face")
ARCHIVE = DATA / "private/archives/face-poses.zip"
OBJ = DATA / "private/source/face_reference.obj"
NPZ = DATA / "private/source/face_reference.npz"
README = DATA / "private/source_notes/face__README.txt"
DIGEST = {
    ARCHIVE: "5c42d6b20753bd2f0e21079e29e539e3b3bc1a312305077832865087386710bb",
    OBJ: "a181c90621257ba2156733ef63af976d392a82c04c1624b50541dadd02f9f7f3",
    NPZ: "9b6c3d5e3f74482d18ccfd1a610da59936d132a5bff473efef847b87dd53d12c",
}


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, result):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    return pin(path)


def source():
    if any(pin(path)["sha256"] != digest for path, digest in DIGEST.items()):
        raise ValueError("DATA001 face source does not have the preregistered original bytes")
    with zipfile.ZipFile(ARCHIVE) as original:
        member = original.read("face-poses/face-reference.obj")
        names = [name for name in original.namelist() if name.rsplit("/", maxsplit=1)[-1].lower() == "readme.txt"]
        if len(names) != 1 or original.read(names[0]) != README.read_bytes():
            raise ValueError("The locally reviewed README differs from the original archive")
    if sha256(member).hexdigest() != DIGEST[OBJ]:
        raise ValueError("The local original OBJ is not the author archive member")
    vertices, normals, faces, normal_ids = [], [], [], []
    for line in member.decode("ascii").splitlines():
        values = line.split()
        if not values:
            continue
        if values[0] == "v":
            vertices.append([float(x) for x in values[1:]])
        elif values[0] == "vn":
            normals.append([float(x) for x in values[1:]])
        elif values[0] == "f":
            words = [word.split("/") for word in values[1:]]
            faces.append([int(word[0])-1 for word in words])
            normal_ids.append([int(word[-1])-1 for word in words])
    exact = dict(vertices=vertices, source_normals=normals, faces=faces, face_normal_ids=normal_ids)
    with np.load(NPZ, allow_pickle=False) as staged:
        equal = {key: np.array_equal(staged[key], value) for key, value in exact.items()}
    if not all(equal.values()) or len(vertices) != 29299 or len(faces) != 57836:
        raise ValueError("Archived DATA001 numerical source is not the author OBJ exactly")
    record = {"status": "pass", "authors": "Robert W. Sumner and Jovan Popović, Deformation Transfer for Triangle Meshes, 2004",
              "scan_credit": "Daniel Vlasic, Matt Brand, Hanspeter Pfister, Jovan Popović, Multilinear Models for Facial Synthesis",
              "source_member": "face-poses/face-reference.obj", "archive": pin(ARCHIVE), "author_obj": pin(OBJ),
              "author_readme": pin(README), "identical_data001_arrays": pin(NPZ), "source_index": pin(DATA / "SOURCE_INDEX.json"),
              "array_equality_from_fresh_obj_parse": equal, "vertex_count": len(vertices), "triangles": len(faces),
              "usage": "Held to existing private research use, author attribution retained, with no redistribution or public release grant inferred.",
              "prior_damage_geometry_or_fit_results_read": False}
    ROOT.mkdir(parents=True, exist_ok=True)
    return save(ROOT / "SOURCE.json", record)


if __name__ == "__main__":
    print(source())
