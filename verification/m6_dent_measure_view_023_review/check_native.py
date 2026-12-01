"""Independent measurements from saved Blender arrays and the original 023 image pairs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def mesh(directory):
    meta = read(directory / "NATIVE.json")
    with np.load(directory / "NATIVE.npz", allow_pickle=False) as arrays:
        matrix = arrays["matrix"]
        world = arrays["local"].astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
        np.testing.assert_allclose(world, arrays["world"], rtol=0, atol=1e-12)
        return meta, world, arrays["triangles"]


def registered_component(faces, region, seeds, protected):
    edges = defaultdict(set)
    for a, b, c in faces[np.any(region[faces], axis=1)]:
        for i, j in ((a, b), (a, c), (b, c)):
            if region[i] and region[j]:
                edges[i].add(j)
                edges[j].add(i)
    pending = deque(i for i in seeds if region[i] and i not in protected)
    touched = set(pending)
    while pending:
        point = pending.popleft()
        for other in edges[point] - touched:
            touched.add(other)
            if other not in protected:
                pending.append(other)
    return touched


def measure(raw):
    outcomes = {}
    for folder in sorted((raw / "runtime/measure_003").iterdir()):
        if not folder.is_dir():
            continue
        case = read(folder / "RESULT.json")
        got = read(folder / "MEASURE.json")
        before, after = [read(folder / (tag + "_MEASURE.json")) for tag in ("BEFORE", "AFTER")]
        assert before["response"] == after["response"] and before["error"] is None
        assert case["cleanup"]["status"] == "pass" and got["writes"] == 0
        family, state, _ = folder.name.split("_", 2)
        family_dir = raw / "measurement_assets_002" / family
        state_dir = family_dir / state
        rm, ref, rfaces = mesh(family_dir / "read_reference")
        cm, cur, faces = mesh(state_dir / "reopen")
        assert case["pid"] != cm["pid"] and case["source"]["sha256"] == cm["source_sha256"]
        assert np.array_equal(rfaces, faces) and rm["units_m"] == cm["units_m"]
        if got["status"] != "measured":
            assert got["status"] == "target_depth_unknown" and got["target_depth_mm"] is None
            assert got["coverage_known"] == 0 and got["reason"] == "no_authorized_corresponding_reference"
            outcomes[folder.name] = {"status": got["status"]}
            continue
        reg = read(state_dir / "REGISTRATION.json")
        seeds = faces[got["main_surface_source_triangle"]]
        assert np.array_equal(seeds, got["source_vertices"])
        d = np.array(reg["view_direction_outward"], dtype=float)
        d /= np.linalg.norm(d)
        np.testing.assert_allclose(d, got["reference"]["direction_world"], rtol=0, atol=1e-12)
        mm = rm["units_m"] * 1000
        delta = (ref - cur) * mm
        signed = delta @ d
        lateral = np.linalg.norm(delta - signed[:, None] * d, axis=1)
        weights = np.asarray(got["barycentric"])
        depth = float(weights @ signed[seeds])
        assert abs(depth - got["target_depth_mm"]) < 1e-8
        anchor = weights @ ref[seeds]
        radius_mm = np.linalg.norm(ref - anchor, axis=1) * mm
        region = radius_mm <= got["reference"]["read_radius_mm"]
        ids = np.flatnonzero(region)
        protected = set().union(*map(set, reg["hard_regions"].values()))
        connected = registered_component(faces, region, seeds, protected)
        writable = set(reg["transition_vertices"]) - protected
        rows = got["points"]
        assert [p["vertex"] for p in rows] == ids.tolist()
        counts = Counter()
        writable_signed = []
        max_error = 0.0
        for p in rows:
            i = p["vertex"]
            may_write = i in writable and radius_mm[i] <= 1000 * reg["max_radius_m"]
            assert (p["zone"] == "permitted_write_region") == may_write
            is_known = i in connected and lateral[i] <= got["lateral_limit_mm"]
            if not is_known:
                assert p["classification"] == "unmatched" and p["signed_target_mm"] is None and p["lateral_mm"] is None
            else:
                tol = got["classification_threshold_mm"]
                want = "remaining_dent" if signed[i] > tol else "overshoot" if signed[i] < -tol else "within_tolerance"
                assert p["classification"] == want
                max_error = max(max_error, abs(signed[i] - p["signed_target_mm"]), abs(lateral[i] - p["lateral_mm"]))
                if may_write:
                    writable_signed.append(signed[i])
            counts[p["classification"]] += 1
        assert max_error < 1e-8
        assert counts["unmatched"] == got["coverage_unknown"] and len(rows) - counts["unmatched"] == got["coverage_known"]
        outcomes[folder.name] = dict(status="measured", depth_mm=depth, rows=len(rows), known=got["coverage_known"],
                                     unknown=counts["unmatched"], classifications=dict(counts),
                                     maximum_signed_or_lateral_error_mm=float(max_error),
                                     known_writable=len(writable_signed),
                                     writable_rms_mm=float(np.sqrt(np.mean(np.square(writable_signed))))
                                     if writable_signed else None)
    return outcomes


def project(points, camera):
    matrix = np.array(camera["world_camera"])
    xyz = (points - matrix[:3, 3]) @ matrix[:3, :3]
    extent = np.array(camera["full_resolution"])
    assert extent[0] == extent[1]
    xy = (.5 + xyz[:, :2] * [1, -1] / camera["scale"]) * extent
    if camera["crop"]:
        xy -= np.array(camera["crop"][:2])
    return xy


def compare_images(raw):
    plan = read(raw / "intake/FROZEN_VISUAL_PLAN.json")
    release = read(raw / "intake/VISUAL_RELEASE_002.json")
    cases = {}
    for case in release["cases"]:
        name = case["case"]
        sections = {}
        for view in ("front", "target_angle", "portrait"):
            pair = [case["pixels"][view + "_" + suffix] for suffix in ("before", "preview")]
            arrays = []
            for pin in pair:
                with Image.open(pin["file"]["path"]) as im:
                    assert im.size == (pin["width"], pin["height"])
                    arrays.append(np.asarray(im.convert("RGB"), dtype=np.int16))
            diff = np.max(np.abs(arrays[1] - arrays[0]), axis=-1)
            h, w = diff.shape
            truth = case["metrics"][view]
            assert np.count_nonzero(diff) == truth["exactly_different_rgb"]
            assert np.count_nonzero(diff >= 10) == truth["at_least_ten"] and diff.max() == truth["peak"]
            # A fixed grid finds a suggested place to inspect. No anatomy labels or scored locations enter the search.
            grid = [(int(tile.astype(np.int64).sum()), i, j)
                    for i, row in enumerate(np.array_split(diff, 8, axis=0))
                    for j, tile in enumerate(np.array_split(row, 8, axis=1))]
            _, row, column = max(grid)
            suggest = None if not diff.any() else [int((column + .5) * w / 8), int((row + .5) * h / 8)]
            sections[view] = dict(width=w, height=h, changed=int(np.count_nonzero(diff)),
                                  peak=int(diff.max()), changed_by_ten=int(np.count_nonzero(diff >= 10)),
                                  changed_by_ten_percent=100 * float(np.count_nonzero(diff >= 10)) / diff.size,
                                  strongest_grid_cell_center=suggest)
        if name != "wind":
            first = next(x for x in plan["rows"] if x["case"] == name)
            _, before, faces = mesh(Path(first["before"]["path"]).parent / "reopen")
            _, after, after_faces = mesh(Path(first["asset"]["path"]).parent / "reopen")
            assert np.array_equal(faces, after_faces)
            moved = np.any(before != after, axis=1)
            changed_faces = faces[np.any(moved[faces], axis=1)]
            if len(changed_faces):
                vertices = np.unique(changed_faces)
                coords = np.vstack((before[vertices], after[vertices]))
                for view in sections:
                    camera = case["pixels"][view + "_before"]["camera"]
                    xy = project(coords, camera)
                    lo, hi = xy.min(axis=0), xy.max(axis=0)
                    sections[view]["moved_faces_projected_bounds"] = [*lo.tolist(), *hi.tolist()]
                    center = sections[view]["strongest_grid_cell_center"]
                    sections[view]["grid_center_in_projected_bounds"] = bool(np.all(lo <= center) and np.all(center <= hi))
            cases[name] = dict(moved=int(moved.sum()), incident_faces=len(changed_faces), views=sections)
        else:
            cases[name] = dict(views=sections)
    return cases


def render_example(raw, images, destination):
    release = read(raw / "intake/VISUAL_RELEASE_002.json")
    case = next(c for c in release["cases"] if c["case"] == "far")
    originals = []
    for role in ("portrait_before", "portrait_preview"):
        with Image.open(case["pixels"][role]["file"]["path"]) as im:
            originals.append(im.convert("RGB"))
    w, h = originals[0].size
    cx, cy = images["far"]["views"]["portrait"]["strongest_grid_cell_center"]
    side = 3 * w // 8
    left, top = min(max(cx - side // 2, 0), w - side), min(max(cy - side // 2, 0), h - side)
    box = (left, top, left + side, top + side)
    margin, title = 12, 46
    board = Image.new("RGB", (3 * side + 4 * margin, side + title + margin), "white")
    draw = ImageDraw.Draw(board)
    font = ImageFont.truetype("msyh.ttc", 22)
    board.paste(originals[0].resize((side, side), Image.Resampling.LANCZOS), (margin, title))
    x1, y1, x2, y2 = box
    draw.rectangle((margin + x1 * side / w, title + y1 * side / h,
                    margin + x2 * side / w - 1, title + y2 * side / h - 1), outline="#ffd65c", width=3)
    labels = ["全脸与复查位置", "修前 · 原始像素", "试稿 · 原始像素"]
    for i, label in enumerate(labels):
        x = margin + i * (side + margin)
        draw.text((x, 8), label, fill="#202020", font=font)
        if i:
            board.paste(originals[i - 1].crop(box), (x, title))
    destination.parent.mkdir(parents=True, exist_ok=True)
    board.save(destination)
    with Image.open(destination) as final:
        for i, image in enumerate(originals, start=1):
            x = margin + i * (side + margin)
            assert final.crop((x, title, x + side, title + side)).tobytes() == image.crop(box).tobytes()
    return {"path": str(destination), "native_crop_xyxy": list(box), "two_native_panels_pixel_equal": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--figure", type=Path)
    args = parser.parse_args()
    data = dict(measurements=measure(args.root), images=compare_images(args.root))
    if args.figure:
        data["far_control_figure"] = render_example(args.root, data["images"], args.figure)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
