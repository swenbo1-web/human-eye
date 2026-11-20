"""Exercise the actual cell creator and unchanged public MCP stdio in an isolated runtime."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from runtime import build_runtime, create_cell
import numpy as np


CYCLE = "M6-SESSION-INPUT-011"
ROLES = ("reference_view1", "reference_view2", "current_view1", "current_view2")
INITIAL_STATE = dict(version=0, pending=False, operations=[])


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf8", newline="\n")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def artifact(root, path):
    data = path.read_bytes()
    return dict(path=path.relative_to(root).as_posix(), bytes=len(data), sha256=digest(data))


def build_source(runtime, jobs):
    from background import run_job
    from consumer_bridge import CAMERA_KEYS
    from png_neutral import neutral_png

    source = runtime / "private" / "fixture"
    source.mkdir()
    blend = source / "surface.blend"
    scene = source / "scene.json"
    reopened = source / "reopened.npz"
    jobs.append(run_job("blender_fixture.py", dict(operation="create_baseline",
                        output_blend=str(blend)), "fixture_build"))
    job = dict(current_blend=str(blend), object_name="surface", source_original=str(blend))
    jobs.append(run_job("blender_read.py", dict(job, readback_npz=str(reopened),
                        scene_signature_json=str(scene)), "fixture_read"))
    with np.load(reopened, allow_pickle=False) as packet:
        arrays = {key: packet[key] for key in packet.files}
    faces, ids = arrays["faces"], arrays["source_ids"]
    sorted_edges = np.sort(np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]],
                                           faces[:, [2, 0]])), axis=1)
    edges, counts = np.unique(sorted_edges, return_counts=True, axis=0)
    boundary = np.unique(edges[counts == 1])
    second_ring = np.setdiff1d(np.unique(edges[np.isin(edges, boundary).any(axis=1)]), boundary)
    interior = np.setdiff1d(ids, np.union1d(boundary, second_ring))
    arrays.update(F_source_ids=ids, I_ids=interior, B0_ids=boundary, B1_ids=second_ring,
                  protected_ids=np.setdiff1d(ids, interior), local_edges=edges)
    packet = source / "input.npz"
    np.savez_compressed(packet, **arrays)

    coords = arrays["vertices_world"]
    ell = float(np.linalg.norm(coords[edges[:, 0]] - coords[edges[:, 1]], axis=1).mean())
    target = coords.mean(axis=0)
    linear = arrays["matrix_world"][:3, :3]
    normal = linear[:, 2] / np.linalg.norm(linear[:, 2])
    tangent = linear[:, 0] / np.linalg.norm(linear[:, 0])
    views = []
    for index, sign in enumerate((1, -1), 1):
        direction = normal + sign * .6 * tangent
        location = target + 1.5 * direction / np.linalg.norm(direction)
        views.append(dict(name=f"view{index}", location=location.tolist(), target=target.tolist(),
                          ortho_scale=float(1.5 * np.linalg.norm(np.ptp(coords, axis=0))),
                          resolution=[24, 24]))
    spec = source / "spec.json"
    write(spec, dict(object_name="surface", unit="source_native", ell=ell, render_views=views,
                     max_operation_displacement_m=ell, max_cumulative_displacement_m=ell,
                     world_preservation_tol=1e-6, geometry_gates={}, quality_gate={},
                     require_scene_preservation=True))

    render = run_job("blender_render.py", dict(job, output_dir=str(source / "renders"), views=views),
                     "fixture_render")
    jobs.append(render)
    captures = {view["specification"]["name"]: view for view in render["receipt"]["views"]}
    (source / "images").mkdir()
    images = []
    for role in ROLES:
        view = captures[role.split("_", 1)[1]]
        path = source / "images" / (role + ".png")
        path.write_bytes(neutral_png(Path(view["image"]["path"]).read_bytes()))
        images.append(dict(path=path.relative_to(source).as_posix(), role=role,
                           camera={key: view[key] for key in CAMERA_KEYS}))
    descriptor = source / "bundle.json"
    write(descriptor, dict(saved=blend.name, packet=packet.name, scene=scene.name, spec=spec.name,
                           images=images))
    return descriptor


def numerical_checks(source_packet, pixels):
    """Send exact-byte equality assertions through the real numerical tool, with small input."""
    geometry = dict(V="vertices_world", V0="vertices_world", faces="faces",
                    source_ids="source_ids", F_ids="F_source_ids", I_ids="I_ids")
    code = ["assert version == 0"]
    with np.load(source_packet, allow_pickle=False) as source:
        code.extend(f"assert {name}.shape == {source[key].shape!r} and "
                    f"{name}.dtype.name == {source[key].dtype.name!r}"
                    for name, key in geometry.items())
        for name, key in geometry.items():
            if name != "V0":
                code.append(f"assert {name}.tobytes().hex() == {source[key].tobytes().hex()!r}")
    code.append("assert V0.tobytes() == V.tobytes()")
    code.append("print('geometry_exact')")
    for role, array in pixels.items():
        code.append(f"rgb = read_image_pixels({role!r})")
        code.append(f"assert rgb.shape == {array.shape!r} and rgb.dtype.name == 'uint8'")
        code.append(f"assert rgb.tobytes().hex() == {array.tobytes().hex()!r}")
    code.append("print('four_RGB_exact')")
    return "\n".join(code) + "\n"


def verify_images(result, message, source_images, pixels):
    from image_inputs import read_png_rgb
    from png_neutral import neutral_png

    if message["isError"] or result.get("version") != 0 or result.get("delivery_kind") != "initial_fit_views":
        raise ValueError("first_fit_images_not_delivered_at_version_zero")
    rows, content = result["images"], message["content"][1:]
    if (result["transport"] != "native_MCP_ImageContent" or len(content) != len(ROLES)
            or [row["role"] for row in rows] != list(ROLES)):
        raise ValueError("MCP_image_content_count_or_role_mismatch")
    evidence = []
    for row, block in zip(rows, content):
        role = row["role"]
        source, camera = source_images[role]
        data = base64.b64decode(block["data"], validate=True)
        rgb = read_png_rgb(data)
        if (block["type"] != "image" or block["mimeType"] != "image/png" or
                data != source or neutral_png(data) != data or not np.array_equal(rgb, pixels[role]) or
                row["sha256"] != digest(data) or row["bytes"] != len(data) or row["camera"] != camera):
            raise ValueError("MCP_image_bytes_pixels_or_camera_changed_" + role)
        evidence.append(dict(role=role, png_sha256=digest(data), rgb_sha256=digest(rgb.tobytes()),
                             RGB_shape=list(rgb.shape), PNG_bytes=len(data)))
    return evidence


def old_first_read(runtime, work, checks):
    from bridge_preflight import Client
    from consumer_bridge import schemas

    case = runtime / "private" / "consumer_cases" / "x01"
    session = runtime / "private" / "sessions" / "x01"
    state_path = session / "session.json"
    before = state_path.read_bytes()
    state = read(state_path)
    checks["old_created_case_layout"] = all(Path(state[key]).resolve() == case / "input.npz"
                                            for key in ("initial_npz", "current_npz"))
    client = Client(work, "x01", "N")
    try:
        result, message = client.tool("images")
        attempt = client.audit / "tool_01"
        reason = read(attempt / "PRIVATE_ERROR.json")
        checks["old_first_public_images_failed_at_unchanged_guard"] = (
            client.tools == schemas("N") and read(attempt / "REQUEST.json")["name"] == "images"
            and message["isError"] and len(message["content"]) == 1
            and result["error"] == "tool_execution_failed"
            and reason["message"] == "session_state_artifact_outside_cell"
        )
    finally:
        client.close()
    checks["old_state_unchanged_and_bridge_closed"] = (
        state_path.read_bytes() == before and read(client.audit / "BRIDGE_RESULT.json")["closed"]
    )
    return dict(first_tool="images", public_result=result, private_reason=reason,
                state=artifact(runtime, state_path), audit=artifact(runtime, client.audit / "BRIDGE_RESULT.json"))


def fixed_first_reads(runtime, work, cell, route, foreign, packet, images, pixels, checks):
    from bridge_preflight import Client
    from consumer_bridge import schemas

    session = runtime / "private" / "sessions" / cell
    case = runtime / "private" / "consumer_cases" / cell
    state_path = session / "session.json"
    before = state_path.read_bytes()
    state = read(state_path)
    staged = session / "input.npz"
    local = case / "input.npz"
    foreign_path = runtime / "private" / "sessions" / foreign / "input.npz"
    source = packet.read_bytes()
    checks[f"{route}_owned_byte_identical_input_at_creation"] = (
        all(Path(state[key]).resolve() == staged for key in ("initial_npz", "current_npz"))
        and staged.read_bytes() == local.read_bytes() == source
        and foreign_path != staged and foreign_path.read_bytes() == source
        and {key: state[key] for key in INITIAL_STATE} == dict(INITIAL_STATE, pending=None)
    )
    client = Client(work, cell, route)
    try:
        checks[f"{route}_public_tool_inventory"] = client.tools == schemas(route)
        public, response = client.tool("state")
        checks[f"{route}_first_public_state_is_pristine"] = (
            not response["isError"] and public == INITIAL_STATE
            and read(client.audit / "tool_01" / "REQUEST.json")["name"] == "state"
        )
        result, message = client.tool("images")
        delivered = verify_images(result, message, images, pixels)
        checks[f"{route}_four_exact_published_images"] = len(delivered) == 4
        public, response = client.tool("execute_python", code=numerical_checks(packet, pixels))
        calculated = client.audit / "tool_03" / "python"
        details = read(calculated / "COMPLETE_RESULT.json")
        reads = details["image_pixel_reads"]
        checks[f"{route}_geometry_and_RGB_exact_in_actual_worker"] = (
            not response["isError"] and public["observed_version"] == 0 and not public["truncated"]
            and public["stdout"].splitlines() == ["geometry_exact", "four_RGB_exact"]
            and public["created_payloads"] == []
            and [(item["role"], item["sha256"]) for item in reads] ==
                [(item["role"], item["png_sha256"]) for item in delivered]
        )
        deny_code = (
            f"try:\n    with open({str(foreign_path)!r}, 'rb'):\n"
            "        raise AssertionError('foreign_file_opened')\n"
            "except PermissionError:\n    print('foreign_file_denied')\n"
        )
        public, response = client.tool("execute_python", code=deny_code)
        access_path = client.audit / "tool_04" / "python" / "FILE_ACCESS.json"
        accesses = read(access_path)["events"]
        checks[f"{route}_foreign_equal_bytes_packet_access_denied"] = (
            not response["isError"] and public["stdout"].splitlines() == ["foreign_file_denied"]
            and any(event.get("path") == str(foreign_path) and event["allowed"] is False
                    and not event["write"] for event in accesses)
        )
    finally:
        client.close()
    bridge_result = client.audit / "BRIDGE_RESULT.json"
    bridge = read(bridge_result)
    checks[f"{route}_state_bytes_unchanged_with_no_ops_or_suggestions"] = (
        state_path.read_bytes() == before and bridge["closed"] and bridge["source_unchanged"]
        and bridge["images_unchanged"] and bridge["suggestion_runs"] == []
        and bridge["payload_registry"] == [] and bridge["actual_state"] == state
    )
    return dict(state=artifact(runtime, state_path), staged_input=artifact(runtime, staged),
                bridge=artifact(runtime, bridge_result), numeric_worker=artifact(runtime, calculated / "EXECUTION.json"),
                foreign_control=artifact(runtime, access_path), protocol=client.initial["protocolVersion"],
                process_id=client.process.pid, images=delivered, tools=client.tools)


def foreign_state_control(runtime, work, checks):
    """Challenge only the disposable x04 control. Keep passing x02 and x03 intact."""
    from bridge_preflight import Client

    folder = runtime / "private/sessions/x04"
    path = folder / "session.json"
    foreign = runtime / "private/sessions/x03/input.npz"
    clean = folder / "before_control.json"
    clean.write_bytes(path.read_bytes())
    original = read(clean)
    probe = dict(original, current_npz=str(foreign))
    write(path, probe)
    controlled = path.read_bytes()
    client = Client(work, "x04", "N")
    try:
        value, response = client.tool("state")
        attempt = client.audit / "tool_01"
        err = read(attempt / "PRIVATE_ERROR.json")
    finally:
        client.close()
    bridge = client.audit / "BRIDGE_RESULT.json"
    checks["bridge_original_state_guard_denies_external_same_bytes_packet"] = (
        not foreign.is_relative_to(folder)
        and foreign.read_bytes() == Path(original["current_npz"]).read_bytes()
        and str(foreign) not in json.dumps(value)
        and response["isError"] and value["error"] == "tool_execution_failed"
        and err["message"] == "session_state_artifact_outside_cell"
        and path.read_bytes() == controlled and read(bridge)["closed"]
        and probe["version"] == 0 and probe["operations"] == [] and probe["pending"] is None
    )
    return dict(before=artifact(runtime, clean), controlled=artifact(runtime, path),
                request=artifact(runtime, attempt / "REQUEST.json"),
                public=artifact(runtime, attempt / "COMPLETE_RESULT.json"),
                private=artifact(runtime, attempt / "PRIVATE_ERROR.json"), bridge=artifact(runtime, bridge))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    options = parser.parse_args()
    started, cpu = time.perf_counter(), time.process_time()
    runtime = Path(build_runtime(options.tag)).resolve()
    sys.path.insert(0, str(runtime))
    from image_inputs import read_png_rgb

    checks = {}
    jobs = []
    output = dict(cycle_id=CYCLE, runtime_tag=options.tag, status="failed", checks=checks,
                  fixture_jobs=jobs, creators={}, model_sessions=0, training=0, new_paid_API=0,
                  official_cell_states_modified=0)
    work = runtime / "private" / "stdio"
    work.mkdir(parents=True)
    try:
        descriptor = build_source(runtime, jobs)
        bundle = read(descriptor)
        packet = descriptor.parent / bundle["packet"]
        images = {row["role"]: ((descriptor.parent / row["path"]).read_bytes(), row["camera"])
                  for row in bundle["images"]}
        pixels = {role: read_png_rgb(raw) for role, (raw, _) in images.items()}
        output["fixture"] = artifact(runtime, descriptor)
        output["source_packet"] = artifact(runtime, packet)
        output["creators"]["x01"] = create_cell(runtime, "x01", descriptor, legacy=True)
        output["old_first_read"] = old_first_read(runtime, work, checks)
        for cell in ("x02", "x03"):
            output["creators"][cell] = create_cell(runtime, cell, descriptor)
        rows = {route: fixed_first_reads(runtime, work, cell, route, foreign, packet, images, pixels, checks)
                for route, cell, foreign in (("N", "x02", "x03"), ("P", "x03", "x02"))}
        output["fixed_reads"] = rows
        checks["only_P_lists_suggestion_and_shared_schemas_match"] = (
            rows["N"]["tools"] == [tool for tool in rows["P"]["tools"] if tool["name"] != "suggestion"]
            and sum(tool["name"] == "suggestion" for tool in rows["P"]["tools"]) == 1
            and rows["N"]["process_id"] != rows["P"]["process_id"]
        )
        output["creators"]["x04"] = create_cell(runtime, "x04", descriptor)
        output["disposable_foreign_state_control"] = foreign_state_control(runtime, work, checks)
        checks["accepted_states_unchanged_after_foreign_control"] = all(
            artifact(runtime, runtime / row["state"]["path"]) == row["state"] for row in rows.values())
        if not all(checks.values()):
            raise RuntimeError("MCP_preflight_failed: " + ", ".join(key for key, ok in checks.items() if not ok))
        output["status"] = "pass"
    except Exception as exc:
        output["error"] = dict(type=type(exc).__name__, message=str(exc))
        raise
    finally:
        output.update(wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu,
                      passed=sum(checks.values()), total=len(checks))
        receipt = work.parent / "PREFLIGHT.json"
        write(receipt, output)
        print(json.dumps(dict(status=output["status"], passed=output["passed"], total=output["total"],
                              wall_s=output["wall_s"], receipt=str(receipt)), ensure_ascii=False))


if __name__ == "__main__":
    main()
