"""Zero-model R2 control through the unchanged public relay and ordinary Blender."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import queue
import secrets
import subprocess
import sys
import threading
import time
import traceback

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
OLD = VERIFY / "m6_r3_nearest_answer_002/consumer"
sys.path.insert(0, str(OLD))
from app import NOW, PYTHON, TOOL_CAP, check, env, job_api, json_bytes, need, pin, read, save
from relay import OBSERVE, TOOLS, tool_result
import run as previous

CYCLE = "M6-R3-NEAREST-ANSWER-002-R2"
ROOT = Path("D:/HumanEye/runs") / CYCLE
INITIAL = ROOT / "relay_check"
RAW = INITIAL / "settled_001"
FIXTURE = ROOT.parent / "M6-R3-NEAREST-ANSWER-002-R1/fixture"
PROMPT = ROOT / "PREFLIGHT_PROMPT.json"
SOURCE_SHA = {
    "A": "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c",
    "B": "3cbff5e191efcd7ef58c9e154afd2780e64615f2e2637c25075b4d8dd8473be6",
}
DENIED = "read_current_scene_label"


class Client:
    def __init__(self, folder):
        self.folder = folder
        self.job = None
        self.process = None
        self.reader = None
        self.stdio_error = None
        self.stream = queue.Queue()
        self.send_count = 0
        self.attempts = {}

    def start(self, path):
        api = job_api()
        self.job = api.Job()
        self.stdio_error = (self.folder / "RELAY.stderr.bin").open("xb")
        command = [str(PYTHON), "-I", "-B", "-X", "utf8", str(OLD / "relay.py"), str(path)]
        self.process = subprocess.Popen(command, cwd=self.folder, env=env(), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=self.stdio_error,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
        api.checked(api.assign(self.job.handle, int(self.process._handle)))
        self.reader = threading.Thread(target=self.read_stream, daemon=True)
        self.reader.start()
        save(self.folder / "LAUNCH.json", {"pid": self.process.pid, "command": command, "monotonic_ns": NOW()})

    def read_stream(self):
        with (self.folder / "RELAY_ACTUAL_RX.jsonl").open("xb") as archive:
            for line in self.process.stdout:
                archive.write(line)
                self.stream.put((NOW(), line))
        self.stream.put((NOW(), None))

    def request(self, name, method, params, *, notify=False):
        self.send_count += 1
        packet = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            packet["id"] = self.send_count
        if len(self.attempts) == 0:
            self.writer = (self.folder / "RELAY_ACTUAL_TX.jsonl").open("xb")
        raw = json_bytes(packet)
        self.writer.write(raw)
        self.writer.flush()
        started = NOW()
        info = {"send_index": self.send_count, "first_write_ns": started, "request": packet}
        self.attempts[name] = info
        self.process.stdin.write(raw)
        self.process.stdin.flush()
        if notify:
            return None
        received, line = self.stream.get(timeout=45)
        need(line is not None, "original relay ended before matching response")
        reply = json.loads(line)
        need(reply.get("id") == packet["id"], "original relay response id differs")
        info.update(complete_receive_ns=received, response_bytes=len(line), reply=reply)
        return reply

    def close(self):
        forced = False
        code = None
        owned_remaining = None
        pids_before_wait = None
        start = NOW()
        try:
            if self.process is not None:
                if self.process.stdin is not None:
                    self.process.stdin.close()
                try:
                    code = self.process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    self.job.kill()
                    forced = True
                    code = self.process.wait(timeout=8)
                pids_before_wait = self.job.pids()
                until = NOW() + 5_000_000_000
                while self.job.accounting()["active_processes"] and NOW() < until:
                    time.sleep(.025)
                owned_remaining = self.job.pids()
            if self.reader is not None:
                self.reader.join(timeout=5)
        finally:
            if hasattr(self, "writer"):
                self.writer.close()
            if self.stdio_error is not None:
                self.stdio_error.close()
            if self.job is not None:
                self.job.close()
        return {"status": "pass" if code == 0 and not forced and owned_remaining == [] and
                self.reader is not None and not self.reader.is_alive() else "fail",
                "exit_code": code, "forced": forced, "pids_before_wait": pids_before_wait,
                "owned_remaining": owned_remaining, "elapsed_ns": NOW() - start}


def public_body(packet):
    result = packet["result"]
    need(not result.get("isError"), "unexpected tool rejection")
    text, = [item["text"] for item in result["content"] if item["type"] == "text"]
    return json.loads(text)


def check_snap(snapshot, fixture, frame):
    observed = snapshot["geometry"]
    need(set(observed) == set(fixture["geometry"]) and
         all(all(observed[name][key] == val for key, val in expected.items())
             for name, expected in fixture["geometry"].items()) and
         snapshot["scale"] == fixture["scale"] and snapshot["frame"] == frame and
         snapshot["subframe"] == fixture["subframe"], "actual private native geometry differs")


def verify_wires(folder, arm, client, expected_port, proposal, accepted):
    link, = folder.glob("scene_link_*")
    binding = read(link / "service.json")
    need(binding["blender"] == {"host": "127.0.0.1", "port": expected_port, "timeout_s": 30.0} and
         binding["request_budget_s"] == 30.0 and binding["observe_on_prompt"] is False and
         binding["expected_identity"]["source_sha256"] == SOURCE_SHA[arm], "private service binding drift")
    identity_path = link / "rpc_001/IDENTITY.json"
    observed_identity = read(identity_path)
    need(observed_identity["source_sha256"] == SOURCE_SHA[arm] and
         observed_identity["production_mode"] is True, "installed runtime identity changed")
    close = read(link / "CLOSE.json")
    need(close["service_exit_code"] == 0 and close["forced"] is False and
         close["count"] == client.send_count, "original relay or ordinary runtime closure differs")
    findings = {}
    for name, info in client.attempts.items():
        rpc = link / f"rpc_{info['send_index']:03}"
        need(read(rpc / "RELAY_TX.bin") == info["request"], "actual relay input differs")
        if "reply" in info:
            need(read(rpc / "RELAY_RX.bin") == info["reply"], "actual relay output differs")
        findings[name] = {"tx": pin(rpc / "RELAY_TX.bin"), "rx": pin(rpc / "RELAY_RX.bin"),
                          "timing": pin(rpc / "TIMING.json")}
        if name in ("surface_nearest_minimal", "surface_nearest_extra_focal_id"):
            actual = read(rpc / "ORDINARY_RX.bin")
            need(read(rpc / "ORDINARY_TX.bin") == info["request"] and
                 tool_result(actual.get("result", {"isError": True})) == info["reply"]["result"],
                 "request or public sanitization differs from real ordinary wire")
            findings[name].update(ordinary_tx=pin(rpc / "ORDINARY_TX.bin"), ordinary_rx=pin(rpc / "ORDINARY_RX.bin"))
            if name == "surface_nearest_extra_focal_id":
                result = actual.get("result", {})
                decoded = json.loads(result["content"][0]["text"])
                args = info["request"]["params"]["arguments"]
                expected_invalid = deepcopy(proposal)
                expected_invalid["query"]["focal_id"] = proposal["query"]["objects"][0]["name"]
                need(args == expected_invalid and result.get("isError") and
                     decoded["error"] == "surface_nearest query accepts only mode and optionally one object selector" and
                     decoded["executed"] is False and decoded["host_mutation_started"] is False,
                     "ordinary runtime did not reject the one-field query change")
                findings[name]["ordinary_rejection"] = decoded
        elif name in ("get_scene_info", "get_object_info"):
            need(not (rpc / "ORDINARY_TX.bin").exists(), "native call entered ordinary stdio unexpectedly")
            need(read(rpc / "BLENDER_TX.bin")["type"] == name and
                 read(rpc / "BLENDER_RX.bin")["status"] == "success", "native read not bound")
            findings[name].update(blender_tx=pin(rpc / "BLENDER_TX.bin"), blender_rx=pin(rpc / "BLENDER_RX.bin"))
        elif name == "disallowed":
            need(not (rpc / "BLENDER_TX.bin").exists() and not (rpc / "ORDINARY_TX.bin").exists() and
                 read(rpc / "TIMING.json")["ordinary"] is None, "disallowed tool routed downstream")
    trace_id = accepted["trace_id"]
    rows = [json.loads(line) for line in (link / "AUDIT.jsonl").read_bytes().splitlines()]
    audit, = [row for row in rows if row.get("event") == "request_trace" and
              row.get("trace", {}).get("trace_id") == trace_id]
    need(audit["identity_check"]["actual"]["source_sha256"] == SOURCE_SHA[arm] and
         audit["identity_check"]["compatible"] is True and
         str(audit["trace"]["annotations"]["mcp_request_id"])
         == str(client.attempts["surface_nearest_minimal"]["request"]["id"]),
         "ordinary surface trace not bound to exact reply")
    need(read(link / "rpc_004/ORDINARY_TX.bin")["params"]["arguments"] == proposal,
         "frozen minimal args not sent unchanged")
    need((folder / "call_counter.txt").read_text(encoding="ascii").strip() == "0004",
         "only four allowlisted tool attempts should consume relay budget")
    return {"identity": pin(identity_path), "close": pin(link / "CLOSE.json"), "trace_id": trace_id,
            "ordinary_process_pid": audit["pid"], "ordinary_audit": pin(link / "AUDIT.jsonl"), "wire": findings}


def one(folder, arm, manifest, apis, asset, source, truth, proposal, window, old_catalog):
    folder.mkdir()
    prior, gui, support = apis
    record = {"arm": arm, "status": "fail", "model_turns": 0}
    host = client = None
    before = None
    port = None
    accepted = None
    try:
        installed = previous.installed(manifest)
        need(installed["source_sha256"] == SOURCE_SHA[arm], "unexpected installed source")
        host = gui.Owned(folder / "native", asset, support, window)
        port = host.port
        before = prior.loadsnap(host, "BEFORE", folder)
        check_snap(before, source, source["frame"])
        cfg = previous.service_link(folder, host, installed)
        save(folder / "FIRST_PROMPT_MARK.json", {"start_ns": NOW(), "deadline_ns": NOW() + 120_000_000_000,
                                                  "scope": "synthetic state marker for zero-model relay controller"})
        client = Client(folder)
        client.start(cfg)
        client.request("initialize", "initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                       "clientInfo": {"name": "private_geometry_control", "version": "1"}})
        client.request("initialized", "notifications/initialized", {}, notify=True)
        listing = client.request("tools/list", "tools/list", {})["result"]["tools"]
        catalog = {row["name"]: row for row in listing}
        need(set(catalog) == TOOLS and catalog == old_catalog, "actual catalog changed")
        schema = catalog[OBSERVE]["inputSchema"]
        nearest_rule, = [row for row in schema["allOf"]
                         if row.get("if", {}).get("properties", {}).get("query", {}).get("properties", {})
                         .get("mode", {}).get("const") == "surface_nearest"]
        required = nearest_rule["then"]["required"]
        need("session_id" in required and "include_image" in required and
             "query" in nearest_rule["if"]["required"], "unexpected observe schema requirements")
        record["catalog"] = {"names": sorted(catalog), "observe_required": required}
        request = lambda label, tool, arguments: client.request(label, "tools/call", {"name": tool, "arguments": arguments})
        accepted = public_body(request("surface_nearest_minimal", OBSERVE, proposal))
        need(accepted["result_kind"] == "surface_nearest" and accepted["status"] == "complete" and
             accepted["focal"]["name"] == truth["focal"] and
             [x["name"] for x in accepted["nearest_objects"]] == truth["nearest_all"] and
             accepted["distance_m"] == truth["distance_m"] and
             accepted["coverage"]["targets_excluding_focal"] == truth["expected_other_objects"] and
             accepted["coverage"]["unresolved"] == 0 and
             all(x["witness_status"] == "measured" for x in accepted["best_known_evidence"]),
             "actual nearest, distance, or measured evidence differs from frozen geometry")
        bad = deepcopy(proposal)
        bad["query"]["focal_id"] = truth["focal"]
        need(request("surface_nearest_extra_focal_id", OBSERVE, bad)["result"].get("isError") is True,
             "ordinary runtime accepted R1's extra query field")
        native_scene = public_body(request("get_scene_info", "get_scene_info", {}))
        need({x["name"] for x in native_scene["objects"]} == set(source["geometry"]),
             "native scene read points to a different object set")
        native_object = public_body(request("get_object_info", "get_object_info", {"name": truth["focal"]}))
        need(native_object["name"] == truth["focal"] and native_object["type"] == "MESH",
             "native named read points to a different object")
        need(request("disallowed", DENIED, {})["result"].get("isError") is True,
             "unregistered control did not reject")
        record["checks"] = "all visible tool/schema assertions passed"
    except BaseException:
        record["failure"] = traceback.format_exc()
    finally:
        if client is not None:
            try:
                record["relay_close"] = client.close()
                need(record["relay_close"]["status"] == "pass", "owned relay job did not close")
                if "checks" in record:
                    record["wire_check"] = verify_wires(folder, arm, client, port, proposal, accepted)
                save(folder / "REQUEST_SUMMARY.json", client.attempts)
            except BaseException:
                record["relay_close_or_binding_failure"] = traceback.format_exc()
        if host is not None:
            try:
                after = prior.loadsnap(host, "AFTER", folder)
                check_snap(after, source, source["frame"])
                need(before is not None and prior.geokey(before) == prior.geokey(after), "scene changed")
                record["native_bound_and_unchanged"] = True
            except BaseException:
                record["scene_failure"] = traceback.format_exc()
            finally:
                try:
                    record["GUI_close"] = host.close()
                    need(record["GUI_close"]["status"] == "pass" and
                         not record["GUI_close"]["released_port"]["any_listener"], "private GUI unreleased")
                except BaseException:
                    record["GUI_close_failure"] = traceback.format_exc()
    if ("wire_check" in record and record.get("native_bound_and_unchanged") and
            record["GUI_close"]["status"] == "pass" and all("failure" not in key for key in record)):
        record["status"] = "pass"
    save(folder / "RESULT.json", record)
    return record


def main():
    RAW.mkdir(parents=True, exist_ok=False)
    root_receipt = {"status": "fail", "arms": {}, "model_turns": 0,
                    "scope": "Original relay and real private Blender. Codex app-server permissions tested separately.",
                    "source": pin(__file__), "original_relay": pin(OLD / "relay.py"),
                    "initial_scaffold_receipt": pin(INITIAL / "RESULT.json"),
                    "initial_scaffold_source": pin(INITIAL / "initial_controller.py"),
                    "recovery": "Wait up to five seconds for the owned Job to settle after clean child exit. "
                                "Attribute the flat ordinary schema-error response by its exact request delta."}
    try:
        frozen = read(FIXTURE / "FREEZE.json")
        for key in ("asset", "public_spec", "driver_truth", "native_readback"):
            check(frozen[key])
        spec = read(PROMPT)
        public = read(frozen["public_spec"]["path"])
        source = read(frozen["native_readback"]["path"])
        truth = read(frozen["driver_truth"]["path"])
        asset = pin(check(spec["asset"]))
        proposal = spec["example_arguments"]
        need(asset == pin(check(public["asset"])) and public["focal"] == spec["focal"] == truth["focal"]
             and proposal == {"session_id": "anchor_probe", "include_image": False, "response_detail": "full",
                              "query": {"mode": "surface_nearest", "objects": [{"name": public["focal"]}]}},
             "the frozen public minimal example changed")
        need(truth["rounded_mm"] not in spec["prompt"] and
             not any(name in spec["prompt"] for name in truth["nearest_all"]), "private calibration answer in prompt")
        root_receipt.update(prompt=pin(PROMPT), fixture=pin(FIXTURE / "FREEZE.json"), asset=asset)
        prior, gui, _, _, support = previous.geometry_settings()
        gui.PRIVATE, gui.CYCLE, gui.ASSET_SHAS = RAW, CYCLE, {asset["sha256"]: "preflight"}
        catalog = read(previous.CATALOG_SMOKE / "COMMON_CATALOG.json")
        window = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16),
                  "controller": "standalone zero-model relay custody"}
        for arm, manifest in (("A", previous.A), ("B", previous.B)):
            result = one(RAW / arm, arm, manifest, (prior, gui, support), asset, source, truth, proposal, window, catalog)
            root_receipt["arms"][arm] = {"status": result["status"], "receipt": pin(RAW / arm / "RESULT.json")}
            if result["status"] != "pass":
                break
        need(len(root_receipt["arms"]) == 2 and
             all(row["status"] == "pass" for row in root_receipt["arms"].values()),
             "standalone two-arm controls did not completely pass")
        root_receipt["status"] = "pass"
    except BaseException:
        root_receipt["failure"] = traceback.format_exc()
    save(RAW / "RESULT.json", root_receipt)
    print(root_receipt)
    return root_receipt["status"] == "pass"


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
