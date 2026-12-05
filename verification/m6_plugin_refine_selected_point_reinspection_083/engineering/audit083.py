"""Replay exact caller and raster rays, decode true child photos, and compare the paired drafts."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json

import numpy as np
from PIL import Image

from check083 import GALLERY, ROOT, ensure, pin, put, read
from audit080 import draft_images
from audit079 import calls
from project078 import first, project


CASES = ("artec_A/explicit_first", "artec_B/first_box_midpoint", "artec_B/explicit_second")
B_NAMES = ("A_EXPLICIT_FIRST", "B_ORIGINAL_FIRST_BOX", "B_EXPLICIT_SECOND_UNIQUE_CURRENT_FRONT")


def picture(leaf, label, folder, source_index, expected_sha):
    receipt = read(leaf / (label + ".json"))
    path = leaf / folder / "RX.jsonl"
    with path.open("rb") as stream:
        reply = next(row for line in stream if (row := json.loads(line)).get("id") == receipt["rpc_id"])
    image = reply["result"]["content"][source_index]
    ensure(image["type"] == "image" and image["mimeType"] == "image/png", image)
    png = b64decode(image["data"], validate=True)
    checksum = sha256(png).hexdigest()
    ensure(checksum == expected_sha, "The actual wire PNG differs from the native frame")
    with Image.open(BytesIO(png)) as decoded:
        decoded.load()
        ensure(decoded.format == "PNG" and decoded.size == (960, 960), "Independent 960² image decode failed")
    return {"sha256": checksum, "bytes": len(png), "wire": pin(path), "rpc_id": receipt["rpc_id"], "block_index": source_index}


def frame_pixels(world, faces, camera):
    p = np.asarray(camera["projection_matrix"], dtype=float)
    v = np.asarray(camera["view_matrix"], dtype=float)
    width, height = camera["size_px"]
    affine = np.ones((len(world), 4), dtype=float)
    affine[:, :3] = world
    clip = (affine @ v.T) @ p.T
    w = clip[:, 3]
    pixels = np.column_stack(((.5 + clip[:, 0]/w/2)*width, (.5 - clip[:, 1]/w/2)*height,
                              -(affine @ v.T)[:, 2]))
    return pixels[faces]


def ray(world, faces, screen, xy):
    face, bary = first(screen, xy)
    material = np.asarray(bary) @ world[faces[face]]
    return {"triangle": face, "ordered_vertices": faces[face].tolist(), "barycentric": bary, "world_m": material.tolist()}


def close_match(oracle, claimed, face_name="triangle", world_name="world_m"):
    error = float(np.linalg.norm(np.asarray(oracle["world_m"]) - claimed[world_name])*1000)
    ensure(oracle["triangle"] == claimed[face_name] and error < .008, {"oracle": oracle, "actual": claimed, "error_mm": error})
    return error


def reconstruct_a(early, recovery, world, faces, originals):
    results = {}
    for index, case_id in enumerate(CASES, start=1):
        leaf = early if index < 3 else recovery
        tag = str(index) + "_STOCK"
        parent = read(leaf / "M4_STOCK_PARENT_FRAME.json")["value"]
        child = read(leaf / (tag + "_M4_CHILD_OBLIQUE.json"))["value"]
        owner = read(leaf / (tag + "_M4_PARENT_RASTER_PICK.json"))["value"]
        repick = read(leaf / (tag + "_M4_CHILD_PICK.json"))["value"]
        m6 = read(leaf / (tag + "_M6_RECOGNIZES_EXACT_ORIGINAL_POINT.json"))["value"]["target"]
        cards = [row for row in child["registered_frame_pick"] if row["frame"]["image_ref"].startswith("native-appearance-image:")]
        card, = cards
        eye = picture(leaf, tag + "_M4_CHILD_OBLIQUE", "m4_stdio", card["native_content_block_index"], card["frame"]["image_sha256"])
        samples = {}
        for role, readback, frame in (("parent", owner, parent), ("child", repick, child)):
            camera = frame["facts"]["native_appearance"]["camera"]
            pixel = readback["pixel"]
            screen = frame_pixels(world, faces, camera)
            measured = ray(world, faces, screen, [pixel["column"]+.5, pixel["row"]+.5])
            error = close_match(measured, readback["hit"], "source_triangle_index", "point_world_m")
            samples[role] = {**measured, "world_error_from_actual_mm": error, "actual_pixel_index": pixel}
        original = originals[case_id]
        close_match(original, m6, "triangle", "world")
        dist_mm = float(np.linalg.norm(np.asarray(original["world_m"]) - samples["parent"]["world_m"])*1000)
        results[case_id] = {"m4_stock": samples, "exact_current_native": original, "native_child_png": eye,
                           "parent_center_vs_exact_original_mm": dist_mm}
    return results


def reconstruct_b(early, recovered, world, faces, originals):
    results = {}
    for case_id, name in zip(CASES, B_NAMES, strict=True):
        leaf = recovered if name == B_NAMES[-1] else early
        observed = read(leaf / (name + ".json"))["value"]
        start = originals[case_id]
        close_match(start, observed["original"])
        front, child = (observed[key] for key in ("observer_front", "oblique"))
        center = front["raster_pixel"]
        indexed = ray(world, faces, frame_pixels(world, faces, front["camera"]), [center["column"]+.5, center["row"]+.5])
        close_match(indexed, front["raster_observation"], "source_triangle_index", "point_world_m")
        child_xy = child["original_continuous_xy"]
        returned = ray(world, faces, frame_pixels(world, faces, child["camera"]), child_xy)
        proved = child["original_continuous_ray"]
        if observed["status"] == "point_reinspected":
            close_match(returned, proved)
            same_mm = float(np.linalg.norm(np.asarray(returned["world_m"]) - start["world_m"])*1000)
            ensure(returned["triangle"] == start["triangle"] and same_mm < .008, returned)
        else:
            ensure("current_address" not in observed, observed)
            same_mm = None
        png = picture(leaf, name, "stdio", child["image_content_index"], child["frame"]["image_sha256"])
        results[case_id] = {"status": observed["status"], "original_front": start, "raster_front": indexed,
            "new_continuous_child": returned, "exact_original_oblique_distance_mm": same_mm, "native_child_png": png,
            "wrong_face_from_integer_is_distinct": indexed["triangle"] != start["triangle"]}
    return results


def audit(a_gen="a02", b_gen="b03"):
    raw = ROOT / "engineering"
    early, recovered, b, wind = raw / "a01/A_artec", raw / a_gen / "A_artec", raw / b_gen / "B_artec", raw / "a01/A_wind"
    slots = {}
    for file in sorted(raw.glob("*/*/RESULT.json")):
        data = read(file)
        ensure(data["closed"]["status"] == "pass" and data["source_unchanged"] and
               ("m4_closed" not in data or data["m4_closed"]["status"] == "pass"), data)
        slots[file.parent.relative_to(raw).as_posix()] = {"status": data["status"], "wall_ns": data["wall_ns"],
            "file": pin(file), "m6_closed": pin(file.parent / "stdio/CLOSED.json"), "calls": calls(file.parent)}
    ensure(all(read(slot / "RESULT.json")["status"] == "passed" for slot in (recovered, b, wind)), slots)
    src = read(GALLERY)["cases"]["artec"]["sources"]["current"]
    known = read(ROOT / "engineering_inputs/POINT_CALIBRATION.json")["points"]
    with np.load(src["native"]["path"], allow_pickle=False) as source:
        world, faces = source["world"], source["triangles"]
        front = project(world, src["views"]["front"])[faces]
        originals = {key: ray(world, faces, front, value["original_xy"]) for key, value in known.items()}
        original = reconstruct_a(early, recovered, world, faces, originals)
        new = reconstruct_b(raw / "b01/B_artec", b, world, faces, originals)
    with np.load(recovered / "ACTUAL_NATIVE_PAIR.npz", allow_pickle=False) as a, \
            np.load(b / "ACTUAL_NATIVE_PAIR.npz", allow_pickle=False) as final:
        for col in ("zero_mm", "world_mm", "faces"):
            ensure(np.array_equal(a[col], final[col]), "Same continuous original and native brush differ")
    for slot in (recovered, b):
        score = read(slot / "UNALTERED_524_FACES_SCORE.json")
        ensure(score["scored_faces"] == 524 and score["unlicensed_vertices_moved"] == score["original_normal_vertices_moved"] == 0 and
               score["adjacent_edge_evidence"]["status"] == "passed" and score["actual"]["excess_outward_area_mm2"] == 0 and
               all(n == 0 for group in score["hard_protected_moves"].values() for n in group.values()), score)
    b_product = read(read(b / "RESULT.json")["product"]["path"])["product"]["commit"]
    ensure(b_product == "67ccca2b309849ca20b94eba6f98d95e3191fc06", "The final candidate route was not exercised")
    ensure(read(b / "PREPARATION_PUBLICATION_COMPARISON.json")["preparation_generated_no_file"] and
           read(b / "STALE_GEOMETRY_NO_OBSERVER_BUSINESS.json")["physical_edit_refused"] and
           read(b / "REINSPECTION_DID_NOT_ISSUE_UNSENT_M6_FRONT_ORIGINAL.json")["is_error"] and
           read(b / "ORIGINAL_TICKET_REFUSED_AFTER_ACTUAL_PREVIEW.json")["is_error"], "Actual stale or image issuance controls missing")
    put(ROOT / "ENGINEERING.json", {"status": "passed", "slots": slots, "A_ordinary": original, "B_ordinary": new, "b_product": b_product,
        "same_original_approved_trial_native_bit_exact": True, "A_same_draft_png": draft_images(recovered),
        "B_same_draft_png": draft_images(b)})


if __name__ == "__main__":
    from sys import argv

    audit(*argv[1:])
