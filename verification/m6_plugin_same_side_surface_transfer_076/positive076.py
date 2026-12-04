"""Freeze the registered dense, same-pose Artec restoration case."""
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfile

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076")
SOURCE = Path("D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input")


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as file:
        digest = file_digest(file, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def put(path, data):
    with Path(path).open("x", encoding="utf8", newline="\n") as file:
        json.dump(data, file, indent=2, ensure_ascii=False, allow_nan=False)
        file.write("\n")
    return pin(path)


def checked(data):
    path = Path(data["path"])
    if pin(path) != data:
        raise ValueError("Reference source changed before the actual preview")
    return path


def freeze():
    old = SOURCE / "release_001" / "artec" / "healthy"
    affected = SOURCE / "build_003" / "artec" / "narrow"
    history, current = (read(p/"PACKET.json") for p in (old, affected))
    chart = read(affected/"REGISTRATION.json")
    assert chart == read(old/"REGISTRATION.json")
    output = ROOT / "artec_input"
    output.mkdir(exist_ok=False)
    historical_blend = output / "HISTORICAL.blend"
    current_blend = output / "CURRENT.blend"
    for p, stored in ((history, historical_blend), (current, current_blend)):
        copyfile(checked(p["copy"]), stored)
        assert pin(stored)["sha256"] == p["copy"]["sha256"]
    with np.load(checked(history["real_arrays"]), allow_pickle=False) as a, np.load(
            checked(current["real_arrays"]), allow_pickle=False) as b:
        historical, points, faces = a["current_mesh_xyz"], b["current_mesh_xyz"], b["current_faces"]
        assert np.array_equal(a["current_faces"], faces)
        archived = output / "HISTORY_WORLD.npz"
        with archived.open("xb") as file:
            np.savez_compressed(file, world_mm=historical*1000., faces=faces)
    camera = chart["observation"]["cameras"]["front"]
    matrix = np.asarray(camera["world_camera"], dtype=float)[:3]
    scale = camera["scale"] / camera["full_resolution"][0]
    xy = ((points-matrix[:, 3]) @ matrix[:, :2] / scale) * (1., -1.) + camera["full_resolution"][0]/2
    axis = chart["chart"]["target"]
    origin, u, v = (np.asarray(axis[key], dtype=float) for key in ("origin_px", "u_px", "v_px"))
    uv = (xy-origin) @ np.linalg.inv(np.stack((u, v)))
    x, y = uv.T
    center = origin + .19*v
    roi = np.hypot(x/.135, (y-.19)/.105) <= 1.
    radius = np.hypot(x, y-.19)
    fit = (radius >= .112) & (radius <= .151)
    # The second outer ring is never used to fit the migration. Keep both
    # circles below the independently registered eyelid guard.
    held = (radius >= .154) & (radius <= .177)
    visible_band = (y >= .055) & (x >= -.205)
    licensed = roi & visible_band & ~fit & ~held
    fit &= visible_band
    held &= visible_band
    old_file = pin(archived)
    assert len(faces) == 300_000 and len(points) == 150_002 and old_file["bytes"] <= 8*1024**2
    coords = np.rint(center).astype(int)
    box = [int(coords[0]-25), int(coords[1]-25), int(coords[0]+25), int(coords[1]+25)]
    settings = {"observation": chart["observation"], "box": box, "side": "screen_right",
        "method": "same_side_continuous", "direction": matrix[:, 2].tolist(),
        "licensed": np.flatnonzero(licensed).tolist(), "support": np.flatnonzero(fit).tolist(),
        "upper_lid_y": int(np.floor((origin+.055*v)[1])),
        "radius_mm": 5.4, "aperture_mm": 5.4, "ring_mm": [6.7, 9.1], "total_mm": 16.0, "peak_mm": .60,
        "references": [{"name": "same-side historical Artec scan before the controlled dent", **old_file}],
        "same_side_history": {"held": np.flatnonzero(held).tolist(), "repeat_mm": .021,
                              "historical_blend_sha256": history["copy"]["sha256"]}}
    return put(output / "INPUT.json", {"object_name": chart["observation"]["object_name"],
        "asset": pin(current_blend), "history_blend": pin(historical_blend), "input_details": pin(affected/"PACKET.json"),
        "history_details": pin(old/"PACKET.json"), "expression_repair": settings,
        "metric": {"coordinate_units": "artificial research scene millimetres, not measured physical anatomy",
                   "area_rms_min_gain_mm": .021, "repeat_mm": .021, "equal_total_tolerance_mm": .021,
                   "fold_increase_max_deg": 8., "preserve_clean_licensed_peak_mm": .021,
                   "mask": "frozen observed anatomy ellipse; omit registered marker triangle corners from unmarked area",
                   "require_no_new_flip_collision_or_out_of_license_motion": True}})


if __name__ == "__main__":
    print(freeze())
