"""Independent verification of actual app pixels, source coordinates and compact replies."""
from __future__ import annotations

from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path


def read(path):
    return json.loads(Path(path).read_bytes())


def require(value, reason):
    if not value:
        raise ValueError(reason)


def decode(frame, *, error=False):
    require(bool(frame.get("isError")) is error, "App-server tool success flag changed")
    content = frame["content"]
    require(content[0]["type"] == "text" and all(item["type"] == "image" for item in content[1:]),
            "Unexpected text/image blocks")
    body = json.loads(content[0]["text"])
    images = [b64decode(item["data"], validate=True) for item in content[1:]]
    return body, images, len(content[0]["text"].encode("utf8"))


def read_rgba(raw):
    import numpy as np
    from PIL import Image

    with Image.open(BytesIO(raw)) as image:
        require(image.mode == "RGBA", "Expected genuine source alpha")
        return np.asarray(image).copy()


def exact_service(root, client_pack):
    call, frame = client_pack["business_index"], client_pack["reply"]
    job = root / "business" / f"{call:03d}"
    service = read(job / "MCP_REPLY_META.json")
    raw = read(job / "MCP_REQUEST.json")
    require(raw["params"]["name"] == service["name"] == client_pack["name"]
            and raw["params"]["arguments"] == client_pack["arguments"], "Actual request binding mismatch")
    returned, images, byte_count = decode(frame, error=bool(service["is_error"]))
    require(returned == service["result"] and [{"bytes": len(raw), "sha256": sha256(raw).hexdigest()} for raw in images] == service["images"],
            "Actual client tool reply differs from matched broker wire")
    return job, returned, images, byte_count


def verify_numeric(root, client_items, past_camera, actual_native_pid):
    import numpy as np

    reference, ref_body, ref_img, _ = exact_service(root, client_items[0])
    inventory, inv_body, current_img, _ = exact_service(root, client_items[1])
    executor, num_body, extra, _ = exact_service(root, client_items[2])
    require(len(ref_img) == len(current_img) == 1 and not extra, "Two native full RGBA images expected")
    require(ref_body["camera"] == inv_body["camera"] and ref_body["camera"]["camera_world"] == past_camera["matrix_world"],
            "Actual registered camera changed")
    require([ref_body["camera"][key] for key in ("width","height")] == past_camera["resolution"],
            "Registered pixel dimensions changed")
    require(num_body["status"] == "completed" and num_body["error"] is None, "Numeric request did not complete")
    stdout = json.loads(num_body["stdout"])
    require(stdout["camera"] == {role: inv_body["camera"] for role in ("reference", "current")},
            "Actual bounded tool camera differs")
    packet = executor / "capture" / "MESH.npz"
    stage = read(executor / "capture" / "BLENDER_RESULT.json")
    with np.load(packet, allow_pickle=False) as nps:
        V, faces, ids = nps["vertices"], nps["faces"], nps["source_ids"]
        require(stdout["geometry"] == {"vertex_count": len(V), "triangle_count": len(faces),
                         "edge_rows": faces[[0, -1]].tolist(), "selected_vertices": V[[0, -1]].tolist(),
                         "source_ids": ids[[0, -1]].tolist()}, "Actual bounded geometry was not the native packet")
    require(stage["owned_blender_pid"] == actual_native_pid and num_body["capture"]["source_sha256"] == stage["source_sha256"],
            "Live native source not matched to numeric packet")
    current_origin = read(inventory / "render" / "BLENDER_RESULT.json")
    ref_origin = read(reference / "inventory" / "BLENDER_RESULT.json")
    require(current_origin["owned_blender_pid"] == ref_origin["owned_blender_pid"] == actual_native_pid,
            "Real capture and render PIDs did not match")
    records = read(executor / "executor" / "COMPLETE_RESULT.json")["image_pixel_reads"]
    expected = []
    for role, [raw] in (("reference", ref_img), ("current", current_img)):
        pixel = read_rgba(raw)
        digest = sha256(raw).hexdigest()
        alpha = pixel[..., 3]
        require(alpha.max() == 255 and alpha.min() == 0 and np.any((alpha>0) & (alpha<255)), "Calibration PNG omitted real graded alpha")
        expected.append(dict(role=role, width=pixel.shape[1], height=pixel.shape[0], sha256_png=digest,
                             rgba_sha256=sha256(pixel.tobytes()).hexdigest(),
                             rgb_sha256=sha256(pixel[..., :3].tobytes()).hexdigest()))
        require(stdout["pixels"][role] == {"rgb_shape": list(pixel[..., :3].shape),
                "rgba_shape": list(pixel.shape), "rgb_agreement": True, "rgba_read_only": True,
                "rgb_read_only": True, "sums": pixel.sum(axis=(0, 1)).tolist()},
                "Numeric PNG read mismatch")
        stored = [row for row in records if row["role"] == role]
        require(len(stored) == 2, "Unexpected pixel decoder read count")
        for staged in stored:
            require(staged["sha256"] == digest and staged["decoded_sha256"] == expected[-1][staged["mode"].lower()+"_sha256"],
                    "Independent whole decoded array bytes differ")
    return {"pixels": expected, "geometry": stdout["geometry"], "camera": inv_body["camera"],
            "native_pid": actual_native_pid, "mesh": stage["mesh"], "source_sha256": stage["source_sha256"],
            "packet": str(packet), "record": str(executor / "executor/COMPLETE_RESULT.json"),
            "full_reference": ref_img[0], "full_current": current_img[0]}


def verify_contour(root, client_items, verified, *, read_only):
    import numpy as np

    locate, initial, early_imgs, n_first = exact_service(root, client_items[3])
    detail, visible, images, n_detail = exact_service(root, client_items[4])
    require(initial["status"] == visible["status"] == "local_deviation"
            and initial["evidence_ref"] == visible["evidence_ref"]
            and initial["source"] == visible["source"]
            and initial["source"]["source_sha256"] == verified["source_sha256"] and not early_imgs and len(images) == 2,
            "Initial compact localization and same-reference follow-up disagree")
    allowed_contact = {"full", "scaled", "unknown", "not_needed"}
    require(initial["contact"].get("decision") in allowed_contact and initial["contact"] == visible["contact"]
            and (not read_only or "proposal" not in initial),
            "Required compact contact decision or unknown was missing")
    require(initial["focus"]["native_witness_count"] == len(visible["focus"]["witnesses"]) > 0,
            "Initial referenced witness count differs from delivered local source evidence")
    require(initial["focus"]["side"] == visible["focus"]["side"] and initial["focus"]["direction"] == visible["focus"]["direction"],
            "Candidate changed source side or direction")
    require("witnesses" not in initial["focus"] and n_first < n_detail, "First tool payload expanded local detail")
    observed = read(locate / "contour" / "BLENDER_RESULT.json")
    require(observed["owned_blender_pid"] == verified["native_pid"] and observed["focus"] == visible["focus"],
            "Visible source witnesses were not generated in the owned Blender")
    x0, y0, x1, y1 = visible["crop"]["registered_pixel_window"]
    require(visible["crop"]["order"] == ["reference","current"], "Crop order changed")
    for raw, role in zip(images, ("full_reference","full_current"), strict=True):
        source = read_rgba(verified[role])
        want = source[y0:y1, x0:x1]
        require(np.array_equal(read_rgba(raw), want), "Local RGBA pixels differ from uncropped source of same camera")
    camera = verified["camera"]
    inverse = np.linalg.inv(np.asarray(camera["camera_world"], dtype=float))
    fields = visible["focus"]["witnesses"]
    max_pixel_error = 0.
    max_world_error = 0.
    with np.load(verified["packet"], allow_pickle=False) as nps:
        for w in fields:
            face = w["source_triangle"]
            pair = nps["faces"][face]
            require(np.array_equal(pair, w["vertex_ids"]) and int(nps["native_polygon_ids"][face]) == w["source_polygon"],
                    "Localized witness source-triangle and native polygon mapping differ")
            # The witness point should lie at the given source barycentrics and registered pixel centre.
            # Camera alignment of 011 and 012 uses a centered orthographic projection.
            world = np.asarray(w["xyz_world"], dtype=float)
            coeff = np.asarray(w["barycentric"])
            require(abs(coeff.sum()-1) < 2e-5 and np.min(coeff) > -1e-3, "Invalid source barycentrics")
            reconstructed = coeff @ nps["vertices"][pair]
            max_world_error = max(max_world_error, float(np.linalg.norm(world-reconstructed)))
            camera_point = inverse @ np.r_[world,1.]
            uv = [camera["width"]/2 + camera_point[0] / camera["pixel_world_x"],
                  camera["height"]/2 - camera_point[1] / camera["pixel_world_y"]]
            max_pixel_error = max(max_pixel_error, math.dist(uv, w["pixel"]))
            require(x0 <= w["pixel"][0] < x1 and y0 <= w["pixel"][1] < y1, "Source witness falls outside referenced image crop")
    require(max_world_error < 2e-5 and max_pixel_error < .06, "Source witnesses disagreed with true native coordinates or pixels")
    return {"initial_text_bytes": n_first, "detail_text_bytes": n_detail,
            "localized_native_witnesses": len(fields), "crop": [x0,y0,x1,y1], "reference": initial["evidence_ref"],
            "point_to_camera_max_px": max_pixel_error, "point_to_source_max_world": max_world_error,
            "crop_png_bytes": [len(raw) for raw in images], "compact_contact": initial["contact"],
            "local_ref_delivered": str(detail / "MCP_REPLY_META.json")}


def verify_edit(root, items, verified):
    import numpy as np

    _, applied, images, _ = exact_service(root, items[-2])
    _, delivered, delivery_images, _ = exact_service(root, items[-1])
    expected = read(root / "COMMITTED.json")
    result = read(root / "DELIVERY.json")
    saved = Path(result["saved"]["path"])
    require(not images and len(delivery_images) == 2 and delivered["independently_reopened"] is True
            and delivered["edited"] is True and expected["readback"]["exact_digest"] == result["readback"]["exact_digest"],
            "Actual readback and successful commit disagree")
    readback_path = Path(result["readback"]["geometry"]["path"])
    with np.load(readback_path, allow_pickle=False) as nps, np.load(verified["packet"], allow_pickle=False) as base:
        rows = nps["local"].astype(np.float32).view(np.int32)
        old = base["positions_local"].astype(np.float32).view(np.int32)
        changed = np.flatnonzero(np.any(rows!=old, axis=1)).tolist()
        require(changed == [0] and np.array_equal(nps["triangles"], base["faces"]),
                "Owned edit changed unexpected native vertices or source topology")
    require(delivered["saved_sha256"] == sha256(saved.read_bytes()).hexdigest(),
            "Delivered Blend does not match native saved file")
    return {"changed_vertices": changed, "saved": result["saved"], "readback": result["readback"]["geometry"],
            "readback_shape": list(rows.shape), "applied": applied}
