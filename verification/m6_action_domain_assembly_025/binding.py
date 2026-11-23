"""025 fixed P1 source binding, native box proof and exact envelope exclusions.

Reads existing archives only.  It neither solves the action-domain optimum nor
starts Blender.  Archive qualification is distinct from the required live seal.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction as Q
import hashlib
import itertools
import json
import math
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private/source"
ORIGINAL = Path("D:/he_m4_assembly_cross_asset_product_native_001/slots/P1")
CONTRACT = "0814d53dfce36d41bf186e7c22aeb4577e9c4653"
CONTRACT_PATH = "docs/M6_ACTION_DOMAIN_ASSEMBLY_025_TASK.md"
ASSET_SHA = "91129d2e82749162bd0c9f4b232be10bd74d422be53c73e248325c0894b14a85"
SOURCE_SHA = "f2c3274773f14334aa766e44683b2c9bed99764943d7bba100892aa7ca731e3c"
DOMAIN = ((Q(-101, 100), Q(0)), (Q(-26, 100), Q(0)))
PREFERRED, START, GAP = (Q(-1), Q(-1, 4)), (Q(0), Q(0)), Q(1, 1024)
SOURCE_FIELDS = ("asset_sha256", "scene", "frame", "subframe", "scale_length", "unit_settings", "view_layer", "source_index_domain")
GEOMETRY_FIELDS = ("vertices", "vertices_world_m", "polygons", "polygon_count", "triangles", "triangle_polygons")
OBJECT_FIELDS = ("name", "object_id", "mesh_name", "matrix_world", "native_matrix_world", "parent", "modifiers", "display", "visible_get")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def verify(ref):
    now = artifact(ref["path"])
    if any(now[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("bound_source_changed:" + ref["path"])


def fresh(path, value):
    path = Path(path)
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf8") + b"\n"
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("refuse_to_replace_source_seal:" + str(path))
    else:
        with path.open("xb") as stream:
            stream.write(raw)
    return artifact(path)


def _copy(source, target, expected=None):
    raw = Path(source).read_bytes()
    if expected and hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("original_archive_identity_failed:" + str(source))
    if target.exists():
        if target.read_bytes() != raw:
            raise ValueError("private_source_copy_changed:" + str(target))
    else:
        with target.open("xb") as stream:
            stream.write(raw)
    return artifact(target)


def _out(path=None):
    out = Path(path).resolve() if path else PRIVATE
    if not out.is_relative_to((HERE / "private").resolve()):
        raise ValueError("source_output_outside_025_private")
    out.mkdir(parents=True, exist_ok=True)
    return out


def load_capture(source=None):
    return json.loads(Path(source or PRIVATE / "TERMINAL_SOURCE.json").read_bytes())


def canonical_capture(doc):
    source = {key: doc["source"][key] for key in SOURCE_FIELDS}
    objects = []
    if len(doc["objects"]) != 28 or len({o["name"] for o in doc["objects"]}) != 28:
        raise ValueError("complete_28_object_capture_required")
    ordered = sorted(doc["objects"], key=lambda o: o["object_id"])
    if len({o["object_id"] for o in ordered}) != 28:
        raise ValueError("unique_native_object_ids_required")
    if "source_face_offsets" in doc:
        original_offsets = [0]
        for obj in doc["objects"]:
            original_offsets.append(original_offsets[-1] + len(obj["evaluated"]["triangles"]))
        if original_offsets != doc["source_face_offsets"]:
            raise ValueError("source_face_offsets_changed")
    if "display_object_mask" in doc and doc["display_object_mask"] != [o["visible_get"] for o in doc["objects"]]:
        raise ValueError("source_display_mask_mismatch")
    offsets = [0]
    for row in ordered:
        obj = {key: row[key] for key in OBJECT_FIELDS}
        for kind in ("native", "evaluated"):
            obj[kind] = {key: row[kind][key] for key in GEOMETRY_FIELDS}
            mesh = obj[kind]
            if not mesh["vertices"] or not mesh["triangles"] or any(len(t) != 3 for t in mesh["triangles"]):
                raise ValueError("native_triangle_mesh_required:" + row["name"])
            if mesh["polygon_count"] != len(mesh["polygons"]) or len(mesh["triangles"]) != len(mesh["triangle_polygons"]):
                raise ValueError("native_polygon_row_mapping_required:" + row["name"])
            if any(not math.isfinite(x) for p in mesh["vertices_world_m"] for x in p):
                raise ValueError("nonfinite_native_world_geometry")
            matrix = row["native_matrix_world"] if kind == "native" else row["matrix_world"]
            world = [[(sum(matrix[k][a] * p[a] for a in range(3)) + matrix[k][3]) * source["scale_length"]
                      for k in range(3)] for p in mesh["vertices"]]
            if encode(world) != encode(mesh["vertices_world_m"]):
                raise ValueError("native_world_ordered_double_transform_mismatch:" + row["name"])
        offsets.append(offsets[-1] + len(obj["evaluated"]["triangles"]))
        objects.append(obj)
    if source["asset_sha256"] != ASSET_SHA or source["scale_length"] != 1.0:
        raise ValueError("fixed_asset_and_world_metre_context_required")
    return {"source": source, "objects": objects, "source_face_offsets": offsets,
            "display_object_mask": [o["visible_get"] for o in ordered]}


def decode_packet(path_or_doc):
    doc = json.loads(Path(path_or_doc).read_bytes()) if isinstance(path_or_doc, (str, Path)) else path_or_doc
    if doc.get("schema") == "human-eye-scene-delta-v1":
        return doc
    text = doc.get("result", {}).get("result")
    if not isinstance(text, str) or "HUMAN_EYE_BLENDER_MCP:" not in text:
        raise ValueError("original_cold_scene_delta_packet_required")
    return json.loads(text.split("HUMAN_EYE_BLENDER_MCP:", 1)[1])["result"]


def verify_packet(path_or_doc, terminal):
    packet = decode_packet(path_or_doc)
    capture = packet["capture"]
    if capture["unit"] != "m" or capture["coordinate_frame"] != "world" or len(capture["meshes"]) != 28:
        raise ValueError("full_world_metre_cold_packet_required")
    resources = {r["id"]: r for r in packet["resources"]}
    if len(resources) != 28:
        raise ValueError("all_28_cold_resources_required")
    if [r["object_id"] for r in capture["meshes"]] != [o["object_id"] for o in terminal["objects"]]:
        raise ValueError("packet_source_object_order_mismatch")
    checked = []
    for mesh, source in zip(capture["meshes"], terminal["objects"]):
        link = mesh["_scene_resource"]
        resource = resources[link["id"]]
        actual = source["evaluated"]
        if (mesh["name"] != source["name"] or resource["revision"] != link["revision"]
                or encode(resource["vertices_local"]) != encode(actual["vertices"])
                or resource["faces"] != actual["triangles"]
                or encode(link["matrix"]) != encode(source["matrix_world"])
                or link["scale"] != terminal["source"]["scale_length"]):
            raise ValueError("canonical_packet_native_source_mismatch:" + source["name"])
        checked.append({"name": source["name"], "object_id": source["object_id"],
                        "resource_id": link["id"], "resource_revision": link["revision"],
                        "exact_local_matrix_triangle_match": True})
    return {"status": "pass", "object_count": 28, "resources": len(resources), "objects": checked,
            "packet": artifact(path_or_doc) if isinstance(path_or_doc, (str, Path)) else None}


def _cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def _bounds(obj):
    points = [tuple(Q(float(x)) for x in p) for p in obj["evaluated"]["vertices_world_m"]]
    lower = tuple(min(p[k] for p in points) for k in range(3))
    upper = tuple(max(p[k] for p in points) for k in range(3))
    return points, lower, upper


def box_certificate(obj, source_offset=0):
    points, lo, hi = _bounds(obj)
    if obj["native"] != obj["evaluated"] or obj["native_matrix_world"] != obj["matrix_world"]:
        raise ValueError("native_evaluated_box_must_match:" + obj["name"])
    if obj["parent"] is not None or obj["modifiers"]:
        raise ValueError("parent_or_modifier_box_not_qualified:" + obj["name"])
    if any(obj["matrix_world"][i][j] != int(i == j) for i in range(3) for j in range(3)):
        raise ValueError("native_world_axis_identity_linear_matrix_required:" + obj["name"])
    if len(points) != 8 or len(set(points)) != 8 or set(points) != set(itertools.product(*zip(lo, hi))):
        raise ValueError("exact_eight_world_axis_box_corners_required:" + obj["name"])
    mesh = obj["native"]
    if len(mesh["triangles"]) != 12 or mesh["polygon_count"] != 6 or any(len(p) != 4 for p in mesh["polygons"]):
        raise ValueError("native_six_quad_twelve_triangle_box_required")
    directed = Counter()
    facets = defaultdict(list)
    source_rows = []
    for row, (tri, polygon) in enumerate(zip(mesh["triangles"], mesh["triangle_polygons"])):
        if len(set(tri)) != 3 or any(v not in mesh["polygons"][polygon] for v in tri):
            raise ValueError("native_triangle_polygon_membership_failed")
        a, b, c = (points[i] for i in tri)
        normal = _cross(tuple(y-x for x, y in zip(a, b)), tuple(y-x for x, y in zip(a, c)))
        axes = [k for k in range(3) if normal[k]]
        if len(axes) != 1:
            raise ValueError("native_axis_planar_nondegenerate_face_required")
        axis = axes[0]
        side = 0 if a[axis] == lo[axis] else 1 if a[axis] == hi[axis] else None
        if side is None or any(p[axis] != a[axis] for p in (a, b, c)) or (normal[axis] > 0) != bool(side):
            raise ValueError("native_box_outward_surface_failed")
        facets[(axis, side)].append(row)
        for x, y in zip(tri, tri[1:] + tri[:1]):
            directed[(x, y)] += 1
        source_rows.append({"triangle_row": row, "global_source_triangle_row": source_offset+row,
                            "polygon_id": polygon, "source_vertex_indices": tri,
                            "world_axis": axis, "side": "upper" if side else "lower"})
    if len(facets) != 6 or any(len(rows) != 2 for rows in facets.values()):
        raise ValueError("box_six_facets_not_complete")
    if any(count != 1 or directed[(b, a)] != 1 for (a, b), count in directed.items()):
        raise ValueError("native_closed_oriented_box_edge_incidence_failed")
    if len(directed)//2 != 18:
        raise ValueError("native_box_euler_edge_count_failed")
    return {"status": "pass", "name": obj["name"], "bounds_world_m": [[str(x) for x in lo], [str(x) for x in hi]],
            "vertices": 8, "triangles": 12, "native_polygons": 6,
            "proof": "eight_exact_cartesian_corners_six_outward_axis_facets_closed_oriented_triangle_edge_incidence",
            "source_rows": source_rows,
            "live_dependency_metadata": "constraints_animation_shape_keys_rotation_scale_must_be_confirmed_on_new_live_read"}


def build_problem(doc, source_ref=None):
    doc = canonical_capture(doc)
    offsets = doc["source_face_offsets"]
    objects, by_name = [], {o["name"]: o for o in doc["objects"]}
    for index, obj in enumerate(doc["objects"]):
        points, lo, hi = _bounds(obj)
        proof = box_certificate(obj, offsets[index]) if obj["name"] in ("N20", "N01", "N23") else None
        objects.append({"name": obj["name"], "object_id": obj["object_id"], "object_index": index,
                        "lower": lo, "upper": hi, "box_verified": proof is not None, "box_proof": proof,
                        "source_rows": list(range(len(obj["evaluated"]["triangles"]))),
                        "global_source_triangle_offset": offsets[index], "raw_source": source_ref,
                        "native_geometry": obj["native"], "evaluated_geometry": obj["evaluated"],
                        "matrix_world": obj["matrix_world"], "display": obj["display"]})
    mover = next(o for o in objects if o["name"] == "N20")
    envelope_lo = tuple(mover["lower"][k] + (DOMAIN[k][0] if k < 2 else 0) for k in range(3))
    envelope_hi = tuple(mover["upper"][k] + (DOMAIN[k][1] if k < 2 else 0) for k in range(3))
    excluded, eligible = [], []
    for obstacle in objects:
        if obstacle is mover:
            continue
        gaps = tuple(max(obstacle["lower"][k]-envelope_hi[k], envelope_lo[k]-obstacle["upper"][k], Q(0)) for k in range(3))
        axis = max(range(3), key=lambda k: gaps[k])
        if gaps[axis] >= GAP:
            excluded.append({"name": obstacle["name"], "object_id": obstacle["object_id"], "axis": axis,
                             "gap_world_m": gaps[axis], "surplus_over_solver_gap_m": gaps[axis]-GAP,
                             "all_axis_gaps_m": gaps, "proof_scope": "entire_closed_rectangular_translation_domain_swept_native_vertex_AABB"})
        else:
            eligible.append(obstacle["name"])
    if len(excluded) != 25 or set(eligible) != {"N01", "N23"}:
        raise ValueError("fixed_25_exclusions_and_two_native_boxes_not_proved")
    return {"mover": mover, "obstacles": [o for o in objects if o is not mover],
            "object_order": [o["name"] for o in objects], "eligible": eligible, "excluded": excluded,
            "envelope_lower": envelope_lo, "envelope_upper": envelope_hi,
            "domain": DOMAIN, "preferred": PREFERRED, "start": START, "gap": GAP,
            "source": source_ref, "status": "archived_native_geometry_verified_live_metadata_pending",
            "raw_capture": doc}


def _json_exact(value):
    if isinstance(value, Q):
        return str(value)
    if isinstance(value, dict):
        return {k: _json_exact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_exact(v) for v in value]
    return value


def freeze_archive(output_dir=None):
    began, cpu = time.perf_counter(), time.process_time()
    out = _out(output_dir)
    if (out / "ARCHIVE_SEAL.json").exists():
        seal = json.loads((out / "ARCHIVE_SEAL.json").read_bytes())
        for ref in seal["files"].values():
            verify(ref)
        return seal
    refs = {"asset": _copy(ORIGINAL / "native/input.blend", out / "input.blend", ASSET_SHA),
            "terminal": _copy(ORIGINAL / "initial_capture/TERMINAL_SOURCE.json", out / "TERMINAL_SOURCE.json", SOURCE_SHA),
            "cold_wire": _copy(ORIGINAL / "native/WIRE/002/RESPONSE.bin", out / "COLD_PACKET_RESPONSE.bin"),
            "device_receipt": _copy(ORIGINAL / "initial_capture/DEVICE_EVIDENCE.json", out / "DEVICE_EVIDENCE.json")}
    contract = subprocess.check_output(["git", "show", CONTRACT + ":" + CONTRACT_PATH], cwd=ROOT)
    path = out / "CONTRACT.md"
    if not path.exists():
        path.write_bytes(contract)
    elif path.read_bytes() != contract:
        raise ValueError("frozen_contract_changed")
    refs["contract"] = artifact(path)
    doc = load_capture(refs["terminal"]["path"])
    canonical = canonical_capture(doc)
    packet = verify_packet(refs["cold_wire"]["path"], doc)
    problem = build_problem(doc, refs["terminal"])
    refs["canonical"] = fresh(out / "CANONICAL_SOURCE.json", canonical)
    refs["packet_binding"] = fresh(out / "COLD_PACKET_BINDING.json", packet)
    refs["geometry_qualification"] = fresh(out / "GEOMETRY_QUALIFICATION.json", _json_exact({
        key: problem[key] for key in ("object_order", "eligible", "excluded", "envelope_lower", "envelope_upper", "domain", "preferred", "start", "gap", "status")} | {
        "native_boxes": {o["name"]: o["box_proof"] for o in [problem["mover"], *problem["obstacles"]] if o["box_verified"]}}))
    refs["binding_source"] = artifact(__file__)
    seal = {"cycle_id": "M6-ACTION-DOMAIN-ASSEMBLY-025", "status": "archive_bound_live_pending", "files": refs,
            "original_asset": artifact(ORIGINAL / "native/input.blend"),
            "original_terminal": artifact(ORIGINAL / "initial_capture/TERMINAL_SOURCE.json"),
            "object_count": 28, "evaluated_vertices": sum(len(o["evaluated"]["vertices"]) for o in doc["objects"]),
            "evaluated_triangles": doc["source_face_offsets"][-1], "excluded_count": 25,
            "eligible_in_original_object_order": problem["eligible"],
            "work": {"wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu},
            "Blender_launches": 0, "candidate_solver_calls": 0}
    fresh(out / "ARCHIVE_SEAL.json", seal)
    return seal


def load_problem(source=None):
    if source is None:
        seal = json.loads((PRIVATE / "ARCHIVE_SEAL.json").read_bytes())
        for ref in seal["files"].values():
            verify(ref)
        source = seal["files"]["terminal"]["path"]
    return build_problem(load_capture(source), artifact(source))


def verify_live(live_source, packet=None, output_dir=None):
    """Bind the independent actual reopen before any candidate write is allowed."""
    began, cpu = time.perf_counter(), time.process_time()
    seal = freeze_archive()
    live = load_capture(live_source)
    archived = load_capture(seal["files"]["terminal"]["path"])
    if encode(canonical_capture(live)) != encode(canonical_capture(archived)):
        raise ValueError("live_original_28_object_geometry_or_context_mismatch")
    by_name = {o["name"]: o for o in live["objects"]}
    dependency = {}
    for name in ("N20", "N01", "N23"):
        obj = by_name[name]
        if obj.get("constraints") != [] or obj.get("animation_present") is not False or obj.get("shape_keys_present") is not False:
            raise ValueError("live_box_dependency_metadata_not_explicitly_clear:" + name)
        if obj.get("scale") != [1.0, 1.0, 1.0]:
            raise ValueError("live_box_unit_scale_required:" + name)
        rotation = obj.get("rotation_euler") if obj.get("rotation_mode") != "QUATERNION" else obj.get("rotation_quaternion")
        if rotation != ([0.0, 0.0, 0.0] if obj.get("rotation_mode") != "QUATERNION" else [1.0, 0.0, 0.0, 0.0]):
            raise ValueError("live_native_box_rotation_not_identity:" + name)
        dependency[name] = {key: obj.get(key) for key in ("constraints", "animation_present", "shape_keys_present", "scale", "rotation_mode", "rotation_euler", "rotation_quaternion")}
    result = {"status": "pass", "archive_seal": artifact(PRIVATE / "ARCHIVE_SEAL.json"),
              "live_source": artifact(live_source), "canonical_source": seal["files"]["canonical"],
              "source_geometry_context_equal": True, "fresh_process_PID": live["source"].get("pid"),
              "original_process_PID": archived["source"].get("pid"), "box_live_dependencies": dependency,
              "live_packet_binding": verify_packet(packet, live) if packet else None,
              "work": {"wall_s": time.perf_counter()-began, "CPU_s": time.process_time()-cpu},
              "Blender_launches_by_binding": 0}
    return fresh(_out(output_dir) / "LIVE_BINDING.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path)
    parser.add_argument("--packet", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_live(args.live, args.packet) if args.live else freeze_archive(), ensure_ascii=False))
