"""Reproduce the post-hoc image-box check for the two Artec first answers in M6 078."""
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
CALIBRATION = HERE.parent / "m6_bound_reference_to_preview_078_preflight" / "score_artec_pin.py"


def image_rgb(view, checked):
    entry = view["file"]
    with Image.open(checked(Path(entry["path"]), entry["sha256"])) as image:
        return np.array(image.convert("RGB"), dtype=np.int16)


def main():
    receipt = json.loads((HERE / "RESULT.json").read_bytes())
    calibration = runpy.run_path(str(CALIBRATION))
    checked = calibration["checked"]
    archive = calibration["RUN"]
    inventory = json.loads(checked(archive / "RAW_INVENTORY.json", calibration["INVENTORY_SHA"]).read_bytes())
    gallery_sha = next(row["sha256"] for row in inventory["files"] if row["relative"] == "gallery/GALLERY.json")
    sources = json.loads(checked(archive / "gallery/GALLERY.json", gallery_sha).read_bytes())["cases"]["artec"]["sources"]
    for slot in ("artec_A", "artec_B"):
        answer = Path(receipt["raw_root"]) / "consumer" / "app_formal_001" / slot / "turn_1" / "FINAL.txt"
        checked(answer, receipt["first_answer_sha256"][slot])

    worlds = {}
    topology = None
    for name, source in sources.items():
        entry = source["native"]
        with np.load(checked(Path(entry["path"]), entry["sha256"]), allow_pickle=False) as mesh:
            worlds[name] = mesh["world"]
            if topology is not None and not np.array_equal(topology, mesh["triangles"]):
                raise ValueError("The archived surfaces have different topology")
            topology = mesh["triangles"]
    changed = np.any(worlds["current"] != worlds["historical"], axis=1)
    affected = topology[changed[topology].any(axis=1)]
    expected = receipt["posthoc_boxes"]
    assert int(changed.sum()) == expected["changed_vertices"]
    assert len(affected) == expected["all_triangles_incident_to_any_change"]

    for name, case in expected["cases"].items():
        role = case["view"]
        x0, y0, x1, y1 = case["box_inclusive_px"]
        low, upper = np.array([x0, y0]), np.array([x1 + 1, y1 + 1])
        current = image_rgb(sources["current"]["views"][role], checked)
        history = image_rgb(sources["historical"]["views"][role], checked)
        different = np.abs(current - history).max(axis=2) >= 4
        box = different[y0:y1 + 1, x0:x1 + 1]
        assert int(box.sum()) == case["paired_image_differences_ge_4dn_in_box"]
        assert int(different.sum()) == case["paired_image_differences_ge_4dn_whole_image"]

        for stage, world in worlds.items():
            uv, _ = calibration["project"](world, sources[stage]["views"][role])
            projected = uv[affected]
            inside = ((uv >= low) & (uv < upper)).all(axis=1)
            tri_min, tri_max = projected.min(axis=1), projected.max(axis=1)
            enclosed = ((tri_min >= low) & (tri_max < upper)).all(axis=1)
            overlap = ((tri_min < upper) & (tri_max >= low)).all(axis=1)
            counts = case[stage + "_projected_controlled_change"]
            assert int((changed & inside).sum()) == counts["changed_vertices_in_box"]
            assert int(enclosed.sum()) == counts["changed_triangles_wholly_inside"]
            assert int(overlap.sum()) == counts["changed_triangles_whose_bboxes_intersect"]

        view = sources[case["source"]]["views"][role]
        pin = calibration["assess"](archive, case["source"], role, view["file"]["sha256"], case["original_image_pixel"])
        assert pin["first_faces"] == case["first_triangle"]
        assert pin["status"] == case["pin_two_view_status"]
        print(name, pin["first_faces"], "affected faces in box", case["current_projected_controlled_change"]["changed_triangles_wholly_inside"])


if __name__ == "__main__":
    main()
