"""Exercise both relay conditions against the same real, private X3 scene."""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import traceback

from relay import OBSERVE, PINS, PREFIX, ROOT, SOURCE, pin, read, require, save

HERE = Path(__file__).resolve().parent
RAW = ROOT / "relay"
SOURCE_002 = HERE.parents[1] / "m6_plugin_nearest_entry_002/qualify/engineering.py"
PLAN_002 = ROOT.parent / "M6-PLUGIN-NEAREST-ENTRY-002/qualify/PLAN.json"
SHORT = "human_eye_surface_nearest"
EXPLICIT = "qualification-003-explicit"
e_spec = importlib.util.spec_from_file_location("guidance_002_engineering", SOURCE_002)
e = importlib.util.module_from_spec(e_spec)
sys.modules[e_spec.name] = e
e_spec.loader.exec_module(e)


def wire(folder, arm):
    names = ("CLIENT_TX", "SERVICE_TX", "SERVICE_RX", "CLIENT_RX")
    streams = {name.lower(): (folder / f"{name}.bin").read_bytes() for name in names}
    clocks = e.entries(folder / "CLOCKS.jsonl")
    rows = {direction: [] for direction in streams}
    offsets = dict.fromkeys(streams, 0)
    for row in clocks:
        key = row["direction"]
        offset = offsets[key]
        require(row["offset"] == offset and row["sequence"] == len(rows[key]) + 1 and row["nbytes"] > 0,
                "missing or overlapping raw packet")
        end = offset + row["nbytes"]
        rows[key].append((row, streams[key][offset:end]))
        offsets[key] = end
    require(all(offsets[key] == len(value) for key, value in streams.items()), "incomplete clock coverage")
    require(streams["client_tx"] == streams["service_tx"], "relay changed client request bytes")
    for (i, inp), (o, out) in zip(rows["client_tx"], rows["service_tx"], strict=True):
        require(inp == out and i["at_ns"] <= o["at_ns"] and i["id"] == o["id"]
                and i["method"] == o["method"] and not i["modified"] and not o["modified"],
                "request clocks or byte records have diverged")
    changed = []
    for (i, inp), (o, out) in zip(rows["service_rx"], rows["client_rx"], strict=True):
        require(i["at_ns"] <= o["at_ns"] and i["id"] == o["id"] and i["method"] == o["method"],
                "response clocks or identities have diverged")
        if inp == out:
            require(not o["modified"], "marked unchanged bytes as changed")
            continue
        require(arm == "B" and i["method"] == "tools/list" and o["modified"], "noncatalog response was modified")
        original, rendered = json.loads(inp), json.loads(out)
        old = next(tool for tool in original["result"]["tools"] if tool["name"] == OBSERVE)
        new = next(tool for tool in rendered["result"]["tools"] if tool["name"] == OBSERVE)
        require(new["description"] == PREFIX + old["description"], "description differs from frozen prefix")
        new["description"] = old["description"]
        require(rendered == original and len(out) == len(inp) + len(PREFIX) and out.replace(PREFIX.encode(), b"", 1) == inp,
                "B changed additional catalog bytes")
        changed.append(o["id"])
    require(len(changed) == int(arm == "B"), "wrong count of catalog modifications")
    return {"requests": len(rows["client_tx"]), "responses": len(rows["client_rx"]), "changed_catalog_ids": changed,
            "files": [pin(folder / f"{name}.bin") for name in names] + [pin(folder / "CLOCKS.jsonl")]}


class Client(e.Client):
    def __init__(self, folder, host, install, arm):
        super().__init__(None, folder, host, install, False)
        self.variant = arm

    def start(self):
        cfg = self.folder / "CONFIG.json"
        save(cfg, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
                   "project_root": self.arm["site_packages"], "state_file": str(self.folder / "STATE.json"),
                   "audit_file": str(self.audit), "quad_size": 128, "max_sessions": 4, "request_budget_s": 30.0,
                   "expected_identity": {"source_sha256": self.arm["source_sha256"]},
                   "blender": {"host": self.host.host, "port": self.host.port, "timeout_s": 30.0}})
        command = [sys.executable, "-I", "-B", str(HERE / "relay.py"), "--arm", self.variant,
                   "--audit-dir", str(self.folder / "business_relay"), "--service-config", str(cfg)]
        self.stderr = (self.folder / "STDIO.stderr").open("xb")
        self.worker = subprocess.Popen(command, cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=self.stderr, creationflags=subprocess.CREATE_NO_WINDOW)
        save(self.folder / "LAUNCH.json", {"argv": command, "popen_pid": self.worker.pid, "config": pin(cfg)})
        self.handles["wrapper"] = e.win.OwnedProcess(self.worker.pid, os.getpid(), sys.executable)
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.reader.start()

    def open(self):
        self.start()
        init = self.rpc("initialize", "initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                        "clientInfo": {"name": ROOT.name, "version": "1"}})
        hello = init["reply"]["result"]["_meta"]["human_eye"]
        constructor, = [row for row in e.entries(self.audit) if row.get("measurement_scope") == "service_constructor_only"]
        require(hello["source_sha256"] == SOURCE and hello["distribution_version"] == "9.7.2+k049ne002"
                and hello["production_mode"] is True and constructor["identity_check"]["compatible"]
                and constructor["identity_check"]["actual"]["source_sha256"] == SOURCE,
                "actual production initialization identity diverges")
        self.archive_dir, = (self.folder / "business_relay").glob("relay_*")
        launch = read(self.archive_dir / "LAUNCH.json")
        relay_pid, launch_pid, self.pid = launch["relay_pid"], launch["service_pid"], constructor["pid"]
        base_python = sys._base_executable
        self.handles["relay"] = self.handles["wrapper"] if relay_pid == self.worker.pid else e.win.OwnedProcess(
            relay_pid, self.worker.pid, base_python)
        self.handles["launcher"] = e.win.OwnedProcess(launch_pid, relay_pid, self.arm["command_prefix"][0])
        self.handles["service"] = self.handles["launcher"] if launch_pid == self.pid else e.win.OwnedProcess(
            self.pid, launch_pid, base_python)
        self.rpc("initialized", "notifications/initialized", notification=True)
        catalog = self.rpc("catalog", "tools/list")
        return catalog["reply"]["result"]["tools"], {
            "handshake": hello, "server_constructor": constructor, "actual_backend_launch": pin(self.archive_dir / "LAUNCH.json")}

    def close(self):
        handles = self.handles
        # The prior client implements the same EOF/process wait path. It expects
        # wrapper and service labels, so collect the additional handles before its final verification.
        try:
            if self.worker is None:
                return {"clean": False}
            self.worker.stdin.close()
            forced = False
            try:
                code = self.worker.wait(timeout=12)
            except subprocess.TimeoutExpired:
                forced = True
                self.worker.terminate()
                code = self.worker.wait(timeout=12)
            self.reader.join(timeout=4)
            evidence = {key: item.final() for key, item in handles.items()}
            result = {"exit_code": code, "forced": forced, "processes": evidence, "reader_joined": not self.reader.is_alive(),
                      "clean": code == 0 and not forced and not self.reader.is_alive()
                      and set(evidence) == {"wrapper", "relay", "launcher", "service"}
                      and all(v["wait_result"] == v["exit_code"] == 0 for v in evidence.values())}
            save(self.folder / "CLOSE.json", result)
            return result
        finally:
            if self.stderr:
                self.stderr.close()
            for handle in set(handles.values()):
                handle.release()


def lane(out, host, install, variant, expected):
    client = Client(out, host, install, variant)
    result = {"status": "fail", "arm": variant}
    try:
        catalog, identity = client.open()
        result.update(catalog=catalog, identity=identity)
        require(set(tool["name"] for tool in catalog) == e.ORDINARY | {SHORT} and len(catalog) == 6,
                "wrong six-tool catalog")
        focal = {"name": expected["focal"]}
        replies = {
            "short": client.tool("short", SHORT, {"target": focal}),
            "ordinary": client.tool("ordinary", OBSERVE, e.near(focal, EXPLICIT)),
            "bad_selector": client.tool("bad_selector", OBSERVE, {
                "query": {"mode": "surface_nearest", "focal_id": expected["focal"]}, "include_image": False,
                "session_id": EXPLICIT}),
            "missing_target": client.tool("missing_target", SHORT, {"target": {"name": "pne003_deliberately_absent_mesh"}}),
            "invalid_rpc": client.rpc("invalid_rpc", "tools/list", []),
            "ping": client.rpc("ping", "ping"),
        }
        for label in ("short", "ordinary"):
            e.closest(replies[label], expected, install)
        e.same(replies["short"], replies["ordinary"], "short/ordinary same geometry")
        e.reject(replies["bad_selector"], "query accepts only mode")
        e.reject(replies["missing_target"])
        e.reject(replies["invalid_rpc"], "params must be an object")
        require(e.decoded(replies["ping"]) == {}, "post-error ping failed")
        traces, observations = client.traces()
        sessions = {}
        for label in ("short", "ordinary", "bad_selector", "missing_target"):
            rec = replies[label]
            trace = traces[rec["id"]]
            require(trace["annotations"]["delivery"] == "stdio_write_completed", "no production write receipt")
            if label in ("short", "ordinary"):
                data = e.body(rec)
                require(data["trace_id"] == trace["trace_id"], "unbound real result")
                session = observations[trace["request_id"]]["session_id"]
                require(trace["correlation"]["session_id"] == session, "unbound production session")
                sessions[label] = session
        require(sessions["ordinary"] == EXPLICIT and sessions["short"].startswith("mcp-")
                and sessions["short"] != sessions["ordinary"], "relay changed default or explicit session")
        result.update(status="pass", replies=replies, sessions=sessions, production_audit=pin(client.audit))
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["close"] = client.close()
            require(result["close"]["clean"], "relay and backend did not close normally")
            result["backend_relay"] = pin(client.archive_dir / "RESULT.json")
            require(read(client.archive_dir / "RESULT.json")["clean"], "backend relay recorded a failure")
            result["wire"] = wire(client.archive_dir, variant)
        except Exception:
            result.update(status="fail", closure_or_protocol_failure=traceback.format_exc())
        save(out / "RESULT.json", result)
    return result


def run(stage):
    require(stage.resolve().is_relative_to(RAW.resolve()), "qualification artifact location must be private")
    stage.mkdir(exist_ok=False, parents=True)
    install = e.install(PINS)
    require(install["source_sha256"] == SOURCE, "not the fixed 002 backend")
    fixture = read(PLAN_002)["cases"]["X3"]
    asset = pin(e.check(fixture["asset"]))
    e.check(fixture["native"])
    gui, _ = e.prior.api()
    gui.PRIVATE, gui.CYCLE = RAW, ROOT.name
    gui.ASSET_SHAS = {asset["sha256"]: "X3"}
    support = {name: pin(e.check(value)) for name, value in read(e.SUPPORT)["support"].items()}
    receipt = {"status": "fail", "model_turns": 0, "relay_source": pin(HERE / "relay.py"),
               "qualification_source": pin(Path(__file__)), "installation": pin(PINS), "engine_source": SOURCE,
               "fixture": {"asset": asset, "native": fixture["native"]}, "lanes": {}}
    owner = None
    try:
        access = {"cycle_id": ROOT.name, "status": "available", "token": secrets.token_hex(16)}
        owner = gui.Owned(stage / "native", asset, support, access)
        before = e.snapshot(owner, "BEFORE", stage, fixture)
        completed = {}
        for variant in ("A", "B"):
            answer = lane(stage / variant, owner, install, variant, fixture)
            receipt["lanes"][variant] = pin(stage / variant / "RESULT.json")
            require(answer["status"] == "pass", "real lane failed: " + variant)
            completed[variant] = answer
        left, right = completed["A"], completed["B"]
        restored = deepcopy(right["catalog"])
        tool = next(x for x in restored if x["name"] == OBSERVE)
        original = next(x for x in left["catalog"] if x["name"] == OBSERVE)
        require(tool["description"] == PREFIX + original["description"], "wrong catalog treatment")
        tool["description"] = original["description"]
        require(restored == left["catalog"], "unexpected difference between tool catalogs")
        for label in left["replies"]:
            e.same(left["replies"][label], right["replies"][label], label)
        after = e.snapshot(owner, "AFTER", stage, fixture)
        require({k: v for k, v in before.items() if k != "resident"}
                == {k: v for k, v in after.items() if k != "resident"}, "native geometry/scene changed")
        receipt.update(status="pass", one_exact_catalog_prefix=True, business_byte_parity=True,
                       all_inbound_bytes_unchanged=True, before=pin(stage / "BEFORE.json"), after=pin(stage / "AFTER.json"))
    except Exception:
        receipt["failure"] = traceback.format_exc()
    finally:
        if owner is not None:
            try:
                close = owner.close()
                receipt["host_close"] = close
                require(close["status"] == "pass" and close["process_reaped"] and close["forced"] is None
                        and close["released_port"]["any_listener"] is False and close["source_unchanged"]
                        and close["owned_copy_unchanged"], "owned Blender did not close safely")
            except Exception:
                receipt.update(status="fail", host_close_failure=traceback.format_exc())
        save(stage / "RESULT.json", receipt)
    print(json.dumps(pin(stage / "RESULT.json")), flush=True)
    return receipt["status"] == "pass"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=RAW / "qualification_001")
    raise SystemExit(0 if run(parser.parse_args().out) else 1)
