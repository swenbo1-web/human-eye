"""Geometric camera replay on new synthetic arrays only, never a live registration."""
from pathlib import Path
from hashlib import sha256
import time
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from host_audit import Surface, inspect_slot, load, visible_faces
from certificate import INPUT_SHA256


def verify(root, capture):
    _, bundle = inspect_slot(root/"slots"/"toward", load(root/"plans"/"LOCK.json")["jobs"],
                             load(root/"RUN.json"), "toward")
    current, historical, point, scope, study = bundle
    core = load(HERE/"bound.json")["input"]
    snapshot = load(capture)
    serial = json.dumps(core, sort_keys=True, separators=(",", ":")).encode()
    if snapshot["input_sha256"] != INPUT_SHA256 or sha256(serial).hexdigest() != INPUT_SHA256:
        raise ValueError("wrong analytic input")
    vi, fi = np.array(core["source_vertices"]), np.array(core["source_faces"])
    x = np.asarray(core["xyzr"])
    compare = (historical.world[vi, 2]*1000.-current.world[vi, 2]*1000.)
    if (not np.array_equal(current.world[vi]*1000., x[:, :3])
            or not np.array_equal(compare, x[:, 3])
            or not np.array_equal(vi[np.asarray(core["faces"])], current.faces[fi])
            or not np.array_equal(current.faces, historical.faces)
            or current.slots.any() or historical.slots.any()):
        raise ValueError("wrong surface")
    xyz = np.asarray(snapshot["basis_m"])
    if not np.array_equal(xyz[:len(x)], current.world[vi]):
        raise ValueError("wrong base")
    extended = np.r_[vi, len(current.world)+np.arange(len(xyz)-len(vi))]
    old = fi[:core["footprint_count"]]
    active = np.arange(snapshot["count"])
    revised = extended[np.array(snapshot["faces"])[active]]
    faces = np.vstack([revised, np.delete(current.faces, old, axis=0)])
    # Verify that the auxiliary outer faces did not change and each triangle
    # remains paired with its neighbour without T junctions.
    if not np.array_equal(extended[np.array(snapshot["faces"])[len(active):]],
                          current.faces[fi[len(old):]]):
        raise ValueError("open rim")
    from surface import Chart
    geometry = np.vstack([current.world, xyz[len(x):]])
    ch = Chart(geometry[:, :2]*1000., faces, np.zeros(len(geometry), bool))
    measurements = {}
    # Use only camera data. No source identity or permission is inherited.
    source = dict(units_m=1., views=current.source["views"])
    for i in (0, 4):
        w, zs = snapshot["z_m"][i]
        world = geometry.copy()
        world[extended, 2] = zs
        mesh = dict(world=world, triangles=faces, material_slots=np.zeros(len(faces), dtype=int))
        surface = Surface(mesh, source, current.cameras)
        measurements[str(w)] = visible_faces(surface, active.tolist(), time.perf_counter()+30.)
    return dict(context="detached arrays in the two original cameras", first_layer=measurements,
                compared_faces=len(active), whole_mesh_faces=len(faces),
                whole_mesh_vertices=ch.n, paired_sides=len(ch.sides),
                current_fixture_only=True, trial_authorized=False, writes=0)


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
