"""Exercise real app-server tools and owned Blender with zero submitted model turns."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import secrets
import subprocess
import sys
import traceback

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013")
RUNTIME = RAW / "runtime"
CYCLE = RAW.name
OLD = HERE.parent / "m6_plugin_reference_contour_011"
EDGE = HERE.parent / "m6_plugin_contour_edge_012"
BROKER = HERE / "broker.py"
PUBLISHED = RAW.parent / "M6-PLUGIN-REFERENCE-CONTOUR-011/fixtures/gen_002/published/PUBLIC.json"
PUBLIC_SHA = "d72f8e5838aad6e7a6c96edd253a01020937322ea405521eaab8777d83c77508"
VISIBLE_PREFLIGHT = "c372b"
READ = {"blender_reference", "blender_scene", "blender_compute"}
WRITE = {"blender_apply", "blender_deliver"}
CONTOUR = "find_reference_contour"
sys.path.insert(0, str(HERE))
from preflight_evidence import decode, exact_service, verify_contour, verify_edit, verify_numeric


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    out = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(out)
    return out


prior = load("contour_012_preflight_only", EDGE / "preflight.py")
ctl = prior.ctl
need, now, pin, read, check, save = prior.need, prior.now, prior.pin, prior.read, prior.check, prior.save

CODE = """import json
pixels = {}
for role in ("reference", "current"):
    rgb = read_image_pixels(role)
    rgba = read_image_rgba(role)
    pixels[role] = dict(rgb_shape=list(rgb.shape), rgba_shape=list(rgba.shape),
                        rgba_read_only=not rgba.flags.writeable, rgb_read_only=not rgb.flags.writeable,
                        rgb_agreement=bool(np.array_equal(rgb, rgba[..., :3])),
                        sums=rgba.sum(axis=(0, 1)).tolist())
result = dict(pixels=pixels,camera=image_cameras,geometry=dict(
    vertex_count=len(V),triangle_count=len(faces),edge_rows=faces[[0,-1]].tolist(),
    selected_vertices=V[[0,-1]].tolist(),source_ids=source_ids[[0,-1]].tolist()))
print(json.dumps(result,sort_keys=True))
"""
EDIT_CODE = """save_edit(source_ids[[0]], np.array([[0.00025, 0., 0.]]), mode="displacements_world")"""
READONLY_NEGATIVE_CODE = """save_edit(source_ids[[0]], np.array([[0.00025, 0., 0.]]), mode="displacements_world")"""


def allowed(mode, arm):
    return READ | (WRITE if mode == "edit" else set()) | ({CONTOUR} if arm == "B" else set())


def service_command(work, bound):
    result = ctl.service_command(work, bound)
    config = bound["config"]
    path = check(config) if isinstance(config, dict) else Path(config).resolve(strict=True)
    names = sorted(allowed(bound["mode"], bound["arm"]))
    result["args"] = ["-I", "-B", "-X", "utf8", str(BROKER), "--config", str(path)]
    result["enabled_tools"] = names
    result["tools"] = {name: {"approval_mode": "approve"} for name in names}
    return result


def child_settings(work, link=None):
    result = ctl.original_settings(work, None)
    if link is not None:
        result["mcp_servers.current_scene"] = service_command(work, read(link))
    return result


def fixture(occlusion=False):
    need(pin(PUBLISHED)["sha256"] == PUBLIC_SHA, "011 independent preflight source manifest changed")
    catalog = read(PUBLISHED)
    note = catalog["visibility_case"] if occlusion else next(row for row in catalog["slots"] if row["id"] == VISIBLE_PREFLIGHT)
    check(note["blend"])
    check(catalog["reference"])
    return {"asset": note["blend"], "reference": catalog["reference"], "camera": catalog["camera"],
            "origin": pin(PUBLISHED), "older_fixture_id": note["id"]}


def prepare_owned(owner, mode):
    """Disable private process autosave in memory and verify its actual PID and scope."""
    if mode not in ("read_only", "edit"):
        raise ValueError("Owned experiment mode is required")
    code = ("import bpy, json, os\n"
            "p = bpy.context.preferences.filepaths\n"
            "p.use_auto_save_temporary_files = False\n"
            "p.save_version = 0\n"
            "print('CONTOUR_013_PRIVATE_MODE=' + json.dumps({"
            "'pid':os.getpid(),'auto':p.use_auto_save_temporary_files,'save_version':p.save_version}))\n")
    result = owner.run(code, timeout_s=12)
    if result["response"]["status"] != "success":
        raise ValueError("Unable to disable autosave for private Blender process")
    output = result["response"]["result"]
    text = output["result"] if isinstance(output, dict) else output
    line, = [line for line in text.splitlines() if line.startswith("CONTOUR_013_PRIVATE_MODE=")]
    actual = json.loads(line.partition("=")[2])
    need(actual == {"pid": owner.pid, "auto": False, "save_version": 0}, "Private process autosave scope was not disabled")
    return {"mode": mode, "actual": actual, "native_queue": result}



def close_owned(owner, mode):
    """Reap the isolated GUI without Blender's unconditional quit.blend in read-only mode."""
    if mode == "edit":
        return owner.close()
    started = now()
    callback = owner.workspace / "READ_ONLY_CLOSE.json"
    code = ("import bpy,json,os,sys,time\n"
            "def finish_read_only():\n"
            "    module=sys.modules['blender_mcp']\n"
            "    server=getattr(bpy.types,'blendermcp_server',None)\n"
            "    module.unregister()\n"
            f"    with open({str(callback)!r},'x',encoding='utf8') as f:\n"
            "        json.dump({'pid':os.getpid(),'stopped':server is not None and not server.running,"
            "'at_ns':time.perf_counter_ns()},f)\n"
            "    os._exit(0)\n"
            "bpy.app.timers.register(finish_read_only,first_interval=.35)\n"
            "print(json.dumps({'scheduled':True,'pid':os.getpid()}))\n")
    scheduled = failure = forced = None
    try:
        if owner.process.poll() is None:
            scheduled = owner.run(code, timeout_s=8)
            need(scheduled["response"]["status"] == "success", "Scoped native read-only exit scheduling failed")
        owner.process.wait(timeout=12)
    except Exception:
        failure = traceback.format_exc()
        if owner.process.poll() is None:
            forced = owner._terminate_owned("read_only_exit_failed")
    finally:
        owner.closed = True
    port = owner.identity_tools.port_identity(owner.host, owner.port, owner.pid)
    first = owner.asset["sha256"]
    original = pin(owner.asset["path"])["sha256"] == first
    copy = pin(owner.workspace / "input.blend")["sha256"] == first
    terminal = read(callback) if callback.is_file() else {}
    good = (failure is None and forced is None and owner.process.returncode == 0 and
            not port["any_listener"] and original and copy and
            terminal.get("pid") == owner.pid and terminal.get("stopped") is True)
    receipt = {"status": "pass" if good else "fail", "pid": owner.pid, "process_reaped": owner.process.poll() is not None,
               "released_port": port, "exit_code": owner.process.returncode, "scope": "private add-on unregistered, process exits without Blender user save on quit",
               "schedule_receipt": scheduled, "callback": terminal, "error": failure, "forced": forced,
               "source_unchanged": original, "owned_copy_unchanged": copy, "elapsed_ns": now()-started}
    save(owner.workspace / "TERMINAL_OWNERSHIP.json", receipt)
    need(good, "Owned read-only Blender process did not close cleanly")
    return receipt


def open_app(app, link, arm, mode):
    folder = app.folder
    hello = app.launch()
    config = app.request("config/read", {"cwd": str(app.workspace), "includeLayers": False})["config"]
    expected = service_command(app.workspace, read(link))
    actual = config["mcp_servers"]["current_scene"]
    need(all(actual.get(key) == val for key, val in expected.items()), "Effective approved tool catalogue changed")
    need(config["sandbox_mode"] == "read-only" and config["approval_policy"] == "never"
         and config["model"] == ctl.MODEL and config["model_reasoning_effort"] == ctl.EFFORT
         and config["project_doc_max_bytes"] == 0 and config["notify"] == [] and config["web_search"] == "disabled"
         and all(name == "current_scene" or row.get("enabled") is False for name, row in config["mcp_servers"].items())
         and all(config["features"].get(key) is (key == "code_mode_host") for key in ctl.r1.old_app.DENY_FEATURES),
         "Original permission boundary changed")
    account = ctl.prior.account_identity(app.request("account/read", {"refreshToken": False})["account"])
    need(account == ctl.prior.activation_account_digest(), "Original verified Pro account changed")
    directory = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
    need(ctl.prior.availability(directory)[ctl.MODEL] and directory["nextCursor"] is None, "Sol medium unavailable")
    opened = ctl.r1.open_cell(app, app.workspace)
    thread = opened["thread"]["id"]
    need(opened["runtimeWorkspaceRoots"] == [str(app.workspace)] and opened.get("cwd") == str(app.workspace)
         and not list(app.workspace.iterdir()), "Child workspace not isolated and empty")
    save(folder / "THREAD_START.json", opened)
    full = app.request("mcpServerStatus/list", {"threadId": thread, "detail": "full"}, timeout_s=90)
    save(folder / "APP_CATALOG.json", full)
    visible, = [row for row in full["data"] if row["name"] == "current_scene"]
    tools = visible["tools"]
    resources = visible["resources"]
    expected_resource = {"uri": "reference://registered/front", "name": "Full character reference", "mimeType": "image/png"}
    need(full["nextCursor"] is None and set(tools) == allowed(mode, arm) and len(resources) == 1
         and all(resources[0].get(key) == val for key, val in expected_resource.items())
         and all(not r["resourceTemplates"] and (r["name"] == "current_scene" or (not r["tools"] and not r["resources"]))
                 for r in full["data"]), "Thread catalog or resources changed")
    return {"hello": hello, "thread": thread, "account": account, "catalog": save(folder / "VISIBLE_CATALOG.json", tools),
            "resources": resources, "effective_approval": actual["tools"]}


def invoke(app, thread, name, args, records):
    number = len(records) + 1
    began = now()
    reply = app.request("mcpServer/tool/call", {"threadId": thread, "server": "current_scene",
                                     "tool": name, "arguments": args}, timeout_s=90)
    result = {"business_index": number, "name": name, "arguments": args, "begin_ns": began,
              "end_ns": now(), "reply": reply}
    path = app.folder / f"CLIENT_ACTION_{number:02d}.json"
    records.append(result)
    save(path, result)
    return reply


def forced_wire(folder, cfg):
    """Send both unavailable names to the actual broker independently of Codex's gate."""
    root = folder / "forced_wire"
    root.mkdir()
    config = root / "CONFIG.json"
    save(config, {**cfg, "root": str(root.resolve())})
    rows = [{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},
                                                                "clientInfo":{"name":"compare-read","version":"1"}}},
            {"jsonrpc":"2.0","method":"notifications/initialized"},
            {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"blender_apply",
                            "arguments":{"proposal":"refused_direct","operation_id":"forced-apply"}}},
            {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"blender_deliver","arguments":{}}}]
    tx = b"".join(ctl.r1.old_app.json_bytes(row) for row in rows)
    (root / "FORCED_TX.bin").write_bytes(tx)
    start = now()
    proc = subprocess.run([str(ctl.OFFICIAL_PYTHON), "-I", "-B", "-X", "utf8", str(BROKER), "--config", str(config)],
                          input=tx, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=35,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    (root / "FORCED_RX.bin").write_bytes(proc.stdout)
    (root / "FORCED_STDERR.bin").write_bytes(proc.stderr)
    need(proc.returncode == 0, "Direct forced requests could not use actual broker")
    replies = [json.loads(row) for row in proc.stdout.splitlines()]
    need([reply["id"] for reply in replies] == [1,2,3] and all(
         decode(reply["result"], error=True)[0]["reason"] == "read_only_blend_write_denied" for reply in replies[1:]),
         "Forced write tools were not denied by the read-only broker")
    active = prior.business_root(root)
    need(not list(active.rglob("NATIVE_TX.bin")) and not list(root.rglob("*.blend")),
         "Forced rejected broker tool reached Blender or wrote a .blend")
    return save(root / "RESULT.json", {"status": "pass", "scope": pin(active / "NATIVE_SCOPE.json"),
                   "denied_forced_names": ["blender_apply", "blender_deliver"], "returncode": proc.returncode,
                   "elapsed_ns": now()-start, "actual_tx": pin(root / "FORCED_TX.bin"),
                   "actual_rx": pin(root / "FORCED_RX.bin"), "closed": pin(active / "STDIO_CLOSED.json")})


def forced_native(owner, active, cfg):
    records = []
    src = HERE / "broker_native.py"
    for index, action in enumerate(("edit", "preserve"), 1):
        dest = active / "forced_native" / str(index) / action
        dest.mkdir(parents=True)
        request = dest / "COMMAND.json"
        save(request, {"action": action, "blender_input": cfg["input_blend"]["path"]})
        raw = owner.run("import runpy\nrunpy.run_path(" + repr(str(src)) + ", init_globals={'REQUEST':" +
                        repr(str(request)) + "})\n", timeout_s=12)
        error = json.dumps(raw["response"], ensure_ascii=False)
        need("read_only_native_blend_write_denied" in error and not (dest/"result.blend").exists(),
             "Native write denial was not reached inside actual Blender")
        records.append({"request": pin(request), "native_queue": raw})
    return save(active / "FORCED_NATIVE_RESULT.json", {"status": "pass", "probes": records,
                "unchanged_blend": cfg["input_blend"] == pin(cfg["input_blend"]["path"])})


def once(folder, arm, mode, chosen, gui, support, *, occluder=False):
    folder.mkdir()
    work = folder / "work"
    work.mkdir()
    root = folder / "server"
    root.mkdir()
    began = now()
    app = owner = cfg = None
    records = []
    result = {"arm": arm, "mode": mode, "fixture": chosen, "status": "fail", "began_ns": began}
    stage = "own_gui"
    try:
        owner = gui.Owned(folder / "native", chosen["asset"], support,
                          {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)})
        result["native_ready_ns"] = now()
        result["disable_autosave"] = prepare_owned(owner, mode)
        cfg = {"root": str(root.resolve()), "public_reference": chosen["reference"], "camera": chosen["camera"],
               "host": owner.host, "port": owner.port, "input_blend": pin(owner.workspace/"input.blend"),
               "arm": arm, "mode": mode, "tool_cap": 18, "profile": "isolated"}
        scope = root / "CONFIG.json"
        save(scope, cfg)
        link = folder / "LAUNCH_BINDING.json"
        save(link, {"arm": arm, "mode": mode, "config": pin(scope)})
        ctl.r1.old_app.frozen_settings = child_settings
        stage = "actual_catalog"
        app = ctl.r1.App(folder, work.resolve(), link)
        result["opened"] = open_app(app, link, arm, mode)
        result["client_ready_ns"] = now()
        thread = result["opened"]["thread"]
        if occluder:
            stage = "occluded_control"
            tool = invoke(app, thread, CONTOUR, {}, records)
            observed, imgs, size = decode(tool)
            native_scope = prior.business_root(root)
            job, _, _, _ = exact_service(native_scope, records[0])
            native = read(job / "contour" / "BLENDER_RESULT.json")
            need(observed["status"] == "unknown" and "occluded" in observed["reason"] and "proposal" not in observed
                 and not imgs and native["owned_blender_pid"] == owner.pid
                 and not (job / "contour" / "PROPOSAL.json").exists()
                 and any(row["occluded_or_unbound_row_count"] for row in observed["visibility"].values()),
                 "The known visual blocker did not remain a current sourced unknown")
            result["unknown"] = {"reason": observed["reason"], "first_text_bytes": size, "native": pin(job/"contour"/"BLENDER_RESULT.json")}
        else:
            stage = "same_registered_rgba_and_geometry"
            invoke(app, thread, "blender_reference", {}, records)
            scene = invoke(app, thread, "blender_scene", {"image": True}, records)
            inventory, _, _ = decode(scene)
            mesh = max(inventory["current_meshes"], key=lambda row: row["vertices"])["name"]
            invoke(app, thread, "blender_compute", {"mesh": mesh, "code": CODE}, records)
            native_scope = prior.business_root(root)
            verified = verify_numeric(native_scope, records, chosen["camera"], owner.pid)
            result["pixel_and_geometry"] = {k: v for k,v in verified.items() if k not in ("full_reference","full_current")}
            if arm == "B":
                stage = "localized_reference"
                tool = invoke(app, thread, CONTOUR, {}, records)
                initial, _, _ = decode(tool)
                invoke(app, thread, CONTOUR, {"evidence_ref": initial["evidence_ref"], "include_images": True}, records)
                result["contour"] = verify_contour(native_scope, records, verified, read_only=mode=="read_only")
            if mode == "read_only":
                stage = "physical_write_denial"
                bad = invoke(app, thread, "blender_compute", {"mesh": mesh, "code": READONLY_NEGATIVE_CODE}, records)
                denied, _, _ = decode(bad, error=True)
                need(denied["status"] == "execution_error" and
                     denied["error"]["message"] == "numeric_proposal_staging_is_disabled_in_read_only_mode",
                     "Numeric worker staged a proposal under read-only mode")
                result["read_only_forced_wire"] = forced_wire(folder, cfg)
                result["read_only_forced_native"] = forced_native(owner, native_scope, cfg)
            else:
                stage = "owned_save_and_reopen"
                alt = invoke(app, thread, "blender_compute", {"mesh": mesh, "code": EDIT_CODE}, records)
                prepared, _, _ = decode(alt)
                proposal, = prepared["created_proposals"]
                invoke(app, thread, "blender_apply", {"proposal": proposal["proposal"], "operation_id": "verify-private-edit"}, records)
                invoke(app, thread, "blender_deliver", {}, records)
                result["edit_application_verified"] = verify_edit(native_scope, records, verified)
        result["status"] = "pass"
    except Exception:
        result.update(failed_at=stage, error=traceback.format_exc())
    finally:
        if app is not None:
            try:
                done = result["app_close"] = app.close()
                need(not done["forced"] and not done["pids"] and done["exit_code"] == 0 and done["readers_joined"],
                     "Owned app and MCP descendants remain")
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner is not None:
            try:
                end = result["gui_close"] = close_owned(owner, mode)
                need(end["process_reaped"] and not end["released_port"]["any_listener"], "Owned Blender still owns resources")
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        try:
            result["model_submissions"] = len(ctl.prior.observed_transmit(folder))
            need(result["model_submissions"] == 0, "Zero-model preflight crossed model boundary")
            result["activity"] = [pin(f) for f in sorted(folder.glob("CLIENT_ACTION_??.json"))]
            result["app_stdout"] = pin(folder / "app_protocol/RX.jsonl") if app is not None else None
            result["app_stdin"] = pin(folder / "app_protocol/TX.jsonl") if app is not None else None
            result["service_wires"] = [{"relative_instance": str(p.relative_to(root)),
                                        "wire": pin(p/"WIRE.jsonl"), "in": pin(p/"MCP_IN.bin"), "out": pin(p/"MCP_OUT.bin")}
                                       for p in sorted((root/"instances").glob("*")) if (p/"WIRE.jsonl").is_file()]
            if mode == "read_only" and cfg is not None:
                seen = [str(p) for p in folder.rglob("*.blend")]
                need(seen == [cfg["input_blend"]["path"]] and pin(seen[0]) == cfg["input_blend"],
                     "Read-only private process wrote or changed a .blend")
        except Exception:
            result.update(status="fail", audit_failure=traceback.format_exc())
        result["ended_ns"] = now()
        save(folder / "RESULT.json", result)
        print(folder.name, mode, result["status"], result.get("failed_at") or "", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation", required=True)
    parser.add_argument("--mode", required=True, choices=("read_only", "edit"))
    parser.add_argument("--engineering", type=Path)
    args = parser.parse_args()
    if not (args.generation.startswith("preflight_") and args.generation[10:].isdigit()):
        raise ValueError("Use a fresh preflight generation ID")
    if args.mode == "edit":
        engineering = read(args.engineering) if args.engineering else {}
        need(engineering.get("status") == "pass" and
             (engineering.get("modification_qualified") is True or
              (engineering.get("mode") == "write" and engineering.get("required") == engineering.get("supplied") == 5)),
             "An actual passed write qualification is required before owned edit smoke")
    out = RUNTIME / args.generation
    out.mkdir(exist_ok=False, parents=True)
    start = now()
    visible, occlusion = fixture(), fixture(occlusion=True)
    gui = ctl.load("contour_013_preflight_gui", ctl.GUI_SOURCE)
    gui.PRIVATE, gui.CYCLE = RUNTIME, CYCLE
    gui.ASSET_SHAS = {case["asset"]["sha256"]: "current" for case in (visible, occlusion)}
    support = gui.prepare()
    slots = {}
    for name, arm, context in (("A","A",visible),("B","B",visible),("Unknown","B",occlusion)):
        record = once(out/name, arm, args.mode, context, gui, support, occluder=name=="Unknown")
        slots[name] = record
        if record.get("app_cleanup_failure") or record.get("gui_cleanup_failure"):
            break
    ok = list(slots) == ["A","B","Unknown"] and all(k["status"] == "pass" for k in slots.values())
    cats = {name: slots[name]["opened"]["catalog"] for name in ("A","B") if "opened" in slots.get(name,{})}
    if len(cats) == 2:
        a = read(check(cats["A"]))
        b = read(check(cats["B"]))
        ok = ok and all(b.get(key) == val for key,val in a.items()) and set(b)-set(a) == {CONTOUR}
    revision = [Path(__file__), BROKER, HERE/"broker_native.py", HERE/"numeric.py", HERE/"preflight_evidence.py",
                HERE/"contour013.py", HERE/"contact013.py", EDGE/"broker.py", EDGE/"broker_route.py", OLD/"native_service.py"]
    cases = {name: pin(out/name/"RESULT.json") for name in slots}
    result = {"status": "pass" if ok else "fail", "mode": args.mode, "broker": pin(BROKER), "catalogs": cats,
              "arms": {name: cases[name] for name in ("A","B") if name in cases}, "unknown_control": cases.get("Unknown"),
              "model_submissions": sum(k.get("model_submissions",0) for k in slots.values()),
              "source_files": [pin(p) for p in revision if p.is_file()], "owned_gui_support": support,
              "preflight_engineering": pin(args.engineering) if args.engineering else None, "started_ns": start, "ended_ns": now()}
    if args.mode == "read_only":
        result["read_only_forced_wire"] = {name: slots.get(name,{}).get("read_only_forced_wire") for name in ("A","B")}
    else:
        result["edit_application_verified"] = {name: slots.get(name,{}).get("edit_application_verified") for name in ("A","B")}
    done = save(out/"RESULT.json", result)
    print(done, result["status"], flush=True)


if __name__ == "__main__":
    main()
