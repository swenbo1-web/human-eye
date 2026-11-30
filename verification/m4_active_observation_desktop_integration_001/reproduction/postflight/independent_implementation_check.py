"""Read-only audit of the installed desktop integration's closed engineering runs."""

from base64 import b64decode
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
import argparse
import ast
import json
import math
import tomllib

import numpy as np
from PIL import Image


BATCH = "M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001"
PRIOR = "M4-ACTIVE-OBSERVATION-VISIBLE-FOCUS-001"
PRIOR_NATIVE = "26fed9a6d34d9b64d6bf3f2e56436a929a3a9ea744f0f6d5219889aad6a6dfac"
BASE_SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
NEW_SOURCE = "f21b26f6512a18460efa0a66c1b3337ac16af5fa8fe059f7673070a211b05775"
ORDINARY = ["human_eye_scene_observe", "human_eye_transform", "human_eye_connection_status",
            "human_eye_clearance_segment", "human_eye_arm_twist_observe", "human_eye_surface_nearest"]
DEDICATED = ["human_eye_spatial_relations", "human_eye_surface_nearest"]
ACTIVE = ("RAIL_NATURAL", "h13", "h13_EXPLICIT", "h13_WARM", "h13_NO_IMAGE", "h14")
ORIGINAL_FIELDS = ("color", "depth", "owners", "triangle_ids", "face_patch_offsets", "display_object_mask")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(Path(path).read_bytes())


def stamp(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": sha256(data).hexdigest()}


def check(mark):
    path = Path(mark["path"])
    need(stamp(path) == mark, "closed proof bytes changed/" + path.name)
    return path


def write_receipt(path, value):
    raw = (json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False, indent=2) + "\n").encode()
    parsed = json.loads(raw)
    with path.open("xb") as f:
        f.write(raw)
    need(path.read_bytes() == raw and read(path) == parsed, "full receipt readback changed")
    return stamp(path)


def prior_optics(root):
    run = root.parent / PRIOR
    audit = stamp(run / "postflight/FORMAL_AUDIT_DERIVED.json")
    need(audit["sha256"] == PRIOR_NATIVE, "prior independently measured native frames no longer exact")
    report = read(check(audit))
    old = report["arms"]["E"]
    confirmed = report["audit_script"]["sha256"]
    source = run / "postflight/frozen_sources/verification/m4_active_observation_visible_focus_001/grade.py"
    need(stamp(source)["sha256"] == confirmed, "frozen pure optical helper differs from audited source")
    spec = spec_from_file_location("prior_frozen_physical_readback_verifier", source)
    grade = module_from_spec(spec)
    spec.loader.exec_module(grade)
    grade.bind(run)
    return grade, old, audit


def actual_host(folder, fixture, optics):
    closed = read(folder / "HOST_CLOSED.json")
    stop = read(folder / "HOST_EXIT.json")
    ready = read(folder / "HOST_READY.json")
    proc = read(folder / "BLENDER_SPAWN.json")
    need(stop["returncode"] == 0 and stop["read_only_close"] == closed and
         stop["pid"] == ready["pid"] == proc["pid"] == closed["pid"]
         and closed["raw_host_geometry_unchanged"] and closed["failure"] is None and closed["restored_scope"] == "RAIL",
         "cold genuine Blender lifecycle or native source close not proved")
    assets = (("asset", fixture["asset"], "input.blend"), ("rail_asset", fixture["ordinary_rail_asset"], "ordinary_rail.blend"))
    for key, original, name in assets:
        local = stamp(folder / name)
        need(local == ready[key] == closed[key + "_before"] == closed[key + "_after"]
             and local["sha256"] == original["sha256"] and local["bytes"] == original["bytes"],
             "native source file changed or diverged from retained original")
    stock = read(check(fixture["stock"]))["scenarios"]
    initial, final = [read(check(closed[k])) for k in ("initial", "final")]
    for cap in (initial, final):
        optics.base.verify_capture(cap, "RAIL", stock)
    transitions = [("switch", "RAIL", "h13"), ("switch", "h13", "h14"), ("finish", "h14", "RAIL")]
    need([(x["operation"], x["before"], x["after"]) for x in closed["scope_controls"]] == transitions,
         "native source document sequence changed")
    for n, event in enumerate(closed["scope_controls"], 1):
        event_file = folder / "control" / f"{n:03d}_RX.json"
        need(read(event_file) == event, "raw scope change receipt altered")
        check(event["request"])
        for side in ("before", "after"):
            optics.base.verify_capture(read(check(event[side + "_capture"])), event[side], stock)
    events, ids, resources = [], set(), {}
    last = 0
    for n, e in enumerate(closed["events"], 1):
        p = folder / "host_wire" / f"{n:03d}"
        need(read(p / "RECEIPT.json") == e and check(e["tx"]) == p / "TX.bin" and check(e["rx"]) == p / "RX.bin"
             and e["product_host_provenance"] == "unmodified_installed_read_template"
             and last <= e["started_ns"] <= e["template_checked_ns"] <= e["stock_host_done_ns"] <= e["sent_ns"] <= e["guard_finished_ns"],
             "actual stock raw TCP packet, ordering, or template provenance changed")
        command = read(check(e["tx"]))
        need(command["type"] == "execute_code" and set(command["params"]) == {"code"},
             "unexpected genuine stock TCP command envelope")
        entries = [x.value for x in ast.parse(command["params"]["code"]).body if isinstance(x, ast.Assign)
                   and len(x.targets) == 1 and isinstance(x.targets[0], ast.Name) and x.targets[0].id == "_request"]
        expr, = entries
        request = json.loads(ast.literal_eval(expr.args[0]))
        answer = read(check(e["rx"]))
        prefix = "HUMAN_EYE_BLENDER_MCP:"
        text = answer["result"]["result"]
        need(answer["status"] == "success" and answer["result"]["executed"] is True
             and text.startswith(prefix) and text.endswith("\n"), "native underlying TCP read did not close stock protocol")
        reply = json.loads(text[len(prefix):])
        need(reply["id"] == request["id"] == e["command_id"] and request["id"] not in ids
             and request["command"] == e["command"] and reply.get("error") == e["stock_error"],
             "actual request and underlying native response identity diverged")
        ids.add(request["id"])
        p = reply.get("result")
        # The nearest command wraps its scene delta one layer deeper than a full capture.
        raw = p
        if isinstance(p, dict) and p.get("schema") == "human-eye-scene-delta-v1" and "capture" in p["capture"]:
            raw = {**p, "capture": p["capture"]["capture"]}
        cap = optics.flow.decode_capture(raw, resources)
        if cap and cap.get("capture_scope") == "complete_scene_meshes":
            optics.base.verify_capture(cap, e["scenario"], stock)
        events.append({"event": e, "request": request, "payload": p, "capture": cap})
        last = e["guard_finished_ns"]
    need(closed["counts"]["read"] == len(events) and closed["counts"]["rejected"] ==
         sum(e["event"]["stock_error"] is not None for e in events), "closed native read ledger omits host transaction")
    return closed, events, initial, stock


def wires(folder, source, closed, transfers):
    index = read(folder / "WIRE_INDEX.json")
    audits = read(folder / "AUDIT_PINS.json")
    logs = {name: check(p).read_bytes() for name, p in audits.items()}
    clients = {}
    for endpoint in ("ordinary", "dedicated"):
        f = folder / endpoint
        active, stopped = (read(f / name) for name in ("SPAWN.json", "CLOSED.json"))
        configuration = tomllib.loads(check(active["registered_mcp_config"]).read_text(encoding="utf8"))
        entry = configuration["mcp_servers"]["human_eye_live"]
        need(active["pid"] == stopped["pid"] and stopped["process_exit"] == stopped["trailing_bytes"] == 0
             and stopped["closed_from_public_eof"] and stopped["closed_ns"] <= closed["close_ns"]
             and active["profile"] is False and active["standard_registration_exact"] == (endpoint == "ordinary")
             and active["argv"] == [entry["command"], *entry["args"], *([] if endpoint=="ordinary" else ["--spatial-task-only"])]
             and active["registered_runtime"]["identity"]["source_sha256"] == source,
             "client did not run exact configured desktop launcher to quiet EOF")
        check(active["registered_connector"])
        clients[endpoint] = {"started": stamp(f / "SPAWN.json"), "closed": stamp(f / "CLOSED.json")}
    rows = {}
    last = 0
    for n, row in enumerate(index, 1):
        f = folder / "wire" / f"{n:03d}"
        need(read(f / "RECEIPT.json") == row and row["id"] == n and row["label"] not in rows
             and last <= row["started_ns"] <= row["closed_ns"], "public exchange ordering lost")
        need(check(row["tx"]) == f / "TX.bin" and check(row["rx"]) == f / "RX.bin", "indexed public raw request files changed")
        tx, rx = (read(f / f"{key}.bin") for key in ("TX", "RX"))
        result = rx.get("result", {})
        blocks = result.get("content", [])
        body = json.loads(blocks[0]["text"]) if blocks else None
        images = []
        if blocks:
            need(blocks[0]["type"] == "text", "first actual MCP block is not text")
            for x in blocks[1:]:
                need(x["type"] == "image" and x["mimeType"] == "image/png", "wrong actual MCP image order/type")
                images.append(b64decode(x["data"], validate=True))
        need(tx["id"] == rx["id"] == n and tx["method"] == row["method"] and tx["jsonrpc"] == rx["jsonrpc"] == "2.0"
             and row["image_blocks"] == len(images) and row["rejected"] == ("error" in rx or result.get("isError") is True),
             "public wire IDs, tool method, image count or acceptance altered")
        if row["method"] == "initialize":
            meta = result["_meta"]["human_eye"]
            need(meta["source_sha256"] == source and meta["production_mode"] and meta["source_kind"] == "installed_distribution",
                 "public initialize did not actually load expected registered installed implementation")
        audit = logs[row["run"]]
        start, stop = row["audit_size_before"], row["audit_size_after"]
        need(0 <= start <= stop <= len(audit) and (start == stop or audit[start:stop].endswith(b"\n")), "audit partial packet")
        events = [json.loads(x) for x in audit[start:stop].splitlines()]
        calls = [x for x in transfers if row["started_ns"] <= x["event"]["started_ns"] <=
                 x["event"]["stock_host_done_ns"] <= row["closed_ns"]]
        need(all(x["event"]["scenario"] == row["scope"] for x in calls), "public exchange host capture crossed document")
        last = row["closed_ns"]
        for a in row["new_files"]:
            check(a)
        rows[row["label"]] = {"index": row, "TX": tx, "RX": rx, "body": body, "blocks": images,
                              "host": calls, "audit": events}
    need(sum(len(r["host"]) for r in rows.values()) == len(transfers), "unattributed native read outside public receipt")
    ordinary_rows = rows["ordinary_TOOLS_LIST"]["RX"]["result"]["tools"]
    dedicated = rows["dedicated_TOOLS_LIST"]["RX"]["result"]["tools"]
    need([x["name"] for x in ordinary_rows] == ORDINARY and [x["name"] for x in dedicated] == DEDICATED
         and ordinary_rows[-1] == dedicated[-1] and rows["DEDICATED_RECOVERY"]["RX"]["result"]["tools"] == dedicated,
         "actual desktop alias tools/list method or dedicated recovery contract changed")
    return rows, clients, len(index)


def one_capture(row, expected, require_capture=True):
    h, = row["host"]
    need(h["request"]["command"] == expected and h["event"]["stock_error"] is None
         and (not require_capture or h["capture"] is not None), "read disagrees with actual admitted native operation")
    return h


def role_points(geometry, mesh, point):
    from fractions import Fraction
    return min(geometry.point_triangle_sq(point, tuple(tuple(Fraction(x) for x in mesh["vertices"][i]) for i in tri))
               for tri in mesh["faces"])


def legacy(rows, native, optics):
    from fractions import Fraction
    base = optics.base
    need(rows["DIRECTORY"]["body"]["status"] == "complete" and rows["DIRECTORY"]["host"]
         and [x["object_id"] for x in rows["DIRECTORY"]["body"]["objects"]] ==
         [x["object_id"] for x in one_capture(rows["DIRECTORY"], "capture_directory", False)["payload"]["objects"]],
         "actual directory ordered object list does not come from current native read")
    by_name = {x["name"]: x for x in rows["DIRECTORY"]["body"]["objects"]}
    native_by_id = {m["object_id"]: m for m in native["meshes"]}
    target, rail = [by_name[name]["object_id"] for name in ("M21", "M13")]
    m1, m2 = native_by_id[target], native_by_id[rail]
    dist, pairs = base.material.exact_nearest(m1, m2, base.geometry)
    need(dist == Fraction(1, 4), "independent full rail gap is not 0.5 m")
    exact = {m["name"]: str(base.material.exact_nearest(m1, m, base.geometry)[0]) for m in native["meshes"] if m["object_id"] != target}
    need([k for k, x in exact.items() if Fraction(x) == min(map(Fraction, exact.values()))] == ["M13"],
         "ordinary closest ranking is not the current exact global nearest object")
    outcomes = {}
    for label, field, actual, mm in (("PAIR_NAMED", "name", ["M21", "M13"], 500.0), ("PAIR_ID_NO_MM", "id", [target, rail], None)):
        row = rows[label]
        cap = one_capture(row, "capture_task")["capture"]
        body = row["body"]
        args = row["TX"]["params"]["arguments"]
        need(row["TX"]["params"]["name"] == "human_eye_scene_observe" and not row["index"]["rejected"] and not row["blocks"]
             and args["query"]["objects"] == [{field: y} for y in actual]
             and [x["object_id"] for x in body["binding"]["objects"]] == [target, rail]
             and body["binding"]["scene_revision"] == cap["revision"]
             and set(x["object_id"] for x in cap["meshes"]) == {target, rail}, "ordinary pair lost current designated object order/provenance")
        for x in cap["meshes"]:
            original = native_by_id[x["object_id"]]
            need(all(x[k] == original[k] for k in ("faces", "vertices", "name")), "selected pair mesh differs from the held real native geometry")
        value = body["facts"]["surface_proximity"]["value"]
        p, q = [tuple(Fraction(x) for x in value["nearest_witness"][k]) for k in ("a", "b")]
        need(value["distance_m"] == .5 and (value.get("distance_mm") == mm if mm else "distance_mm" not in value)
             and all(role_points(base.geometry, m, pt) == 0 for m, pt in ((m1, p), (m2, q)))
             and sum((x-y)**2 for x,y in zip(p,q,strict=True)) == dist,
             "measured pair lost actual point witness or conditional user-facing mm convention")
        outcomes[label] = {"distance_m": value["distance_m"], "distance_mm": value.get("distance_mm"), "mm_present": "distance_mm" in value,
                           "RX": row["index"]["rx"], "native_capture": row["host"][0]["event"]["rx"]}
    bad = rows["NEAREST_BAD_SELECTOR"]
    need(bad["index"]["rejected"] and not bad["host"] and not bad["blocks"]
         and "exactly one" in bad["body"]["error"], "invalid nearest selector reached host or did not reject")
    for label, selector in (("NEAREST_NAME", {"name":"M21"}), ("NEAREST_ID", {"id":target})):
        row = rows[label]
        host = one_capture(row, "capture_nearest_candidates")
        witness = host["payload"]["capture"]
        cap = host["capture"]
        body = row["body"]
        args = row["TX"]["params"]
        cover = body["coverage"]
        need(args == {"name":"human_eye_surface_nearest", "arguments":{"target":selector}}
             and witness["protocol"] == "single-read-surface-candidates-v1"
             and witness["focal_id"] == target and body["focal"] == {"id":target,"name":"M21"}
             and body["binding"]["scene_revision"] == cap["revision"]
             and body["binding"]["document_epoch"] == cap["host_identity"]["document_epoch"]
             and cover["targets_excluding_focal"] == len(exact)
             and cover["distance_valid"] + cover["strictly_excluded"] + cover["unresolved"] == len(exact)
             and body["status"] in ("complete", "partial"), "nearest actual public result does not bind current stock ranked input")
        complete = body["status"] == "complete"
        chosen = body["nearest_objects"] if complete else body["best_known_objects"]
        gap = body["distance_m"] if complete else body["best_known_distance_m"]
        need(chosen[0] == {"id":rail, "name":"M13"} and gap == .5 and (complete or body["unresolved"]),
             "legacy nearest did not recover and report current M21 to M13 result")
        outcomes[label] = {"status": body["status"], "candidate": chosen[0]["name"], "distance_m": gap,
                           "coverage": cover, "RX": row["index"]["rx"], "nearest_native_RX": host["event"]["rx"]}
    d = rows["DEDICATED_REJECT_ORDINARY"]
    need(d["index"]["rejected"] and not d["host"] and "server mode" in d["body"]["error"], "dedicated entry no longer isolates explicit protocol boundary")
    return {"same_current_role_pair": ["M21","M13"], "true_independent_ranked_squared_m": exact,
            "verified_target_reference_source_triangle_pairs": [list(x) for x in sorted(pairs)], "cases": outcomes}


def bound_focus(row, cap, optics):
    from fractions import Fraction
    body = row["body"]
    focus, binding = body["facts"]["focus"], body["binding"]
    m=cap["meshes"]
    a,b=optics.base.source_role(cap,focus)
    ref=focus["region_ref"]
    nearest=focus["nearest_surface"]
    witness=nearest["witness"]
    current=cap["capture_state"]
    instances=cap["host_identity"]["object_instances"]
    ordered=[{"host_id":x["object_id"],"instance_id":instances[x["object_id"]],"vertices":x["vertices"],"faces":x["faces"]} for x in m]
    fingerprint=optics.view.old.fingerprint
    geometry=optics.base.geometry
    require_generation = {key:current[key] for key in ("instance_id","epoch","revision")}
    need(binding["capture_state"]==current and binding["document_epoch"]==ref["document_epoch"]==cap["host_identity"]["document_epoch"]
         and binding["scene_revision"]==cap["revision"] and require_generation==ref["capture_generation"]
         and ref["region_id"]=="source-region:"+fingerprint({k:v for k,v in ref.items() if k!="region_id"})
         and witness["ordered_geometry_sha256"]==ref["ordered_geometry_sha256"]==fingerprint(ordered),
         "current public source frame does not bind actual own native geometry, generation, and epoch")
    points=[]
    rows=[]
    for idx, key in ((a,"a"),(b,"b")):
        role=witness[key]
        pt=tuple(map(Fraction,role["point_m"]))
        tr=role["source_triangle_index"]
        mesh=m[idx]
        src=tuple(tuple(Fraction(x) for x in mesh["vertices"][k]) for k in mesh["faces"][tr])
        need(role["host_id"]==mesh["object_id"] and role["instance_id"]==instances[role["host_id"]]
             and geometry.point_triangle_sq(pt,src)<=Fraction(1,2**72),
             "public focus gap witness is not on its indexed current evaluated triangle")
        points.append(pt)
        rows.append(tr)
    distance,ties=optics.base.material.exact_nearest(m[a],m[b],geometry)
    gap=math.sqrt(float(distance))
    need(nearest["status"]=="measured" and tuple(rows) in ties
         and ref["source_triangle_indices"]==focus["task_source_triangle_indices"]==[rows[0]]
         and focus["primary_source_triangle_index"]==rows[0]
         and ref["host_id"]==m[a]["object_id"] and ref["instance_id"]==instances[ref["host_id"]]
         and math.isclose(nearest["distance_m"],gap,rel_tol=2e-14,abs_tol=1e-14)
         and math.isclose(math.sqrt(float(sum((x-y)**2 for x,y in zip(*points,strict=True)))),gap,rel_tol=2e-14,abs_tol=1e-14),
         "exact raw full object pair doesn't support the current gap or primary source row")
    if "task_focus" in body["facts"]:
        current_roles=body["facts"]["task_focus"]
        need(current_roles["status"]=="resolved" and current_roles["focal"]["selected"]["host_id"]==m[a]["object_id"]
             and current_roles["reference"]["selected"]["host_id"]==m[b]["object_id"],
             "natural roles did not resolve on newest actual captured geometry")
    return a,rows[0],{"roles":[m[a]["name"],m[b]["name"]],"source_rows":rows,"gap_world_m":gap,
                      "ordered_geometry_sha256":ref["ordered_geometry_sha256"], "current_document_epoch":ref["document_epoch"]}


def rgb(raw):
    with Image.open(BytesIO(raw)) as picture:
        need(picture.format=="PNG" and picture.mode=="RGB" and picture.size==(512,512), "image original PNG representation changed")
        return np.asarray(picture).copy()


def equal_arrays(now,old):
    with np.load(now,allow_pickle=False) as n,np.load(old,allow_pickle=False) as o:
        return all(n[k].dtype==o[k].dtype and n[k].shape==o[k].shape and n[k].tobytes()==o[k].tobytes() for k in ORIGINAL_FIELDS)


def physical(frame, cap, body, optics, origin, *,owner,source):
    png=frame.with_suffix(".png")
    data=png.read_bytes()
    png_pin, archive=stamp(png),stamp(frame)
    need(png_pin["sha256"]==origin["PNG"]["sha256"] and data==check(origin["PNG"]).read_bytes()
         and equal_arrays(frame,check(origin["NPZ"])), "installed integration changed original audited-camera optical array or PNG")
    with np.load(frame,allow_pickle=False) as p:
        color,depth,owners,indices,offsets=[p[k] for k in ("color","depth","owners","triangle_ids","face_patch_offsets")]
        with np.load(check(origin["NPZ"]),allow_pickle=False) as native_arrays:
            current_scope = p["image_scope_identity"].item()
            # Reading the packed float64 bytes leaves each current archive and compressed size intact.
            need(isinstance(current_scope,str) and len(current_scope)==len(native_arrays["image_scope_identity"].item())==64,
                 "per-generation archive scope token missing")
        need(np.array_equal(rgb(data),color) and depth.shape==owners.shape==indices.shape==(512,512)
             and depth.dtype==np.dtype("<f8") and np.array_equal(offsets,np.cumsum([0]+[len(m["faces"]) for m in cap["meshes"]]))
             and p["display_identity"].item()==body["binding"]["display_identity"],
             "raw archive did not contain same RGB, complete native owner ordering, float64 depth or current display binding")
        mask=np.isfinite(depth)&(depth>0)&(owners==owner)&(indices==offsets[owner]+source)
        valid=int(mask.sum())
        focus=body["facts"]["focus"]
        sample=focus.get("sample")
        if sample and valid>=16:
            point=sample["sampled_pixel"]
            need(mask[point["row"],point["column"]] and point["source_triangle_index"]==source,
                 "actual sampled public pixel not nearest valid current target source in retained archive")
        need(valid==origin["winning_source_pixels"], "native current mask differs from previous independently ray checked pose")
        counts=optics.loc.boundary(mask,color)
        scope={k:p[k].item() for k in ("display_identity","image_scope_identity","owner_mapping_identity")}
    return ({"view":origin["view"],"PNG":png_pin,"NPZ":archive,
             "actual_unchanged_camera_physically_certified_against_premerge":origin["same_actual_camera_matrices"],
             "current_archive_scope":scope,"counts":counts},mask,color)


def mounted_old(arm,label):
    out=arm["cases"][label]
    raw=read(check(out["actual_public_RX"]))
    return out,json.loads(raw["result"]["content"][0]["text"])


def reopen(row,label,reopens,closed):
    items=[x for x in reopens if x["label"]==label]
    frames=row["body"]["frames"]
    locator=row["body"].get("focus_locator")
    need(len(items)==len(row["blocks"])==len(frames)+int(locator is not None), "not every published image was actually same-path reopened")
    for i,item in enumerate(items,1):
        native=check(item["png"])
        described=frames[0] if i==1 else locator
        need(item["kind"]==("original" if i==1 else "locator")
             and Path(item["public_path"])==native==Path(described["image_path"])
             and item["public_rpc_id"]==row["index"]["id"] and item["content_block_index"]==i
             and native.read_bytes()==row["blocks"][i-1] and item["png"]["sha256"]==described["image_sha256"]
             and item["png"]["bytes"]==described["PNG_bytes"] and item["closed_slot_reopened_ns"]>=closed["close_ns"],
             "claimed same-operation output unavailable after observed original process close")
    return items


def active_b(rows,old,closed,fixture,stock,optic,reopens):
    evaluated={}
    request=read(check(fixture["requests"]))["arguments"]
    for label in ACTIVE:
        w=rows[label]
        b=w["body"]
        cap=one_capture(w,"capture")["capture"]
        scope=w["index"]["scope"]
        optic.base.verify_capture(cap,scope,stock)
        owner,row,near=bound_focus(w,cap,optic)
        record=w["index"]
        args=w["TX"]["params"]["arguments"]
        if label!="h13_EXPLICIT":
            base=request["RAIL_NATURAL" if scope=="RAIL" else scope]
            expected={**base,"include_image":False} if label=="h13_NO_IMAGE" else base
            need(args==expected and set(base)=={"query","task_instruction"}, "native ordinary request is not the exact frozen natural entry without hints")
        else:
            roles=read(check(fixture["requests"]))["explicit_h13_current_roles"]
            need(args=={"query":{"mode":"active_observation","objects":[{"id":roles["target"]["host_id"]}],
                        "focus":{"task_region":{"reference":{"id":roles["reference"]["host_id"]},"relation":"nearest_surface"}}}},
                 "explicit fallback introduced extra pose source scope or prompt hints")
        focus=b["facts"]["focus"]
        current=focus.get("sample")
        previous,raw=mounted_old(old,label)
        before=raw["facts"]["focus"].get("sample")
        need(b["status"]==previous["status"] and not record["rejected"]
             and b["binding"].get("camera_identity")==raw["binding"].get("camera_identity")
             and b["binding"]["runtime_source_sha256"]==NEW_SOURCE,
             "formal ordinary candidate status or independently aligned camera policy changed")
        if current is not None:
            volatile=("frame_identity","image_ref")
            need({k:x for k,x in current.items() if k not in volatile}=={k:x for k,x in before.items() if k not in volatile},
                 "actual same-source point, direction or selected camera pixel changed")
        x=[v for v in w["audit"] if v["event"]=="active_observation_render_attempt"]
        y=[v for v in w["audit"] if v["event"]=="observe"]
        need(len(y)==1 and y[0]["status"]==b["status"] and all(v["trace_id"]==y[0]["trace_id"] for v in x),
             "native work audit not tied to same output request")
        work=y[0]["task_work"]
        count=len(x)
        need(count==work["raster_attempts"]==work["raster_completed"]==previous["actual_rasters"] and count<=2,
             "actual renderer attempt and successful tally drifted or exceeded real two-frame budget")
        real=reopen(w,label,reopens,closed)
        inserted=[Path(v["path"]) for v in record["new_files"] if Path(v["path"]).suffix==".npz"]
        need(len(inserted)==count and set(Path(v["path"]).suffix for v in record["new_files"])<={".npz",".png"},
             "private post-call output file ledger contradicts actual on-disk array construction")
        archives=[]
        if count:
            for expected, attempt in zip(previous["constructed_frames"],x,strict=True):
                corresponding=[p for p in inserted if equal_arrays(p,check(expected["NPZ"]))]
                path,=corresponding
                need(attempt["view_name"]==expected["view"], "audited optical pose did not line up with original real render candidate")
                prepared=physical(path,cap,b,optic,expected,owner=owner,source=row)
                archives.append(prepared)
                inserted.remove(path)
            need(work["NPZ_bytes"]==work["temporary_encoded_archive_bytes"]==sum(a[0]["NPZ"]["bytes"] for a in archives),
                 "actual encoded archive bytes not whole real per-slot file sizes")
        else:
            need(not inserted and work["NPZ_bytes"]==work["temporary_encoded_archive_bytes"]==0,
                 "warm or no-image charged compressed output bytes or recreated a file")
        if label=="h13_NO_IMAGE":
            need(b["status"]=="predicted" and current is None and not real and not w["blocks"] and "focus_locator" not in b,
                 "no-image still has served evidence")
        else:
            original=real[0]
            manifest=b["frames"][0]
            need(current["frame_identity"]==manifest["frame_identity"]==original["frame_identity"]
                 and current["image_ref"]==manifest["image_ref"]==original["image_ref"], "served frame and public source anchor diverged")
            actual_original=check(original["arrays"])
            if count:
                selected,=[v for v in archives if Path(v[0]["NPZ"]["path"])==actual_original]
            else:
                expected=previous["delivered"]
                selected=physical(actual_original,cap,b,optic,expected,owner=owner,source=row)
            measurement,mask,colors=selected
            need(measurement["counts"]["visible_source_pixels"]==current["primary_surface_pixels"]==current["selected_surface_pixels"],
                 "evidence did not measure declared same-frame visible primary target mesh pixels")
            auxiliary=b.get("focus_locator")
            if auxiliary:
                changed=optic.loc.deltas(colors,rgb(w["blocks"][1]),mask)
                independent_original=optic.loc.boundary(mask,colors)
                independent_marked=optic.loc.boundary(mask,rgb(w["blocks"][1]))
                scope_meta=measurement["current_archive_scope"]
                need(auxiliary["source_arrays_sha256"]==original["arrays"]["sha256"]
                     and auxiliary["source_owner_mapping_identity"]==scope_meta["owner_mapping_identity"]
                     and auxiliary["source_host_binding_sha256"]==b["binding"]["binding_sha256"]
                     and auxiliary["source_image_sha256"]==original["png"]["sha256"]
                     and auxiliary["source_frame_identity"]==original["frame_identity"]
                     and auxiliary["source_image_ref"]==original["image_ref"]
                     and auxiliary["object_index"]==owner and auxiliary["source_triangle_index"]==row==0
                     and auxiliary["visible_source_pixels"]==int(mask.sum())==6178
                     and auxiliary["original_content_block_index"]==1 and auxiliary["native_content_block_index"]==2
                     and auxiliary["mask_sha256"]==sha256(np.ascontiguousarray(mask).tobytes()).hexdigest()
                     and independent_original["contrasting_target_boundary_pixels"]==0
                     and independent_marked["contrasting_target_boundary_pixels"]>=4
                     and changed["modified_non_target_pixels"]==0 and changed["target_support_exactly_equals_changed"],
                     "visible locator was not derived solely from finite nearest selected original source pixels in same current frame")
                locator_result={"PNG":real[1]["png"],"modified_pixels":changed["modified_target_pixels"],
                                 "outside_source_changes":changed["modified_non_target_pixels"],
                                 "original_contrast":independent_original,"derived_contrast":independent_marked}
            else:
                need(label in ("RAIL_NATURAL","h14"), "real selected opening view omitted expected separately labelled aid")
                locator_result=None
        visible=[v["primary_verified_pixels"] for v in focus["views"]]
        if count:
            need(visible==[p[0]["counts"]["visible_source_pixels"] for p in archives], "current all-view source pixel counts did not match both retained archives")
        entry={"status":b["status"],"actual_original_rasters":count,"view_target_pixels":visible,
               "current_near":near,"physical_rasters":[v[0] for v in archives],"image_readback":real,"RX":record["rx"],
               "stock_read_RX":w["host"][0]["event"]["rx"],"capture_state":cap["capture_state"],
               "actual_original_NPZ_bytes":work["NPZ_bytes"],"region_ref":focus["region_ref"]}
        if current is not None:
            entry.update(actual_delivered=measurement, locator=locator_result)
        evaluated[label]=entry
    a,w,c=[evaluated[k] for k in ("h13","h13_WARM","h14")]
    need(w["actual_original_rasters"]==0 and w["image_readback"][0]["image_ref"]==a["image_readback"][0]["image_ref"]
         and all(v["png"]==r["png"] for v,r in zip(w["image_readback"],a["image_readback"],strict=True))
         and c["status"]=="unknown" and c["view_target_pixels"]==[0,0] and not c["locator"]
         and c["image_readback"][0]["png"]["sha256"]==a["image_readback"][0]["png"]["sha256"]
         and c["image_readback"][0]["frame_identity"]!=a["image_readback"][0]["frame_identity"]
         and c["image_readback"][0]["arrays"]["sha256"]!=a["image_readback"][0]["arrays"]["sha256"]
         and c["current_near"]["current_document_epoch"]!=a["current_near"]["current_document_epoch"],
         "closed control same raw RGB was confused with open-source ownership or warm served wrong original")
    return evaluated


def manual(rows, optic, stock):
    original=rows["h13_SOURCE_FALLBACK"]
    reused=rows["h13_REGION_REF"]
    ref=original["body"]["region_ref"]
    next_ref=reused["body"]["region_ref"]
    a,b=[one_capture(w,"capture")["capture"] for w in (original,reused)]
    for cap in (a,b):
        optic.base.verify_capture(cap,"h13",stock)
    region=original["TX"]["params"]["arguments"]["query"]
    reuse=reused["TX"]["params"]["arguments"]["query"]
    dir_row=rows["h13_DIRECTORY"]
    directory=one_capture(dir_row,"capture_directory",False)["payload"]
    same=[x for x in directory["objects"] if x["object_id"]==ref["host_id"]]
    need(len(same)==1 and any(m["object_id"]==ref["host_id"] and len(m["faces"])>0 for m in a["meshes"])
         and ref==next_ref==reuse["region_ref"] and region["region"]["object"]["id"]==ref["host_id"]
         and ref["source_triangle_indices"]==region["region"]["source_triangle_indices"]==[0]
         and ref["document_epoch"]==a["host_identity"]["document_epoch"]==b["host_identity"]["document_epoch"]
         and region["reference"]==reuse["reference"] and not original["blocks"] and not reused["blocks"],
         "explicit source or remembered current region does not belong to the same actual scoped capture")
    proximity=[]
    for w in (original,reused):
        v=w["body"]["task_result"]["facts"]["surface_proximity"]
        need(v["status"]=="measured" and abs(v["value"]["distance_m"]-.03125)<1e-8
             and "distance_mm" not in v["value"],"manual checked source control lost exact pair m-only display")
        proximity.append(v)
    need(proximity[0]==proximity[1],"same scope source region reference changed current measured witness")
    return {"current_source_row":0,"visible_in_fresh_directory":True,"witness_gap_m":proximity[0]["value"]["distance_m"],
            "original_TX_RX":{"TX":original["index"]["tx"],"RX":original["index"]["rx"]},
            "ref_read_TX_RX":{"TX":reused["index"]["tx"],"RX":reused["index"]["rx"]}}


def desktop(root):
    run=root/"preflight/desktop/final"
    path=run/"registration/RESULT.json"
    data=read(path)
    need(data["passed"] and data["native_launches"]==data["models"]==0 and not data["human_GUI_dispatch_used"],
         "desktop rehearsal overstates native/model/GUI coverage")
    mount=["A","B","restored"]
    for label in mount:
        raw=data[label]
        real=data[label+"_actual_client"]
        want=NEW_SOURCE if label=="B" else BASE_SOURCE
        need(raw["build_id"]=="sha256:"+want and sorted(raw["names"])==sorted(ORDINARY)
             and raw["close"]["EOF"] and raw["close"]["returncode"]==0 and real["close"]["EOF"] and real["close"]["returncode"]==0
             and real["app_server_invoked_actual_MCP"] and real["project_config_loaded"] and real["tool_count"]==6
             and real["hook_registry_lists_project"] and len(real["hook_trust"])==5 and
             all(x["trustStatus"]=="untrusted" and x["enabled"] for x in real["hook_trust"]),
             "native desktop client activation rollback, actual directory, or hook trust claims incomplete")
        for stream in ("TX", "RX", "stderr"):
            check(raw["close"][stream])
            check(real["close"][stream])
        expectation=json.loads(check(raw["close"]["RX"]).read_bytes().splitlines()[0])["result"]["_meta"]["human_eye"]
        need(expectation["source_sha256"]==want,"actual rollback registered MCP did not reload intended runtime identity")
    for item in data["protected_registration"]:
        check(item)
    backup_root=run/".human-eye/setup-backups"
    checked=[]
    for item in data["rollback_managed_files"]:
        latest=check(item["after"])
        need(item["same_values"] and (item["before"]==item["after"])==item["same_bytes"],
             "raw actual rollback does not restore managed config semantics")
        previous=[p for p in backup_root.glob("*/files/**/*") if p.is_file() and p.name==latest.name
                  and stamp(p)["sha256"]==item["before"]["sha256"]]
        if not item["same_bytes"]:
            backup,=previous
            b,a=[json.loads(p.read_bytes().decode("utf-8-sig")) for p in (backup,latest)]
            need(b==a, "restored JSON file byte delta is not serialization only")
        checked.append({"file":item["file"],"same_bytes":item["same_bytes"],"same_values":item["same_values"],
                        "old_production_backup":stamp(previous[0]) if previous else None})
    return {"attached_lab_registered_A_B_and_restored":True,"ordinary_hook_registry_count":5,"app_server_hook_trust_untrusted":True,
            "real_gui_dispatch_claimed":False,"protected_project_registration_unchanged":True,
            "protocol_injected_hook_controls":list(data["actual_injected_protocol_only_hooks"]), "rollback_file_effects":checked,
            "raw_actual_registration_rollback":stamp(path)}


def arm(root, label, fixture, optics, archive):
    folder=root/"slots"/label
    result=read(folder/"RESULT.json")
    reg=read(folder/"REGISTERED.json")
    stage=root/"preflight"/("FROZEN_BASELINE.json" if label=="A" else "FROZEN_CANDIDATE.json")
    need(reg["freeze"]==stamp(stage) and reg["installation"]==stamp(root/"preflight"/f"DESKTOP_NATIVE_{label}.json")
         and reg["fixture"]==stamp(root/"preflight/fixture/ASSET_BINDING.json")
         and result["passed"] and not result["failures"] and reg["stage"]=="run"
         and result["blender_started"] and not result["replay_only"] and result["model"]==reg["models"]==0
         and result["actual_business_calls"]==len(result["actual_business_labels"])==16 and reg["arm"]==label
         and result["actual_business_labels"]==reg["public_business"],"actual cold registered arm did not close its authorized itinerary")
    closed, host, native, stock=actual_host(folder,fixture,optics)
    rows, process, exchanges=wires(folder,BASE_SOURCE if label=="A" else NEW_SOURCE,closed,host)
    need(result["public_wire_calls"]==exchanges==21 and len(host)==(8 if label=="A" else 14)
         and result["actual_business_labels"]==[n for n,r in rows.items() if r["index"]["method"]=="tools/call"],
         "native host/public work denominator changed")
    base=legacy(rows,native,optics)
    manual_row=manual(rows,optics,stock)
    opened=read(folder/"IMAGE_REOPEN.json")
    declared=0 if label=="A" else 5
    require_locators=0 if label=="A" else 3
    need(sum(x["kind"]=="original" for x in opened)==result["originals_reopened"]==declared
         and sum(x["kind"]=="locator" for x in opened)==result["locators_reopened"]==require_locators
         and result["file_reopens"]==declared+require_locators, "published original and locator custody denominator")
    if label=="A":
        states={}
        for key in ACTIVE:
            w=rows[key]
            need(w["index"]["rejected"] and not w["host"] and not w["blocks"]
                 and not w["index"]["new_files"]
                 and not any(x["event"]=="active_observation_render_attempt" for x in w["audit"]),
                 "installed old desktop's feature rejection used private scope or produced optical bytes")
            states[key]={"status":"original_pre_host_rejected","reason":w["body"]["error"],"raw_RX":w["index"]["rx"]}
    else:
        states=active_b(rows,archive,closed,fixture,stock,optics,opened)
        unopened=[x for x in opened if x["label"] not in ACTIVE]
        need(not unopened and sum(x["actual_original_rasters"] for x in states.values())==7,
             "current true product did not emit required one plus three pairs of physical render buffers")
    return {"formal_Blender_launches":1,"public_transactions":exchanges,"actual_business_calls":16,
            "actual_native_TCP_reads":len(host),"native_unchanged_restore":stamp(folder/"HOST_CLOSED.json"),
            "originals_read_after_close":declared,"locators_read_after_close":require_locators,
            "ordinary_and_dedicated_cli_close":process,"nearest_mm_and_distinct_scope":base,
            "manual_current_source":manual_row,"active":states,"native_result":stamp(folder/"RESULT.json"),
            "actual_native_wall_ns":result["complete_slot_ns"],"images_reopen_receipt":stamp(folder/"IMAGE_REOPEN.json")}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    args=parser.parse_args()
    root=args.batch.resolve(strict=True)
    need(root.name==BATCH,"wrong admitted integration run")
    optics,prior,pin=prior_optics(root)
    asset=root/"preflight/fixture/ASSET_BINDING.json"
    fixture=read(asset)
    a,b=[arm(root,label,fixture,optics,prior) for label in ("A","B")]
    integration=desktop(root)
    portable=root/"preflight/portable/DIFFERENTIAL.json"
    history=root/"preflight/history/RESULT.json"
    need(read(portable)["passed"] and read(history)["passed"],"retained narrow regressions or actual portable differential not closed")
    summary={"A":{"real_host_reads":a["actual_native_TCP_reads"],"true_legacy_nearest":"M21→M13, 0.5 m",
              "ordinary_named_pair":"0.5 m / 500 mm","ordinary_ID_pair_m":.5,"new_active_routes_rejected_before_host":6,
              "original_png_reopens":0,"locator_reopens":0},
             "B":{"real_host_reads":b["actual_native_TCP_reads"],"true_legacy_nearest":"M21→M13, 0.5 m",
              "ordinary_named_pair":"0.5 m / 500 mm","ordinary_ID_pair_m":.5,
              "rail_first_valid_pixels":b["active"]["RAIL_NATURAL"]["view_target_pixels"],
              "open_first_and_second_pixels":b["active"]["h13"]["view_target_pixels"],
              "closed_both_view_pixels":b["active"]["h14"]["view_target_pixels"],
              "warm_rasters":b["active"]["h13_WARM"]["actual_original_rasters"],
              "no_image_rasters":b["active"]["h13_NO_IMAGE"]["actual_original_rasters"],
              "original_png_reopens":5,"locator_reopens":3,"new_locator_outside_source_changes":
              b["active"]["h13"]["locator"]["outside_source_changes"]}}
    row={"passed":True,"scope":"independent engineering implementation review","formal_Blender_slots_read":2,"new_native_work":0,
         "new_models":0,"portable_failed_originals_retained":True,"roll_back_actual_client":integration,
         "sanitized_report_rows":summary,"arms":{"A":a,"B":b},"prior_independent_own_array_and_pose_reference":pin,
         "evidence_checker":stamp(__file__),"fixture":stamp(asset),"portable_exact_baselines":stamp(portable),
         "history_actual_194_reference":stamp(history)}
    print(json.dumps(write_receipt(root/"postflight/INDEPENDENT_IMPLEMENTATION_REVIEW.json",row),ensure_ascii=False))


if __name__=="__main__":
    main()
