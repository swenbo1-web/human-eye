"""Read the fixed M4 region once through the actual stock 006 desktop stdio entry."""
from __future__ import annotations

import argparse
from collections import Counter
import base64
from copy import deepcopy
import importlib.util
import json
import math
import os
import re
from pathlib import Path
import secrets
import subprocess
import threading
from time import perf_counter_ns as now
import tomllib
import traceback

HERE = Path(__file__).resolve().parent
CYCLE = "M6-PLUGIN-REFERENCE-CONTOUR-011"
RAW = Path("D:/HumanEye/runs") / CYCLE / "baseline"
ASSET = Path("D:/codex data/2026-10-02/fps-blender-models/Yanyite/outputs/Yanyite_Appearance.blend")
ASSET_SHA = "614684bb54bcbea6f2494fe704a0f77dd2a607fdba115a391686abdb362b8a7d"
SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
VERSION = "9.7.2+k049ne002mm006"
INSTALL = RAW.parents[1] / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer/OFFICIAL_INSTALL.json"
CATALOG = INSTALL.parent / "live_001/VISIBLE_CATALOG.json"
M4 = ("75f75b920c9e21a0148cfca110ae04e75b8641d6:"
      "verification/m4_yanyite_opposite_direction_product_native_001/RESULT.json")
HELPER = HERE.parent / "m6_plugin_nearest_entry_002/qualify/engineering.py"
NATIVE = HERE.parent / "m6_post032_profile_036"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


entry = load("_011_stock_stdio", HELPER)
entry.CYCLE, entry.RAW = CYCLE, RAW
pin, check, read, save, need = entry.pin, entry.check, entry.read, entry.save, entry.need


class DesktopClient(entry.Client):
    """Reuse the 002 wire reader and owned cleanup with the exact desktop options."""

    def __init__(self, folder, host, arm, desktop_cfg, server):
        super().__init__(None, folder, host, arm, False)
        self.desktop_cfg, self.server = desktop_cfg, server

    def start(self):
        target = self.folder / "CONFIG.json"
        cfg = deepcopy(self.desktop_cfg)
        cfg["state_file"] = str(self.folder / "STATE.json")
        cfg["audit_file"] = str(self.audit)
        cfg["blender"].update(host=self.host.host, port=self.host.port)
        save(target, cfg)
        prefix = self.arm["command_prefix"]
        command = [self.server["command"], *self.server["args"][:-1], str(target)]
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("HUMAN_EYE_", "PYTHON"))}
        self.stderr = (self.folder / "STDIO.stderr").open("xb")
        self.worker = subprocess.Popen(command, cwd=self.folder, env=env, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=self.stderr,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
        save(self.folder / "LAUNCH.json", {"argv": command, "launcher": self.arm["launcher"],
                   "wrapper_pid": self.worker.pid, "config": pin(target), "no_intermediary_relay": True,
                   "changed_connector_fields": ["state_file", "audit_file", "blender.port"],
                   "local_working_dir": str(self.folder)})
        self.handles["wrapper"] = entry.win.OwnedProcess(self.worker.pid, os.getpid(), prefix[0])
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.reader.start()


def collect_pins():
    stock = read(INSTALL)
    edition = entry.install(INSTALL)
    need((edition["source_sha256"], edition["version"], edition["source_file_count"]) ==
         (SOURCE, VERSION, 145), "wrong installed desktop 006")
    cfg_file = check(stock["desktop_config"])
    cfg = read(check(stock["desktop_connector"]))
    server = tomllib.loads(cfg_file.read_text(encoding="utf-8"))["mcp_servers"]["human_eye_live"]
    need([server["command"], *server["args"]] == [*edition["command_prefix"], "serve", "--config",
                                                   stock["desktop_connector"]["path"]]
         and server["enabled"] and cfg["blender"]["host"] == "127.0.0.1", "unexpected desktop launch")
    need(cfg["project_root"] == edition["site_packages"], "unexpected config source")
    asset = pin(ASSET)
    need(asset["sha256"] == ASSET_SHA, "current Yanyite source did not match the frozen bytes")
    return {"desktop": stock["desktop_config"], "desktop_connector": stock["desktop_connector"],
            "install": pin(INSTALL), "edition": edition, "asset": asset, "support_script": pin(Path(__file__)),
            "transport_helper": pin(HELPER), "m4_source": M4}, cfg, server


def frozen_call(folder):
    historical = subprocess.check_output(["git", "show", M4], cwd=HERE, timeout=20)
    sealed = folder / "M4_PUBLISHED.json"
    with sealed.open("xb") as f:
        f.write(historical)
    case = json.loads(historical)["arms"]["P1"]["actual_requests"][0]
    args = case["arguments"]
    need(case["tool"] == entry.OBSERVE and args["include_image"] and args["response_detail"] == "full"
         and args["query"]["mode"] == "source_region", "unexpected M4 request definition")
    return case["tool"], args, pin(sealed)


def first_payload(row, folder, host, args):
    envelope = row["reply"]["result"]
    text, *images = envelope["content"]
    need(text["type"] == "text" and not envelope["isError"], "unexpected ordinary source region error")
    body = json.loads(text["text"])
    body_file = folder / "RESULT_BODY.json"
    if body_file.exists():
        need(read(body_file) == body, "retained body differs from raw response")
    else:
        save(body_file, body)
    task = body["task_result"]
    value = task["facts"]["surface_proximity"]
    nearest = value["value"]
    frame, = body["frames"]
    visibility = body["facts"]["visibility"]
    region = body["facts"]["region"]
    need(body["result_kind"] == "source_region" and body["status"] == "complete"
         and body["read_only"] is True and body["execution_authority"] is False
         and body["binding"]["runtime_source_sha256"] == SOURCE
         and value["witness_status"] == "measured", "unexpected ordinary source facts")
    need(len(region["source_triangle_indices"]) == 301 and len(region["source_vertex_indices"]) == 225
         and math.isclose(nearest["distance_m"], .8884277344390303, rel_tol=1e-13, abs_tol=1e-13)
         and nearest["nearest_witness"]["direction_a_to_b"] == [0.0, -1.0, 0.0], "historic M4 negative-Y facts differ")
    need(task["region_ref"] == body["region_ref"]
         and region["source_triangle_indices"] == body["region_ref"]["source_triangle_indices"],
         "invalid reusable source ref")
    picture, = images
    need(picture["type"] == "image" and picture["mimeType"] == "image/png", "expected native image")
    png = base64.b64decode(picture["data"], validate=True)
    image_path = Path(frame["image_path"]).resolve(strict=True)
    arrays_path = Path(frame["arrays_path"]).resolve(strict=True)
    need(all(path.is_relative_to(folder.resolve()) for path in (image_path, arrays_path)),
         "unexpected image persistence outside isolated run")
    need(image_path.read_bytes() == png and pin(image_path)["sha256"] == frame["image_sha256"]
         and pin(arrays_path)["sha256"] == frame["arrays_sha256"]
         and frame["frame_identity"] == visibility["frame_identity"]
         and frame["image_ref"] == visibility["image_ref"], "image/visibility source mismatch")
    need(json.loads(check(row["tx"]).read_bytes())["params"]["arguments"] == args, "changed business arguments")
    import numpy as np
    objects = body["binding"]["image_scope"]["objects"]
    target, = [item for item in objects if item["host_id"] == region["host_id"]]
    object_index = target["object_index"]
    selected = region["source_triangle_indices"]
    with np.load(arrays_path, allow_pickle=False) as arrays:
        need(str(arrays["owner_mapping_identity"]) == frame["owner_mapping_identity"],
             "owner array identity changed")
        offset = int(arrays["face_patch_offsets"][object_index])
        local_faces = arrays["triangle_ids"] - offset
        mask = (arrays["owners"] == object_index) & np.isin(local_faces, selected)
        rows, columns = np.nonzero(mask)
        need(len(rows) == visibility["selected_surface_pixels"]
             and np.unique(local_faces[mask]).tolist() == visibility["visible_source_triangle_indices"]
             and [int(columns.min()), int(rows.min()), int(columns.max()), int(rows.max())]
                 == visibility["visible_pixel_bounds"]
             and np.all(np.isfinite(arrays["depth"][mask])), "archive ownership/visibility facts differ")
        local_pixel = {"row": int(rows[0]), "column": int(columns[0]),
                       "local_triangle": int(local_faces[rows[0], columns[0]]),
                       "source": "offline NPZ witness, not present inline in stock first reply"}
    sample = [key for key, field in (("body", body), ("frame", frame), ("visibility", visibility))
              if "sampled_pixel" in field]
    return {"status": body["status"], "observation_status": body["observation_status"],
            "reply_top_level_keys": sorted(body), "frames": len(images), "view_name": frame["view_name"],
            "returned_png": pin(image_path), "returned_array_reference": pin(arrays_path),
            "delivered_sampled_pixel_locations": sample,
            "complete_visibility_witness": visibility["complete_witness"],
            "offline_local_pixel": local_pixel, "visibility_pixel_bounds": visibility["visible_pixel_bounds"],
            "visible_pixels": visibility["selected_surface_pixels"],
            "visible_triangle_count": len(visibility["visible_source_triangle_indices"]),
            "selected_triangles": len(region["source_triangle_indices"]),
            "selected_vertices": len(region["source_vertex_indices"]),
            "region_ref_reusable_present": True, "region_ref_keys": sorted(body["region_ref"]),
            "facts": nearest, "source_mapping": task["source_mapping"],
            "displayed_objects": {name: row["visible"] for name, row in host["geometry"].items()
                                  if row["type"] == "MESH"},
            "text_bytes": len(text["text"].encode("utf8")), "png_bytes": len(png),
            "client_elapsed_ns": row["read_ns"] - row["write_ns"],
            "tx": row["tx"], "rx": row["rx"], "work": body["work"], "stages": body["stages"]}


def readback(attempt):
    """Recover derived evidence from the original reply, without starting a service."""
    started = now()
    folder = RAW / attempt
    result_file = folder / "RESULT.json"
    result = read(result_file)
    inputs = read(check(result["inputs"]))
    archive = pin(folder / "EXECUTED_PROBE.py")
    frozen = inputs["support_script"]
    need(all(archive[k] == frozen[k] for k in ("bytes", "sha256")),
         "original executable source bytes missing")
    for key in ("desktop", "desktop_connector", "asset", "install", "m4_publication"):
        check(inputs[key])
    needed_wire = result["wire"]
    tx = read(check(needed_wire["tx"]))
    rx = read(check(needed_wire["rx"]))
    need(tx["id"] == rx["id"] and tx["params"] == inputs["request"], "incomplete original wire")
    row = {"tx": needed_wire["tx"], "rx": needed_wire["rx"], "reply": rx, "write_ns": 0,
           "read_ns": needed_wire["client_elapsed_ns"]}
    before = read(folder / "BEFORE.json")
    after = read(folder / "AFTER.json")
    need(result["unchanged_frame_geometry"] and entry.prior.geokey(before) == entry.prior.geokey(after)
         and all(before[k] == after[k] for k in ("frame", "subframe", "scale")),
         "baseline front and back snapshots differ")
    payload = first_payload(row, folder, before, inputs["request"]["arguments"])
    need(payload["delivered_sampled_pixel_locations"] == [], "unexpected stock inline pixel witness")
    audit = folder / "service/AUDIT.jsonl"
    traces = [item for item in entry.entries(audit) if item.get("event") == "request_trace"
              and item["trace"]["annotations"].get("mcp_request_id") is not None]
    request, = traces
    trace = request["trace"]
    capture_count = sum(s["name"] == "host.capture" for s in trace["spans"])
    need(request["identity_check"]["actual"]["source_sha256"] == SOURCE
         and trace["annotations"]["delivery"] == "stdio_write_completed"
         and trace["annotations"]["mcp_request_id"] == tx["id"] and capture_count == 1,
         "host trace identity/capture count differs")
    close = read(check(result["stdio_close"]))
    gui = result["native_close"]
    need(close["clean"] and gui["process_reaped"] and gui["forced"] is None
         and gui["source_unchanged"] and gui["owned_copy_unchanged"] and gui["original_addon_unchanged"]
         and not gui["released_port"]["any_listener"] and gui["exit_code"] == 0,
         "original processes or private admission were not closed")
    stdout = folder / "native/GUI.stdout.txt"
    cmds = Counter(re.findall(r"^Queued command: ([A-Za-z_]+)\s*$",
                               stdout.read_text(encoding="utf-8", errors="replace"), re.MULTILINE))
    qa = Counter(read(path)["request"]["type"] for path in (folder / "native/qa_wire").glob("*.json"))
    need(all(cmds[key] >= count for key, count in qa.items()) and (cmds - qa) == {"execute_code": 1},
         "actual business socket queue differs from original capture trace")
    report = {"status": "pass", "cycle_id": CYCLE, "model_turns": 0, "new_blender_processes": 0,
              "new_business_calls": 0, "original_result": pin(result_file), "first_payload": payload,
              "actual_stock_runtime": read(folder / "IDENTITY.json"),
              "audit": pin(audit), "trace": trace, "host_capture_count": capture_count,
              "range_in_scope_objects": read(folder / "RESULT_BODY.json")["frames"][0]["all_object_count"],
              "range_in_scope_triangles": read(folder / "RESULT_BODY.json")["frames"][0]["all_triangle_count"],
              "actual_native_stdio_business_count": sum((cmds - qa).values()),
              "native_stdout": pin(stdout), "geometry_preserved": True,
              "stdio_close": result["stdio_close"], "native_close": gui,
              "original_wall_ns": result["wall_ns"], "service_elapsed_ns": trace["duration_ns"],
              "offline_readback_ns": now() - started,
              "disposition": "Original live stdout succeeded; recover direction from its nested witness object."}
    return save(RAW / "QUALIFIED.json", report), report["status"]


def run(attempt):
    start = now()
    folder = RAW / attempt
    folder.mkdir(parents=True, exist_ok=False)
    result = {"status": "fail", "cycle_id": CYCLE, "model_turns": 0, "errors": []}
    client = host = None
    try:
        inputs, cfg, server = collect_pins()
        tool, args, original = frozen_call(folder)
        inputs["m4_publication"] = original
        inputs["request"] = {"name": tool, "arguments": args}
        gui = load("_011_ordinary_gui", NATIVE / "gui.py")
        gui.CYCLE, gui.PRIVATE, gui.ASSET_SHAS = CYCLE, RAW, {ASSET_SHA: "Yanyite"}
        support = gui.prepare()
        inputs["support"] = support
        result["inputs"] = save(folder / "INPUTS.json", inputs)
        window = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        host = gui.Owned(folder / "native", inputs["asset"], support, window)
        result["native_start_ns"] = now() - start
        before = entry.prior.loadsnap(host, "BEFORE", folder)
        _, svc = entry.prior.api()
        need(entry.prior.check_input("Yanyite", before, svc), "owned frame content differs from archived geometry")
        client = DesktopClient(folder / "service", host, inputs["edition"], cfg, server)
        ready_started = now()
        catalog, identity = client.open()
        result["stdio_ready_ns"] = now() - ready_started
        need({r["name"]: r for r in catalog} == read(CATALOG), "baseline differs from the accepted six tools")
        result["catalog"] = save(folder / "CATALOG.json", catalog)
        result["runtime_identity"] = save(folder / "IDENTITY.json", identity)
        row = client.tool("negative_y_first", tool, args)
        result["wire"] = {"tx": row["tx"], "rx": row["rx"], "client_elapsed_ns": row["read_ns"]-row["write_ns"]}
        result["first_payload"] = first_payload(row, folder, before, args)
        traces, _ = client.traces()
        trace, = traces.values()
        need(str(trace["annotations"]["mcp_request_id"]) == row["id"] and
             trace["annotations"]["delivery"] == "stdio_write_completed", "reply trace mismatch")
        result["service_trace"] = save(folder / "TRACE.json", trace)
        result["service_elapsed_ns"] = trace["duration_ns"]
        result["host_capture_count"] = sum(span["name"] == "host.capture" for span in trace["spans"])
        need(result["host_capture_count"] == 1, "expected a single ordinary host capture")
        result["audit"] = pin(client.audit)
    except Exception:
        result["errors"].append({"phase": "setup_or_capture", "traceback": traceback.format_exc()})
    finally:
        if client is not None:
            try:
                result["stdio_close"] = client.close()
                need(read(check(result["stdio_close"]))["clean"], "owned stdio did not exit cleanly")
            except Exception:
                result["errors"].append({"phase": "stdio_cleanup", "traceback": traceback.format_exc()})
        if host is not None:
            try:
                after = entry.prior.loadsnap(host, "AFTER", folder)
                need(entry.prior.geokey(before) == entry.prior.geokey(after)
                     and all(before[k] == after[k] for k in ("frame", "subframe", "scale")),
                     "geometry or frame was modified by baseline")
                result["unchanged_frame_geometry"] = True
            except Exception:
                result["errors"].append({"phase": "geometry_readback", "traceback": traceback.format_exc()})
            finally:
                try:
                    close = host.close()
                    result["native_close"] = close
                    need(close["status"] == "pass" and close["process_reaped"] and close["forced"] is None
                         and close["exit_code"] == 0 and not close["released_port"]["any_listener"]
                         and close["source_unchanged"] and close["owned_copy_unchanged"]
                         and close["original_addon_unchanged"], "native owner, port, or source cleanup failed")
                    if "first_payload" in result:
                        for key in ("returned_png", "returned_array_reference"):
                            check(result["first_payload"][key])
                except Exception:
                    result["errors"].append({"phase": "native_cleanup", "traceback": traceback.format_exc()})
        if "inputs" in result:
            try:
                for key in ("desktop", "desktop_connector", "install", "asset"):
                    check(inputs[key])
            except Exception:
                result["errors"].append({"phase": "desktop_or_source_digest", "traceback": traceback.format_exc()})
        result["wall_ns"] = now() - start
        result["status"] = "pass" if not result["errors"] and "first_payload" in result else "fail"
        return save(folder / "RESULT.json", result), result["status"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", choices=("attempt_001", "attempt_002", "attempt_003"))
    parser.add_argument("--readback", action="store_true")
    args = parser.parse_args()
    receipt, state = (readback if args.readback else run)(args.attempt)
    print(state, receipt)
    raise SystemExit(state != "pass")
