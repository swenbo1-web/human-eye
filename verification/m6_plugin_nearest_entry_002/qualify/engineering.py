"""Qualify the ordinary and dedicated 049 production stdio tools directly."""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction
import importlib.util
import json
import os
from pathlib import Path
import queue
import secrets
import subprocess
import sys
import threading
from time import perf_counter_ns as now
import traceback


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
CYCLE = "M6-PLUGIN-NEAREST-ENTRY-002"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "qualify"
BASE = ROOT.parent / "M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json"
BASE_SHA = "d30196668038e72c1315c5f9a36825c2197b06a283006244e701594217622567"
BASE_SOURCE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
FIXTURE_ROOT = ROOT.parent / "M6-PLUGIN-FIRST-ANSWER-001/fixtures"
GUI = ROOT.parent / "M6-041-KERNEL-HOOK/s1/s1.py"
SUPPORT = ROOT.parent / "M6-R3-PAIR-PARALLEL-001/serial/PLAN_02.json"
WINDOWS = VERIFY / "m6_r3_final_replacement_049/g60_b02/g60_windows.py"
STATUS = "human_eye_connection_status"
OBSERVE = "human_eye_scene_observe"
NEAREST = "human_eye_surface_nearest"
RELATIONS = "human_eye_spatial_relations"
ARM_TWIST = "human_eye_arm_twist_observe"
ORDINARY = {STATUS, OBSERVE, ARM_TWIST, "human_eye_transform", "human_eye_clearance_segment"}
SPECIAL = {NEAREST, RELATIONS}
EXPLICIT = "engineering-explicit-session"
EDIT_NAME = "Sima_173"
DELTA_Z = Fraction(1, 64)
MISSING = "pne002_deliberately_absent_mesh"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


prior = load("_pne002_gui", GUI)
win = load("_pne002_windows", WINDOWS)
pin, read, need = prior.pin, prior.read, prior.need


def check(ref):
    source = Path(ref["path"]).resolve(strict=True)
    want = {key: ref[key] for key in ("bytes", "sha256")}
    actual = pin(source)
    need(all(actual[k] == v for k, v in want.items()), f"frozen input changed: {source}")
    return source


def save(path, value):
    path = path.resolve()
    need(path.is_relative_to(RAW.resolve()), "evidence output outside qualification")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")
    return pin(path)


def install(path):
    record = read(path)
    arm = dict(record["arm"])
    binding_ref = arm.get("binding", record.get("binding"))
    binding = read(check(binding_ref))
    files = binding["source_files"]
    for row in files:
        src = Path(arm["site_packages"]) / row["path"]
        need(pin(src)["sha256"] == row["sha256"], f"installed source mismatch: {src}")
    entry = Path(arm["command_prefix"][-1])
    need(pin(entry)["sha256"] == binding["launcher_sha256"], "launcher source mismatch")
    identity = binding["identity"]
    need(identity["source_sha256"] == arm["source_sha256"]
         and identity["distribution_version"] == arm["version"], "source identity drift")
    return {**arm, "source_file_count": len(files), "pin": pin(path), "launcher": pin(entry)}


def freeze(path):
    fixture_lock = FIXTURE_ROOT / "recovery_001/FREEZE.json"
    truth = read(check(read(fixture_lock)["truth"]))
    cases = {row["case_id"]: row for row in truth["cases"] if row["case_id"] in ("X3", "C2")}
    for case in cases.values():
        check(case["asset"])
        check(case["native"])
    x3 = cases["X3"]
    src = read(check(x3["native"]))["objects"]
    heights = {n: {Fraction(v[2]) for v in rows["vertices_world"]} for n, rows in src.items()}
    need(all(len(v) == 1 for v in heights.values()) and x3["nearest_all"] == [EDIT_NAME, "Tera_536"],
         "edit oracle isn't the fixed flat X3 tie")
    z = {k: next(iter(v)) for k, v in heights.items()}
    z[EDIT_NAME] += DELTA_Z
    gaps = {n: abs(h-z[x3["focal"]]) for n, h in z.items() if n != x3["focal"]}
    new_best = min(gaps.values())
    truth_edit = {"object": EDIT_NAME, "delta_z": str(DELTA_Z),
                  "winners": sorted(n for n, d in gaps.items() if d == new_best),
                  "distance_m": float(new_best), "exact_m": str(new_best)}
    need(truth_edit["winners"] == [EDIT_NAME] and truth_edit["distance_m"] != x3["distance_m"],
         "edit does not independently change winner and distance")
    for ref in read(SUPPORT)["support"].values():
        check(ref)
    need(pin(BASE)["sha256"] == BASE_SHA, "unexpected baseline bundle")
    return save(path, {"contract": "46d0de208e2d3c7798f7819ffdbb4c46c550ac62", "baseline": pin(BASE),
                       "fixture_lock": pin(fixture_lock), "truth": read(fixture_lock)["truth"],
                       "cases": cases, "edited_X3": truth_edit,
                       "read_only_except_native_QA_edit_on_owned_copy": True, "model_turns": 0,
                       "request_deadline_s": 30.0,
                       "sources": [pin(file) for file in (Path(__file__), GUI, SUPPORT, WINDOWS)]})


def entries(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


class Client:
    def __init__(self, transport, folder, host, arm, dedicated):
        self.worker = self.reader = self.stderr = None
        self.handles = {}
        self.archive = []
        self.seq = 0
        self.queue = queue.Queue()
        self.folder, self.host, self.arm, self.dedicated = folder, host, arm, dedicated
        self.transport = transport
        self.audit = folder / "AUDIT.jsonl"
        folder.mkdir()

    def start(self):
        cfg = self.folder / "CONFIG.json"
        save(cfg, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
                   "project_root": self.arm["site_packages"], "state_file": str(self.folder / "STATE.json"),
                   "audit_file": str(self.audit), "quad_size": 128, "max_sessions": 4,
                   "request_budget_s": 30.0, "expected_identity": {"source_sha256": self.arm["source_sha256"]},
                   "blender": {"host": self.host.host, "port": self.host.port, "timeout_s": 30.0}})
        prefix = self.arm["command_prefix"]
        command = [*prefix, "serve", "--config", str(cfg)]
        if self.dedicated:
            command.append("--spatial-task-only")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("HUMAN_EYE_", "PYTHON"))}
        env.update({k: "1" for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")})
        self.stderr = (self.folder / "STDIO.stderr").open("xb")
        self.worker = subprocess.Popen(command, cwd=self.folder, env=env, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=self.stderr,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
        save(self.folder / "LAUNCH.json", {"argv": command, "launcher": self.arm["launcher"],
                   "wrapper_pid": self.worker.pid, "config": pin(cfg), "no_intermediary_relay": True})
        self.handles["wrapper"] = win.OwnedProcess(self.worker.pid, os.getpid(), prefix[0])
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.reader.start()

    def receive(self):
        with self.worker.stdout:
            for line in self.worker.stdout:
                self.queue.put((now(), line))
        self.queue.put((now(), None))

    def rpc(self, label, method, params=None, *, notification=False):
        self.seq += 1
        key = f"{self.seq:03}"
        request = {"jsonrpc": "2.0", "method": method}
        if not notification:
            request["id"] = key
        if params is not None:
            request["params"] = params
        folder = self.folder / (key + "_" + label)
        folder.mkdir()
        tx = folder / "TX.bin"
        data = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        tx.write_bytes(data)
        started = now()
        self.worker.stdin.write(data)
        self.worker.stdin.flush()
        if notification:
            return None
        received, raw = self.queue.get(timeout=45)
        need(raw, "direct stdio closed before reply")
        rx = folder / "RX.bin"
        rx.write_bytes(raw)
        reply = json.loads(raw)
        need(reply["id"] == key, "direct request/response mismatch")
        rec = {"id": key, "label": label, "tx": pin(tx), "rx": pin(rx), "reply": reply,
               "write_ns": started, "read_ns": received}
        self.archive.append(rec)
        return rec

    def open(self):
        self.start()
        init = self.rpc("initialize", "initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                         "clientInfo": {"name": CYCLE, "version": "1"}})
        hello = init["reply"]["result"]["_meta"]["human_eye"]
        source = self.arm["source_sha256"]
        need(hello["source_sha256"] == source and hello["distribution_version"] == self.arm["version"]
             and hello["source_file_count"] == self.arm["source_file_count"] and hello["production_mode"] is True,
             "wrong direct service handshake")
        start, = [e for e in entries(self.audit) if e.get("measurement_scope") == "service_constructor_only"]
        need(start["identity_check"]["compatible"] and start["identity_check"]["actual"]["source_sha256"] == source,
             "launcher handshake not supported by process evidence")
        self.pid = start["pid"]
        self.handles["service"] = self.handles["wrapper"] if self.pid == self.worker.pid else win.OwnedProcess(
            self.pid, self.worker.pid, sys._base_executable)
        self.rpc("initialized", "notifications/initialized", notification=True)
        listing = self.rpc("catalog", "tools/list")["reply"]["result"]["tools"]
        return listing, {"handshake": hello, "runtime_constructor": start, "service_pid": self.pid}

    def tool(self, label, name, args):
        return self.rpc(label, "tools/call", {"name": name, "arguments": args})

    def close(self):
        evidence, forced, code = {}, False, None
        try:
            if self.worker is not None:
                try:
                    self.worker.stdin.close()
                except OSError:
                    pass
                try:
                    code = self.worker.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    forced = True
                    self.worker.terminate()
                    code = self.worker.wait(timeout=10)
                if self.reader:
                    self.reader.join(timeout=3)
                evidence = {key: handle.final() for key, handle in self.handles.items()}
        finally:
            if self.stderr:
                self.stderr.close()
            for handle in set(self.handles.values()):
                handle.release()
        return save(self.folder / "CLOSE.json", {"exit_code": code, "forced": forced, "processes": evidence,
                    "reader_joined": self.reader is not None and not self.reader.is_alive(),
                    "clean": code == 0 and not forced and self.reader is not None and not self.reader.is_alive()
                    and set(evidence) == {"wrapper", "service"}
                    and all(v["wait_result"] == v["exit_code"] == 0 for v in evidence.values())})

    def traces(self):
        traces, observations = {}, {}
        for row in entries(self.audit):
            if row.get("event") == "request_trace":
                trace = row["trace"]
                key = trace["annotations"].get("mcp_request_id")
                if key is not None:
                    need(key not in traces and row["pid"] == trace["pid"] == self.pid, "mixed process or request traces")
                    need(row["identity_check"]["compatible"]
                         and row["identity_check"]["actual"]["source_sha256"] == self.arm["source_sha256"],
                         "runtime source changed while serving")
                    traces[key] = trace
            if row.get("event") == "observe":
                observations[row["request_id"]] = row
        return traces, observations


def decoded(rec):
    reply = rec["reply"]
    if "error" in reply:
        return {"rpc_error": reply["error"]}
    value = deepcopy(reply["result"])
    if "content" in value:
        block, = value["content"]
        need(block["type"] == "text", "read-only fixture returned unexpected image or other content")
        block["text"] = json.loads(block["text"])
    return value


def body(rec):
    return decoded(rec)["content"][0]["text"]


def normalize(rec):
    value = decoded(rec)
    if "content" not in value:
        return value
    metadata = value["content"][0]["text"]
    metadata.pop("trace_id", None)
    # Only these per-install/runtime receipt fields can differ. All geometry,
    # coverage, witnesses, read-only and error fields stay in the comparison.
    if "binding" in metadata:
        metadata["binding"].pop("runtime_source_sha256", None)
    identity = metadata.get("runtime_identity")
    if identity:
        for key in ("source_sha256", "build_id", "distribution_version"):
            identity.pop(key, None)
    if rec["label"] == "status":
        metadata.pop("state_file", None)
    return value


def same(left, right, label):
    a, b = normalize(left), normalize(right)
    if a != b:
        raise ValueError("public parity failed: " + label)


def ok(rec):
    need(decoded(rec).get("isError") is False, "expected successful read: " + rec["label"])


def reject(rec, marker=None):
    value = decoded(rec)
    need(value.get("isError") is True or "rpc_error" in value, "expected rejection: " + rec["label"])
    if marker is not None:
        need(marker in json.dumps(value), "different expected rejection: " + rec["label"])


def near(selector, session=EXPLICIT):
    return {"query": {"mode": "surface_nearest", "objects": [selector]},
            "include_image": False, "session_id": session}


def find_focal(directory, focal):
    found, = [r["object_id"] for r in body(directory)["objects"] if r["name"] == focal]
    return found


def closest(rec, expected, arm, edit=None):
    ok(rec)
    value = body(rec)
    partial = expected.get("expected_status") == "partial"
    winners = edit["winners"] if edit else expected["best_known_all"]
    distance = edit["distance_m"] if edit else expected["distance_m"]
    need(value["focal"]["name"] == expected["focal"] and value["unit"] == "m"
         and value["execution_authority"] is False and value["binding"]["runtime_source_sha256"] == arm["source_sha256"],
         "wrong source, units, visibility, or authority")
    need(value["best_known_distance_m"] == distance
         and sorted(row["name"] for row in value["best_known_objects"]) == sorted(winners)
         and sorted(row["name"] for row in value["unresolved"]) == sorted(expected["unknown_names"])
         and value["coverage"]["targets_excluding_focal"] == expected["coverage_total"],
         "nearest result differs from independent native geometry")
    need(value["status"] == ("partial" if partial else "complete")
         and (value["nearest_objects"] is None and value["distance_m"] is None if partial else
              sorted(row["name"] for row in value["nearest_objects"]) == sorted(winners)
              and value["distance_m"] == distance), "incorrect complete/partial publication")
    return value


def snapshot(host, label, folder, case):
    saved = prior.loadsnap(host, label, folder)
    native = read(check(case["native"]))
    need([saved[k] for k in ("frame", "subframe", "scale")] == [native[k] for k in ("frame", "subframe", "scale")],
         "frozen scene frame or units differ")
    if label == "BEFORE":
        meshes = {k: v for k, v in saved["geometry"].items() if v["type"] == "MESH"}
        need(set(meshes) == set(native["geometry"]), "frozen objects differ")
        need(all(meshes[k].get(f) == value for k, obj in native["geometry"].items() for f, value in obj.items()),
             "scene native geometry digest differs")
    return saved


def edit_once(host, folder, before, case):
    source = f"""import bpy, json
obj = bpy.context.scene.objects[{EDIT_NAME!r}]
assert bpy.data.filepath == {str(host.workspace / 'input.blend')!r}
was = float(obj.location.z)
obj.location.z = was + {float(DELTA_Z)!r}
bpy.context.view_layer.update()
print(json.dumps(dict(name=obj.name, before=was, after=float(obj.location.z))))
"""
    edit = host.run(source, timeout_s=30)
    save(folder / "NATIVE_EDIT_RPC.json", edit)
    need(edit["response"]["status"] == "success", "owned native edit failed")
    after = snapshot(host, "AFTER_EDIT", folder, case)
    a, b = before["geometry"], after["geometry"]
    need(set(a) == set(b) and all(a[n] == b[n] for n in a if n != EDIT_NAME), "edit changed a second object")
    expected = deepcopy(a[EDIT_NAME])
    expected["matrix"][2][3] += float(DELTA_Z)
    need(expected["world_sha256"] != b[EDIT_NAME]["world_sha256"], "native world-coordinate hash did not change")
    expected["world_sha256"] = b[EDIT_NAME]["world_sha256"]
    need(expected == b[EDIT_NAME], "edit changed more than the intended world Z translation")
    return {"pre": pin(folder / "BEFORE.json"), "post": pin(folder / "AFTER_EDIT.json"),
            "rpc": pin(folder / "NATIVE_EDIT_RPC.json"), "one_object_translation_confirmed": True}


def ordinary(client, case, candidate, edit_truth=None, before=None):
    focal = case["focal"]
    name = {"name": focal}
    rows = {}
    take = lambda key, tool, args: rows.setdefault(key, client.tool(key, tool, args))
    ok(take("status", STATUS, {}))
    directory = take("directory", OBSERVE, {"query": {"mode": "directory"}, "session_id": EXPLICIT,
                                               "include_image": False})
    ok(directory)
    obj = {"id": find_focal(directory, focal)}
    explicit = take("nearest_name", OBSERVE, near(name))
    closest(explicit, case, client.arm)
    byid = take("nearest_id", OBSERVE, near(obj))
    closest(byid, case, client.arm)
    same(explicit, byid, "ordinary name vs ID")
    for key, tool, args, marker in (
        ("ordinary_missing_session", OBSERVE, {"query": near(name)["query"], "include_image": False}, "requires session_id"),
        ("ordinary_bad_selector", OBSERVE, near({**name, **obj}), None),
        ("ordinary_absent_target", OBSERVE, near({"name": MISSING}), None),
        ("arm_twist_invalid_read", ARM_TWIST, {}, None),
        ("dedicated_only_not_exposed", RELATIONS, {"target": name, "candidates": [obj]}, "Tool not exposed"),
    ):
        reject(take(key, tool, args), marker)
    if candidate:
        for mode, selector, old in (("alias_name", name, explicit), ("alias_id", obj, byid)):
            alias = take(mode, NEAREST, {"target": selector})
            closest(alias, case, client.arm)
            same(old, alias, mode)
        for label, args in (
            ("alias_bad_selector", {"target": {**name, **obj}}),
            ("alias_missing_argument", {}),
            ("alias_illegal_session", {"target": name, "session_id": EXPLICIT}),
        ):
            reject(take(label, NEAREST, args))
        absent = take("alias_absent_target", NEAREST, {"target": {"name": MISSING}})
        reject(absent)
        same(rows["ordinary_absent_target"], absent, "ordinary/alias absent target")
        if edit_truth:
            warm = take("alias_warmed_before_edit", NEAREST, {"target": name})
            repeat = take("alias_repeated_before_edit", NEAREST, {"target": name})
            same(warm, repeat, "repeat pre-edit")
            edit_proof = edit_once(client.host, client.folder.parent.parent, before, case)
            after = take("alias_first_after_edit", NEAREST, {"target": name})
            old = take("ordinary_after_edit", OBSERVE, near(name))
            first = closest(after, case, client.arm, edit_truth)
            closest(old, case, client.arm, edit_truth)
            same(after, old, "post-edit")
            pre_binding = body(repeat)["binding"]
            need(first["binding"]["scene_revision"] != pre_binding["scene_revision"]
                 and first["binding"]["scene_fingerprint"] != pre_binding["scene_fingerprint"]
                 and first["binding"]["document_epoch"] == pre_binding["document_epoch"], "stale or different post-edit scene")
        else:
            edit_proof = None
    else:
        reject(take("ordinary_alias_absent", NEAREST, {"target": name}), "Tool not exposed")
        edit_proof = None
    rows["invalid_rpc"] = client.rpc("invalid_rpc", "tools/list", [])
    reject(rows["invalid_rpc"], "params must be an object")
    rows["ping"] = client.rpc("ping", "ping")
    need(decoded(rows["ping"]) == {}, "service stopped after rejection")
    return rows, edit_proof


def dedicated(client, case, focal_id):
    name, obj = {"name": case["focal"]}, {"id": focal_id}
    rows = {"nearest": client.tool("nearest", NEAREST, {"target": name}),
            "nearest_id": client.tool("nearest_id", NEAREST, {"target": obj})}
    for key in ("nearest", "nearest_id"):
        closest(rows[key], case, client.arm)
    same(rows["nearest"], rows["nearest_id"], "dedicated name vs ID")
    peer = case["best_known_all"][0]
    rows["relations"] = client.tool("relations", RELATIONS, {"target": name, "candidates": [{"name": peer}]})
    ok(rows["relations"])
    rows["ordinary_unavailable"] = client.tool("ordinary_unavailable", OBSERVE, near(name))
    reject(rows["ordinary_unavailable"], "Tool not exposed")
    rows["ping"] = client.rpc("ping", "ping")
    need(decoded(rows["ping"]) == {}, "dedicated ping")
    return rows, None


def bind_sessions(client, rows, candidate, dedicated_mode, edit):
    traces, observed = client.traces()
    labels = ("nearest", "nearest_id") if dedicated_mode else ("nearest_name", "nearest_id")
    if candidate and not dedicated_mode:
        labels += ("alias_name", "alias_id")
        if edit:
            labels += ("alias_repeated_before_edit", "alias_first_after_edit", "ordinary_after_edit")
    proof = {}
    for name in labels:
        rec = rows[name]
        trace = traces[rec["id"]]
        row = observed[trace["request_id"]]
        session = row["session_id"]
        need(body(rec)["trace_id"] == trace["trace_id"] and trace["correlation"]["session_id"] == session,
             "returned data or service session doesn't bind actual trace")
        assert_default = dedicated_mode or name.startswith("alias_")
        need((session.startswith("mcp-") and session != EXPLICIT) if assert_default else session == EXPLICIT,
             "wrong service-assigned session")
        proof[name] = {"session": session, "request": trace["request_id"], "trace_id": trace["trace_id"],
                       "task_work": row["task_work"], "pid": trace["pid"]}
    need(len({item["session"] for item in proof.values() if item["session"] != EXPLICIT}) <= 1,
         "default session changed inside one service")
    if edit:
        need(proof["alias_repeated_before_edit"]["task_work"]["result_cache_hit"] is True
             and proof["alias_first_after_edit"]["task_work"]["result_cache_hit"] is False
             and proof["alias_first_after_edit"]["task_work"]["kernel_calls"] > 0,
             "unchanged cache or a false cache discard after actual edit")
    return proof


def one(folder, host, arm, case, candidate, dedicated_mode, focal_id=None, edit=None, before=None):
    client = Client(None, folder, host, arm, dedicated_mode)
    result = {"status": "fail"}
    try:
        listing, identity = client.open()
        result.update(catalog=listing, identity=identity)
        names = {r["name"] for r in listing}
        expected = SPECIAL if dedicated_mode else (ORDINARY | {NEAREST} if candidate else ORDINARY)
        need(names == expected and len(names) == len(listing), "unexpected actual stdio catalog")
        rows, edit_proof = (dedicated(client, case, focal_id) if dedicated_mode else
                            ordinary(client, case, candidate, edit, before))
        result["rows"] = rows
        result["edit"] = edit_proof
        result["session_proof"] = bind_sessions(client, rows, candidate, dedicated_mode, edit)
        result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["close"] = client.close()
        except Exception:
            result["close_failure"] = traceback.format_exc()
        if "close_failure" in result or not read(check(result["close"]))["clean"]:
            result["status"] = "fail"
        result["attempted"] = client.archive
        save(folder / "RESULT.json", result)
    return result


def compare(reply_sets, require_dedicated):
    old, new = reply_sets["original"], reply_sets["candidate"]
    old_map, new_map = ({item["name"]: item for item in reply["catalog"]} for reply in (old, new))
    need(all(old_map[name] == new_map[name] for name in old_map), "legacy catalog changed")
    for label in (set(old["rows"]) & set(new["rows"])) - {"dedicated_only_not_exposed"}:
        same(old["rows"][label], new["rows"][label], "old read or error: " + label)
    same(old["rows"]["dedicated_only_not_exposed"], new["rows"]["dedicated_only_not_exposed"], "unexposed relation")
    if require_dedicated:
        a, b = reply_sets["original_dedicated"], reply_sets["candidate_dedicated"]
        need(a["catalog"] == b["catalog"], "dedicated catalog changed")
        need(next(item for item in a["catalog"] if item["name"] == NEAREST) == new_map[NEAREST],
             "new alias definition differs from accepted native definition")
        for label in a["rows"]:
            same(a["rows"][label], b["rows"][label], "dedicated parity: " + label)
        same(a["rows"]["nearest"], new["rows"]["alias_name"], "dedicated baseline vs new ordinary alias")


def run(out, candidate_pins, plan_path):
    plan = read(plan_path)
    for ref in plan["sources"]:
        check(ref)
    a, b = install(check(plan["baseline"])), install(candidate_pins)
    need(a["source_sha256"] == BASE_SOURCE != b["source_sha256"], "unexpected two live identities")
    need(candidate_pins.resolve().is_relative_to((ROOT / "candidate").resolve()), "candidate must use isolated installation")
    gui, _ = prior.api()
    gui.PRIVATE, gui.CYCLE = RAW, CYCLE
    support = {label: pin(check(ref)) for label, ref in read(SUPPORT)["support"].items()}
    out.mkdir(parents=True, exist_ok=False)
    release = save(out / "SCOPE.json", {"inputs": pin(plan_path), "installs": {"original": a, "candidate": b},
                                        "gui_support": support, "model_turns": 0, "direct_production_stdio": True})
    report = {"scope": release, "cases": {}, "model_turns": 0}
    for name in ("X3", "C2"):
        case = plan["cases"][name]
        source = pin(check(case["asset"]))
        folder = out / name
        folder.mkdir()
        host = None
        row = {"status": "fail", "services": {}}
        try:
            gui.ASSET_SHAS = {source["sha256"]: name}
            window = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
            host = gui.Owned(folder / "native", source, support, window)
            before = snapshot(host, "BEFORE", folder, case)
            service = folder / "service"
            service.mkdir()
            replies = {}

            def entry(label, arm, candidate=False, task=False, **kwargs):
                answer = one(service / label, host, arm, case, candidate, task, **kwargs)
                row["services"][label] = pin(service / label / "RESULT.json")
                replies[label] = answer
                need(answer["status"] == "pass", "actual " + label + " entry failed")

            entry("original", a)
            focal_id = find_focal(replies["original"]["rows"]["directory"], case["focal"])
            if name == "X3":
                entry("original_dedicated", a, task=True, focal_id=focal_id)
                entry("candidate_dedicated", b, candidate=True, task=True, focal_id=focal_id)
            entry("candidate", b, candidate=True, edit=plan["edited_X3"] if name == "X3" else None, before=before)
            if name == "C2":
                after = snapshot(host, "AFTER", folder, case)
                need(before == after, "partial fixture changed during read-only checks")
            compare(replies, require_dedicated=name == "X3")
            row["status"] = "pass"
        except Exception:
            row["failure"] = traceback.format_exc()
        finally:
            if host is not None:
                try:
                    row["GUI_close"] = host.close()
                    close = row["GUI_close"]
                    need(close["status"] == "pass" and close["process_reaped"] and close["forced"] is None
                         and close["released_port"]["any_listener"] is False and close["source_unchanged"]
                         and close["owned_copy_unchanged"], "owned Blender was not closed or source changed")
                except Exception:
                    row["status"] = "fail"
                    row["GUI_close_failure"] = traceback.format_exc()
        report["cases"][name] = {"status": row["status"], "receipt": save(folder / "RESULT.json", row)}
    report["status"] = "pass" if all(value["status"] == "pass" for value in report["cases"].values()) else "fail"
    print(json.dumps(save(out / "RESULT.json", report)), flush=True)
    return report["status"] == "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "run"))
    parser.add_argument("--plan", type=Path, default=RAW / "PLAN.json")
    parser.add_argument("--candidate", type=Path, default=ROOT / "candidate/PINS.json")
    parser.add_argument("--out", type=Path, default=RAW / "attempt_001")
    args = parser.parse_args()
    if args.command == "freeze":
        print(json.dumps(freeze(args.plan)))
        return True
    return run(args.out, args.candidate, args.plan)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

