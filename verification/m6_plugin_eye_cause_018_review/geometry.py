"""Rebuild registered first hits by 2D triangle projection and compare actual App payloads."""

from base64 import b64decode
from collections import Counter, defaultdict, deque
import hashlib
import json
from pathlib import Path

import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/runtime")
ATOMS = {"appearance", "lighting", "surface", "normals"}


def read(path):
    return json.loads(path.read_bytes())


def contents(path):
    facts, images = {}, []
    for action in sorted(path.glob("CLIENT_ACTION_*.json")):
        packet = read(action)["reply"]
        assert not packet["isError"]
        for chunk in packet["content"]:
            if chunk["type"] == "text":
                data = json.loads(chunk["text"])
                for item in data.get("sections", [data]):
                    assert item["evidence"] not in facts
                    facts[item["evidence"]] = item["facts"]
            elif chunk["type"] == "image":
                png = b64decode(chunk["data"], validate=True)
                assert png.startswith(b"\x89PNG\r\n\x1a\n")
                images.append(hashlib.sha256(png).hexdigest())
    assert set(facts) == ATOMS
    return facts, Counter(images)


def connected_vertices(triangles, seed):
    neighbors = defaultdict(list)
    for a, b, c in triangles.tolist():
        neighbors[a].extend((b, c))
        neighbors[b].extend((a, c))
        neighbors[c].extend((a, b))
    seen, queue = {seed}, deque([seed])
    while queue:
        for v in neighbors[queue.popleft()]:
            if v not in seen:
                seen.add(v)
                queue.append(v)
    return seen


class ProjectedScene:
    def __init__(self, data, camera):
        self.coordinates = []
        self.owners = []
        self.rows = []
        matrix = np.asarray(camera["matrix_world"], dtype=float)
        for key in sorted(k for k in data if k.endswith("_triangles")):
            prefix = key.split("_")[0]
            triangles = data[key]
            view = np.linalg.solve(matrix[:3, :3], (data[prefix + "_world"] - matrix[:3, 3]).T).T
            self.coordinates.append(view[triangles])
            self.owners.extend([int(prefix)] * len(triangles))
            self.rows.extend(range(len(triangles)))
        self.v = np.concatenate(self.coordinates)
        self.minimum = self.v[:, :, :2].min(axis=1)
        self.maximum = self.v[:, :, :2].max(axis=1)
        self.w, self.h = camera["resolution"]
        assert self.w == self.h
        self.step = camera["ortho_scale"] / self.w

    def first(self, pixel):
        xy = (np.array([pixel[0] + .5 - self.w / 2, self.h / 2 - pixel[1] - .5]) * self.step)
        subset = np.flatnonzero(np.all((self.minimum <= xy) & (xy <= self.maximum), axis=1))
        hits = []
        for idx in subset:
            triangle = self.v[idx]
            sides = (triangle[1:, :2] - triangle[0, :2]).T
            if abs(np.linalg.det(sides)) < 1e-20:
                continue
            u, v = np.linalg.solve(sides, xy - triangle[0, :2])
            if min(u, v, 1 - u - v) >= -1e-9:
                depth = -np.dot((1 - u - v, u, v), triangle[:, 2])
                if depth >= 0:
                    hits.append((depth, self.owners[idx], self.rows[idx]))
        return min(hits)


def rebuild(folder, facts):
    evidence = next((folder / "evidence").rglob("NATIVE.json"))
    capture = read(evidence)
    sources = {}
    for archive in capture["native_archives"]:
        with np.load(evidence.parent / archive["file"], allow_pickle=False) as file:
            data = {k: file[k] for k in file.files}
        scene = ProjectedScene(data, capture["camera"])
        index = archive["subject_archive_index"]
        prefix = f"{index:02d}_"
        component = None
        anchor = capture["principal_anchor_check"]
        if anchor:
            _, owner, source_row = scene.first(anchor["pixel"])
            assert owner == index and source_row == anchor[archive["role"]]["source_triangle"]
            tri = data[prefix + "triangles"]
            component = connected_vertices(tri, int(tri[source_row, 0]))
            assert len(component) == anchor["component_source_vertex_count"]
        sources[archive["role"]] = scene, data, index, component
    depths, authored, unknown = [], [], Counter()
    for witness in capture["native_witnesses"]:
        hits, visible = {}, {}
        for role, (scene, data, subject, main) in sources.items():
            depth, owner, source_row = scene.first(witness["pixel"])
            prefix = f"{owner:02d}_"
            vertices = data[prefix + "triangles"][source_row]
            visible[role] = owner == subject and (main is None or int(vertices[0]) in main)
            if witness["status"] != "paired_visible_main_surface":
                continue
            reported = witness[role]
            assert visible[role] and source_row == reported["source_triangle"]
            assert vertices.tolist() == reported["source_vertices"]
            loops = data[prefix + "loops"][source_row]
            assert loops.tolist() == reported["source_corner_loops"]
            assert abs(depth - reported["depth_world"]) < 5e-7
            hits[role] = depth, loops, data[prefix + "authored"][loops]
        if all(visible.values()):
            assert set(hits) == {"current", "reference"}
            current, reference = hits["current"], hits["reference"]
            depths.append((current[0] - reference[0]) * capture["world_unit_to_m"])
            if np.array_equal(current[1], reference[1]):
                authored.append(not np.array_equal(current[2], reference[2]))
        else:
            assert witness["status"] == "unknown"
            unknown[witness["reason"]] += 1
    surface, normals = facts["surface"], facts["normals"]
    assert len(depths) == surface["paired_visible_main_surface_pixels"]
    assert sum(unknown.values()) + len(depths) == surface["sampled_registered_pixels"]
    assert dict(unknown) == surface["unknown_counts_by_reason"]
    assert len(authored) == normals["same_native_corner_authored_checks"]
    assert sum(authored) == normals["pixels_with_different_authored_corner_values"]
    expected = surface["median_current_minus_reference_view_depth_m"]
    if depths:
        assert abs(float(np.median(depths)) - expected) < 5e-7
    else:
        assert expected is None
    return {
        "paired": len(depths), "unknown": dict(unknown), "recomputed_depth_median_m": float(np.median(depths)) if depths else None,
        "comparable_native_corners": len(authored), "authored_changes": sum(authored),
        "approved_reference_image_withheld": capture["approved_reference_image_withheld_for_visibility"],
        "public_anchor_rebuilt": capture["principal_anchor_check"] is not None,
    }


def main():
    plan = read(ROOT / "FORMAL_PLAN.json")
    groups = defaultdict(dict)
    for slot in plan["slots"]:
        groups[slot["case"]][slot["arm"]] = slot["id"]
    output = {}
    for case, arms in groups.items():
        record = {}
        for phase in ("engineering_001", "engineering_002"):
            left = ROOT / phase / arms["A"]
            right = ROOT / phase / arms["B"]
            a, images_a = contents(left)
            b, images_b = contents(right)
            assert a == b and images_a == images_b
            record[phase] = {"equal_sections": sorted(b), "identical_png_count": sum(images_b.values()),
                             "public_pairs": b["surface"]["paired_visible_main_surface_pixels"]}
            if phase == "engineering_002":
                record["reconstructed"] = rebuild(right, b)
        output[case] = record
    path = Path(__file__).with_name("GEOMETRY.json")
    path.write_bytes((json.dumps(output, indent=2) + "\n").encode("utf-8"))
    print([(c, v["reconstructed"]["paired"], v["reconstructed"]["authored_changes"]) for c, v in output.items()])


if __name__ == "__main__":
    main()
