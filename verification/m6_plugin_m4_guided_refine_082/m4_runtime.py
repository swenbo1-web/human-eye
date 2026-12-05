"""Bind the sealed M4 production service to a private ordinary Blender endpoint."""

from contextlib import contextmanager
from hashlib import sha256
import json
from math import isclose, isfinite
import msvcrt
from pathlib import Path
import socket
from time import perf_counter_ns, sleep
import uuid


RECOVERY = Path("D:/HumanEye/runs/M4-M6-ARTEC-CURRENT-SURFACE-HANDOFF-001/candidate/recovery")
INSTALL = RECOVERY / "install/INSTALL.json"
SERVER = RECOVERY / "execution/serve.py"
TEMPLATE = RECOVERY / "install/CONNECTOR_TEMPLATE.json"
COMMIT = "f0006b46f668d81c7452b84a261b1eb62fc4aa7a"
SOURCE = "2f20a3f9f5f440cc6e784ed28c64700015b3c397b58a1000e214538d9c6ff1c6"
TOOL = "human_eye_scene_observe"
MODE_SET = {"native_appearance", "registered_frame_pick", "source_region"}
PNG = "36044ad5d9353d9b94279ad9e324937a4cf9ce60760b7568c1d2d6fde199795e"


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def config(leaf, port):
    if not 1024 < port < 65536 or port == 9876:
        raise ValueError("M4 requires an owned private Blender endpoint")
    for path, expected in (
        (INSTALL, "ab8c5ce78676e015bdb38ee89529015c6221f6ff9c89188de7cbcabecb425c9d"),
        (SERVER, "10fad29f73cbd27a9f1cd22abb20b94d393d894ecb36eb177191ff14d321b571"),
        (TEMPLATE, "01cfb6046f4ea85264ed4551082ef5ff6fba3bea4431ca5442e3343b71119615"),
    ):
        if digest(path) != expected:
            raise ValueError(f"Sealed M4 runtime input changed: {path}")
    product = json.loads(INSTALL.read_text(encoding="utf8"))
    if product["commit"] != COMMIT or product["source_sha256"] != SOURCE:
        raise ValueError("Sealed M4 product identity changed")
    leaf = Path(leaf).resolve()
    leaf.mkdir(parents=True, exist_ok=False)
    record = json.loads(TEMPLATE.read_text(encoding="utf8"))
    record.update(
        project_root=product["installation"]["path"],
        state_file=str(leaf / "state.json"),
        audit_file=str(leaf / "runtime_observe.jsonl"),
        expected_identity={"source_sha256": SOURCE},
        request_budget_s=75,
    )
    record["blender"].update(host="127.0.0.1", port=port, timeout_s=70)
    path = leaf / "CONNECTOR.json"
    with path.open("x", encoding="utf8") as stream:
        json.dump(record, stream, indent=2)
    python = product["dependency_python"]["path"]
    if digest(python) != product["dependency_python"]["sha256"]:
        raise ValueError("Sealed M4 dependency interpreter changed")
    return [python, "-IB", "-X", "utf8", str(SERVER), "--config", str(path)]


@contextmanager
def owned_m4(leaf, owner, asset):
    """Open the same pinned source in its own unmodified ordinary Blender add-on."""
    other = type(owner)(Path(leaf) / "m4_native", asset["asset"], owner.support,
                        {"cycle_id": "M6-PLUGIN-M4-GUIDED-REFINE-082", "status": "available",
                         "token": Path(leaf).name + "-m4"}, deadline_ns=owner.deadline_ns)
    try:
        yield other
    finally:
        other.close()


def endpoint(owner):
    return {"port": owner.port, "pid": owner.pid, "file": str(owner.workspace / "input.blend")}


def stage_m4(owner, leaf, source, connector, selected, *, m4_owner):
    """Prepare the M4 stdio command and bind both relays to the same ownership lock."""
    del source, connector
    gallery = json.loads(Path(selected["gallery"]["path"]).read_bytes())
    current = gallery["cases"][selected["case"]]["sources"]["current"]
    where = Path(leaf).resolve() / "m4_runtime"
    downstream = config(where, m4_owner.port)
    bound = where / "BINDING.json"
    record = {
        "editing": endpoint(owner), "observation": endpoint(m4_owner),
        "owned_deadline_ns": min(owner.deadline_ns, m4_owner.deadline_ns), "view": current["views"]["front"],
        "object_name": current["object_name"], "frame": current["frame"],
        "source_asset": current["source"], "m4_source_sha256": SOURCE,
    }
    if record["editing"]["port"] == record["observation"]["port"] or owner.pid == m4_owner.pid:
        raise ValueError("Paired scene owners must be independently identifiable")
    deadline = record["owned_deadline_ns"]
    expected = current["source"]["sha256"]
    if any(digest(e["file"]) != expected for e in (record["editing"], record["observation"])):
        raise ValueError("The two live private files do not match the frozen source")
    qa(bound, "stage_observation", record["observation"], change_optics(record["view"], True), deadline)
    snapshots = scene_pair(bound, record, deadline)
    if snapshots["editing"] != snapshots["observation"]:
        raise ValueError("The two private scenes disagree before any model dispatch")
    record["initial_native_scene"] = snapshots["editing"]
    with bound.open("x", encoding="utf8") as stream:
        json.dump(record, stream, indent=2)
    binding = {"path": str(bound), "sha256": digest(bound)}
    return {"m4": {"downstream": downstream, "cwd": str(where), "environment": {}, "m4_binding": binding},
            "m6": {"m4_binding": binding}}


def qa(bound, label, endpoint, script, deadline):
    header = f"""import bpy
import os
assert os.getpid() == {endpoint['pid']}
assert os.path.normcase(os.path.abspath(bpy.data.filepath)) == os.path.normcase(os.path.abspath({endpoint['file']!r}))
"""
    packet = json.dumps({"type": "execute_code", "params": {"code": header + script}},
                        separators=(",", ":")).encode()
    started = perf_counter_ns()
    capture = bytearray()
    reply = None
    receipt = bound.parent / "qa_wire" / (uuid.uuid4().hex + "_" + label)
    receipt.parent.mkdir(exist_ok=True)
    receipt.with_suffix(".TX.bin").write_bytes(packet)
    try:
        remaining = (deadline - perf_counter_ns()) / 1e9
        if remaining <= 0:
            raise TimeoutError("Private optics setup deadline")
        with socket.create_connection(("127.0.0.1", endpoint["port"]), timeout=min(8., remaining)) as connection:
            connection.sendall(packet)
            while len(capture) <= 1_048_576:
                remaining = (deadline - perf_counter_ns()) / 1e9
                if remaining <= 0:
                    raise TimeoutError("Private Blender optics receipt deadline")
                connection.settimeout(min(8., remaining))
                block = connection.recv(4096)
                if not block:
                    raise EOFError("Private Blender closed before optics receipt")
                capture.extend(block)
                try:
                    reply = json.loads(capture)
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                break
        if not isinstance(reply, dict) or reply.get("status") != "success" or not reply.get("result", {}).get("executed"):
            raise ValueError(f"Actual Blender refused private {label}: {reply}")
        return reply["result"]["result"].strip()
    finally:
        receipt.with_suffix(".RX.bin").write_bytes(capture)
        with receipt.with_suffix(".json").open("x", encoding="utf8") as stream:
            json.dump({"label": label, "started_ns": started, "done_ns": perf_counter_ns(),
                       "deadline_ns": deadline, "actual": reply, **endpoint}, stream, indent=2)


def scene_pair(bound, record, deadline):
    return {kind: scene_state(bound, record, kind, deadline) for kind in ("editing", "observation")}


def scene_state(bound, record, kind, deadline):
    view = record["view"]
    native = kind == "observation"
    # Camera resolution/engine come from each original scale contract. All mesh and
    # visibility comparisons are between the live evaluated source arrays.
    script = f"""import hashlib
import json
import numpy as np
scene = bpy.context.scene
camera = scene.camera
render = scene.render
assert camera is not None and camera.data.type == 'ORTHO'
assert [list(row) for row in camera.matrix_world] == {view['world_camera']!r}
assert camera.data.ortho_scale == {view['scale']!r}
assert [camera.data.shift_x, camera.data.shift_y] == [0., 0.]
assert [render.resolution_x, render.resolution_y, render.resolution_percentage] == {[960, 960, 100] if native else [*view['full_resolution'], 100]!r}
assert render.engine == {'BLENDER_EEVEE' if native else 'BLENDER_WORKBENCH'!r}
assert render.pixel_aspect_x == render.pixel_aspect_y == 1.
assert [scene.frame_current, scene.frame_subframe] == {record['frame']!r}
assert scene.unit_settings.scale_length == 1.
graph = bpy.context.evaluated_depsgraph_get()
layer = bpy.context.view_layer
obj = scene.objects[{record['object_name']!r}]
d = hashlib.sha256()
def fields(value):
    d.update(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())
def array(collection, prop, size, dtype):
    values = np.empty(len(collection)*size, dtype=dtype)
    collection.foreach_get(prop, values)
    fields((prop, len(collection), dtype))
    d.update(values.tobytes())
fields([layer.name, [scene.frame_current, scene.frame_subframe], scene.unit_settings.scale_length])
for other in sorted(scene.objects, key=lambda entry: entry.name):
    if other.type != 'CAMERA':
        fields([other.name, other.type, other.hide_render, other.hide_viewport,
                other.visible_get(view_layer=layer), [list(row) for row in other.matrix_world]])
assert not any(x.type == 'MESH' and x.name != obj.name and
               (x.visible_get(view_layer=layer) or not x.hide_render) for x in scene.objects)
assert obj.visible_get(view_layer=layer) and not obj.hide_render
evaluated = obj.evaluated_get(graph)
mesh = evaluated.to_mesh()
try:
    mesh.calc_loop_triangles()
    array(mesh.vertices, 'co', 3, '<f4')
    array(mesh.loops, 'vertex_index', 1, '<i4')
    array(mesh.loop_triangles, 'vertices', 3, '<i4')
    array(mesh.polygons, 'material_index', 1, '<i4')
    array(mesh.polygons, 'use_smooth', 1, 'bool')
    if len(mesh.corner_normals):
        array(mesh.corner_normals, 'vector', 3, '<f4')
    fields([[slot.name, list(slot.material.diffuse_color) if slot.material else None] for slot in evaluated.material_slots])
finally:
    evaluated.to_mesh_clear()
print(d.hexdigest())
"""
    identity = qa(bound, "precheck_" + kind, record[kind], script, deadline)
    if len(identity) != 64 or any(c not in "0123456789abcdef" for c in identity):
        raise ValueError("The private Blender did not return a native scene digest")
    return identity


@contextmanager
def route_call(spec, *, m4, deadline_ns=None):
    """Share admission across both owned providers and refuse stale observation."""
    binding = spec.get("m4_binding")
    if binding is None:
        if m4:
            raise ValueError("Missing current native binding in paired route")
        yield
        return
    record_path = Path(binding["path"])
    payload = record_path.read_bytes()
    if sha256(payload).hexdigest() != binding["sha256"]:
        raise ValueError("Paired native binding changed")
    record = json.loads(payload)
    limit = record["owned_deadline_ns"]
    deadline = min(limit, deadline_ns) if deadline_ns else limit
    with record_path.with_name("scene.lock").open("a+b") as lock:
        while True:
            if perf_counter_ns() >= deadline:
                raise TimeoutError("Shared paired route deadline while waiting for native ownership")
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                sleep(.01)
            else:
                break
        try:
            if m4:
                snapshots = scene_pair(record_path, record, deadline)
                if any(states != record["initial_native_scene"] for states in snapshots.values()):
                    raise ValueError("Current appearance and geometry no longer match between the two private owners")
            if perf_counter_ns() >= deadline:
                raise TimeoutError("Paired route expired before native dispatch")
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def change_optics(view, enter):
    """Private QA scene setup only; callers restore optics before M6 can save."""
    if view["file"]["sha256"] != PNG or view["crop"] is not None:
        raise ValueError("The supplied gallery image is not the sealed full current front")
    if not enter:
        return """import bpy
scene = bpy.context.scene
render = scene.render
camera = scene.camera
name, engine, x, y, percentage, near, far = bpy.app.driver_namespace.pop('he082_optics')
assert camera.name == name
camera.data.clip_start, camera.data.clip_end = near, far
render.resolution_x, render.resolution_y, render.resolution_percentage = x, y, percentage
render.engine = engine
bpy.context.view_layer.update()
print('Restored original scene optics')
"""
    return f"""import bpy
scene = bpy.context.scene
render = scene.render
camera = scene.camera
bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
assert camera.data.type == 'ORTHO'
assert [list(row) for row in camera.matrix_world] == {view['world_camera']!r}
assert camera.data.ortho_scale == {view['scale']!r}
assert [render.resolution_x, render.resolution_y] == {view['full_resolution']!r}
assert render.pixel_aspect_x == render.pixel_aspect_y == 1.
assert camera.data.shift_x == camera.data.shift_y == 0.
assert scene.unit_settings.scale_length == 1.
assert 'he082_optics' not in bpy.app.driver_namespace
bpy.app.driver_namespace['he082_optics'] = (
    camera.name, render.engine, render.resolution_x, render.resolution_y, render.resolution_percentage,
    camera.data.clip_start, camera.data.clip_end)
render.engine = 'BLENDER_EEVEE'
render.resolution_x = render.resolution_y = 960
render.resolution_percentage = 100
camera.data.clip_start, camera.data.clip_end = .001, 2.
bpy.context.view_layer.update()
print('Verified aligned private 960 square optics')
"""


def native_current_point(body, current):
    """Project the hit the person or model requested; issue only a candidate image address."""
    if body.get("status") != "observed" or body.get("result_kind") != "registered_frame_pick":
        return None
    binding = body.get("binding", {})
    hit = body.get("hit") or {}
    view = current["views"]["front"]
    if (binding.get("runtime_source_sha256") != SOURCE or hit.get("object_name") != current["object_name"]
            or not isinstance(hit.get("source_triangle_index"), int) or view["file"]["sha256"] != PNG
            or view["crop"] is not None or current["units_m"] != 1.0):
        return None
    point = hit.get("point_world_m")
    if not isinstance(point, list) or len(point) != 3 or not all(isinstance(x, (float, int)) and isfinite(x) for x in point):
        return None
    matrix, scale = view["world_camera"], view["scale"]
    relative = [point[axis] - matrix[axis][3] for axis in range(3)]
    local = [sum(relative[axis] * matrix[axis][j] for axis in range(3)) for j in (0, 1)]
    width, height = view["full_resolution"]
    px = [(0.5 + local[0] / scale) * width, (0.5 - local[1] / scale) * height]
    if not all(0 <= value < limit for value, limit in zip(px, (width, height))):
        return None
    return {"image_ref": view["image_ref"], "pixel": px}


def front_alignment(body, current):
    """Describe one resolution change when the stock frame actually has the same view."""
    optics = body.get("facts", {}).get("native_appearance", {}).get("camera", {})
    view = current["views"]["front"]
    if (optics.get("projection") != "orthographic" or optics.get("size_px") != [960, 960]
            or view["full_resolution"] != [1440, 1440] or view["file"]["sha256"] != PNG
            or current["units_m"] != 1.0):
        return None
    world = view["world_camera"]
    inverse = [[world[j][i] for j in range(3)] for i in range(3)]
    for row in inverse:
        row.append(-sum(x * world[j][3] for j, x in enumerate(row)))
    inverse.append([0., 0., 0., 1.])
    if not matrix_near(optics.get("view_matrix"), inverse):
        return None
    size = 2. / view["scale"]
    if not matrix_near(optics.get("projection_matrix", [])[:2], [[size, 0., 0., 0.], [0., size, 0., 0.]]):
        return None
    return {"source_image_ref": view["image_ref"], "native_size": [960, 960],
            "source_size": [1440, 1440], "native_index_from_source_continuous_pixel": "floor((2/3) * x), floor((2/3) * y)",
            "note": "The 960 index selects a native pixel center. Confirm the actual visible native hit."}


def matrix_near(actual, expected):
    return (isinstance(actual, list) and len(actual) == len(expected) and
            all(isinstance(row, list) and len(row) == len(wanted) and
                all(isclose(x, y, abs_tol=2e-6, rel_tol=2e-6) for x, y in zip(row, wanted))
                for row, wanted in zip(actual, expected)))
