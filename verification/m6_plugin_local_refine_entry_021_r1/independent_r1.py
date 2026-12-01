"""Cross-check actual client PNGs against independent same-camera Blender renders."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1").resolve()
sys.path.insert(0, str(HERE.parent / "m6_plugin_local_refine_entry_021"))
import fixture_reopen as independent

independent.HERE, independent.ROOT = HERE, RAW


def require(value, reason):
    if not value:
        raise ValueError(reason)


def load(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as file:
        json.dump(value, file, ensure_ascii=False, allow_nan=False, indent=2)
        file.write("\n")


def pin(path):
    target = Path(path).resolve(strict=True)
    with target.open("rb") as f:
        digest = file_digest(f, "sha256").hexdigest()
    return {"path": str(target), "bytes": target.stat().st_size, "sha256": digest}


def rgb(path, crop=None):
    with Image.open(path) as source:
        image = source.convert("RGB")
        return np.asarray(image.crop(tuple(crop)) if crop is not None else image)


def source_digest(actual):
    with np.load(actual["mesh_input_arrays"]["path"], allow_pickle=False) as proof:
        order = ("points", "base", "native_triangles", "triangle_loops", "native_polygons",
                 "evaluated_corner_normals", "authored_corner_normals", "matrix_world")
        return independent.source_digest(*(proof[key] for key in order))


def capture(arm, file, folder, key):
    native, process = independent.capture(file, folder / arm, key)
    digest = source_digest(native)
    posture = {"object": native["saved_source_object"], "frame": native["registered_frame"],
               "units_m": native["meters_per_scene_unit"]}
    frames = {view: {"png": frame["image"], "world_camera": frame["world_camera"],
                     "scale": frame["scale"], "full_resolution": frame["resolution"],
                     "crop": frame["target_crop"] if view != "portrait" else None}
              for view, frame in native["views"].items()}
    return {"label": arm, "source": native["input"], "geometry_sha256": digest,
            "native": pin(folder / arm / "NATIVE_REOPEN.json"), "process": process,
            "posture": posture, "frames": frames}


def view_results(wire):
    for index, line in enumerate(wire.read_bytes().splitlines(), 1):
        envelope = json.loads(line)
        result = envelope.get("result")
        if not result or result.get("isError") or not result.get("content"):
            continue
        value = json.loads(result["content"][0]["text"])
        if value.get("status") == "preview_view":
            yield index, result, value


def candidate_png_index(output):
    native = {}
    for file in output.resolve(strict=True).rglob("*.png"):
        sha = pin(file)["sha256"]
        native.setdefault(sha, file)
    return native


def compare(wire, sources, frames):
    rows = {row["geometry_sha256"]: row for row in sources}
    require(len(rows) == len(sources), "Independent before/light/subtle states are not distinct")
    matches = []
    seen = set()
    for line, result, view in view_results(wire):
        for item in view["images"]:
            content = result["content"][item["content_index"]]
            data = b64decode(content["data"], validate=True)
            digest = sha256(data).hexdigest()
            source = rows[item["evaluated_geometry_sha256"]]
            require(("before" if item["state"] == "before" else source["label"]) == source["label"],
                    "Image state differs from independently reopened actual geometry")
            require(content["type"] == "image" and content["mimeType"] == "image/png"
                    and digest == item["sha256"] and len(data) == item["bytes"],
                    "Client bytes disagree with their declared image")
            frame = source["frames"][item["view"]]
            camera = item["camera"]
            require(all(camera[k] == frame[k] for k in ("scale", "full_resolution", "crop"))
                    and np.array_equal(camera["world_camera"], frame["world_camera"]),
                    "Camera matrix, crop or resolution drifted from the independently fixed view")
            client = rgb(BytesIO(data))
            full_sha = item["native_full_render"]["sha256"]
            full = frames[full_sha]
            independent_frame = rgb(frame["png"]["path"], camera["crop"])
            native_pixels = rgb(full, camera["crop"])
            require(np.array_equal(client, native_pixels), "Client visual pixels disagree with native render crop")
            delta = np.abs(client.astype(np.int32) - independent_frame.astype(np.int32))
            seen.add((source["label"], item["view"]))
            matches.append({"line": line, "preview_ref": view["preview_ref"], "role": item["role"],
                            "state": source["label"], "blender_geometry": source["geometry_sha256"],
                            "client_png_sha256": digest, "client_png_bytes": len(data),
                            "client_rgb_sha256": sha256(client.tobytes()).hexdigest(),
                            "native_full": pin(full), "independent_full": frame["png"],
                            "same_camera": True, "exact_client_matches_actual_native_crop": True,
                            "independent_rgb_exact": not bool(delta.any()),
                            "independent_rgb_changed_pixels": int(np.count_nonzero(np.any(delta, axis=2))),
                            "independent_rgb_peak_abs": int(delta.max()),
                            "independent_rgb_mean_abs": float(delta.mean())})
    require({(row["label"], view) for row in sources for view in ("front", "target_angle")} <= seen,
            "Independent comparison missed one of the six required current pixels")
    return matches


def run(args):
    folder = args.out.resolve()
    require(folder.is_relative_to(RAW / "fixture") and folder != RAW / "fixture",
            "Independent native inspection output must be under this batch's fixture directory")
    folder.mkdir(parents=True, exist_ok=False)
    states = [("before", args.before, None),
              ("light", args.light, "Human Eye · Local Lift"),
              ("subtle", args.delivery, "Human Eye · Local Lift")]
    sources = [capture(label,path,folder,key) for label,path,key in states]
    require(all(s["posture"] == sources[0]["posture"] for s in sources), "Independent states changed pose or object")
    matches = compare(args.wire, sources, candidate_png_index(args.native_images))
    write(folder / "RESULT.json", {"status": "pass", "actual_client_wire": pin(args.wire),
          "independent_sources": sources, "eligible_roles": len(matches),
          "all_client_pixels_exact_native_crop": all(row["exact_client_matches_actual_native_crop"] for row in matches),
          "all_independent_rgb_exact": all(row["independent_rgb_exact"] for row in matches), "frames": matches})
    print(pin(folder/"RESULT.json"))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for n in ("before", "light", "delivery", "wire", "native-images", "out"):
        p.add_argument("--" + n, type=Path, required=True)
    run(p.parse_args())
