"""Independently score the production JSON-RPC wire and the two native mesh endpoints."""
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from receive_m4_points import ADMIN, ASSET, COMMIT, CYCLE, GALLERY, SEALS, same


HERE = Path(__file__).resolve().parent
LEAF = CYCLE / "ordinary002"


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path)
    data = path.read_bytes()
    return {"path": path.as_posix(), "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def verified(entry):
    actual = pin(entry["path"])
    same(all(actual[k] == entry[k] for k in ("sha256", "bytes")), entry["path"])
    return actual


def live_json(name, prefix):
    raw = read(LEAF / (name + ".json"))["response"]["result"]["result"]
    return json.loads(next(line[len(prefix):] for line in raw.splitlines() if line.startswith(prefix)))


def project(world, view):
    cam = np.array(view["world_camera"])
    local = (np.asarray(world) - cam[:3, 3]) @ np.linalg.inv(cam[:3, :3]).T
    size = np.asarray(view["full_resolution"])
    return (local[..., :2] * [1, -1] / view["scale"] + 0.5) * size, -local[..., 2]


def first_hit(data, view, point):
    """Exhaust all native triangles in camera space at the exact continuous pixel."""
    tri = data["triangles"]
    xy, depths = project(data["world"], view)
    a, b, c = np.moveaxis(xy[tri], 1, 0)
    ab, ac = b-a, c-a
    q = point-a
    det = ab[:, 0]*ac[:, 1] - ab[:, 1]*ac[:, 0]
    valid = np.abs(det) > 1e-13
    with np.errstate(divide="ignore", invalid="ignore"):
        u = (q[:, 0]*ac[:, 1] - q[:, 1]*ac[:, 0])/det
        v = (ab[:, 0]*q[:, 1] - ab[:, 1]*q[:, 0])/det
    ids = np.flatnonzero(valid & (u >= -1e-10) & (v >= -1e-10) & (u+v <= 1+1e-10))
    weights = np.column_stack((1-u[ids]-v[ids], u[ids], v[ids]))
    z = (weights * depths[tri[ids]]).sum(axis=1)
    possible = np.flatnonzero(z > 0)
    same(len(possible) > 0, "No native ray hit")
    front = possible[z[possible] <= np.min(z[possible]) + 1e-9]
    same(len(front) == 1, "Non-unique first layer")
    i = front[0]
    face = int(ids[i])
    return {"triangle": face, "polygon": int(data["polygons"][face]), "material_slot": int(data["material_slots"][face]),
            "barycentric": weights[i].tolist(), "world_m": (weights[i] @ data["world"][tri[face]]).tolist()}


def frame_map(path):
    out = {}
    for wire in path.read_bytes().splitlines(keepends=True):
        obj = json.loads(wire)
        if "id" in obj:
            same(obj["id"] not in out, "Duplicate JSON-RPC ID")
            out[obj["id"]] = (obj, wire)
    return out


def dist_mm(a, b):
    return float(1000 * np.linalg.norm(np.asarray(a) - np.asarray(b)))


def check():
    result = read(LEAF/"RESULT.json")
    same(result["status"] == "read" and result["commit"] == COMMIT, "Ordinary host")
    scope = read(LEAF/"ARMED.json")["local_refine"]["expression_repair"]
    current_image = read(GALLERY)["cases"]["artec"]["sources"]
    raw_order = live_json("SOURCE_ORDER_RAW", "SOURCE_ORDER=")
    same(raw_order["vertex_count"] == 150002 and raw_order["triangles"] == 300000
         and raw_order["frame"] == [1, 0.0] and raw_order["unit_scale"] == 1.0, "Live scene identity")
    tx = frame_map(LEAF/"stdio/TX.jsonl")
    rx = frame_map(LEAF/"stdio/RX.jsonl")
    same(set(tx) == set(rx) == set(range(1, 9)), "Unexpected RPC set")
    same([tx[i][0]["params"]["arguments"]["op"] for i in range(3,9)] ==
         ["reference_gallery"]*2 + ["compare_reference"]*4, "Operations differ from read-only scope")
    native = {}
    image_checks = {}
    payloads = [block for block in rx[4][0]["result"]["content"] if block["type"] == "image"]
    same(len(payloads) == 2, "Two original registered images required")
    for i, (role, source) in enumerate(current_image.items()):
        for key in ("source", "native"):
            verified(source[key])
        with np.load(source["native"]["path"], allow_pickle=False) as arrays:
            native[role] = {k: arrays[k] for k in arrays.files}
        photo = source["views"]["front"]
        blob = base64.b64decode(payloads[i]["data"], validate=True)
        same(blob == Path(photo["file"]["path"]).read_bytes(), "Registered original PNG bytes")
        with Image.open(BytesIO(blob)) as image:
            image.load()
            same(image.size == (1440, 1440), "Original size")
        image_checks[role] = {"image_ref": photo["image_ref"], **verified(photo["file"])}
    organization = {k: bool(np.array_equal(native["current"][k], native["historical"][k]))
                    for k in ("triangles", "polygons", "triangle_loops", "material_slots")}
    same(all(organization.values()), "Cross-version topology or materials changed")
    before, after = (live_json(k, "QA021=") for k in ("BEFORE", "AFTER"))
    close = read(LEAF/"stdio/CLOSED.json")
    closed = result["closed"]
    same(before == after and result["delivery_files"] == [] and closed["exit_code"] == close["exit_code"] == 0
         and close["reader_closed"] and closed["process_reaped"] and not (close["forced"] or closed["forced"])
         and not closed["released_port"]["any_listener"] and closed["source_unchanged"]
         and closed["owned_copy_unchanged"], "Custody or current state")
    frames, scored, pairs = {}, {}, {}
    for j, (label, seal) in enumerate(SEALS.items()):
        m4path = ADMIN / ("M4_" + label + "_TO_M6.json")
        m4 = read(m4path)
        same(pin(m4path)["sha256"] == seal and m4["source"]["sha256"] == result["current_source"]["sha256"], label)
        source_packets = {k: verified(entry) for k, entry in m4["live_product_replies"].items()}
        face = m4["face"]
        row = raw_order["rows"][str(face)]
        ordered = row["vertices"]
        same(ordered == m4["ordered_vertices"] and row["material_slot"] == 0 and row["polygon"] == m4["polygon"], label)
        same(row["world_m"] == native["current"]["world"][ordered].tolist()
             and ordered == native["current"]["triangles"][face].tolist()
             and row["loops"] == native["current"]["triangle_loops"][face].tolist(), label + " live vertex rows")
        a, b, c = np.asarray(row["world_m"])
        uv = np.linalg.lstsq(np.stack([b-a,c-a], axis=1), np.asarray(m4["world_m"])-a, rcond=None)[0]
        w = [1-uv.sum(), *uv]
        m4_native_error = dist_mm(np.asarray(w) @ row["world_m"], m4["world_m"])
        same(m4_native_error < 0.002 and np.allclose(w, m4["barycentric"], atol=1e-7, rtol=0), "M4 barycentric ordering")
        permitted = [v in scope["licensed"] for v in ordered]
        x,y = m4["ordinary_m6_current_address"]["pixel"]
        x0,y0,x1,y1 = scope["box"]
        inside_box = x0<=x<x1 and y0<=y<y1
        same((j == 0) == inside_box and permitted == [j == 0]*3, "Licensed corner membership")
        frames[label] = [m4[x]["frame"]["frame_identity"] for x in ("parent", "side")]
        scored[label] = {"m4_handoff": pin(m4path), "m4_source_receipts": source_packets, "m4_frames": frames[label],
                         "triangle": face, "polygon": row["polygon"], "ordered_vertices": ordered, "loops": row["loops"],
                         "inside_original_box": inside_box, "licensed_corners": permitted,
                         "m4_world_m": m4["world_m"], "m4_ordered_reconstruction_error_mm": m4_native_error,
                         "comparisons": {}}
        for role, rpc_id in (("current",5+j), ("historical",7+j)):
            args = tx[rpc_id][0]["params"]["arguments"]
            raw = rx[rpc_id][0]["result"]
            value = raw.get("structuredContent") or json.loads(raw["content"][0]["text"])
            local = read(LEAF/(label + "_" + role.upper() + ".json"))
            same(local["rpc_id"] == rpc_id and local["value"] == value and local["request"] == args, "Wire equality")
            same(args["target"] == m4["ordinary_m6_current_address"] and
                 args["reference"]["image_ref"] == image_checks[role]["image_ref"], "Reference identity")
            same(not raw.get("isError") and value["writes"] == 0 and value["geometry_edit_authorized"] is False, "Read-only")
            wire = LEAF/"point_wire"
            wire.mkdir(exist_ok=True)
            records = {}
            for kind, content in (("TX",tx),("RX",rx)):
                outfile = wire/f"{rpc_id:03d}_{kind}.json"
                if outfile.exists():
                    same(outfile.read_bytes() == content[rpc_id][1], "Previously extracted wire differs")
                else:
                    outfile.write_bytes(content[rpc_id][1])
                records[kind] = pin(outfile)
            witnesses = {}
            for key, source_role in (("target","current"),("reference",role)):
                observed = value[key]
                arr = native[source_role]
                same(observed["status"] == "observed" and observed["triangle"] == observed["polygon"] == face
                     and observed["skin_material_slot"] == 0 and observed["pose_frame"] == raw_order["frame"]
                     and observed["source_sha256"] == current_image[source_role]["source"]["sha256"], "Live witness")
                verts = arr["world"][ordered]
                true_point = w @ verts
                view = current_image[source_role]["views"]
                pixel, _ = project(true_point, view["front"])
                same(np.linalg.norm(pixel - args[key]["pixel"]) < 1e-5, "Continuous pixel address")
                errors = {"to_same_material_mm": dist_mm(true_point,observed["world"]),
                          "ordered_reconstruction_to_wire_mm": dist_mm(np.array(observed["barycentric"])@verts,observed["world"])}
                rays = {}
                for direction in ("front", "oblique"):
                    px = args[key]["pixel"] if direction == "front" else project(true_point,view[direction])[0]
                    hit = first_hit(arr,view[direction],px)
                    same((hit["triangle"],hit["material_slot"]) == (face,0), "Independent native first layer")
                    errors[direction+"_ray_to_material_mm"] = dist_mm(hit["world_m"],true_point)
                    rays[direction] = hit
                same(max(errors.values()) <= 0.002, "World-point discrepancy exceeds 0.002 mm")
                witnesses[key] = {"role": source_role, "barycentric": observed["barycentric"], "world_m": observed["world"],
                                  "material_world_m": true_point.tolist(), "errors_mm": errors, "independent_rays": rays,
                                  "section": observed["section"], "reference_pixel": args[key]["pixel"]}
            expected = "unchanged" if role == "current" else ("supported" if j == 0 else "unknown")
            same(value["transfer"] == expected, "Unexpected transfer decision")
            if role == "historical":
                same(value.get("relation_phase") == ("locate_only" if j == 0 else None), "Historical relation scope")
                if j == 1:
                    same(value["reason"] == "selected_target_is_protected_or_outside_original_license", "Protection decision")
            clock = read(LEAF/f"stdio/{rpc_id:03d}_CLOCK.json")
            pairs[rpc_id] = {k:clock[k] for k in ("start_ns","received_ns","tx_bytes","rx_bytes")}
            scored[label]["comparisons"][role] = {
                "rpc_id": rpc_id,"transfer": expected, "reason": value["reason"], "geometry_edit_authorized": False,
                "relation_phase": value.get("relation_phase"), "gap_mm": value.get("proposed_outward_gap_mm"),
                "elapsed_s": local["wall_ns"]/1e9, "wire": records, "witnesses": witnesses}
        cur = scored[label]["comparisons"]["current"]["witnesses"]["target"]
        scored[label]["m4_m6_world_discrepancy_mm"] = dist_mm(m4["world_m"],cur["world_m"])
    same(len(set(frames["PRIMARY"] + frames["PROTECTED"])) == 4, "Independent M4 frame identities")
    originals = read(LEAF/"ORIGINALS.json")
    failed = read(CYCLE/"ordinary001/RESULT.json")
    same(failed["status"]=="failed" and failed["closed"]["process_reaped"] and not failed["closed"]["released_port"]["any_listener"], "First attempt closure")
    return {"schema": 1, "m4_mainline_original": "0/1", "m4_isolated_product": "f0006b46f668d81c7452b84a261b1eb62fc4aa7a",
            "m6_product": COMMIT, "m6_runtime_sha256": result["source_sha256"], "current_surface_matches": "2/2",
            "natural_082_submissions": 0, "current_file": verified(result["current_source"]),
            "historical_file": verified(result["historical_source"]), "reference_front_originals": image_checks,
            "historical_full_mesh_equal": organization, "original_licensed_box": scope["box"], "points": scored,
            "same_native_state": before, "blender_pid": closed["pid"], "stdio_close": close,
            "released_private_port": closed["released_port"]["port"], "close_forced": False, "delivery_count": 0,
            "time_s": {"successful_full_host_including_close": result["wall_ns"]/1e9,
                       "gallery": read(LEAF/"GALLERY.json")["wall_ns"]/1e9,
                       "two_originals": originals["wall_ns"]/1e9,
                       "two_current": sum(scored[s]["comparisons"]["current"]["elapsed_s"] for s in scored),
                       "two_historical": sum(scored[s]["comparisons"]["historical"]["elapsed_s"] for s in scored),
                       "first_attempt_including_close": failed["wall_ns"]/1e9}, "production_clocks": pairs,
            "receipts": {s:pin(LEAF/s) for s in ("stdio/TX.jsonl","stdio/RX.jsonl","stdio/IDENTITY.json","SOURCE_ORDER_RAW.json",
                         "BEFORE.json","AFTER.json","stdio/CLOSED.json","native/GUI_CLOSED.json","RESULT.json")}}


if __name__ == "__main__":
    result = check()
    out = HERE / "M6_RECEIVER.json"
    # Keep the exact Windows receipt bytes whose SHA-256 was sent with the handoff.
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\r\n")
    print(out, {k: p["m4_m6_world_discrepancy_mm"] for k,p in result["points"].items()}, result["time_s"])
