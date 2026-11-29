"""Check pre-existing source identities and normal/shape counterexamples for 018."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np


RUNS = Path("D:/HumanEye/runs")
EXPERIMENTS = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe/verification")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_json(path):
    return json.loads(path.read_bytes())


def verified_file(path, sha):
    data = path.read_bytes()
    assert digest(data) == sha, path
    return {"path": str(path), "sha256": sha, "bytes": len(data)}


def archived_files(run, expected):
    inventory = run / "RAW_INVENTORY.json"
    verified_file(inventory, expected)
    return {run / entry["relative"]: entry["sha256"] for entry in load_json(inventory)["files"]}


def compare_packets(first, second, inventory):
    inputs = [verified_file(p, inventory[p]) for p in (first, second)]
    with np.load(first, allow_pickle=False) as a, np.load(second, allow_pickle=False) as b:
        assert set(a.files) == set(b.files)
        changes = {}
        for key in a.files:
            before, after = a[key], b[key]
            assert before.shape == after.shape and before.dtype == after.dtype
            unequal = (before != after).reshape(len(before), -1)
            changes[key] = int(np.count_nonzero(np.any(unequal, axis=1)))
    return {
        "inputs": inputs,
        "changed_rows": changes,
    }


def asset_intake():
    fixture = load_json(RUNS / "M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind/fixture/PUBLIC.json")
    wind = fixture["current_blend"]
    yanyite = load_json(EXPERIMENTS / "m6_real_data_001/SOURCE_MANIFEST.json")["isolated_copy"]
    data = EXPERIMENTS / "m6_perception_data_001"
    acquisition = load_json(data / "ACQUISITION.json")
    face = next(x for x in acquisition["selected"] if x["id"] == "face_reference")
    archive = next(x for x in acquisition["archives"] if x["sha256"] == face["archive_sha256"])
    archive_file = verified_file(data / archive["path"], archive["sha256"])
    face_file = verified_file(data / face["obj_path"], face["obj_sha256"])
    with ZipFile(archive_file["path"]) as source:
        obj = source.read(face["member"])
    assert obj == Path(face_file["path"]).read_bytes()
    vertex_count = triangle_count = 0
    for line in obj.splitlines():
        fields = line.split()
        if fields and fields[0] == b"v":
            vertex_count += 1
        if fields and fields[0] == b"f":
            triangle_count += len(fields) - 3
    assert (vertex_count, triangle_count) == (face["vertex_count"], face["triangle_count"])
    return {
        "wind": verified_file(Path(wind["path"]), wind["sha256"]),
        "yanyite": verified_file(Path(yanyite["path"]), yanyite["sha256"]),
        "sumner_face": {
            "mesh": face_file, "author_archive": archive_file, "member": face["member"],
            "vertices": vertex_count, "triangles": triangle_count,
        },
        "scope": "Existing file identity and local availability. Eye visibility and new matched scenes require live qualification.",
    }


def main():
    cycle17 = RUNS / "M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017"
    inventory17 = archived_files(cycle17, "f5742a43ca62c319689c9e105473987df4d1ad810fbe5ac31a6869cd6d75305f")
    states = cycle17 / "wind/engineering_003/owned/service/33448"
    before = states / "001/NATIVE_EVALUATED.npz"
    after = states / "003/NATIVE_EVALUATED.npz"
    restored = states / "006/NATIVE_EVALUATED.npz"
    pull = compare_packets(before, after, inventory17)
    assert {k: v for k, v in pull["changed_rows"].items() if v} == {
        "points": 67, "evaluated_corner_normals": 527,
    }
    undo = compare_packets(before, restored, inventory17)
    assert not any(undo["changed_rows"].values())
    cycle16 = RUNS / "M6-PLUGIN-FENGCHI-NATIVE-REFINE-016"
    inventory16 = archived_files(cycle16, "103aae6478a89b88db31d9756c898292c4dcb258169fc7e03c1130b8d7ac90d2")
    old_normal = cycle16 / "runtime/preflight_002/B"
    normal = compare_packets(
        old_normal / "audit/initial/NATIVE.npz",
        old_normal / "connector/3864/audit_008/snapshot/NATIVE.npz",
        inventory16,
    )
    assert {k: v for k, v in normal["changed_rows"].items() if v} == {
        "m000_corner_normal": 23131, "m000_attr_7": 23153, "m000_attr_18": 2,
    }
    result = {
        "cycle": "M6-PLUGIN-EYE-CAUSE-018",
        "contract": "31c4804f833c107f0be186e3e7f9d11771e93cc9",
        "assets": asset_intake(),
        "017_geometry_change": pull,
        "017_reverted": undo,
        "016_restored_positions_after_native_normal_api": normal,
        "interpretation": "In 017 a real shape-key displacement changed evaluated positions and corner normals with identical base positions and encoded authored normals. In 016 the restored positions coincided but decoded normals, encoded normals and two sharp-edge rows did not. No 018 candidate, model or render was run by this intake.",
    }
    path = Path(__file__).with_name("INTAKE.json")
    path.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"{path.name}: three bound assets and three historical packet comparisons")


if __name__ == "__main__":
    main()
