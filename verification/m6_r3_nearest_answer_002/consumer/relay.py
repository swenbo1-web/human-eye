"""Private narrow MCP forwarding to the unmodified ordinary Human Eye entry and Blender reads."""
from __future__ import annotations

import argparse
import json
import msvcrt
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import NOW, check, env, json_bytes, need, pin, read, save

OBSERVE = "human_eye_scene_observe"
NATIVE = (
    {"name": "get_scene_info", "description": "Get information about the current Blender scene and its objects.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "get_object_info", "description": "Get information about a named object in the current Blender scene.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"],
                     "additionalProperties": False}},
)
TOOLS = frozenset([OBSERVE, *(row["name"] for row in NATIVE)])
PRIVATE_FIELDS = frozenset({"runtime_source_sha256", "runtime_build_id", "runtime_identity", "implementation_revision",
                            "distribution_version", "source_file_count", "source_sha256", "build_id",
                            "installation_path", "project_root", "blender_filepath"})
PATH = re.compile(r"(?i)(?:[A-Z]:[\\/]|(?:^|\s)/mnt/)[^\r\n\t\"<>]+")
HEX_TAG = re.compile(r"(?i)sha256:[0-9a-f]{64}")


def clean(value):
    if isinstance(value, dict):
        return {key: clean(body) for key, body in value.items() if key not in PRIVATE_FIELDS and key != "_meta"}
    if isinstance(value, list):
        return [clean(body) for body in value]
    if isinstance(value, str):
        return HEX_TAG.sub("[source]", PATH.sub("[local path]", value))
    return value


def available_catalog(records):
    only, = [row for row in records if row.get("name") == OBSERVE]
    # Description and argument schema are the actual tool catalog's entry.
    rows = [{key: only[key] for key in ("name", "description", "inputSchema")}, *NATIVE]
    need({row["name"] for row in rows} == TOOLS, "unexpected tool exposure")
    return rows


def tool_result(body):
    if body.get("isError"):
        return public_failure("The current scene could not supply that read. Check the query and object names.")
    value = clean(body)
    for block in value.get("content", []):
        if block.get("type") == "text":
            try:
                decoded = json.loads(block["text"])
            except json.JSONDecodeError:
                continue
            block["text"] = json.dumps(clean(decoded), separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return value


def public_failure(text):
    return {"content": [{"type": "text", "text": text}], "isError": True}


def spend(folder, deadline_ns, cap):
    if NOW() >= deadline_ns:
        return False
    # Every connection within a slot shares one on-disk call counter.
    with (folder / "call_counter.txt").open("r+b", buffering=0) as f:
        msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        try:
            f.seek(0)
            prior = int(f.read().decode("ascii"))
            if prior >= cap:
                return False
            f.seek(0)
            f.write(f"{prior + 1:04d}\n".encode("ascii"))
            f.truncate()
            return True
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


class Relay:
    def __init__(self, config):
        self.config = config
        self.base = Path(config["slot"])
        self.folder = self.base / f"scene_link_{os.getpid()}"
        self.folder.mkdir()
        self.service = None
        self.catalog = None
        self.began_ns = NOW()
        self.records = []

    def start(self):
        arm = self.config["installed"]
        check(arm["binding"])
        config = self.config["service_config"]
        need(config["blender"]["host"] == "127.0.0.1" and config["observe_on_prompt"] is False,
             "unexpected endpoint or hook")
        private = self.folder / "service.json"
        config = {**config, "state_file": str(self.folder / "STATE.json"),
                  "audit_file": str(self.folder / "AUDIT.jsonl")}
        save(private, config)
        self.err = (self.folder / "ORDINARY_SERVICE.stderr.bin").open("xb")
        service_env = env()
        service_env.update({key: "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                                                  "NUMEXPR_NUM_THREADS")})
        self.service = subprocess.Popen([*arm["command_prefix"], "serve", "--config", str(private)],
                                        cwd=self.folder, env=service_env, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=self.err,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
        save(self.folder / "SPAWN.json", dict(pid=self.service.pid, at_ns=NOW(), config=pin(private)))

    def ordinary(self, req, directory):
        packet = json_bytes(req)
        (directory / "ORDINARY_TX.bin").write_bytes(packet)
        start = NOW()
        self.service.stdin.write(packet)
        self.service.stdin.flush()
        if "id" not in req:
            return None, dict(first_write_ns=start, reply_complete_ns=None, tx_bytes=len(packet), rx_bytes=0)
        raw = self.service.stdout.readline()
        arrival = NOW()
        (directory / "ORDINARY_RX.bin").write_bytes(raw)
        need(raw, "ordinary stdio ended")
        reply = json.loads(raw)
        need(reply.get("id") == req["id"], "ordinary reply id")
        return reply, dict(first_write_ns=start, reply_complete_ns=arrival, tx_bytes=len(packet), rx_bytes=len(raw))

    def native(self, req, directory):
        packet = json.dumps({"type": req["name"], "params": req.get("arguments", {})},
                            ensure_ascii=True, allow_nan=False).encode("ascii")
        (directory / "BLENDER_TX.bin").write_bytes(packet)
        began = NOW()
        end = began + 30_000_000_000
        source = self.config["service_config"]["blender"]
        response = bytearray()
        status = None
        try:
            with socket.create_connection((source["host"], source["port"]), timeout=30) as conn:
                conn.sendall(packet)
                while True:
                    remaining = (end - NOW()) / 1e9
                    need(remaining > 0, "native read deadline")
                    conn.settimeout(remaining)
                    data = conn.recv(65536)
                    need(data, "native read ended early")
                    response.extend(data)
                    need(len(response) <= 4 * 1024 * 1024, "native read size")
                    try:
                        value = json.loads(response)
                    except ValueError:
                        continue
                    status = value.get("status")
                    need(status == "success", "native read rejected")
                    content = {"content": [{"type": "text", "text": json.dumps(clean(value.get("result")),
                               separators=(",", ":"), ensure_ascii=False, allow_nan=False)}]}
                    break
        finally:
            (directory / "BLENDER_RX.bin").write_bytes(response)
        return content, dict(first_write_ns=began, reply_complete_ns=NOW(), tx_bytes=len(packet),
                             rx_bytes=len(response), native_status=status)

    def handle(self, request, folder):
        method = request.get("method")
        if method == "initialize":
            reply, timing = self.ordinary(request, folder)
            identity = reply["result"]["_meta"]["human_eye"]
            arm = self.config["installed"]
            need(identity["source_sha256"] == arm["source_sha256"]
                 and identity["distribution_version"] == arm["version"]
                 and identity["source_file_count"] == arm["source_file_count"]
                 and identity["production_mode"] is True, "installed service identity changed")
            save(folder / "IDENTITY.json", identity)
            body = clean(reply["result"])
            body["serverInfo"] = {"name": "current_scene", "version": "1"}
            return body, timing
        if method == "notifications/initialized":
            return self.ordinary(request, folder)
        if method == "tools/list":
            if self.catalog is None:
                reply, timing = self.ordinary(request, folder)
                self.catalog = available_catalog(reply["result"]["tools"])
                save(self.folder / "CATALOG.json", self.catalog)
            else:
                timing = None
            return {"tools": self.catalog}, timing
        if method == "tools/call":
            args = request.get("params", {})
            name = args.get("name")
            arguments = args.get("arguments", {})
            begin = self.base / "FIRST_PROMPT_MARK.json"
            if (name not in TOOLS or type(arguments) is not dict or not begin.is_file()
                    or not spend(self.base, read(begin)["deadline_ns"], self.config["tool_cap"])):
                return public_failure("That current-scene read is unavailable in this session."), None
            if name == OBSERVE:
                reply, timing = self.ordinary(request, folder)
                return tool_result(reply.get("result", {"isError": True})), timing
            if not ((name == "get_scene_info" and not arguments) or
                    (name == "get_object_info" and set(arguments) == {"name"}
                     and type(arguments["name"]) is str and 0 < len(arguments["name"]) <= 300)):
                return public_failure("The native read accepts the current scene or a valid object name."), None
            return self.native(args, folder)
        if method == "ping":
            return {}, None
        if method in ("resources/list", "resources/templates/list", "prompts/list"):
            key = {"resources/list": "resources", "resources/templates/list": "resourceTemplates",
                   "prompts/list": "prompts"}[method]
            return {key: []}, None
        return None, None

    def run(self):
        self.start()
        for index, raw in enumerate(sys.stdin.buffer, 1):
            received = NOW()
            folder = self.folder / f"rpc_{index:03d}"
            folder.mkdir()
            (folder / "RELAY_TX.bin").write_bytes(raw)
            request = json.loads(raw)
            failure = None
            timing = None
            try:
                answer, timing = self.handle(request, folder)
                if "id" not in request:
                    encoded = b""
                elif answer is None:
                    encoded = json_bytes({"jsonrpc": "2.0", "id": request["id"],
                                          "error": {"code": -32601, "message": "Method unavailable"}})
                else:
                    encoded = json_bytes({"jsonrpc": "2.0", "id": request["id"], "result": answer})
            except BaseException:
                failure = traceback.format_exc()
                encoded = json_bytes({"jsonrpc": "2.0", "id": request["id"], "error": {
                    "code": -32000, "message": "Current scene read failed"}}) if "id" in request else b""
            before_write = NOW()
            if encoded:
                sys.stdout.buffer.write(encoded)
                sys.stdout.buffer.flush()
            sent = NOW()
            (folder / "RELAY_RX.bin").write_bytes(encoded)
            record = dict(method=request.get("method"), name=request.get("params", {}).get("name"),
                          monotonic_received_ns=received, monotonic_before_write_ns=before_write,
                          monotonic_sent_ns=sent, ordinary=timing, failed=failure is not None)
            if failure is not None:
                record["private_error"] = failure
            save(folder / "TIMING.json", record)
            self.records.append(record)

    def close(self):
        closed = NOW()
        forced = False
        if self.service is not None:
            try:
                self.service.stdin.close()
            except OSError:
                pass
            try:
                self.service.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.service.terminate()
                self.service.wait(timeout=5)
                forced = True
        if hasattr(self, "err"):
            self.err.close()
        save(self.folder / "CLOSE.json", dict(begin_ns=self.began_ns, close_begin_ns=closed, end_ns=NOW(),
             service_process=self.service.pid if self.service else None,
             service_exit_code=self.service.returncode if self.service else None,
             relay_pid=os.getpid(), forced=forced, count=len(self.records)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    cfg = read(parser.parse_args().config)
    relay = Relay(cfg)
    try:
        relay.run()
    finally:
        relay.close()


if __name__ == "__main__":
    main()

