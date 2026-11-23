"""028 independent native-source, live-binding and full scan quality checks.

This module starts no host, performs no edits, and writes no evidence files.
It uses 027's frozen archive reader/compact-table decoder, while independently
adapting fresh host IDs and checking the actual native geometry and points.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as Q
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import time

HERE = Path(__file__).resolve().parent
ARCHIVE_READER = HERE.parent / "m6_bounded_surface_scan_027/inputs.py"
POINT_TOLERANCE = Q(1, 10**10)  # Unchanged independently qualified publication tolerance.
MISSING = object()
_VIEWS = {}


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def _archive():
    name = "_live028_frozen_archive_reader"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ARCHIVE_READER)
        value = importlib.util.module_from_spec(spec)
        sys.modules[name] = value
        spec.loader.exec_module(value)
    return sys.modules[name]


def _read(value):
    if isinstance(value, (str, Path)):
        return json.loads(Path(value).read_bytes()), artifact(value)
    if not isinstance(value, dict):
        raise ValueError("native_snapshot_dict_or_path_required")
    return value, {"in_memory_canonical_sha256": hashlib.sha256(_encode(value)).hexdigest()}


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")


def _bits(value):
    if type(value) is float:
        return {"binary64": struct.pack(">d", value).hex()}
    if isinstance(value, list):
        return [_bits(v) for v in value]
    if isinstance(value, dict):
        return {k:_bits(v) for k,v in value.items()}
    return value


def _equal(a, b):
    return _bits(a) == _bits(b)


def _project(actual, expected):
    """Compare all archived fields; retain fresh ID extras separately."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or not set(expected) <= set(actual):
            raise AssertionError("live_native_snapshot_missing_historical_fields")
        return {k:_project(actual[k],v) for k,v in expected.items()}
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise AssertionError("live_native_snapshot_array_shape_changed")
        return [_project(a,b) for a,b in zip(actual,expected)]
    return actual


def _object_id(row):
    derived = "blender:" + hashlib.sha256(_encode([row.get("library_path", ""),row["name"]])).hexdigest()
    actual = row.get("object_id", derived)
    if actual != derived:
        raise AssertionError("fresh_native_object_ID_not_bound_to_actual_name_library")
    return actual


class ArchiveView:
    """A once-verified immutable reference view, prepared outside timing."""
    def __init__(self, path, expected_manifest_sha256=None):
        reader = _archive()
        path = Path(path or reader.DEFAULT).resolve(strict=True)
        if path.is_dir():
            path /= "INPUTS.json"
        self.manifest_ref = artifact(path)
        if expected_manifest_sha256 is not None and self.manifest_ref["sha256"] != expected_manifest_sha256:
            raise ValueError("quality_expected_archive_manifest_changed")
        self.path = path
        self.manifest = reader.load(path)
        self.native, self.truth, self.rounded, self.public = {}, {}, {}, {}
        for frame,spec in self.manifest["frames"].items():
            self.native[frame] = json.loads(Path(spec["actual_snapshot"]["path"]).read_bytes())
            self.truth[frame] = reader._truth(json.loads(Path(spec["truth"]["path"]).read_bytes()))
            self.rounded[frame] = {}
            for pair,row in self.truth[frame].items():
                key = row["exact_squared_distance_m2"]
                self.rounded[frame][pair] = reader._sqrt(Q(int(key["numerator"]),int(key["denominator"])))
            self.public[frame] = json.loads(Path(spec["historical_full"]["path"]).read_bytes())["body"]["matches"]


def prepare_archive(archive_path=None, expected_manifest_sha256=None):
    started,cpu = time.perf_counter(),time.process_time()
    path = Path(archive_path or _archive().DEFAULT).resolve(strict=True)
    if path.is_dir():
        path /= "INPUTS.json"
    key = str(path)
    if key not in _VIEWS:
        _VIEWS[key] = ArchiveView(path,expected_manifest_sha256)
    elif expected_manifest_sha256 is not None and _VIEWS[key].manifest_ref["sha256"] != expected_manifest_sha256:
        raise ValueError("quality_cached_reference_pin_conflict")
    return {"status":"pass","archive_manifest":_VIEWS[key].manifest_ref,
            "all_original_files_verified_once":True,"memoized_frames":["BASE","REPEAT","EDIT"],
            "independent_rounded_references":3*276,"wall_s":time.perf_counter()-started,
            "CPU_s":time.process_time()-cpu}


def _view(archive_path=None):
    if isinstance(archive_path,ArchiveView):
        return archive_path
    path = Path(archive_path or _archive().DEFAULT).resolve(strict=True)
    if path.is_dir():
        path /= "INPUTS.json"
    key = str(path)
    if key not in _VIEWS:
        prepare_archive(path)
    return _VIEWS[key]


def bind_snapshot(snapshot_path, frame, archive_path=None):
    started = time.perf_counter()
    view = _view(archive_path)
    archive = view.manifest
    frame = "BASE" if frame == "REPEAT" else frame
    expected = view.native[frame]
    actual, source = _read(snapshot_path)
    if len(actual["objects"]) != 24 or len({o["name"] for o in actual["objects"]}) != 24:
        raise AssertionError("full_live_24_native_objects_required")
    by_name = {o["name"]:o for o in actual["objects"]}
    if set(by_name) != {o["name"] for o in expected["objects"]}:
        raise AssertionError("live_native_object_name_domain_changed")
    context = {k:v for k,v in expected.items() if k not in ("pid","blend_filepath","objects")}
    if not _equal(_project(actual,context),context):
        raise AssertionError("live_native_scene_frame_unit_or_context_changed")
    checked, ids = {}, {}
    for old in expected["objects"]:
        row = by_name[old["name"]]
        if not _equal(_project(row,old),old):
            raise AssertionError("live_native_geometry_matrix_topology_display_changed:" + old["name"])
        identifier = _object_id(row)
        if identifier in ids:
            raise AssertionError("duplicate_live_native_object_ID")
        ids[identifier] = row["name"]
        local,matrix = row["vertices_local"],row["matrix_world"]
        world = [[((m[0]*p[0]+m[1]*p[1])+m[2]*p[2])+m[3] for m in matrix[:3]] for p in local]
        if not _equal(world,row["vertices_world"]):
            raise AssertionError("live_native_world_arrays_not_same_ordered_transform")
        if len(row["triangles"]) != row["topology"]["triangle_count"]:
            raise AssertionError("live_original_triangle_row_domain_changed")
        checked[row["name"]] = {"object_id":identifier,"instance_id":row.get("instance_id"),
            "vertices":len(local),"triangles":len(row["triangles"]),
            "geometry_sha256":hashlib.sha256(_encode([row["vertices_local"],row["vertices_world"],row["triangles"],matrix])).hexdigest(),
            "all_archived_native_fields_binary_equal":True}
    return {"status":"pass","frame":frame,"source":source,"native_pid":actual.get("pid"),
            "historical_snapshot":archive["frames"][frame]["actual_snapshot"],
            "archive_reader":artifact(ARCHIVE_READER),"id_to_name":ids,"objects":checked,
            "full_native_fields_compared":True,"ignored_process_fields":["pid","blend_filepath"],
            "wall_s":time.perf_counter()-started}


def bind_lifecycle(before_path, edit_path, archive_path=None):
    before, before_ref = _read(before_path)
    after, after_ref = _read(edit_path)
    base_proof = bind_snapshot(before_path,"BASE",archive_path)
    edit_proof = bind_snapshot(edit_path,"EDIT",archive_path)
    if before.get("pid") != after.get("pid"):
        raise AssertionError("one_owned_host_lifecycle_required_for_BASE_EDIT")
    old = {o["name"]:o for o in before["objects"]}
    new = {o["name"]:o for o in after["objects"]}
    changed = [name for name in sorted(old) if not _equal(old[name],new[name])]
    if changed != ["Obj_008"]:
        raise AssertionError("EDIT_not_exclusive_to_registered_Obj008")
    a,b = old["Obj_008"],new["Obj_008"]
    allowed = {"vertices_world","matrix_world","matrix_local","matrix_basis","location"}
    if not _equal({k:v for k,v in a.items() if k not in allowed},{k:v for k,v in b.items() if k not in allowed}):
        raise AssertionError("registered_EDIT_changed_native_mesh_or_display_dependencies")
    for field in ("matrix_world","matrix_local","matrix_basis"):
        for i in range(4):
            for j in range(4):
                if (i,j)!=(2,3) and not _equal(a[field][i][j],b[field][i][j]):
                    raise AssertionError("registered_EDIT_not_world_Z_translation_only")
    if not _equal(a["location"][:2],b["location"][:2]):
        raise AssertionError("registered_EDIT_changed_world_XY")
    delta = Q(b["matrix_world"][2][3])-Q(a["matrix_world"][2][3])
    if delta >= 0:
        raise AssertionError("registered_EDIT_did_not_decrease_world_Z")
    return {"status":"pass","before":before_ref,"edit":after_ref,"native_pid":before.get("pid"),
            "changed_objects":changed,"other_23_native_objects_binary_identical":True,
            "Obj008_local_mesh_and_display_binary_identical":True,
            "actual_world_Z_delta_m":str(delta),"registered_nominal_world_Z_delta_m":"-3/4000",
            "same_historical_actual_floating_EDIT":True,"BASE":base_proof,"EDIT":edit_proof}


def acquisition_binding(value):
    """Extract a real captured binding without synthesizing any live fields."""
    doc,_ = _read(value)
    if doc.get("protocol") == "single-read-surface-scan-v1":
        return doc["binding"]
    if doc.get("schema") == "human-eye-scene-delta-v1":
        return doc["capture"]["binding"]
    text = doc.get("result",{}).get("result")
    if isinstance(text,str) and text.startswith("HUMAN_EYE_BLENDER_MCP:"):
        envelope = json.loads(text.split(":",1)[1])
        return acquisition_binding(envelope["result"])
    raise ValueError("actual_socket_acquisition_or_binding_required")


def _sub(a,b): return tuple(x-y for x,y in zip(a,b))
def _add(a,b): return tuple(x+y for x,y in zip(a,b))
def _mul(a,t): return tuple(x*t for x in a)
def _dot(a,b): return sum(x*y for x,y in zip(a,b))
def _sq(a,b): return _dot(_sub(a,b),_sub(a,b))
def _cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def _segment_distance(point,a,b):
    edge = _sub(b,a)
    length = _dot(edge,edge)
    t = max(Q(0),min(Q(1),_dot(_sub(point,a),edge)/length)) if length else Q(0)
    return _sq(point,_add(a,_mul(edge,t)))


def _triangle_distance(point,triangle):
    a,b,c = triangle
    edge,other = _sub(b,a),_sub(c,a)
    normal = _cross(edge,other)
    length = _dot(normal,normal)
    if length:
        p = _sub(point,_mul(normal,_dot(normal,_sub(point,a))/length))
        inside = all(_dot(normal,_cross(_sub(y,x),_sub(p,x)))>=0
                     for x,y in ((a,b),(b,c),(c,a)))
        if inside:
            return _sq(point,p)
    return min(_segment_distance(point,a,b),_segment_distance(point,b,c),_segment_distance(point,c,a))


def _surface_point(point,obj):
    p = tuple(Q(float(x)) for x in point)
    vertices = [tuple(Q(float(x)) for x in v) for v in obj["vertices_world"]]
    return any(_triangle_distance(p,tuple(vertices[i] for i in face)) <= POINT_TOLERANCE**2
               for face in obj["triangles"])


def _field_bits_equal(actual,expected,key):
    a,b = actual.get(key,MISSING),expected.get(key,MISSING)
    if a is MISSING or b is MISSING:
        return a is b
    return _equal(a,b)


def verify(archive_path,frame,body,work,detail="brief",*,snapshot,expected_runtime_sha,
           expected_host_sha,expected_host_pid=None,expected_binding=None):
    started = time.perf_counter()
    archive = _archive()
    view = _view(archive_path)
    manifest = view.manifest
    proof = bind_snapshot(snapshot,frame,archive_path)
    source,_ = _read(snapshot)
    actual_objects = {o["name"]:o for o in source["objects"]}
    ids = proof["id_to_name"]
    if expected_host_pid is not None and proof["native_pid"] != expected_host_pid:
        raise AssertionError("native_source_not_from_this_owned_Blender_PID")
    binding = body["binding"]
    if binding["runtime_source_sha256"] != expected_runtime_sha or binding["host_source_sha256"] != expected_host_sha:
        raise AssertionError("actual_runtime_or_started_host_source_mismatch")
    if not binding.get("document_epoch") or not binding.get("directory_sha256"):
        raise AssertionError("actual_live_document_directory_binding_missing")
    if expected_binding is not None:
        if isinstance(expected_binding,(str,Path)):
            expected_binding = acquisition_binding(expected_binding)
        if "protocol" in expected_binding or "schema" in expected_binding or "result" in expected_binding:
            expected_binding = acquisition_binding(expected_binding)
        for key in ("directory_sha256","host_source_sha256"):
            if binding[key] != expected_binding[key]:
                raise AssertionError("public_scan_not_bound_to_actual_socket_acquisition:" + key)
        full = expected_binding["host_identity"]
        if binding["document_epoch"] != full["document_epoch"] or set(full["object_instances"]) != set(ids):
            raise AssertionError("live_socket_full_object_identity_domain_changed")
        for name,row in proof["objects"].items():
            if row["instance_id"] is not None and full["object_instances"][row["object_id"]] != row["instance_id"]:
                raise AssertionError("actual_native_object_incarnation_not_bound")
    spec = manifest["frames"][frame]
    truth = view.truth[frame]
    if (body["status"]!="complete" or body["result_kind"]!="surface_scan" or body["threshold_m"]!=.002
            or body["scope"]!="all_scene_mesh_triangle_surfaces" or body["unit"]!="m" or body["coordinate_frame"]!="world"
            or body["execution_authority"] is not False or body["scope_issues"] or body["unsupported_objects"] or body["unresolved"]
            or not body["delivery"]["complete"]):
        raise AssertionError("actual_complete_scan_semantics_not_preserved")
    old = view.public[frame]
    rows = work["dispositions"]
    if len(rows)!=276:
        raise AssertionError("actual_276_dispositions_required")
    counts,seen = Counter(),set()
    negative = 0
    for row in rows:
        pair_ids = row["object_ids"]
        if len(pair_ids)!=2 or pair_ids!=sorted(pair_ids) or len(set(pair_ids))!=2:
            raise AssertionError("actual_native_pair_order_invalid")
        pair = tuple(sorted(ids[oid] for oid in pair_ids))
        if pair in seen or pair not in truth:
            raise AssertionError("duplicate_or_unbound_actual_pair")
        seen.add(pair)
        target = truth[pair]
        status = row["status"]
        if status not in ("bound_excluded","measured_match","measured_nonmatch") or (status=="measured_match") is not target["matches_threshold"]:
            raise AssertionError("new_unknown_false_positive_or_false_negative")
        counts[status]+=1
        q = target["exact_squared_distance_m2"]
        squared = Q(int(q["numerator"]),int(q["denominator"]))
        if status=="bound_excluded":
            if row["lower_bound_m"]<=.002 or Q(row["lower_bound_m"])**2>squared:
                raise AssertionError("actual_prefilter_not_conservative")
        elif "distance_m" in row:
            if not _equal(row["distance_m"],view.rounded[frame][pair]):
                raise AssertionError("actual_distance_bits_not_exact_independent_rounding")
        elif status=="measured_nonmatch" and row.get("negative_certificate") is True:
            n,d,e = row["negative_threshold_sq_key"]
            if Q(n,d)*Q(2)**e < Q.from_float(.002)**2:
                raise AssertionError("negative_certificate_does_not_cover_current_threshold")
            negative+=1
        else:
            raise AssertionError("missing_real_distance_without_valid_private_negative")
    if seen!=set(truth):
        raise AssertionError("actual_pair_domain_incomplete")
    matches = archive.recover_matches(body)
    if [[o["name"] for o in r["objects"]] for r in matches] != spec["historical_public_match_order"]:
        raise AssertionError("canonical_actual_public_match_order_changed")
    point_checks,directions = 0,0
    for row,prior in zip(matches,old):
        if [o["id"] for o in row["objects"]] != sorted(o["id"] for o in row["objects"]):
            raise AssertionError("actual_public_endpoint_order_changed")
        for obj in row["objects"]:
            if ids[obj["id"]]!=obj["name"]:
                raise AssertionError("actual_public_object_identity_wrong")
        if not _field_bits_equal(row,prior,"distance_m"):
            raise AssertionError("canonical_public_distance_bits_changed")
        for key in ("direction_a_to_b","direction_world","direction_status","direction_reason"):
            if key in row or key in prior:
                if not _field_bits_equal(row,prior,key):
                    raise AssertionError("canonical_public_visible_direction_changed")
                directions+=1
        if detail=="full":
            for key,index in (("point_a_world",0),("point_b_world",1)):
                if not _field_bits_equal(row,prior,key):
                    raise AssertionError("canonical_public_point_bits_or_presence_changed")
                point = row.get(key)
                if point is not None:
                    if not _surface_point(point,actual_objects[row["objects"][index]["name"]]):
                        raise AssertionError("public_point_not_on_actual_native_surface")
                    point_checks+=1
            if row.get("point_a_world") is not None and abs(math.dist(row["point_a_world"],row["point_b_world"])-row["distance_m"])>float(POINT_TOLERANCE):
                raise AssertionError("public_point_pair_distance_inconsistent")
    coverage = body["coverage"]
    if (len(matches)!=spec["matches"] or coverage["objects"]!=24 or coverage["total_pairs"]!=276
            or not coverage["catalog_scope_confirmed"] or any(coverage.get(k)!=counts[k] for k in (
                "bound_excluded","measured_match","measured_nonmatch","unknown","deferred"))
            or body["delivery"]["matches_total"]!=len(matches) or body["delivery"]["delivered_matches"]!=len(matches)):
        raise AssertionError("actual_public_coverage_or_delivery_changed")
    return {"status":"pass","frame":frame,"detail":detail,"native_source":proof,
            "all_pair_dispositions":276,"counts":dict(counts),"matches":len(matches),
            "private_negative_dispositions":negative,"canonical_public_float64_equal":True,
            "actual_native_public_surface_points_checked":point_checks,
            "unchanged_point_publication_tolerance_m":float(POINT_TOLERANCE),"visible_direction_fields_checked":directions,
            "runtime_source_sha256":expected_runtime_sha,"host_source_sha256":expected_host_sha,
            "document_epoch":binding["document_epoch"],"actual_socket_binding_checked":expected_binding is not None,
            "wall_s":time.perf_counter()-started}
