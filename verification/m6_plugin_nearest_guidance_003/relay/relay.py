"""Forward ordinary 002 stdio, with one exact prefixed string in condition B."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from time import perf_counter_ns
import traceback


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-GUIDANCE-003")
PINS = ROOT.parent / "M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json"
PINS_SHA256 = "10b9f9f70c0d83d517ed064f1971015a661ae5aeaf64bef82b26602865b08f0f"
SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
PREFIX = ("For the nearest surfaces to one named mesh across the scene, call "
          "human_eye_surface_nearest with target.name (target.id for a directory ID). ")
OBSERVE = "human_eye_scene_observe"
DIRECTIONS = ("client_tx", "service_tx", "service_rx", "client_rx")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def pin(path):
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest(path)}


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(value, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")


def packet(data):
    try:
        value = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def message_key(value):
    return (type(value), value) if type(value) in (str, int) else None


def production_config(path):
    require(digest(PINS) == PINS_SHA256, "002 installation receipt changed")
    previous = read(PINS)
    arm = previous["arm"]
    config = read(path)
    require(arm["version"] == "9.7.2+k049ne002" and arm["source_sha256"] == SOURCE,
            "unexpected candidate identity")
    require(digest(Path(arm["command_prefix"][-1])) == previous["launcher"]["sha256"],
            "controlled launcher changed")
    require(digest(Path(arm["binding"]["path"])) == arm["binding"]["sha256"],
            "controlled binding changed")
    require(config["expected_identity"]["source_sha256"] == SOURCE
            and Path(config["project_root"]).resolve() == Path(arm["site_packages"]).resolve()
            and config["observe_on_prompt"] is False and config["blender"]["host"] == "127.0.0.1",
            "service endpoint is not the isolated ordinary 002 configuration")
    for key in ("audit_file", "state_file"):
        require(Path(config[key]).resolve().is_relative_to(path.parent), f"nonprivate {key}")
    return [*arm["command_prefix"], "serve", "--config", str(path)]


def with_guidance(data, response):
    tools = response.get("result", {}).get("tools")
    if tools is None:
        return data
    observe, = [row for row in tools if row["name"] == OBSERVE]
    description = observe["description"]
    encodings = {json.dumps(description, ensure_ascii=ascii_only).encode("utf-8")
                 for ascii_only in (True, False)}
    offsets = [data.index(encoded) for encoded in encodings if data.count(encoded) == 1]
    require(len(offsets) == 1, "cannot bind the one original JSON description token")
    insertion = offsets[0] + 1
    changed = data[:insertion] + PREFIX.encode("ascii") + data[insertion:]
    observe["description"] = PREFIX + description
    require(json.loads(changed) == response, "unexpected catalog change")
    return changed


class Relay:
    def __init__(self, folder, arm):
        self.folder, self.arm = folder, arm
        self.lock = threading.Lock()
        self.pending, self.errors = {}, []
        self.sequence = dict.fromkeys(DIRECTIONS, 0)
        self.offset = dict.fromkeys(DIRECTIONS, 0)
        self.catalog_changes = 0
        self.logs = {direction: (folder / (direction.upper() + ".bin")).open("xb")
                     for direction in DIRECTIONS}
        self.clocks = (folder / "CLOCKS.jsonl").open("x", encoding="utf-8", newline="\n")

    def archive(self, direction, data, at_ns, message_id, method, modified=False):
        with self.lock:
            self.logs[direction].write(data)
            self.logs[direction].flush()
            self.sequence[direction] += 1
            row = {"direction": direction, "sequence": self.sequence[direction],
                   "offset": self.offset[direction], "nbytes": len(data), "at_ns": at_ns,
                   "id": message_id, "method": method, "modified": modified}
            self.offset[direction] += len(data)
            self.clocks.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            self.clocks.flush()

    def forward_input(self, client_input, service_input):
        try:
            with service_input:
                for data in client_input:
                    received = perf_counter_ns()
                    req = packet(data)
                    method, message_id = req.get("method"), req.get("id")
                    key = message_key(message_id)
                    if isinstance(method, str) and key is not None:
                        with self.lock:
                            self.pending[key] = method
                    self.archive("client_tx", data, received, message_id, method)
                    forwarded = perf_counter_ns()
                    service_input.write(data)
                    service_input.flush()
                    self.archive("service_tx", data, forwarded, message_id, method)
        except Exception:
            self.errors.append({"stage": "client_to_service", "error": traceback.format_exc()})

    def forward_output(self, service_output, client_output):
        with service_output:
            for data in service_output:
                received = perf_counter_ns()
                obj = packet(data)
                message_id = obj.get("id")
                with self.lock:
                    method = self.pending.pop(message_key(message_id), None) if "method" not in obj else obj["method"]
                self.archive("service_rx", data, received, message_id, method)
                output = with_guidance(data, obj) if self.arm == "B" and method == "tools/list" else data
                modified = output != data
                self.catalog_changes += modified
                sent = perf_counter_ns()
                client_output.write(output)
                client_output.flush()
                self.archive("client_rx", output, sent, message_id, method, modified)

    def run(self, command, service_config):
        with (self.folder / "SERVICE.stderr").open("xb") as stderr:
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "HUMAN_EYE_"))}
            begin = perf_counter_ns()
            service = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
                                       cwd=service_config.parent, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                launch = {"relay_pid": os.getpid(), "relay_parent_pid": os.getppid(),
                          "service_pid": service.pid, "argv": command, "config": pin(service_config),
                          "arm": self.arm, "engine_source": SOURCE, "pins": pin(PINS), "start_ns": begin}
                save(self.folder / "LAUNCH.json", launch)
                stdin = threading.Thread(target=self.forward_input, args=(sys.stdin.buffer, service.stdin), daemon=True)
                stdin.start()
                try:
                    self.forward_output(service.stdout, sys.stdout.buffer)
                except Exception:
                    self.errors.append({"stage": "service_to_client", "error": traceback.format_exc()})
                forced = False
                try:
                    code = service.wait(timeout=8 if not self.errors else 1)
                except subprocess.TimeoutExpired:
                    forced = True
                    service.kill()
                    code = service.wait(timeout=8)
                stdin.join(timeout=2)
                clean = code == 0 and not forced and not stdin.is_alive() and not self.errors
                save(self.folder / "RESULT.json", {
                    **launch, "service_exit_code": code, "forced": forced, "clean": clean,
                    "stdin_thread_joined": not stdin.is_alive(), "errors": self.errors,
                    "catalog_changes": self.catalog_changes, "packets": self.sequence, "end_ns": perf_counter_ns(),
                })
                return clean
            finally:
                if service.poll() is None:
                    service.kill()
                    service.wait(timeout=8)
                for stream in (*self.logs.values(), self.clocks):
                    stream.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=("A", "B"), required=True)
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--service-config", type=Path, required=True)
    args = parser.parse_args()
    cfg, folder = args.service_config.resolve(), args.audit_dir.resolve()
    require(all(path.is_relative_to(ROOT.resolve()) for path in (cfg, folder)),
            "relay accepts only this private run")
    command = production_config(cfg)
    path = folder / f"relay_{os.getpid()}"
    path.mkdir(parents=True, exist_ok=False)
    return 0 if Relay(path, args.arm).run(command, cfg) else 1


if __name__ == "__main__":
    raise SystemExit(main())
