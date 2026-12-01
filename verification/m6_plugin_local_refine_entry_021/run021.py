"""Exercise 021 through normal production stdio and an owned BlenderMCP GUI."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import file_digest
import importlib.util
import json
from pathlib import Path
from queue import Queue
import secrets
import subprocess
import sys
import threading
from time import perf_counter_ns
import traceback

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021").resolve()
SOURCE = ROOT / "candidate/src"
PYTHON = Path("D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe")
SESSION, TOOL = "local-refine-021", "human_eye_local_refine"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def put(path, value):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(value, out, ensure_ascii=False, allow_nan=False, indent=2)
        out.write("\n")


def pin(path):
    resolved = path.resolve(strict=True)
    with resolved.open("rb") as source:
        digest = file_digest(source, "sha256").hexdigest()
    return {"path": str(resolved), "bytes": resolved.stat().st_size, "sha256": digest}


def load_owner():
    spec = importlib.util.spec_from_file_location("qa021_owned_gui", HERE.parent / "m6_post032_profile_036/gui.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.PRIVATE, mod.CYCLE = ROOT, ROOT.name
    return mod


class Client:
    def __init__(self, folder, cfg, source):
        self.folder = folder
        folder.mkdir()
        self.error = (folder / "STDERR.txt").open("xb")
        self.tx = (folder / "TX.jsonl").open("xb")
        self.rx = (folder / "RX.jsonl").open("xb")
        self.sequence = 0
        self.queue = Queue()
        args = [str(PYTHON), "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server", "--config", str(cfg)]
        self.process = subprocess.Popen(args, cwd=source, creationflags=subprocess.CREATE_NO_WINDOW,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.error)
        put(folder / "SPAWN.json", {"argv": args, "cwd": str(source), "pid": self.process.pid, "start_ns": perf_counter_ns()})
        self.thread = threading.Thread(target=self.receive, daemon=True)
        self.thread.start()

    def receive(self):
        for line in self.process.stdout:
            self.queue.put(line)
        self.queue.put(b"")

    def rpc(self, method, params, discard=False):
        self.sequence += 1
        request = {"jsonrpc": "2.0", "id": self.sequence, "method": method, "params": params}
        wire = (json.dumps(request, ensure_ascii=False, allow_nan=False) + "\n").encode()
        start = perf_counter_ns()
        self.tx.write(wire)
        self.tx.flush()
        self.process.stdin.write(wire)
        self.process.stdin.flush()
        response = self.queue.get(timeout=150)
        require(response, "No response from ordinary MCP")
        self.rx.write(response)
        self.rx.flush()
        finish = perf_counter_ns()
        put(self.folder / f"{self.sequence:03}_CLOCK.json",
            {"start_ns": start, "received_ns": finish, "tx_bytes": len(wire), "rx_bytes": len(response),
             "client_response_deliberately_discarded": discard})
        if discard:
            return None
        frame = json.loads(response)
        require(frame["id"] == self.sequence and "result" in frame, "Unexpected ordinary MCP envelope")
        return frame["result"]

    def call(self, name, args, want_error=False, discard=False):
        result = self.rpc("tools/call", {"name": name, "arguments": args}, discard)
        if discard:
            return None
        blocks = result["content"]
        for i, row in enumerate(blocks):
            if row["type"] != "image":
                continue
            raw = b64decode(row["data"], validate=True)
            require(row["mimeType"] == "image/png" and raw.startswith(b"\x89PNG\r\n\x1a\n"), "Invalid observation image")
            with (self.folder / f"{self.sequence:03}_IMAGE_{i}.png").open("xb") as out:
                out.write(raw)
        body = json.loads(next(row["text"] for row in blocks if row["type"] == "text"))
        if result["isError"] != want_error:
            raise ValueError(f"{name} expected error={want_error}, got {body}")
        return body

    def initialize(self):
        return self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                       "clientInfo": {"name": "M6-local-refine-021-QA", "version": "1"}})

    def close(self):
        self.process.stdin.close()
        forced = False
        try:
            code = self.process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            forced = True
            self.process.kill()
            code = self.process.wait(timeout=5)
        self.thread.join(timeout=4)
        self.process.stdout.close()
        for handle in (self.error,self.tx,self.rx):
            handle.close()
        receipt = {"pid":self.process.pid,"exit_code":code,"forced":forced,"reader_closed": not self.thread.is_alive(),
                   "closed_ns":perf_counter_ns()}
        put(self.folder / "CLOSED.json", receipt)
        require(code == 0 and receipt["reader_closed"] and not forced, "Owned normal stdio close failed")
        return receipt


def config(folder, owner, registration, identity, *, enable):
    path = folder / ("LIVE_EDITABLE.json" if enable else "LIVE_BASELINE.json")
    output = folder / "delivery"
    output.mkdir(exist_ok=True)
    args = {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
            "project_root": str(SOURCE), "state_file": str(folder / "LIVE_STATE.json"),
            "audit_file": str(folder / "LIVE_AUDIT.jsonl"), "quad_size": 128,
            "max_sessions": 4, "request_budget_s": 95.0,
            "expected_identity": {"source_sha256": identity["source_sha256"]},
            "blender": {"host": owner.host, "port": owner.port, "timeout_s": 90.0}}
    if enable:
        src = pin(owner.workspace / "input.blend")
        args["local_refine"] = {"session_id": SESSION, "workspace": str(folder), "input_blend": src["path"],
                                "input_sha256": src["sha256"], "output_root": str(output), "registration": registration}
    put(path, args)
    return path


def get_identity():
    import os
    environment = {key:value for key,value in os.environ.items() if not key.upper().startswith("PYTHON")}
    out = subprocess.check_output([str(PYTHON), "-B", "-c",
                                   "from human_eye_plugin.runtime_identity import runtime_identity; import json; "
                                   "print(json.dumps(runtime_identity(mode='live')))"], cwd=SOURCE, env=environment)
    return json.loads(out)


def gui_qa(owner, label, code, target):
    original = owner.run(code, timeout_s=25)
    put(target / (label + ".json"), original)
    require(original["response"]["status"] == "success", f"Native control failed: {label}")
    return original["response"]["result"]["result"]


def probe(owner, folder, mark, name):
    text = gui_qa(owner, mark, (
        "import bpy,numpy as np,hashlib,json\n"
        f"o=bpy.context.scene.objects[{name!r}]\n"
        "def value(v):\n"
        " a=np.empty(len(v)*3,np.float32); v.foreach_get('co',a);return hashlib.sha256(a.tobytes()).hexdigest()\n"
        "dg=bpy.context.evaluated_depsgraph_get();ev=o.evaluated_get(dg);me=ev.to_mesh()\n"
        "try:\n"
        " d={'evaluated':value(me.vertices),'base':value(o.data.vertices),'mode':o.mode,"
        "'frame':bpy.context.scene.frame_current,'note':bpy.context.scene.get('he_021_unsaved_note'),\n"
        " 'keys':[[k.name,float(k.value),value(k.data)] for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []}\n"
        " print('QA021='+json.dumps(d))\n"
        "finally:ev.to_mesh_clear()\n"
    ), folder)
    return json.loads(next(x[6:] for x in text.splitlines() if x.startswith("QA021=")))


def observe(client, reg, *, image=False):
    name = reg["object_name"]
    value = client.call("human_eye_scene_observe", {"session_id": SESSION, "response_detail": "full",
        "query": {"mode": "source_region", "region": {"object": {"name": name},
                   "source_triangle_indices": [reg["source_triangle"]]},
                  "reference": {"name": name}, "requested_facts": ["surface_proximity"]},
        "include_image": image})
    reference = value["region_ref"]
    require(reference["source_triangle_indices"] == [reg["source_triangle"]] and reference["capture_generation"],
            "Source region did not bind the current capture")
    return reference


def edit(client, op, **arguments):
    return client.call(TOOL, {"session_id": SESSION, "op": op, **arguments})


def bad(client, folder, mark, op, expected, **arguments):
    body = client.call(TOOL, {"session_id": SESSION, "op": op, **arguments}, want_error=True)
    put(folder / (mark + ".json"), body)
    require(expected in str(body), f"wrong rejection reason: {body}")
    require(not list((folder / "delivery").glob("*.blend")), "Rejected operation created a delivery")
    return body


def scope_request(region, reg):
    return {"region_ref": region, "evidence_ref": region["region_id"], "layer": "shape_key",
            "goal": "lift_dent", "protect": sorted(reg["hard_regions"])}


def preview(client, scope, strength):
    return edit(client, "preview", scope_ref=scope["scope_ref"], edit="lift_dent",
                 direction="surface_outward", strength=strength)


def commit_request(preview, review, op):
    return {"preview_ref": preview["preview_ref"], "review_ref": review["review_ref"], "operation_id": op,
            "delivery": "save_copy_and_reopen"}


def primary(client, baseline_catalog, owner, folder, reg, cfg, identity):
    edition = client.initialize()
    require(edition["_meta"]["human_eye"]["source_sha256"] == identity["source_sha256"], "Loaded product source drift")
    normal = client.rpc("tools/list", {})["tools"]
    require([row for row in normal if row["name"] != TOOL] == baseline_catalog and sum(r["name"]==TOOL for r in normal)==1,
            "Ordinary tool catalogue changed")
    put(folder / "TOOLS.json", {"baseline": baseline_catalog, "candidate": normal, "runtime": edition})
    name = reg["object_name"]
    before = probe(owner, folder, "BEFORE", name)
    region = observe(client, reg, image=True)
    put(folder / "REGION_REF.json", region)
    bind = scope_request(region, reg)
    bad(client, folder, "REFUSED_WRONG_LAYER", "bind", "registered_shape_key", **{**bind, "layer": "base_mesh"})
    rejected = client.call(TOOL, {"session_id": "unowned", "op": "bind", **bind}, want_error=True)
    require("not_editable" in str(rejected), "Edit authority leaked to a different session")
    put(folder / "REFUSED_WRONG_SESSION.json", rejected)
    bad(client, folder, "REFUSED_OLD_EVIDENCE", "bind", "evidence_must_match",
        **{**bind, "evidence_ref": "historical-eye-reference"})
    bad(client, folder, "REFUSED_OMITTED_GUARD", "bind", "protection_names",
        **{**bind, "protect": ["lower_lid"]})
    scope = edit(client, "bind", **bind)
    put(folder / "BOUND.json", scope)
    p1 = preview(client, scope, "light")
    v1 = edit(client, "review", preview_ref=p1["preview_ref"])
    put(folder / "LIGHT.json", {"preview": p1, "review": v1})
    p2 = preview(client, scope, "subtle")
    v2 = edit(client, "review", preview_ref=p2["preview_ref"])
    put(folder / "SUBTLE.json", {"preview": p2, "review": v2})
    require(p1["preview_ref"] != p2["preview_ref"] and
            p1["maximum_displacement_mm"] > p2["maximum_displacement_mm"] > 0, "Weaker candidate did not come from the fixed base")
    bad(client, folder, "REFUSED_WRONG_REVIEW", "commit", "review_is_not_for_this_preview",
        **commit_request(p2,v1,"wrong-review"))
    if v2["checks"]["status"] != "pass":
        bad(client, folder, "REFUSED_UNQUALIFIED_PRIMARY", "commit", "required_checks_", **commit_request(p2,v2,"unqualified"))
        reverted = edit(client, "revert", preview_ref=p2["preview_ref"])
        put(folder / "UNQUALIFIED_REVERT.json", reverted)
        return {"status": "physical_rejection", "checks": v2["checks"], "clean_base": probe(owner,folder,"REVERT_PROBE",name)==before}
    gui_qa(owner,"EXTERNAL_EDIT",
           "import bpy\nbpy.context.scene.frame_set(1)\nprint(bpy.context.scene.frame_current)\n",folder)
    bad(client, folder, "REFUSED_EXTERNAL_STATE", "commit", "external_edit", **commit_request(p2,v2,"external-edit"))
    gui_qa(owner,"EXTERNAL_RESTORE",
           "import bpy\nbpy.context.scene.frame_set(0)\nprint(bpy.context.scene.frame_current)\n",folder)
    reverted = edit(client, "revert", preview_ref=p2["preview_ref"])
    require(reverted["base_evaluated_geometry_exact"] and probe(owner,folder,"REVERT_PROBE",name)==before,
            "Plugin revert changed the base or the unrelated edits")
    put(folder / "REVERT.json", reverted)
    p3 = preview(client, scope, "subtle")
    v3 = edit(client, "review", preview_ref=p3["preview_ref"])
    require(p2["evaluated_geometry_sha256"]==p3["evaluated_geometry_sha256"]
            and p2["shape_key_coordinate_sha256"]==p3["shape_key_coordinate_sha256"]
            and v3["checks"]["status"]=="pass", "Direct subtle paint and weakened paint differ")
    put(folder / "SELECTED.json", {"preview":p3,"review":v3})
    actual = probe(owner,folder,"SELECTED_PROBE",name)
    visible = observe(client, reg, image=True)
    require(visible["ordered_geometry_sha256"] != region["ordered_geometry_sha256"],
            "Ordinary observer did not acquire the edited frame")
    put(folder/"SELECTED_REGION_REF.json",visible)
    args = commit_request(p3,v3,"keep-001")
    client.call(TOOL,{"op":"commit","session_id":SESSION,**args},discard=True)
    destination = folder/"delivery/lift-keep-001.blend"
    first = pin(destination)
    stat = destination.stat().st_mtime_ns
    client.close()
    with_client = Client(folder/"ordinary_reconnect",cfg,SOURCE)
    try:
        with_client.initialize()
        recovered = edit(with_client, "commit", **args)
        require(recovered["status"]=="saved" and first==pin(destination) and destination.stat().st_mtime_ns==stat
                and first["sha256"]==recovered["saved_sha256"]
                and len(list((folder/"delivery").glob("*.blend")))==1
                and probe(owner,folder,"REPLAY_PROBE",name)==actual, "Lost response retry changed or re-saved the chosen candidate")
        original_reply=json.loads((client.folder/"RX.jsonl").read_bytes().splitlines()[-1])["result"]
        recovered_reply=json.loads((with_client.folder/"RX.jsonl").read_bytes().splitlines()[-1])["result"]
        require(recovered_reply==original_reply,"Original discarded and repeated commit replies differ")
        put(folder/"COMMIT_REPLAY.json", recovered)
    finally:
        with_client.close()
    return {"status":"saved","closed_primary_in_operation":True,"saved":first,"commit":recovered,
            "primary_check":v3["checks"]["status"],"before":before,"actual":actual}


def run(generation, case, fixture_code):
    runtime = ROOT / "runtime" / generation
    runtime.mkdir(parents=True,exist_ok=False)
    owner, client = None,None
    result = {"status": "fail", "case":case, "started_ns":perf_counter_ns()}
    try:
        gui = load_owner()
        asset = pin(ROOT/"fixture/before.blend")
        reg = read(ROOT/"fixture/REGISTRATION.json")
        gui.ASSET_SHAS = {asset["sha256"]:"Fengchi-v21-archived"}
        support = gui.prepare()
        identity = get_identity()
        put(runtime/"SOURCE_IDENTITY.json",identity)
        owner = gui.Owned(runtime/"native",asset,support,
                          {"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        sys.path.insert(0,str(HERE.parent/"m6_plugin_scene_find_local_pull_017/wind"))
        from wind_setup import prime_object_mode
        put(runtime/"PRIME.json",prime_object_mode(owner))
        gui_qa(owner,"UNSAVED_NOTE",
               "import bpy,json\nprefs=bpy.context.preferences.filepaths\n"
               "prior=prefs.use_auto_save_temporary_files\nprefs.use_auto_save_temporary_files=False\n"
               "bpy.context.scene['he_021_unsaved_note']='retain-unrelated-work'\n"
               "print(json.dumps({'scene':bpy.data.filepath,'autosave_before':prior,"
               "'autosave_after':prefs.use_auto_save_temporary_files}))\n",runtime)
        if fixture_code:
            gui_qa(owner, "FAULT_CONTROL_FIXTURE", fixture_code.read_text(encoding="utf8"),runtime)
        off = config(runtime, owner, reg, identity, enable=False)
        old = Client(runtime/"ordinary_disabled",off,SOURCE)
        try:
            old.initialize()
            baseline = old.rpc("tools/list",{})["tools"]
            require(all(row["name"]!=TOOL for row in baseline),"Unarmed normal catalogue leaked mutable local refine")
        finally:
            old.close()
        cfg = config(runtime,owner,reg,identity,enable=True)
        client = Client(runtime/"ordinary",cfg,SOURCE)
        if case == "primary":
            result.update(primary(client,baseline,owner,runtime,reg,cfg,identity))
        else:
            client.initialize()
            region = observe(client, reg)
            bound = edit(client,"bind",**scope_request(region,reg))
            trial = preview(client,bound,"light")
            checked = edit(client,"review",preview_ref=trial["preview_ref"])
            put(runtime/"REVIEW.json",checked)
            require(checked["checks"]["status"]==case,"Fault fixture did not exercise the requested real detector state")
            bad(client,runtime,"REFUSED_COMMIT","commit","required_checks_"+case,**commit_request(trial,checked,"unsafe"))
            rolled=edit(client,"revert",preview_ref=trial["preview_ref"])
            require(rolled["base_evaluated_geometry_exact"],"Rejected candidate did not revert")
            put(runtime/"REVERT.json",rolled)
            result.update(status="safely_refused",review=checked,rollback=rolled)
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if client and not (client.folder/"CLOSED.json").exists():
            try: result["stdio_closed"]=client.close()
            except Exception: result["stdio_cleanup_failure"]=traceback.format_exc()
        if owner:
            try:
                result["gui_closed"]=owner.close()
                require(result["gui_closed"]["process_reaped"] and not result["gui_closed"]["forced"]
                        and result["gui_closed"]["owned_copy_unchanged"] and
                        not result["gui_closed"]["released_port"]["any_listener"], "Owned Blender cleanup incomplete")
            except Exception: result["gui_cleanup_failure"]=traceback.format_exc()
        result["ended_ns"]=perf_counter_ns()
        put(runtime/"RESULT.json",result)
    print(result["status"],flush=True)
    return result["status"] in ("saved","safely_refused") and "gui_cleanup_failure" not in result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--case",choices=("primary","fail","unknown"),default="primary")
    parser.add_argument("--fixture-code",type=Path)
    args=parser.parse_args()
    raise SystemExit(0 if run(args.generation,args.case,args.fixture_code) else 1)
