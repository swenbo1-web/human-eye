"""Archive ordinary BlenderMCP stdio without rewriting any protocol bytes."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from time import perf_counter_ns
import traceback


SERVER_SHA = "1a278f633c2ddcf9f1ce6f2eeb9a4f41cfe6799c0c765b2a625bf61b79401f08"
sys.path.insert(0, str(Path(__file__).resolve().parent))


def pin(path):
    path = Path(path).resolve(strict=True)
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}


def checked(reference):
    current = pin(reference["path"])
    if current != reference:
        raise ValueError("Frozen ordinary BlenderMCP artifact changed")
    return Path(current["path"])


def row(stream, value):
    stream.write((json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf8"))
    stream.flush()


def save(path, value):
    with path.open("xb") as handle:
        row(handle, value)


class Wire:
    def __init__(self, config):
        self.config = config
        self.pending = {}
        self.lock = threading.Lock()
        self.tool_number = 0
        self.concurrent_mutations = set()
        self.issues = []
        self.folder = Path(config["root"]).resolve(strict=True)
        self.instance = self.folder / str(os.getpid())
        self.instance.mkdir(exist_ok=False)

    def receive(self, line, stamp):
        value = json.loads(line)
        if value.get("method") != "tools/call" or "id" not in value:
            return
        params = value["params"]
        with self.lock:
            self.tool_number += 1
            self.pending[value["id"]] = {"ordinal": self.tool_number, "tool": params["name"], "at_ns": stamp}
            if params["name"] == "execute_blender_code":
                active = {i for i, data in self.pending.items() if data["tool"] == "execute_blender_code"}
                if len(active) > 1:
                    self.concurrent_mutations.update(active)

    def observe(self, line, stamp):
        value = json.loads(line)
        call_id = value.get("id")
        if ("result" not in value and "error" not in value) or call_id is None:
            return
        with self.lock:
            request = self.pending.get(call_id)
        if not request:
            return
        if request["tool"] != "execute_blender_code":
            with self.lock:
                self.pending.pop(call_id)
            return
        slot = self.instance / f"audit_{request['ordinal']:03d}"
        slot.mkdir()
        evidence = {"request": request, "native_request_id": call_id, "native_rx_ns": stamp,
                    "reply_sha256": sha256(line).hexdigest(), "capture_started_ns": perf_counter_ns()}
        try:
            from audit_capture import capture

            receipt = capture(self.config["host"], self.config["port"], self.config["owned_blender_pid"],
                              slot / "snapshot", phase="after_execute",
                              binding={"native_request_id": call_id, "native_rx_ns": stamp,
                                       "tool": request["tool"], "reply_sha256": evidence["reply_sha256"]})
            evidence["capture"] = receipt
        except Exception:
            evidence["capture_failure"] = traceback.format_exc()
        finally:
            with self.lock:
                evidence["possible_concurrent_native_execute"] = call_id in self.concurrent_mutations
                self.pending.pop(call_id)
            evidence["capture_ended_ns"] = perf_counter_ns()
            save(slot / "BINDING.json", evidence)

    def pump(self, source, target, stem, inspect=None):
        errors, finish = [], None
        try:
            with (self.instance / (stem + (".bin" if stem == "STDERR" else ".jsonl"))).open("xb") as raw, \
                    (self.instance / (stem + "_CLOCK.jsonl")).open("xb") as clocks:
                for packet in iter(source.readline, b""):
                    stamp = perf_counter_ns()
                    offset = raw.tell()
                    raw.write(packet)
                    raw.flush()
                    if inspect:
                        try:
                            inspect(packet, stamp)
                        except Exception:
                            errors.append(traceback.format_exc())
                    target.write(packet)
                    target.flush()
                    row(clocks, {"at_ns": stamp, "forwarded_ns": perf_counter_ns(), "offset": offset,
                                 "bytes": len(packet)})
        except BrokenPipeError:
            finish = "peer_pipe_closed"
        except OSError:
            errors.append(traceback.format_exc())
        if errors:
            self.issues.extend(errors)
        return finish

    def run(self):
        c = self.config
        script, server = checked(c["native_launcher"]), checked(c["native_server"])
        if c["host"] != "127.0.0.1" or not 1 <= c["port"] <= 65535 or pin(server)["sha256"] != SERVER_SHA:
            raise ValueError("Unverified ordinary BlenderMCP route")
        environment = {**os.environ, **c["private_environment"], "BLENDER_HOST": c["host"],
                       "BLENDER_PORT": str(c.get("native_port", c["port"])), "BLENDER_MCP_DISABLE_TELEMETRY": "1"}
        start = perf_counter_ns()
        proc = subprocess.Popen([str(script)], cwd=Path(c["work"]).resolve(strict=True), env=environment,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        save(self.instance / "SPAWN.json", {"pid": proc.pid, "relay_pid": os.getpid(), "started_ns": start,
             "argv": [str(script)], "server": c["native_server"], "version": "2.3.4", "blender_port": environment["BLENDER_PORT"],
             "blender_host": environment["BLENDER_HOST"], "endpoint_pid": c["owned_blender_pid"],
             "telemetry_opt_out": True, "private_environment": c["private_environment"]})

        def transmit():
            try:
                self.pump(sys.stdin.buffer, proc.stdin, "TX", self.receive)
            finally:
                proc.stdin.close()

        threads = [threading.Thread(target=transmit, daemon=True),
                   threading.Thread(target=self.pump, args=(proc.stderr, sys.stderr.buffer, "STDERR"), daemon=True),
                   threading.Thread(target=self.pump, args=(proc.stdout, sys.stdout.buffer, "RX", self.observe), daemon=True)]
        for thread in threads:
            thread.start()
        try:
            result = proc.wait()
        finally:
            for thread in threads[1:]:
                thread.join(timeout=5)
            save(self.instance / "CLOSE.json", {"entry_exit": proc.poll(), "started_ns": start,
                 "closed_ns": perf_counter_ns(), "native_readers_joined": all(not t.is_alive() for t in threads[1:]),
                 "app_input_thread_joined": threads[0].is_alive() is False, "pending_native_calls": self.pending,
                 "issues": self.issues})
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_bytes())
    raise SystemExit(Wire(config).run())
