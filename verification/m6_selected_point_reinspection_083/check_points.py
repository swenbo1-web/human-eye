"""Replay previous self-selected Artec points on the sealed 082 cameras. Engineering only."""
from hashlib import file_digest
from io import BytesIO
import base64
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_m4_artec_surface_handoff"))
from check_receiver import first_hit, project

RUNS = Path("D:/HumanEye/runs")
PREVIOUS = RUNS / "M6-PLUGIN-M4-GUIDED-REFINE-082"
GALLERY = RUNS / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery/GALLERY.json"
GALLERY_SHA = "4723f399d8e144b2b636a3a10c3589939fddc288c7b5d240f5b152d8af69df4b"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verified(entry):
    path = Path(entry["path"])
    assert path.stat().st_size == entry["bytes"] and digest(path) == entry["sha256"], path
    return path


def frame_evidence(entry):
    wire = verified(entry["wire"])
    photo = verified(entry["file"]).read_bytes()
    with Image.open(BytesIO(photo)) as im:
        assert list(im.size) == entry["camera"]["size_px"]
        im.load()
    # Match the camera, native frame and image block from one actual JSON-RPC response.
    with wire.open("rb") as stream:
        for line in stream:
            event = json.loads(line)
            content = event.get("result", {}).get("content", [])
            metadata = [part["text"] for part in content if part["type"] == "text"]
            if not any(entry["frame"]["image_ref"] in raw for raw in metadata):
                continue
            for raw in metadata:
                try:
                    body = json.loads(raw)
                except (TypeError, ValueError):
                    continue
                camera = body.get("facts", {}).get("native_appearance", {}).get("camera")
                if camera == entry["camera"] and base64.b64decode(content[entry["content_index"]]["data"]) == photo:
                    return {"rpc_id": event["id"], "png": entry["file"]["sha256"], "wire": entry["wire"]["sha256"],
                            "camera": camera}
    raise ValueError(f"Camera and native PNG did not match one stock response in {wire}")


def measured_hit(scene, view, xy, world, original_view):
    hit = first_hit(scene, view, xy)
    back, _ = project(hit["world_m"], original_view)
    return {"triangle": hit["triangle"], "ordered_vertices": scene["triangles"][hit["triangle"]].tolist(),
            "barycentric": hit["barycentric"], "m6_xy": back.tolist(),
            "distance_from_original_mm": float(np.linalg.norm(np.asarray(hit["world_m"])-world)*1000)}


def sample(scene, camera, m6_view, world, approximate_index):
    projection = np.asarray(camera["projection_matrix"])
    size = np.asarray(camera["size_px"])
    view_matrix = np.asarray(camera["view_matrix"])
    clip = projection @ view_matrix @ np.r_[world, 1.]
    pixel = (clip[:2]/clip[3]*[.5, -.5] + .5)*size
    output = {"continuous_xy": pixel.tolist()}
    if np.any(pixel < 0) or np.any(pixel >= size) or not -1 <= clip[2]/clip[3] <= 1:
        return {**output, "status": "outside_recorded_frame"}
    assert camera["projection"] == "orthographic" and size[0] == size[1]
    assert abs(projection[0, 0]-projection[1, 1]) < 1e-6
    view = {"world_camera": np.linalg.inv(view_matrix), "full_resolution": size, "scale": 2/projection[0, 0]}
    principal_offset = projection[:2, 3]*size*[.5, -.5]
    index = np.floor(pixel).astype(int)
    for name, xy in (("continuous_ray", pixel), ("stock_pixel_center", index+.5)):
        output[name] = measured_hit(scene, view, xy-principal_offset, world, m6_view)
    output.update(status="in_recorded_frame", stock_column_row=index.tolist())
    if approximate_index is not None:
        output["ideal_ratio_column_row"] = approximate_index.tolist()
        output["ideal_ratio_pixel_center"] = measured_hit(scene, view, approximate_index+.5-principal_offset, world, m6_view)
    return output


def main():
    assert digest(GALLERY) == GALLERY_SHA
    current = read(GALLERY)["cases"]["artec"]["sources"]["current"]
    m6_view = current["views"]["front"]
    verified(m6_view["file"])
    facts = read(PREVIOUS / "ENGINEERING.json")["independent_rendered_point_proof"]
    frames = {role: frame_evidence(entry) for role, entry in facts["native_camera_and_png"].items()}
    review = read(HERE.parent / "m6_m4_guided_refine_082_review/RESULT.json")
    points = {}
    with np.load(verified(current["native"]), allow_pickle=False) as scene:
        assert scene["triangles"].shape == (300_000, 3)
        for arm in ("artec_A", "artec_B"):
            nominations = review["formal"][arm]["first_nominations"]
            for label, selection in nominations.items():
                xy = np.asarray(selection["pixel"], dtype=float)
                hit = first_hit(scene, m6_view, xy)
                assert hit["triangle"] == selection["triangle"]
                item = {"original_xy": xy.tolist(), "original_triangle": hit["triangle"], "original_world_m": hit["world_m"]}
                for role, metadata in frames.items():
                    ratio = np.asarray(metadata["camera"]["size_px"]) / m6_view["full_resolution"]
                    ideal = np.floor(xy*ratio).astype(int) if role == "front" else None
                    item[role] = sample(scene, metadata["camera"], m6_view, np.array(hit["world_m"]), ideal)
                points[f"{arm}/{label}"] = item
    return {"purpose": "Offline calibration of the 082 self-selected points. No 083 render, edit or model run.",
            "native_sha256": current["native"]["sha256"], "m6_front_png_sha256": m6_view["file"]["sha256"],
            "m4_recorded_frames": {k: {key: v[key] for key in ("rpc_id", "png", "wire")} for k,v in frames.items()},
            "points": points}


if __name__ == "__main__":
    output = main()
    path = HERE / "POINT_CALIBRATION.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
