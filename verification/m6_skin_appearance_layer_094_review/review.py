"""Planning-side image, scope, formal-wire and custody checks for the sealed 094 run."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
RUN = Path("D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094")
PUB = RUN / "fixture/release_004/PUBLIC.json"
BLENDER = "D:/Tools/blender5.2/blender.exe"
JPEG = Path("D:/HumanEye/runs/M6-PLANNING-APPEARANCE-SOURCES/source_001/Map-COL.jpg")
INVENTORY = "2b7cedaf4ebb6ab700320fdc4e5884b8315926496c74a157d20847e97b6f793d"


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checked(record):
    path = Path(record["path"])
    assert path.stat().st_size == record["bytes"] and digest(path) == record["sha256"], path
    return path


def rgb(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"))


def coverage(uv, pixels, width, height):
    # Closed triangle versus a full nearest-neighbour texel square; a shared edge counts for both owners.
    t = uv.astype(float) * [width, height]
    t[:, :, 1] = height - t[:, :, 1]
    bounds_min, bounds_max = t.min(axis=1), t.max(axis=1)
    edges = np.roll(t, -1, axis=1) - t
    axes = np.stack((-edges[:, :, 1], edges[:, :, 0]), axis=-1)
    projection = np.einsum("fki,fji->fkj", axes, t)
    low, high = projection.min(axis=2), projection.max(axis=2)
    half = .5 * np.abs(axes).sum(axis=2)
    owners = []
    for y, x in pixels:
        ids = np.flatnonzero((bounds_max >= [x, y]).all(1) & (bounds_min <= [x + 1, y + 1]).all(1))
        mid = axes[ids] @ np.array((x + .5, y + .5))
        overlap = ((mid + half[ids] >= low[ids]) & (mid - half[ids] <= high[ids])).all(1)
        owners.append(ids[overlap])
    return owners


def projected(xyz, camera):
    pose = np.array(camera["world_camera"])
    local = (xyz - pose[:3, 3]) @ pose[:3, :3]
    size = np.array(camera["full_resolution"])
    return size / 2 + local[..., :2] * [1, -1] * (size[0] / camera["scale"])


def formal_rpc(slot):
    folder = RUN / "consumer/formal_001" / slot
    meta = read(folder / "FORMAL_STOCK_AND_CLOCKS.json")
    record, = [r for r in meta["formal_requests"] if r["status"] == "appearance_assessed"]
    tx, rx = [Path(record[k]) for k in ("request_path", "response_path")]
    request, = [s for s in map(json.loads, tx.read_bytes().splitlines()) if s.get("method") == "tools/call"
                and s["params"]["arguments"].get("op") == "assess_skin_appearance" and "box" in s["params"]["arguments"]]
    response, = [s for s in map(json.loads, rx.read_bytes().splitlines()) if s.get("id") == request["id"]]
    value = json.loads(response["result"]["content"][0]["text"])
    assert value["selection"]["box"] == request["params"]["arguments"]["box"]
    return value, dict(rpc=request["id"], tx_sha256=digest(tx), rx_sha256=digest(rx))


def check_case(case):
    cases = read(PUB)["cases"]
    spec = cases[case]
    arm = "b_primary_002" if case == "texture" else "b_shared_001"
    candidate, = (RUN / "engineering" / arm / case / "delivery").glob("*.blend")
    source = checked(spec["blend"])
    file_digest = digest(candidate)
    reference = rgb(checked(spec["colour_source"]["reference"]["image"]))
    assert np.array_equal(reference, rgb(JPEG))
    working = rgb(checked(spec["colour_source"]["current"]["image"]))
    damaged = np.argwhere(np.any(reference != working, axis=2))
    assert len(damaged) == 197
    with tempfile.TemporaryDirectory(prefix="m6-094-independent-delivery-") as scratch:
        work = Path(scratch)
        (work / "job.json").write_text(json.dumps(dict(source=str(source), trial=str(candidate),
                                                      allowed=spec["writable_faces"])))
        start = time.monotonic()
        cmd = [BLENDER, "-b", "--factory-startup", "--disable-autoexec", "-t", "4", "--python-exit-code", "13",
               "-P", str(HERE / "cold.py"), "--", str(work)]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                output, _ = proc.communicate(timeout=300)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise
            assert proc.returncode == 0, output.decode(errors="replace")[-1600:]
        cold = read(work / "cold.json")
        assert digest(candidate) == file_digest and digest(source) == spec["blend"]["sha256"]
        with np.load(work / "mesh.npz", allow_pickle=False) as data:
            owners = coverage(data["uv"], damaged, working.shape[1], working.shape[0])
            assert all(len(ids) for ids in owners)
            all_owners = np.unique(np.concatenate(owners))
            changed = cold["material_slot_changed_faces"]
            assert set(all_owners) <= set(changed) <= set(spec["writable_faces"])
            for slot, row in cold["native_slot_sources"].items():
                assert np.array_equal(working, rgb(work / (row["original"] + ".png")))
                if "correction" in row:
                    repaired = rgb(work / (row["correction"] + ".png"))
                    assert np.array_equal(reference, repaired)
                    assert (data["slots"][np.array(changed)] == int(slot)).all()
            ownership = dict(surface_owners_actual=all_owners.tolist(), material_faces=changed,
                             outside_permission=len(data["faces"]) - len(spec["writable_faces"]),
                             all_other_material_assignments_retained=len(data["faces"]) - len(changed))
            box_evidence = None
            if case == "texture":
                raw, wire = formal_rpc("s01")
                view, = [v for v in spec["views"].values() if v["file"]["sha256"] == raw["selection"]["photo_sha256"]]
                box = raw["selection"]["box"]
                points = data["xyz"] @ data["world"][:3, :3].T + data["world"][:3, 3]
                xy = projected(points[data["faces"][changed]], view)
                whole = ((xy >= [box["x1"], box["y1"]]) & (xy < [box["x2"], box["y2"]])).all((1, 2))
                count = int(whole.sum())
                assert count == 0 and raw["classification"] == "base_colour" and not raw["layers"]["base_colour"]["proposed_texels"]
                box_evidence = dict(wire=wire, box=box, fully_inside_material_faces=count, compared_faces=len(changed),
                                    layers=raw["layers"], probes=raw["coverage"], reason=raw["reason"])
        pictures = {}
        for role in ("front", "oblique"):
            on, off, again = [rgb(work / f"{state}_{role}.png") for state in ("on", "off", "back_on")]
            assert np.array_equal(on, again) and np.array_equal(off, rgb(checked(spec["views"][role]["file"])))
            known = RUN / "fixture" / ("delivery_" + case + "_001") / ("delivery_on_" + role + ".png")
            assert np.array_equal(on, rgb(known))
            if case == "texture":
                assert np.array_equal(on, rgb(checked(cases["healthy"]["views"][role]["file"])))
            delta = np.abs(on.astype(np.int16) - off).max(axis=2)
            stats = dict(changed=int((delta != 0).sum()), at_least_four_DN=int((delta >= 4).sum()), max_DN=int(delta.max()),
                         on_off_on_reproduced=True, png_dimensions=list(delta.shape[::-1]))
            if case == "shared":
                quad = projected(np.array(cold["shared_world"]), spec["views"][role])
                center = quad.mean(0)
                order = np.argsort(np.arctan2(quad[:, 1] - center[1], quad[:, 0] - center[0]))
                quad = quad[order]
                yy, xx = np.ogrid[:delta.shape[0], :delta.shape[1]]
                mask = np.ones(delta.shape, dtype=bool)
                for a, b in zip(quad, np.roll(quad, -1, axis=0)):
                    dx, dy = b - a
                    mask &= dx * (yy + .5 - a[1]) - dy * (xx + .5 - a[0]) > np.hypot(dx, dy)
                assert mask.any() and not np.any(delta[mask])
                stats.update(shared_projected_interior_gt_one_px=int(mask.sum()), changed_in_shared_interior=0)
            pictures[role] = stats
    return dict(path=str(candidate), sha256=file_digest, blender_pid=proc.pid, exit=proc.returncode,
                verification_seconds=round(time.monotonic() - start, 3), damaged_corrected=len(damaged),
                reference_all_jpeg_channels_equal=int(reference.size), source_file_pixel_574_376=reference[376,574].tolist(),
                cold=cold, ownership=ownership, photos=pictures, formal_selection=box_evidence)


def custody():
    inv = RUN / "RAW_INVENTORY.json"
    assert digest(inv) == INVENTORY
    items = read(inv)
    paths = [checked(e).resolve() for e in items["files"]]
    assert all(p.is_relative_to(RUN) and p == (RUN / e["relative"]).resolve() for p, e in zip(paths, items["files"]))
    assert len(set(paths)) == items["entries"] == 1889
    assert sum(x["bytes"] for x in items["files"]) == items["file_bytes"]
    folder = RUN / "cleanup_094_receipts"
    cleanup = read(folder / "CLEANUP_RESULT.json")
    deleted = [json.loads(s)["file"] for s in (folder / "ACTUAL_DELETIONS.jsonl").read_bytes().splitlines()]
    absent = {(RUN / x["relative"]).resolve() for x in deleted}
    assert len(absent) == len(deleted) == cleanup["counts"]["removed_files"] and all(p.is_relative_to(RUN) and not p.exists() for p in absent)
    assert sum(x["bytes"] for x in deleted) == cleanup["counts"]["removed_bytes"]
    assert not cleanup["final_process_check"]["processes"] and not cleanup["final_process_check"]["listeners"]
    return dict(files=len(paths), bytes=items["file_bytes"], manifest_sha256=INVENTORY,
                removed_files=len(absent), removed_bytes=cleanup["counts"]["removed_bytes"])


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {label: pool.submit(check_case, label) for label in ("texture", "shared")}
        inventory = custody()
        results = {label: future.result() for label, future in pending.items()}
    result = dict(custody=inventory, cases=results)
    (HERE / "DELIVERIES.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
