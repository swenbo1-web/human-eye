"""Run the frozen no-image tool task on an owned Blender and real stdio/socket."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import statistics
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
sys.path.insert(0, str(HERE))
import inputs
import native


def load_module(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


wire = load_module("_frozen_029_client_034", HERE.parent / "m6_bvh_witness_projection_029" / "driver.py")
wire.HERE, wire.PRIVATE, wire.CYCLE = HERE, PRIVATE, inputs.CYCLE
observe = wire.prior.Client.observe
now = time.perf_counter_ns
read, save, pin = inputs.read, inputs.save, inputs.pin


def same(left, right):
    return wire.json_bits(left) == wire.json_bits(right)


def recorded_host_pair(owned, row, arm):
    start = row["timing"]["started_ns"]
    end = row["timing"]["body_decoded_ns"]
    events = native.events(owned.workspace / "WORKER_EVENTS.jsonl")
    event, = [event for event in events if start <= event.get("started_ns", -1) <= end]
    assert event["status"] == "completed" and event["terminal_geometry_and_file_checks_passed"]
    assert event.get("changed_or_new_PNG_files") == [] and event.get("render_events_after") == 0
    directory = owned.workspace / "WIRE"
    index, = [receipt for receipt in read(directory / "INDEX.json") if receipt["sequence"] == event["sequence"]]
    assert index["response_sendall_completed"]
    directory /= str(event["sequence"]).zfill(3)
    tx, rx = (directory / (k + ".bin") for k in ("REQUEST", "RESPONSE"))
    assert tx.stat().st_size == index["request_bytes"] and rx.stat().st_size == index["response_attempted_bytes"]
    command = "capture_source_region_pair" if arm == "A" else "capture_source_region_batch"
    assert command.encode("ascii") in tx.read_bytes()
    output = read(rx)["result"]["result"]
    prefix = "HUMAN_EYE_BLENDER_MCP:"
    line, = [line for line in output.splitlines() if line.startswith(prefix)]
    envelope = json.loads(line.removeprefix(prefix))["result"]
    packet = envelope.get("capture", envelope)
    return {"command": command, "wire": index, "worker_event": event, "request": pin(tx), "response": pin(rx),
            "packet": packet, "raw_envelope": envelope}, packet


def verify_binding(binding, frozen, loaded, target, ref):
    for label in ("frame", "subframe", "scale_length"):
        assert binding["source_frame"][label] == frozen[label]
    assert binding["source_frame"]["view_layer"] and binding["document_epoch"]
    assert binding["coordinate_frame"] == "world" and binding["unit"] == "m"
    assert binding["host_source_sha256"] == loaded["expected_host_sources"]["blender_host.py"]["sha256"]
    assert binding["target"]["name"] == target and binding["reference"]["name"] == ref
    for role, name in (("target", target), ("reference", ref)):
        identity = binding[role]
        assert identity.get("object_id") and identity.get("instance_id")
        assert same(binding["world_matrices"][role], frozen["objects"][name]["matrix_world"])


def verify_exact_public(public, label, frozen, binding):
    expected = frozen["regions"][label]
    assert public["status"] == "complete" and public["read_only"] is True
    assert public["coordinate_frame"] == "world" and public["unit"] == "m"
    assert public["source_triangle_index_domain"] == "zero_based_object_local_current_evaluated_capture_triangle_rows"
    assert public["region_object"] == binding["target"] and public["reference_object"] == binding["reference"]
    for key, val in (("world_box_m", expected["box_m"]), ("selected_triangle_count", expected["triangle_count"]),
                     ("distance_m", expected["distance_m"]), ("point_a_m", expected["source_point_world_m"]),
                     ("point_b_m", expected["reference_point_world_m"]), ("direction_a_to_b", [0., 0., 1.]),
                     ("source_triangle_a", min(expected["source_witness_triangle_ids"])),
                     ("source_triangle_b", min(expected["cube_witness_triangle_ids"]))):
        assert same(public[key], val), (label, key, public.get(key), val)
    assert public["direction_status"] == "measured"
    assert public["distance_m"] >= frozen["threshold_m"] if expected["threshold_met"] else public["distance_m"] < frozen["threshold_m"]
    return {key: public[key] for key in ("world_box_m", "selected_triangle_count", "distance_m",
             "point_a_m", "point_b_m", "direction_a_to_b", "source_triangle_a", "source_triangle_b")}


def verify_selection(region, reference, label, frozen, source):
    expected = frozen["regions"][label]
    target, ref = (source[frozen[k]] for k in ("target", "reference"))
    assert region["source_triangle_count"] == len(target["triangles"])
    assert region["source_vertex_count"] == len(target["vertices_world_m"])
    assert region["source_triangle_indices"] == expected["triangle_ids"]
    original = [target["triangles"][index] for index in expected["triangle_ids"]]
    assert original == region["source_triangle_vertices"]
    assert original == [[region["source_vertex_indices"][v] for v in tri] for tri in region["faces"]]
    assert same(region["vertices"], [target["vertices_world_m"][v] for v in region["source_vertex_indices"]])
    assert region["source_vertex_indices"] == sorted({v for tri in original for v in tri})
    assert reference["faces"] == ref["triangles"] and same(reference["vertices"], ref["vertices_world_m"])


def verify_rows(arm, folder, owned, client_folder, rows, frozen):
    native_rows, packets = zip(*(recorded_host_pair(owned, row, arm) for row in rows), strict=True)
    loaded = read(client_folder / "LOADED.json")
    bindings = [packet["binding"] for packet in packets]
    for binding in bindings:
        verify_binding(binding, frozen, loaded, frozen["target"], frozen["reference"])
    keys = ("document_epoch", "host_source_sha256", "target", "reference", "source_frame", "world_matrices")
    assert all(bindings[0][key] == item[key] for item in bindings[1:] for key in keys)
    saved = read(frozen["terminal"]["path"])
    source = {obj["name"]: obj["evaluated"] for obj in saved["objects"]}
    if arm == "A":
        assert len(packets) == 2
        published = [row["result"] for row in rows]
        compact = [packet["region"] for packet in packets]
        references = [packet["reference"] for packet in packets]
    else:
        batch = rows[0]["result"]
        assert batch["status"] == "complete" and batch["read_only"] is True and batch["execution_authority"] is False
        assert batch["schema"] == "human-eye-source-region-scoped-batch-v1"
        assert all(batch["binding"][key] == bindings[0][key] for key in keys)
        published = batch["regions"]
        assert [row["index"] for row in published] == [0, 1]
        assert [row["index"] for row in packets[0]["regions"]] == [0, 1]
        compact = [row["region"] for row in packets[0]["regions"]]
        references = [packets[0]["reference"]] * 2
        assert packets[0]["work"]["acquisition_cycles"] == packets[0]["work"]["reference_copies"] == 1
    checked = []
    for label, body, region, reference in zip(frozen["labels"], published, compact, references, strict=True):
        checked.append(verify_exact_public(body, label, frozen, bindings[0]))
        verify_selection(region, reference, label, frozen, source)
    assert checked[0]["distance_m"] < checked[1]["distance_m"]
    for row in rows:
        mid = row["timing"]["id"]
        row["mcp_tx"], row["mcp_rx"] = (pin(client_folder / (mid + ext)) for ext in (".TX.bin", ".RX.bin"))
    result = {"status": "pass", "capture_count": len(native_rows),
              "published_with_independent_exact_truth": checked, "origin": bindings[0],
              "true_threshold_m": frozen["threshold_m"], "threshold_met": [False, True],
              "sequence_native_rpc": native_rows}
    save(folder / "QUALITY.json", result)
    return result


def inspect_hidden_cube(owned, frozen, folder):
    expression = ("import json, bpy\n"
        "s=bpy.context.scene\n"
        f"names={tuple(frozen[k] for k in ('target','reference'))!r}\n"
        "print(json.dumps({'pid':__import__('os').getpid(),'frame':s.frame_current,'subframe':s.frame_subframe,"
        "'scale_length':s.unit_settings.scale_length,'origin':bpy.data.filepath,"
        "'visibility':{name:bpy.data.objects[name].visible_get(view_layer=bpy.context.view_layer) for name in names}}))")
    receipt = owned.native.run(expression, timeout_s=30)
    save(folder / "HIDDEN_QA_RAW.json", receipt)
    result = json.loads(receipt["response"]["result"]["result"])
    assert result["pid"] == owned.pid and Path(result["origin"]).resolve() == Path(owned.native.config["asset_copy"]).resolve()
    assert all(result[key] == frozen[key] for key in ("frame", "subframe", "scale_length"))
    assert result["visibility"] == {frozen["target"]: True, frozen["reference"]: False}
    save(folder / "HIDDEN_QA.json", result)


def slot(folder, arm, frozen, support, window):
    started = now()
    folder.mkdir(parents=True)
    owned = client = None
    done = first = None
    errors, rows, shutdown = [], [], {}
    cpu_begin = cpu_end = None
    try:
        owned = native.Owned(folder / "native", frozen["asset"], support, window)
        client = wire.Client(arm, folder / "client", owned)
        client.open()
        cpu_begin = {"host": wire.counters(owned.pid), "product": wire.counters(client.worker.pid)}
        requests = frozen["requests_A"] if arm == "A" else [frozen["request_B"]]
        for request in requests:
            row = observe(client, request)
            done = now()
            row["timing"]["body_decoded_ns"] = done
            row["timing"]["body_available_ns"] = done - row["timing"]["started_ns"]
            rows.append(row)
            if first is None:
                first = done
            assert not row["tool_error"] and not row["rpc_error"], row["result"]
        cpu_end = {"host": wire.counters(owned.pid), "product": wire.counters(client.worker.pid)}
        business_closed = now()
        inspect_hidden_cube(owned, frozen, folder)
        qa_cost = now() - business_closed
    except Exception:
        errors.append(traceback.format_exc())
        qa_cost = None
    finally:
        for name, instance, closer in (("product", client, getattr(client, "finished", None)),
                                       ("native", owned, getattr(owned, "close", None))):
            if instance is not None:
                try:
                    shutdown[name] = closer()
                except Exception:
                    errors.append(traceback.format_exc())
    closed = now()
    after_close_quality = now()
    if not errors:
        try:
            verify_rows(arm, folder, owned, client.folder, rows, frozen)
        except Exception:
            errors.append(traceback.format_exc())
    task_start = rows[0]["timing"]["started_ns"] if rows else None
    summary = {"status": "pass" if not errors else "fail", "arm": arm, "errors": errors,
               "tool_rows": rows, "shutdown": shutdown, "first_region_available_ns": first - task_start if first else None,
               "complete_two_region_ns": done - task_start if done else None,
               "cold_start_to_complete_ns": done - started if done else None,
               "lifecycle_ns": closed - started, "post_close_verification_ns": now() - after_close_quality,
               "QA_after_reply_ns": qa_cost, "cpu_RSS_before_business": cpu_begin, "cpu_RSS_after_business": cpu_end}
    save(folder / "SLOT.json", summary)
    return {**summary, "ref": pin(folder / "SLOT.json")}


def source_manifest(frozen, window, support):
    modules = [__file__, inputs.__file__, native.__file__, wire.__file__, wire.prior.__file__, wire.task024.__file__,
               HERE / "runtime_entry.py"]
    return {"cycle_id": inputs.CYCLE, "window": window, "support": support, "entry_sources": [pin(x) for x in modules],
            "source_builds": {arm: pin(PRIVATE/"runtime"/arm/"BUILD.json") for arm in "AB"},
            "frozen": pin(PRIVATE/"inputs"/"FROZEN.json"), "task_shell": "ordinary no-image tool via stdio"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight_a", "preflight", "measure", "cold"))
    parser.add_argument("tag")
    parser.add_argument("--window", type=Path, required=True)
    parser.add_argument("--offline", type=Path)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    assert args.tag and Path(args.tag).name == args.tag
    folder = PRIVATE / "runs" / args.tag
    folder.mkdir(parents=True)
    frozen, window = inputs.load(), read(args.window)
    assert window["cycle_id"] == inputs.CYCLE and window["status"] == "available"
    source_freeze = None
    if args.mode != "preflight_a":
        frozen_source_path = PRIVATE/"SOURCE_FREEZE.json"
        frozen_source = read(frozen_source_path)
        source_freeze = pin(frozen_source_path)
        assert frozen_source["status"] == "pass"
        assert frozen_source["inputs"] == pin(PRIVATE/"inputs"/"FROZEN.json")
        assert args.offline and frozen_source["offline"] == pin(args.offline)
        for group in ("builds", "files"):
            for reference in frozen_source[group].values():
                inputs.ver(reference)
    if args.mode == "preflight_a":
        orders = ("A",)
    else:
        assert args.offline and str(read(args.offline)["status"]).lower() == "pass"
        if args.mode != "preflight":
            preflight = read(args.preflight)
            assert preflight["status"] == "pass" and preflight["mode"] == "preflight"
            assert preflight["source_freeze"] == source_freeze
        orders = (("AB",) if args.mode == "preflight" else
                  tuple(frozen["orders"]) if args.mode == "measure" else (frozen["cold_order"],))
    support = native.prepare()
    manifest = source_manifest(frozen, window, support)
    save(folder/"RUN.json", {"mode": args.mode, "orders": orders, "offline": pin(args.offline) if args.offline else None,
                             "preflight": pin(args.preflight) if args.preflight else None, "source_freeze": source_freeze, **manifest})
    mark, groups = now(), []
    status = "pass"
    for wave, order in enumerate(orders, 1):
        cells = {}
        for arm in order:
            result = slot(folder/f"wave_{wave:02d}"/arm, arm, frozen, support, window)
            cells[arm] = {"status": result["status"], "artifact": result["ref"],
                          **{key: result[key] for key in ("complete_two_region_ns","first_region_available_ns",
                                                         "cold_start_to_complete_ns","lifecycle_ns")}}
            status = "fail" if result["status"] != "pass" else status
        groups.append({"wave":wave,"order":order,"arms":cells})
        print(args.mode, wave, {arm: v["status"] for arm, v in cells.items()}, flush=True)
        if status != "pass":
            break
    gains = [1-row["arms"]["B"]["complete_two_region_ns"]/row["arms"]["A"]["complete_two_region_ns"]
             for row in groups if all(row["arms"].get(arm,{}).get("status")=="pass" for arm in "AB")]
    full_gate = bool(args.mode=="measure" and len(gains)==len(frozen["orders"]) and
                     statistics.median(gains)>=.10 and sum(g>0 for g in gains)>=5)
    receipt = {"cycle_id":inputs.CYCLE, "mode":args.mode, "status":status, "groups":groups,
               "performance_gate":full_gate, "gain":gains, "paired_median_gain":statistics.median(gains) if gains else None,
               "B_faster":sum(g>0 for g in gains), "stage_wall_ns":now()-mark,
               "manifest": pin(folder/"RUN.json"),
               "frozen_runtime_builds": manifest["source_builds"], "source_freeze": source_freeze}
    save(folder/"RESULTS.json", receipt)
    return int(status!="pass")


if __name__=="__main__":
    raise SystemExit(main())
