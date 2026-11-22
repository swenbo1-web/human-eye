"""Recompute the face-repair comparison from sealed records and actual outputs."""

import argparse
import hashlib
import json
from math import isclose
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def verify_file(path, record):
    data = path.read_bytes()
    assert len(data) == record["bytes"] and hashlib.sha256(data).hexdigest() == record["sha256"], path


def rgb(record):
    path = Path(record["path"])
    verify_file(path, record)
    with Image.open(path) as image:
        return np.array(image.convert("RGB"), dtype=np.int16)


def verify(root):
    private = root / "private"
    index = read(root / "INDEX.json")
    for name, key in (("SEALED", "sealed_evidence_sha256"), ("INVENTORY", "private_inventory_sha256")):
        assert hashlib.sha256((private / (name + ".json")).read_bytes()).hexdigest() == index[key]
    sealed = read(private / "SEALED.json")
    members = read(private / "INVENTORY.json")["files"]
    for member in members:
        verify_file(Path(member["path"]), member)
    for entry in index["local_only_files"]:
        verify_file(root / entry["path"], entry)

    assignment = sealed["assignment"]
    presentation = read(private / "upright_presentation/INPUT.json")
    view_names = (*presentation["fitting_roles"], presentation["full_face_role"])
    frame = {label: {item["role"]: rgb(item["image"]) for item in images}
             for label, images in presentation["panels"].items()}
    images = {}
    for view in view_names:
        pixels = {label: views[view] for label, views in frame.items()}
        if view in presentation["crops"]:
            left, top, right, bottom = presentation["crops"][view]
            local = slice(top, bottom), slice(left, right)
        else:
            local = slice(None), slice(None)
        delta = np.abs(pixels["1"][local] - pixels["2"][local])
        images[view] = dict(scored_pixels=delta.shape[0]*delta.shape[1],
                            different_pixels=int(np.count_nonzero(np.any(delta, axis=2))),
                            maximum_channel_difference=int(delta.max()),
                            full_frame_RGB_error={key: int(np.abs(pixels[key]-pixels["reference"]).sum())
                                                  for key in ("before", "1", "2")})

    shared_data = read(private / "PREPARED.json")
    display = read(private / "shared_display/DISPLAY.json")
    shared = shared_data["wall_s"] + display["timings"]["shared_full_face_reference_and_before"]["wall_s"]
    assert isclose(shared, sealed["measurement"]["C_s"])
    routes, coordinates, bases = {}, {}, []
    for number, method in assignment["numbers"].items():
        run = private / "routes" / assignment["opaque_run_dir"][method]
        verify_file(run / "model.blend", presentation["models"][number])
        verify_file(private / "review" / (number + ".blend"), presentation["models"][number])
        endpoint = read(run / "FINAL.json")
        process = read(run / "EXECUTION.json")["worker"]
        wall = endpoint["last_frame_ready_counter"] - process["launch_counter"]
        cost = sealed["candidate_costs"][method]
        assert process["returncode"] == 0 and isclose(wall, cost["T_wall_s"])
        routes[number] = dict(method=method, route_wall_s=wall, standalone_hot_wall_s=shared+wall,
                              probe_frames=cost["probe_frames"],
                              probe_batch_wall_s=cost["stages"].get("probe_native_batch", {}).get("wall_s", 0))
        with np.load(run / "readback.npz", allow_pickle=False) as result:
            coordinates[number] = result["vertices_world"]
        with np.load(run / "base_field.npz", allow_pickle=False) as field:
            bases.append((field["source_ids"], field["displacements_world"]))
    for first, second in zip(*bases, strict=True):
        assert first.tobytes() == second.tobytes()
    with np.load(private / "shared/public_packet.npz", allow_pickle=False) as original:
        editable = original["I_ids"]
        assert np.array_equal(editable, bases[0][0])
        length = read(private / "shared/spec.json")["ell"]
        motion = np.linalg.norm(coordinates["1"]-coordinates["2"], axis=1)
        assert not np.any(motion[np.setdiff1d(np.arange(len(motion)), editable)])
    added = routes["1"]["standalone_hot_wall_s"] - routes["2"]["standalone_hot_wall_s"]
    assert isclose(added, sealed["measurement"]["delta_T2_minus_T1_s"])
    fitting_rgb_total = {key: sum(images[view]["full_frame_RGB_error"][key] for view in presentation["fitting_roles"])
                         for key in ("before", "1", "2")}
    return dict(inventory_members=len(members), assignment=assignment["numbers"], routes=routes, shared_wall_s=shared,
                additional_response_wall_s=added, added_percent=100*added/routes["2"]["standalone_hot_wall_s"],
                fitting_rgb_total=fitting_rgb_total, images=images, editable_points=len(editable),
                between_final_meshes_RMS_over_ell=float(np.linalg.norm(motion[editable])/np.sqrt(len(editable))/length),
                between_final_meshes_max_over_ell=float(motion.max()/length))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path)
    print(json.dumps(verify(parser.parse_args().experiment), indent=2, allow_nan=False))
