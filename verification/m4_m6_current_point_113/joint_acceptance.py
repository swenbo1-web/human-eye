"""Run review_current in one clean private Blender and one M6 production stdio.

Operator-only verification. Arguments are a trusted local deployment plan,
its expected SHA-256, and a new absolute local output directory. No old
profile, historical asset, target pixel or write capability is supplied.
"""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import joint
from joint_fixture import (CAPTURE, MEASURE, REFINE, checked, decode, encode,
                           need, path_hash, put, sha)

SESSION = "current-read-only-113"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def pin(p):
    raw = p.read_bytes()
    return dict(path=str(p.resolve(strict=True)), bytes=len(raw), sha256=sha(raw))


def copy_pin(item, dest):
    with dest.open("xb") as stream:
        stream.write(checked(item))
    return pin(dest)


def make_plan(root, plan, current, site):
    work = copy_pin(current["source"], root/"input.blend")
    (root/"delivery").mkdir()
    cfg = {k: current[k] for k in ("object_name", "frame", "geometry_sha256", "appearance_sha256",
                                   "units_m", "skin_material_slots")}
    cfg.update(region_xyxy_px=plan["region"], views={})
    for role, view in current["views"].items():
        need(role in ("front", "oblique") and view.get("crop") is None, "uncropped_required")
        cfg["views"][role] = dict(file=copy_pin(view["file"], root/(role+".png")),
                                  **{k: view[k] for k in ("world_camera", "scale", "full_resolution")})
    spec = dict(session_id=SESSION, registration={}, output_root=str(root/"delivery"),
                armed_input=work["path"], expected_input_sha256=work["sha256"],
                op=MEASURE, current_reference=cfg)
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost
    host = BlenderMCPHost(site, port=12345)
    templates, known = [], {}
    try:
        host.enable_local_refine(current_reference=True)
        for index in (1, 2, 6, 7):
            command = CAPTURE if index <= 5 else REFINE
            warm = index in (2, 7)
            host._resident_ready = host._local_refine_ready = warm
            deadline = time.perf_counter_ns()+10_000_000_000
            if command == CAPTURE:
                params = dict(document_path_sha256=path_hash(work["path"]), deadline_ns=deadline)
            else:
                params = dict(spec=dict(spec, pixel=plan["region"][:2] if warm else None, deadline_ns=deadline))
            code = host._code(command, params, "a"*32)
            lines = code.split("\n")
            lines[1] = "_request = _owner_request"
            template = "\n".join(lines).encode()
            compile(template, "<installation>", "exec", dont_inherit=True)
            name = root/("template-%02d.txt" % index)
            name.write_bytes(template)
            known[sha(template)] = command, warm
            templates.append(dict(command=command, warm=warm, pin=pin(name)))
            outer = encode(dict(type="execute_code", params=dict(code=code)))
            need(decode(outer, spec, known, index)[0] == sha(template), "header_preflight")
    finally:
        host.close()
    result = dict(current=work, spec=spec, templates=templates, owner=plan["binding"],
                  fixture=pin(HERE/"joint_fixture.py"), example=pin(HERE/"joint.py"),
                  launcher=pin(Path(__file__).resolve()))
    put(root/"PLAN.json", result)
    return result


def stop(proc, dest):
    forced = False
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        forced = True
        proc.terminate()
        proc.wait(timeout=10)
    put(dest, dict(pid=proc.pid, exit_code=proc.returncode, forced=forced))
    need(not forced and proc.returncode == 0, "unclean_exit")


@contextmanager
def blender(root, binary, fixture):
    checked(binary)
    checked(fixture)
    cmd = [binary["path"], "--background", "--factory-startup", "--disable-autoexec",
           "--python-exit-code", "17", "--python", fixture["path"], "--", str(root)]
    with (root/"BLENDER.log").open("xb") as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=FLAGS, cwd=root)
        try:
            deadline = time.monotonic()+45
            while not (root/"READY.json").is_file():
                need(proc.poll() is None and time.monotonic() < deadline, "blender_start")
                time.sleep(.03)
            ready = json.loads((root/"READY.json").read_bytes())
            need(ready["pid"] == proc.pid, "different_blender")
            yield ready["port"]
        finally:
            (root/"FINISH").touch(exist_ok=False)
            stop(proc, root/"BLENDER_CLOSED.json")


@contextmanager
def stdio(root, install, plan, port):
    spec = plan["spec"]
    config = dict(schema_version="1.0", enabled=True, observe_on_prompt=False,
                  project_root=install["installation"], expected_identity=dict(source_sha256=install["source_sha256"]),
                  state_file=str(root/"STATE.json"), audit_file=str(root/"AUDIT.jsonl"),
                  request_budget_s=25., blender=dict(host="127.0.0.1", port=port, timeout_s=20.),
                  local_refine=dict(workspace=str(root), input_blend=spec["armed_input"],
                                    input_sha256=spec["expected_input_sha256"], output_root=spec["output_root"],
                                    registration={}, session_id=SESSION, current_reference=spec["current_reference"]))
    put(root/"OWNER.json", config)
    cmd = [sys.executable, "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server",
           "--config", str(root/"OWNER.json")]
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONHOME", "PYTHONPATH")}
    env.update(PYTHONNOUSERSITE="1")
    packets = queue.Queue()
    entries = []
    with (root/"STDERR.log").open("xb") as log:
        proc = subprocess.Popen(cmd, env=env, cwd=install["installation"], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=log, creationflags=FLAGS)

        def read():
            for raw in proc.stdout:
                packets.put(raw)
            packets.put(None)

        thread = threading.Thread(target=read, daemon=True)
        thread.start()

        def rpc(method, params):
            number = len(entries)+1
            tx = encode(dict(jsonrpc="2.0", id=number, method=method, params=params))+b"\n"
            start = time.perf_counter_ns()
            proc.stdin.write(tx)
            proc.stdin.flush()
            rx = packets.get(timeout=32)
            elapsed = time.perf_counter_ns()-start
            need(rx is not None, "no_reply")
            item = json.loads(rx)
            need(item["id"] == number, "different_request")
            saved = rx
            record = dict(id=number, elapsed_ns=elapsed, tx=sha(tx), rx=sha(rx), tx_size=len(tx), rx_size=len(rx))
            # Archive repeated PNG payloads once while retaining exact wire reconstruction.
            if method == "tools/call" and "result" in item:
                blocks = item["result"]["content"]
                if len(blocks) == 2:
                    img = blocks[1]
                    need(img["type"] == "image" and img["mimeType"] == "image/png", "png_required")
                    payload = img["data"].encode("ascii")
                    file = spec["current_reference"]["views"]["front"]["file"]
                    need(base64.b64decode(payload, validate=True) == checked(file)
                         and rx.count(payload) == 1, "unrecognized_image")
                    saved = rx.replace(payload, b"<ORIGINAL_PNG_BASE64>")
                    record["png"] = file
            folder = root/("rpc-%02d" % number)
            folder.mkdir()
            (folder/"TX.bin").write_bytes(tx)
            (folder/"RX.bin").write_bytes(saved)
            entries.append(record)
            need("result" in item, "protocol_refusal")
            return item["result"]

        try:
            identity = rpc("initialize", dict(protocolVersion="2025-03-26", capabilities={},
                                              clientInfo=dict(name="current-owner", version="1")))["_meta"]["human_eye"]
            need(identity["source_sha256"] == install["source_sha256"]
                 and identity["source_kind"] == "installed_distribution"
                 and identity["distribution_version"] == install["version"], "different_service")
            catalog = rpc("tools/list", {})["tools"]
            tools = {t["name"]: t for t in catalog}
            need("human_eye_transform" not in tools and MEASURE in json.dumps(tools["human_eye_local_refine"]),
                 "not_current_only")

            def call_tool(name, args):
                need(name == "human_eye_local_refine" and args["op"] == MEASURE
                     and args["session_id"] == SESSION and len(entries) < 12, "not_measurement")
                return rpc("tools/call", dict(name=name, arguments=args))

            yield call_tool
        finally:
            proc.stdin.close()
            stop(proc, root/"M6_CLOSED.json")
            thread.join(timeout=3)
            need(not thread.is_alive() and packets.get(timeout=1) is None, "no_eof")
            proc.stdout.close()
            put(root/"WIRE.json", dict(eof=True, records=entries))


def run(source_plan, expected_sha, root):
    start = time.perf_counter()
    need(sys.flags.isolated and sys.dont_write_bytecode and root.is_absolute(), "private_python_required")
    raw = source_plan.read_bytes()
    need(sha(raw) == expected_sha, "plan_changed")
    deployment = json.loads(raw)
    spec, current = joint._method(deployment["binding"], deployment["region"])
    install = json.loads(checked(spec["installation"]))
    site = Path(install["installation"]).resolve(strict=True)
    for item in install["members"]:
        p = (site/item["path"]).resolve(strict=True)
        need(p.is_relative_to(site) and sha(p.read_bytes()) == item["sha256"], "source_changed")
    sys.path.insert(0, str(site))
    joint._check_site(spec)
    root.mkdir(exist_ok=False)
    plan = make_plan(root, deployment, current, site)
    with blender(root, deployment["blender"], plan["fixture"]) as port:
        with stdio(root, install, plan, port) as call_tool:
            begin = time.perf_counter()
            answer = joint.review_current(
                binding_pin=plan["owner"], current_file=Path(plan["current"]["path"]),
                host_port=port, session_id=SESSION, call_tool=call_tool, out=root/"m4_actual",
                region_xyxy_px=deployment["region"], include_profile=True)
            elapsed = time.perf_counter()-begin
            put(root/"PROFILE.json", answer)
            need(answer["status"] == "confirmed_current_point" and
                 answer["profile"]["status"] == "five_current_points" and answer["writes"] == 0,
                 "expected_complete_development_profile")
    checked(plan["current"])
    checked(current["source"])
    need(not (root/"STATE.json").exists() and not list((root/"delivery").iterdir()), "unexpected_files")
    print(json.dumps(dict(ready=True, seconds=time.perf_counter()-start, review_seconds=elapsed,
                          result=pin(root/"PROFILE.json"), source=install["source_sha256"])))


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]).resolve())
