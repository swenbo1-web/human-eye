"""Independently score the ordinary M4 rays and both real M6 outcomes."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from check082 import GALLERY, ROOT, ensure, pin, put, read
from audit080 import draft_images
from audit079 import calls
from project078 import first, project


def m4_picture(leaf, label):
    result = read(leaf / (label + ".json"))
    value = result["value"]
    pick, = [row for row in value["registered_frame_pick"] if row["frame"]["image_ref"].startswith("native-appearance-image:")]
    metadata, = [row for row in value["frames"] if row["image_ref"] == pick["frame"]["image_ref"]]
    reply = leaf / "m4_stdio/RX.jsonl"
    with reply.open("rb") as stream:
        frame = next(row for line in stream if (row := json.loads(line)).get("id") == result["rpc_id"])
    block = frame["result"]["content"][pick["native_content_block_index"]]
    raw = b64decode(block["data"], validate=True)
    sha = sha256(raw).hexdigest()
    native_file = pin(metadata["image_path"])
    camera = value["facts"]["native_appearance"]["camera"]
    with Image.open(BytesIO(raw)) as png:
        png.load()
        ensure(png.format == "PNG" and list(png.size) == camera["size_px"] == [960, 960], pick)
    ensure(block["mimeType"] == "image/png" and len(raw) == native_file["bytes"] and
           sha == native_file["sha256"] == pick["frame"]["image_sha256"], pick)
    return {"file": native_file, "content_index": pick["native_content_block_index"], "camera": camera,
            "wire": pin(reply), "frame": pick["frame"]}


def two_sources(leaf):
    handoff = read(leaf / "POINT_HANDBACK.json")
    source = read(GALLERY)["cases"]["artec"]["sources"]["current"]
    cameras = {"front": m4_picture(leaf, "M4_ACTUAL_FRONT"), "oblique": m4_picture(leaf, "M4_SAME_TARGET_OBLIQUE")}
    with np.load(source["native"]["path"], allow_pickle=False) as mesh:
        world = mesh["world"]
        faces = mesh["triangles"]
        mesh_position = {}
        for role, camera in cameras.items():
            c = camera["camera"]
            camera_world = np.linalg.inv(np.asarray(c["view_matrix"], dtype=float))
            width, height = c["size_px"]
            projection = np.asarray(c["projection_matrix"], dtype=float)
            pose = {"world_camera": camera_world.tolist(), "full_resolution": c["size_px"], "scale": 2. / projection[0,0]}
            points = project(world, pose)
            # The actual oblique camera moves its principal point by half a pixel.
            points[:,0] += width * projection[0,3] / 2
            points[:,1] -= height * projection[1,3] / 2
            mesh_position[role] = points[faces]
        details = {}
        for label, point in handoff.items():
            pose = "oblique" if label == "OBLIQUE" else "front"
            pix = point["m4_native_receipt"]["pixel"]
            screen = [pix["column"]+.5, pix["row"]+.5]
            face, bary = first(mesh_position[pose], screen)
            material = np.asarray(bary) @ world[faces[face]]
            actual = read(leaf / (label + "_M6_CURRENT_NATIVE.json"))["value"]["target"]
            m4_distance = float(np.linalg.norm(material - point["point"]["world_m"]))*1000
            m6_distance = float(np.linalg.norm(material - actual["world"]))*1000
            ensure(face == point["point"]["face"] == actual["triangle"] and
                   faces[face].tolist() == point["point"]["ordered_vertices"] and m4_distance < .008 and m6_distance < .008,
                   {"label": label, "m4_error_mm": m4_distance, "m6_error_mm": m6_distance, "m6": actual})
            details[label] = {"parent_view": pose, "native_face": face, "ordered_control_points": faces[face].tolist(),
                              "actual_raster_pixel_center": screen, "independent_barycentric": bary,
                              "m4_error_mm": m4_distance, "m6_error_mm": m6_distance}
    return {"native_camera_and_png": cameras, "real_native_points": details, "m6_gallery_cameras": pin(GALLERY)}


def audit():
    slots = {}
    base = ROOT / "engineering"
    for file in sorted(base.glob("*/*/RESULT.json")):
        result = read(file)
        ensure(result["closed"]["status"] == "pass" and result["source_unchanged"], file)
        leaf = file.parent
        measured = {**{k: result[k] for k in ("status", "wall_ns", "host_ready_ns", "stdio_ready_ns")},
                    "result": pin(file), "m6_closed": pin(leaf / "stdio/CLOSED.json"), "calls": calls(leaf)}
        if (leaf / "m4_stdio/CLOSED.json").exists():
            measured["m4_closed"] = pin(leaf / "m4_stdio/CLOSED.json")
        slots[leaf.relative_to(base).as_posix()] = measured
    a = base / "a01/A_artec"
    b = base / "b02/B_artec"
    with np.load(a / "ACTUAL_NATIVE_PAIR.npz", allow_pickle=False) as qa, \
            np.load(b / "ACTUAL_NATIVE_PAIR.npz", allow_pickle=False) as qb:
        ensure(np.array_equal(qa["zero_mm"], qb["zero_mm"]) and np.array_equal(qa["faces"], qb["faces"]),
               "Same authored source/topology does not match")
        difference = np.linalg.norm(qa["world_mm"] - qb["world_mm"], axis=1)
        ensure(float(difference.max()) < .008 and np.array_equal(np.any(qa["world_mm"] != qa["zero_mm"], axis=1),
               np.any(qb["world_mm"] != qb["zero_mm"], axis=1)), "Nearly identical original camera picks did not preserve native edit")

    points = two_sources(b)
    r = read(b / "RESULT.json")["engineering"]
    ensure(all(c["m4_status"] == "error" and c["no_write"] for c in r["document_and_mutation_controls"].values()),
           r["document_and_mutation_controls"])
    for leaf in (a, b):
        review = read(leaf / "ACTUAL_PROTECTION_AND_REVIEW.json")["value"]["checks"]
        score = read(leaf / "UNALTERED_524_FACES_SCORE.json")
        ensure(review["status"] == review["contact_and_face_orientation"]["status"] == "pass" and
               score["scored_faces"] == 524 and score["rms_gain_mm"] > 0 and
               score["unlicensed_vertices_moved"] == score["original_normal_vertices_moved"] == 0 and
               score["adjacent_edge_evidence"]["status"] == "passed" and score["actual"]["excess_outward_area_mm2"] == 0 and
               all(n == 0 for h in score["hard_protected_moves"].values() for n in h.values()), score)
        a0 = leaf / "ACTUAL_NATIVE_BEFORE.npz"
        a1 = leaf / "ACTUAL_NATIVE_RESTORED.npz"
        with np.load(a0, allow_pickle=False) as before, np.load(a1, allow_pickle=False) as restored:
            ensure(all(np.array_equal(before[k], restored[k]) for k in ("world_mm", "faces")), (a0, a1))
    put(ROOT / "ENGINEERING.json", {"status": "passed", "slots": slots, "independent_rendered_point_proof": points,
        "A_same_trial_images": draft_images(a), "B_same_trial_images": draft_images(b),
        "A_B_same_moved_vertex_mask": True,"A_B_changed_native_rows": int(np.count_nonzero(difference)),
        "A_B_native_max_world_difference_mm": float(difference.max()),
        "frame_and_scene_freshness": r["document_and_mutation_controls"],
        "same_ordinary_B_M4_M6_single_owner": True,"two_owner_App_qualification_separate": True})


if __name__ == "__main__":
    audit()
