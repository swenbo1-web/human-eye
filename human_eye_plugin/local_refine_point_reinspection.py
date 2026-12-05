"""Read-only orchestration of a selected gallery point and an ordinary M4 observer."""

from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
import json
from math import dist, floor, isfinite
from pathlib import Path
from queue import Empty, Queue
import re
import struct
import subprocess
from subprocess import DEVNULL, PIPE, Popen, TimeoutExpired
from threading import Thread
from time import perf_counter_ns

from .local_refine_guided_reference import BOX_EDGES, BOX_MAX_SPAN, BOX_MIN_SPAN, IMAGE_LIMIT


REINSPECT = "reinspect_reference_point"
_NATIVE = "reinspect_reference_native"
_OBSERVE = "human_eye_scene_observe"
_MAX_REPLY = 2 * IMAGE_LIMIT
_SHA = re.compile(r"[a-f0-9]{64}")


def configuration(settings):
    if type(settings) is not dict or set(settings) != {"command", "source_sha256"}:
        raise ValueError("point_reinspection_requires_trusted_observer_configuration")
    command, source = settings["command"], settings["source_sha256"]
    if (type(command) is not list or not 1 <= len(command) <= 20
            or any(type(arg) is not str or not arg or len(arg) > 2048 or "\0" in arg for arg in command)
            or not Path(command[0]).is_absolute() or not Path(command[0]).is_file()
            or type(source) is not str or not _SHA.fullmatch(source)):
        raise ValueError("point_reinspection_invalid_trusted_observer_configuration")
    return {"command": tuple(command), "source_sha256": source}


def describe(tool):
    schema = tool["inputSchema"]
    schema["properties"]["op"]["enum"].append(REINSPECT)
    # The existing target schema also serves historical comparison. Permit a
    # coordinate-only address here, without relaxing the compare/prepare parser.
    schema["properties"]["target"]["allOf"][0] = {
        "not": {"required": ["image_ref", "source"]}}
    tool["description"] = (
        "To inspect your own location in the current front photo from a fresh oblique angle, "
        "use reinspect_reference_point with target.pixel [x,y] or target.box (its center). Use the "
        "exact current front image_ref when needed. The result gives the actual new native photo, "
        "whose block can be sent with image(block), the continuous location on it and the separate "
        "native pixel-center sample. It verifies current skin only. Choose historical evidence "
        "separately before deciding whether to edit. " + tool["description"]
    )
    return tool


def select(args, session, default, sources):
    if (set(args) - {"op", "session_id", "target"} or args.get("session_id", default) != session
            or type(target := args.get("target")) is not dict):
        raise ValueError("point_reinspection_requires_current_session_and_selected_point")
    front = sources["current"]["views"].get("front")
    if front is None or front.get("crop") is not None:
        raise ValueError("point_reinspection_current_full_front_image_unavailable")
    if target.get("image_ref", front["image_ref"]) != front["image_ref"]:
        raise ValueError("point_reinspection_image_is_not_the_current_front_original")
    if "source" in target and target["source"] != "current" or "view" in target and target["view"] != "front":
        raise ValueError("point_reinspection_requires_current_front")
    if (set(target) - {"image_ref", "pixel", "box", "source", "view"}
            or ("pixel" in target) == ("box" in target)
            or "image_ref" in target and ("source" in target or "view" in target)):
        raise ValueError("point_reinspection_requires_exactly_one_point_or_box")
    width, height = front["full_resolution"]
    if "box" in target:
        box = target["box"]
        if (type(box) is not dict or set(box) != set(BOX_EDGES) or any(type(x) is not int for x in box.values())
                or not BOX_MIN_SPAN <= box["x2"] - box["x1"] <= BOX_MAX_SPAN
                or not BOX_MIN_SPAN <= box["y2"] - box["y1"] <= BOX_MAX_SPAN
                or not 0 <= box["x1"] <= box["x2"] < width or not 0 <= box["y1"] <= box["y2"] < height):
            raise ValueError("point_reinspection_box_requires_valid_original_inclusive_edges")
        pixel = [(box["x1"] + box["x2"]) / 2., (box["y1"] + box["y2"]) / 2.]
        convention = "center_of_caller_selected_box"
    else:
        pixel = target["pixel"]
        if (type(pixel) is not list or len(pixel) != 2
                or any(type(x) not in (int, float) or not 0 <= x < limit or not isfinite(x)
                       for x, limit in zip(pixel, (width, height)))):
            raise ValueError("point_reinspection_requires_finite_original_xy")
        convention = "continuous_caller_selected_xy"
    return {"image_ref": front["image_ref"], "pixel": pixel}, convention


def _remaining(deadline):
    seconds = (deadline - perf_counter_ns()) / 1e9
    if seconds <= 0:
        raise ValueError("point_reinspection_deadline")
    return seconds


@contextmanager
def _observer(settings, deadline, work):
    started = perf_counter_ns()
    _remaining(deadline)
    process = Popen(settings["command"], stdin=PIPE, stdout=PIPE, stderr=DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    replies = Queue()
    sequence = 0

    def receive():
        while line := process.stdout.readline(_MAX_REPLY + 1):
            replies.put(line)
        replies.put(None)

    reader = Thread(target=receive, daemon=True)
    reader.start()

    def rpc(method, params):
        nonlocal sequence
        _remaining(deadline)
        reply_expected = method != "notifications/initialized"
        message = {"jsonrpc": "2.0", "method": method, "params": params}
        if reply_expected:
            sequence += 1
            message["id"] = sequence
        process.stdin.write(json.dumps(message, separators=(",", ":"), allow_nan=False).encode() + b"\n")
        process.stdin.flush()
        if not reply_expected:
            return None
        try:
            raw = replies.get(timeout=_remaining(deadline))
        except Empty as exc:
            raise ValueError("point_reinspection_observer_deadline") from exc
        if raw is None or len(raw) > _MAX_REPLY or not raw.endswith(b"\n"):
            raise ValueError("point_reinspection_observer_reply_incomplete")
        answer = json.loads(raw)
        if answer.get("id") != sequence or not isinstance(answer.get("result"), dict):
            raise ValueError("point_reinspection_observer_reply_identity_unverified")
        return answer["result"]

    try:
        hello = rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                   "clientInfo": {"name": "human-eye-point-reinspection", "version": "1.0"}})
        identity = hello.get("_meta", {}).get("human_eye", {})
        if identity.get("source_sha256") != settings["source_sha256"] or identity.get("production_mode") is not True:
            raise ValueError("point_reinspection_observer_runtime_identity_mismatch")
        rpc("notifications/initialized", {})
        work["observer_startup_ns"] = perf_counter_ns() - started
        yield rpc
    finally:
        closing = perf_counter_ns()
        try:
            process.stdin.close()
        except BrokenPipeError:
            pass
        forced = False
        try:
            process.wait(timeout=1)
        except TimeoutExpired:
            forced = True
            process.kill()
            process.wait(timeout=2)
        reader.join(timeout=.5)
        process.stdout.close()
        work["observer_close"] = {"wall_ns": perf_counter_ns()-closing, "exit_code": process.returncode,
                                  "reader_closed": not reader.is_alive(), "forced": forced}


def _observe(client, stage, arguments, work):
    started = perf_counter_ns()
    record = {"stage": stage, "requested": True}
    work["observer_requests"].append(record)
    try:
        reply = client("tools/call", {"name": _OBSERVE, "arguments": arguments})
        body = json.loads(reply["content"][0]["text"])
        record.update(returned=True, result=body.get("status"), work=body.get("work"), stages=body.get("stages"))
        if reply.get("isError"):
            raise ValueError(body.get("reason") or body.get("error") or "point_reinspection_observer_refused")
        return body, reply["content"]
    finally:
        record["wall_ns"] = perf_counter_ns() - started


def _camera(body):
    camera = body["facts"]["native_appearance"]["camera"]
    size = camera["size_px"]
    if (camera.get("projection") != "orthographic" or type(size) is not list or len(size) != 2
            or any(type(v) is not int or not 2 <= v <= 2048 for v in size)):
        raise ValueError("point_reinspection_observer_camera_unverified")
    for name in ("projection_matrix", "view_matrix"):
        matrix = camera[name]
        if not (type(matrix) is list and len(matrix) == 4 and all(type(row) is list and len(row) == 4 and
                all(type(v) in (int, float) and isfinite(v) for v in row) for row in matrix)):
            raise ValueError("point_reinspection_observer_camera_unverified")
    return camera


def projection(camera, world_m):
    def mul(matrix, column):
        return [sum(a*b for a, b in zip(row, column, strict=True)) for row in matrix]

    point = mul(camera["projection_matrix"], mul(camera["view_matrix"], [*world_m, 1.]))
    if point[3] <= 0 or not all(isfinite(v) for v in point):
        raise ValueError("point_reinspection_projection_unverified")
    width, height = camera["size_px"]
    return [width*(.5 + .5*point[0]/point[3]), height*(.5 - .5*point[1]/point[3])]


def _frame(body, content):
    card, = [entry for entry in body["registered_frame_pick"]
             if entry["frame"]["image_ref"].startswith("native-appearance-image:")]
    frame = card["frame"]
    camera = _camera(body)
    block = content[card["native_content_block_index"]]
    data = b64decode(block["data"], validate=True)
    if (not body["facts"]["native_appearance"]["render_restored"] or block["type"] != "image"
            or block["mimeType"] != "image/png" or not 24 <= len(data) <= IMAGE_LIMIT
            or data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
            or list(struct.unpack_from(">II", data, 16)) != camera["size_px"]
            or [card["width"], card["height"]] != camera["size_px"] or sha256(data).hexdigest() != frame["image_sha256"]):
        raise ValueError("point_reinspection_observer_frame_bytes_unverified")
    return frame, camera, block, data


def _ray_args(frame, pixel, *, oblique=False):
    query = {"mode": "registered_frame_pick", "frame": frame, "pixel": pixel}
    if oblique:
        query["view_intent"] = "alternate_oblique_native"
    return {"include_image": oblique, "response_detail": "full", "query": query}


def _current_sample(pick, frame, indices, object_name):
    hit = pick.get("hit") or {}
    if (pick.get("status") != "observed" or pick.get("frame") != frame or pick.get("pixel") != indices
            or hit.get("object_name") != object_name or type(hit.get("source_triangle_index")) is not int
            or not isinstance(hit.get("point_world_m"), list) or len(hit["point_world_m"]) != 3):
        raise ValueError("point_reinspection_observer_raster_did_not_reidentify_registered_skin")
    return {**hit, "frame": frame, "pixel": indices, "binding": pick["binding"]}


def _pixel_center(pixel):
    return [pixel["column"] + .5, pixel["row"] + .5]


def _publish(output_root, frame, data):
    folder = Path(output_root) / "open_point_reinspection"
    folder.mkdir(exist_ok=True)
    path = folder / (frame["image_sha256"] + ".png")
    if not path.exists():
        with path.open("xb") as stream:
            stream.write(data)
    if path.read_bytes() != data:
        raise ValueError("point_reinspection_published_image_mismatch")
    return {"path": path.as_posix(), "sha256": frame["image_sha256"], "bytes": len(data),
            "markdown_link": f"[Oblique original](<{path.as_posix()}>)"}


def run(editor, args, default_session):
    settings = editor.point_reinspection
    if settings is None:
        raise ValueError("point_reinspection_not_enabled")
    address, convention = select(args, editor.session_id, default_session, editor.guided_reference_catalogue)
    service = editor.service
    if not service.config.get("enabled", True) or service._read_source_identity()[0] is not None:
        raise ValueError("point_reinspection_source_identity_unverified")
    started = perf_counter_ns()
    work = {"observer_requests": [], "native_reads": []}
    result = {"status": "unknown", "requested_original": address, "selection_convention": convention,
              "writes": 0, "geometry_edit_authorized": False, "historical_relation": "not_measured",
              "work": work}
    deadline = editor._deadline()
    job = {**editor.spec, "op": _NATIVE, "target": address, "deadline_ns": deadline}

    def native(stage, **extra):
        before = perf_counter_ns()
        service._check_request_budget(stage)
        try:
            return service.host.local_refine({**job, **extra})
        finally:
            work["native_reads"].append({"stage": stage, "wall_ns": perf_counter_ns()-before})

    try:
        with service.host.transaction():
            original = native("before_point_reinspection")["original"]
            result["original"] = original
            if original["status"] != "observed":
                result["reason"] = original["reason"]
                return result
            with _observer(settings, deadline, work) as client:
                front, parts = _observe(client, "registered_front", {"include_image": True,
                    "response_detail": "full", "query": {"mode": "native_appearance"}}, work)
                front_frame, front_camera, _, _ = _frame(front, parts)
                xy = projection(front_camera, original["world_m"])
                width, height = front_camera["size_px"]
                if not 0 <= xy[0] < width or not 0 <= xy[1] < height:
                    result["reason"] = "original_point_outside_observer_front"
                    return result
                raster = {"row": floor(xy[1]), "column": floor(xy[0]), "width": width, "height": height}
                result["observer_front"] = {"frame": front_frame, "camera": front_camera,
                                            "original_continuous_xy": xy, "raster_pixel": raster}
                child, parts = _observe(client, "new_oblique", _ray_args(front_frame, raster, oblique=True), work)
                child_frame, child_camera, block, data = _frame(child, parts)
                obs = child["oblique_observation"]
                if (obs["status"] != "observed_same_surface" or obs["prior_frame"] != front_frame
                        or obs["new_frame"] != child_frame or child_frame == front_frame):
                    raise ValueError("point_reinspection_oblique_frame_binding_unverified")
                parent = _current_sample(obs["prior_pick"], front_frame, raster, original["object_name"])
                match, = obs["correspondences"]
                repick = match["new_pixel"]
                picked, _ = _observe(client, "oblique_native_pixel_center", _ray_args(child_frame, repick), work)
                sampled = _current_sample(picked, child_frame, repick, original["object_name"])
                if (parent["binding"]["ordered_geometry_sha256"] != sampled["binding"]["ordered_geometry_sha256"]
                        or parent["binding"]["document_epoch"] != sampled["binding"]["document_epoch"]):
                    raise ValueError("point_reinspection_observer_live_binding_changed")
            original_child = projection(child_camera, original["world_m"])
            rays = {"parent_sample": {"camera": front_camera, "pixel": _pixel_center(raster)},
                    "child_sample": {"camera": child_camera, "pixel": _pixel_center(repick)},
                    "child_original": {"camera": child_camera, "pixel": original_child}}
            proof = native("after_point_reinspection", prior_original=original, sample_views=rays)
            for role, registered in (("parent_sample", parent), ("child_sample", sampled)):
                first = proof["samples"][role]
                if (first["status"] != "observed" or first["triangle"] != registered["source_triangle_index"]
                        or dist(first["world_m"], registered["point_world_m"]) * 1000 > proof["continuous_match_tolerance_mm"]):
                    raise ValueError("point_reinspection_observer_and_current_first_layers_disagree")
            result["observer_front"]["raster_observation"] = parent
            result["observer_front"]["raster_distance_from_original_mm"] = dist(parent["point_world_m"], original["world_m"])*1000.
            result["oblique"] = {"frame": child_frame, "camera": child_camera, "original_continuous_xy": original_child,
                                 "raster_observation": sampled, "original_continuous_ray": proof["samples"]["child_original"],
                                 "native_validation": proof, "image_content_index": 1}
            service._check_request_budget("before_point_reinspection_publication")
            result["oblique"]["original_png"] = _publish(editor.spec["output_root"], child_frame, data)
            result["_point_reinspection_image"] = block
            if proof["exact_original_visible_in_child"]:
                result.update(status="point_reinspected", current_address=address,
                              current_correspondence="same_native_triangle_vertices_material_and_world_point",
                              next_step="If still selected, use this exact current_address for comparison. "
                                        "Use the ordinary gallery to obtain the exact originals if required, "
                                        "and choose any historical reference separately.")
            else:
                result["reason"] = "exact_original_point_not_proven_visible_in_new_oblique"
            return result
    except (KeyError, TypeError, OSError, ValueError, TimeoutExpired) as exc:
        result["reason"] = str(exc)
        return result
    finally:
        work["wall_ns"] = perf_counter_ns() - started
