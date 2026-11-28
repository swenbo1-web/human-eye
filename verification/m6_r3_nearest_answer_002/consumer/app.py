"""Login-backed app-server client and per-invocation tool isolation."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import tomllib

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
RAW = Path("D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002/consumer")
ROOT = RAW.parent
CLI = Path("C:/Users/Administrator/AppData/Local/Programs/OpenAI/Codex/bin/codex.exe")
PYTHON = Path("D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe")
PRECEDENT_039 = VERIFY / "m6_independent_pair_dual_spawn_039/job.py"
USER_CONFIG = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "config.toml"

MODEL = "gpt-5.6-sol"
EFFORT = "medium"
TOOL_CAP = 12
TURN_SECONDS = 600
NOW = time.perf_counter_ns
DENY_FEATURES = (
    "hooks", "apps", "memories", "multi_agent", "multi_agent_v2", "goals", "remote_plugin",
    "plugins", "shell_tool", "view_image", "browser_use", "browser_use_external",
    "browser_use_full_cdp_access", "computer_use", "in_app_browser", "image_generation",
    "code_mode", "code_mode_host", "skill_search", "tool_suggest", "workspace_dependencies",
    "standalone_web_search", "skill_mcp_dependency_install",
)


def need(check, message):
    if not check:
        raise ValueError(message)


def json_bytes(row):
    return json.dumps(row, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii") + b"\n"


def save(path, row):
    with Path(path).open("xb") as target:
        target.write(json_bytes(row))


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    p = Path(path).resolve(strict=True)
    with p.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    return dict(path=str(p), sha256=digest, bytes=p.stat().st_size)


def check(ref):
    actual = pin(ref["path"])
    need(all(actual[k] == ref[k] for k in ["sha256", "bytes"]), "identity changed")
    return Path(actual["path"])


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


def job_api():
    sys.path.insert(0, str(PRECEDENT_039.parent))
    try:
        return module("_nearest002_original_job", PRECEDENT_039)
    finally:
        sys.path.pop(0)


def env():
    """Remove alternate provider and attached Codex tool/agent context."""
    excluded = ("CODEX_THREAD", "CODEX_APP", "CODEX_AGENT", "CODEX_TASK", "CODEX_SESSION",
                "CODEX_API", "OPENAI_", "GEMINI_", "GOOGLE_API", "AGENT_LEARNING", "MCP_",
                "APP_TOOLS", "PYTHON")
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(excluded)
            and not re.search(r"(?:API[_-]?KEY|AUTH[_-]?TOKEN|ACCESS[_-]?TOKEN|CREDENTIAL|PASSWORD)$", k, re.I)}


def frozen_settings(workspace, relay_config=None):
    # Explicit invocation-only overrides. The standard ChatGPT auth provider can
    # use its managed login; shared auth bytes are neither opened nor copied.
    config = tomllib.loads(USER_CONFIG.read_text(encoding="utf8")) if USER_CONFIG.is_file() else {}
    settings = {
        "model": MODEL, "model_reasoning_effort": EFFORT, "service_tier": "default",
        "model_provider": "nearest_study_chatgpt", "forced_login_method": "chatgpt",
        "model_providers.nearest_study_chatgpt": {
            "name": "OpenAI", "wire_api": "responses", "requires_openai_auth": True,
            "supports_websockets": False, "base_url": "https://chatgpt.com/backend-api/codex",
        },
        "hide_agent_reasoning": True, "show_raw_agent_reasoning": False,
        "web_search": "disabled", "project_doc_max_bytes": 0, "notify": [],
        "sandbox_mode": "read-only", "approval_policy": "never",
        "skills.bundled.enabled": False, "skills.include_instructions": False,
        "memories.use_memories": False, "features.skip_host_skill_discovery": True,
    }
    settings.update({"features." + name: False for name in DENY_FEATURES})
    for name in config.get("mcp_servers", {}):
        need(re.fullmatch(r"[A-Za-z0-9_-]+", name) is not None, "MCP config key format")
        settings[f"mcp_servers.{name}.enabled"] = False
    if relay_config is not None:
        settings["mcp_servers.current_scene"] = {
            "command": str(PYTHON), "args": ["-I", "-B", "-X", "utf8", str(HERE / "relay.py"), str(relay_config)],
            "cwd": str(workspace), "required": True, "startup_timeout_sec": 90,
            "tool_timeout_sec": 45, "enabled_tools": ["human_eye_scene_observe", "get_scene_info", "get_object_info"],
        }
    return settings


def toml(value):
    if isinstance(value, dict):
        return "{" + ",".join(json.dumps(key) + "=" + toml(item) for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(toml(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=True)


def command(workspace, relay_config=None):
    arguments = [str(CLI), "--cd", str(workspace)]
    for key, value in frozen_settings(workspace, relay_config).items():
        arguments.extend(["-c", key + "=" + toml(value)])
    return arguments + ["app-server", "--listen", "stdio://"]


class App:
    def __init__(self, folder, workspace, relay_config=None):
        self.folder = Path(folder)
        self.command = command(workspace, relay_config)
        self.workspace = workspace
        self.job = self.process = self.writer = None
        self.threads = []
        self.messages = queue.Queue()
        self.next_id = 0
        self.began_ns = NOW()
        self.archive = self.folder / "app_protocol"
        self.archive.mkdir()
        save(self.archive / "COMMAND.json", self.command)

    def launch(self):
        api = job_api()
        self.job = api.Job()
        self.writer = (self.archive / "TX.jsonl").open("xb")
        self.process = subprocess.Popen(self.command, cwd=self.workspace, env=env(),
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
        # A CLI launch has no configured MCP child until it loads a connection.
        # Bind the process before the initialize request.
        api.checked(api.assign(self.job.handle, int(self.process._handle)))
        for stream, leaf, listen in ((self.process.stdout, "RX.jsonl", True),
                                     (self.process.stderr, "STDERR.bin", False)):
            thread = threading.Thread(target=self._read, args=(stream, leaf, listen), daemon=True)
            self.threads.append(thread)
            thread.start()
        hello = self.request("initialize", {
            "clientInfo": {"name": "geometry_task_host", "version": "1"},
            "capabilities": {"experimentalApi": True},
        }, timeout_s=40)
        self.send({"method": "initialized", "params": {}})
        return hello

    def _read(self, stream, leaf, listen):
        timing = self.archive / ("RX_TIMES.jsonl" if listen else "STDERR_TIMES.jsonl")
        with (self.archive / leaf).open("xb") as target, timing.open("xb") as clock:
            offset = 0
            for line in iter(stream.readline, b""):
                stamp = NOW()
                target.write(line)
                clock.write(json_bytes({"at_ns": stamp, "bytes": len(line), "offset": offset}))
                offset += len(line)
                if listen:
                    self.messages.put((stamp, line))
        if listen:
            self.messages.put((NOW(), None))

    def send(self, row):
        encoded = json_bytes(row)
        self.writer.write(encoded)
        sent_ns = NOW()
        self.process.stdin.write(encoded)
        self.process.stdin.flush()
        return sent_ns

    def read_before(self, deadline_ns):
        remaining = (deadline_ns - NOW()) / 1e9
        if remaining <= 0:
            raise TimeoutError("application reply deadline")
        try:
            stamp, line = self.messages.get(timeout=remaining)
        except queue.Empty as error:
            raise TimeoutError("application reply deadline") from error
        if line is None:
            raise EOFError("application closed protocol stdout")
        return stamp, json.loads(line)

    def send_request(self, method, params):
        self.next_id += 1
        request_id = self.next_id
        return request_id, self.send({"id": request_id, "method": method, "params": params})

    def request(self, method, params, *, timeout_s=30):
        request_id, began = self.send_request(method, params)
        deadline = began + int(timeout_s * 1e9)
        while True:
            _, row = self.read_before(deadline)
            self.reject_server_request(row)
            if row.get("id") == request_id:
                if "error" in row:
                    raise RuntimeError(method + " " + json.dumps(row["error"], ensure_ascii=False))
                return row["result"]

    def reject_server_request(self, row):
        if "method" in row and "id" in row:
            self.send({"id": row["id"], "error": {"code": -32601, "message": "No interactive action approved"}})
            raise RuntimeError("unexpected interactive server request: " + row["method"])

    def close(self):
        mark = NOW()
        forced = False
        if self.process is not None and self.process.stdin is not None:
            try:
                self.process.stdin.close()
            except OSError:
                pass
        try:
            if self.job is not None:
                until = time.monotonic() + 5
                while self.job.accounting()["active_processes"] and time.monotonic() < until:
                    time.sleep(.03)
                if self.job.accounting()["active_processes"]:
                    forced = True
                    self.job.kill()
            if self.process is not None:
                self.process.wait(timeout=5)
            if self.job is not None:
                until = time.monotonic() + 5
                while self.job.accounting()["active_processes"] and time.monotonic() < until:
                    time.sleep(.03)
                pids = self.job.pids()
            else:
                pids = None
        finally:
            if self.job is not None:
                self.job.close()
            if self.writer is not None:
                self.writer.close()
        for thread in self.threads:
            thread.join(timeout=2)
        return dict(forced=forced, pids=pids, exit_code=self.process.returncode if self.process else None,
                    readers_joined=all(not thread.is_alive() for thread in self.threads),
                    began_ns=mark, closed_ns=NOW())

