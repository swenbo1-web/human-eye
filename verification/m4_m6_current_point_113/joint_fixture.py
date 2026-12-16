"""Two-command, read-only Blender fixture for the combined package.

Use only with the owner-controlled test directory. Executable templates are
compiled from the local, verified installation before opening the listener.
No received source text is compiled. Only validated request data is used.
"""
import ast
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import time

CAPTURE = "capture_registered_strip_state"
REFINE = "local_refine"
MEASURE = "measure_current_reference_point"


def need(value, reason):
    if not value:
        raise ValueError(reason)


def sha(raw):
    return sha256(raw).hexdigest()


def encode(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("ascii")


def put(path, value):
    with path.open("xb") as stream:
        stream.write(encode(value))


def checked(item):
    raw = Path(item["path"]).read_bytes()
    need(len(raw) == item["bytes"] and sha(raw) == item["sha256"], "changed_file")
    return raw


def path_hash(path):
    return sha(os.fsencode(os.path.normcase(str(Path(path).resolve(strict=True)))))


def decode(raw, expected, known, index):
    obj = json.loads(raw)
    code = obj["params"]["code"]
    need(raw == encode(dict(type="execute_code", params=dict(code=code))), "envelope")
    lines = code.split("\n")
    head = "_request = _json.loads("
    need(lines[1].startswith(head) and lines[1].endswith(")") and len(lines[1]) <= 32768, "header")
    line = lines[1]
    lines[1] = "_request = _owner_request"
    key = sha("\n".join(lines).encode("utf8"))
    need(key in known, "unregistered_template")
    literal = ast.parse(line[len(head):-1], mode="eval").body
    need(isinstance(literal, ast.Constant) and type(literal.value) is str, "literal")
    request = json.loads(literal.value)
    need(line == head+repr(encode(request).decode("ascii"))+")" and
         set(request) == {"command", "params", "id"} and re.fullmatch("[0-9a-f]{32}", request["id"]),
         "request")
    command, second = known[key]
    need(command == request["command"] == (CAPTURE if index <= 5 else REFINE)
         and second == (index not in (1, 6)), "wrong_phase")
    params = request["params"]
    if command == CAPTURE:
        need(set(params) == {"deadline_ns", "document_path_sha256"} and
             params["document_path_sha256"] == path_hash(expected["armed_input"]), "different_file")
        deadline = params["deadline_ns"]
    else:
        need(set(params) == {"spec"}, "wrong_params")
        spec = params["spec"]
        fixed = {k: v for k, v in spec.items() if k not in ("deadline_ns", "pixel")}
        need(json.dumps(fixed, sort_keys=True) == json.dumps(expected, sort_keys=True),
             "different_measurement")
        xy = spec["pixel"]
        box = expected["current_reference"]["region_xyxy_px"]
        if index % 2:
            need(type(xy) is list and len(xy) == 2 and all(
                type(v) in (int, float) and math.isfinite(v) and box[i] <= v < box[i+2]
                for i, v in enumerate(xy)), "bad_location")
        else:
            need(xy is None, "photo_first")
        deadline = spec["deadline_ns"]
    now = time.perf_counter_ns()
    need(type(deadline) is int and now < deadline <= now+30000000000, "deadline")
    return key, request


def serve(conn, index, expected, known, compiled, folder, bpy):
    conn.settimeout(8)
    raw = bytearray()
    while True:
        part = conn.recv(65536)
        need(part and len(part)+len(raw) <= 4*1024*1024, "request_size")
        raw.extend(part)
        if part.endswith(b"}"):
            try:
                json.loads(raw)
                break
            except ValueError:
                pass
    key, request = decode(raw, expected, known, index)
    start = time.perf_counter_ns()
    capture = StringIO()
    with redirect_stdout(capture):
        exec(compiled[key], {"bpy": bpy, "_owner_request": request})
    body = capture.getvalue()
    parsed = json.loads(body.removeprefix("HUMAN_EYE_BLENDER_MCP:"))
    need(parsed["id"] == request["id"] and parsed["protocol_version"] == "1.0", "bad_host_response")
    reply = encode(dict(status="success", result=dict(executed=True, result=body)))
    stop = time.perf_counter_ns()
    leaf = folder/("%02d" % index)
    leaf.mkdir()
    put(leaf/"REQUEST.json", request)
    (leaf/"RX.bin").write_bytes(reply)
    conn.sendall(reply)
    put(leaf/"SENT.json", dict(template=key, tx_bytes=len(raw), tx_sha256=sha(raw),
                               rx_bytes=len(reply), rx_sha256=sha(reply), elapsed_ns=stop-start,
                               ok="result" in parsed))


def main(root):
    import bpy

    plan = json.loads((root/"PLAN.json").read_bytes())
    source = plan["current"]
    checked(source)
    prefs = bpy.context.preferences.filepaths
    prefs.use_auto_save_temporary_files = False
    bpy.ops.wm.open_mainfile(filepath=source["path"], load_ui=False, use_scripts=False)

    def status():
        scene = bpy.context.scene
        need(not bpy.data.is_dirty and source["path"] == bpy.data.filepath, "file_changed")
        obj = scene.objects[plan["spec"]["current_reference"]["object_name"]]
        return dict(pid=os.getpid(), file=source["path"], frame=[scene.frame_current, scene.frame_subframe],
                    camera=scene.camera.name, scene=scene.session_uid, obj=obj.session_uid,
                    mesh=obj.data.session_uid, triangles=len(obj.data.loop_triangles),
                    auto_save=prefs.use_auto_save_temporary_files, dirty=bpy.data.is_dirty)

    programs, known = {}, {}
    for item in plan["templates"]:
        raw = checked(item["pin"])
        key = sha(raw)
        programs[key] = compile(raw, item["pin"]["path"], "exec", dont_inherit=True)
        known[key] = (item["command"], item["warm"])
    need(len(known) == 4 and plan["spec"]["op"] == MEASURE, "fixed_templates")
    before = status()
    put(root/"BEFORE.json", before)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(.05)
        sock.listen(1)
        count, end = 0, time.monotonic()+140
        put(root/"SETUP.tmp", dict(pid=os.getpid(), port=sock.getsockname()[1]))
        (root/"SETUP.tmp").rename(root/"READY.json")
        while not (root/"FINISH").exists():
            need(time.monotonic() < end, "expired")
            try:
                conn, peer = sock.accept()
            except socket.timeout:
                continue
            with conn:
                count += 1
                need(count <= 15 and peer[0] == "127.0.0.1", "budget")
                serve(conn, count, plan["spec"], known, programs, root, bpy)
    checked(source)
    after = status()
    need(before == after, "scene_changed")
    put(root/"AFTER.json", dict(**after, requests=count))


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
