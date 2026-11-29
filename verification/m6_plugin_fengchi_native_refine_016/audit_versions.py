"""Classify observed live source versions without scoring their appearance."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_capture import pin, read, save

TOPOLOGY = ("source_vertex_ids", "edges", "loop_vertex", "loop_edge",
            "polygon_loop_start", "polygon_loop_total", "polygon_material")
NORMAL_CONFIG = ("custom_normal", ".custom_normal", "sharp_face", "sharp_edge")


def checked(value):
    actual = pin(value["path"])
    if actual["sha256"] != value["sha256"] or actual["bytes"] != value["bytes"]:
        raise ValueError("audit_artifact_identity_changed")
    return Path(actual["path"])


def rows_differ(before, after):
    if before.shape != after.shape or before.dtype != after.dtype:
        raise ValueError("array_layout_differs")
    if before.ndim == 1:
        return np.flatnonzero(before != after)
    return np.flatnonzero(np.any(before != after, axis=tuple(range(1, before.ndim))))


def equal(before, after):
    return before.shape == after.shape and before.dtype == after.dtype and before.tobytes() == after.tobytes()


class Snapshot:
    def __init__(self, path):
        self.path = Path(path)
        self.receipt = read(path)
        self.capable = self.receipt["status"] == "captured"
        self.data = self.meshes = self.scene = None
        if self.capable:
            self.scene = read(checked(self.receipt["scene_facts"]))
            if self.scene["pid"] != self.receipt["expected_pid"] or self.scene["phase"] != self.receipt["phase"]:
                raise ValueError("snapshot_scope_changed")
            if self.scene["began_ns"] < self.receipt["began_ns"] or (
                    self.scene["began_ns"]+self.scene["native_wall_ns"] > self.receipt["end_ns"]):
                raise ValueError("snapshot_native_work_outside_exchange")
            with np.load(checked(self.receipt["geometry"]), allow_pickle=False) as native:
                self.data = {k: native[k] for k in native.files}
            self.meshes = {obj["name"]: obj for obj in self.scene["objects"] if obj["type"] == "MESH"}

    def mesh(self, name):
        info = self.meshes[name]
        prefix = info["array_prefix"]
        return info, {key.removeprefix(prefix): value for key, value in self.data.items() if key.startswith(prefix)}


def facts_equal_mesh(a, b):
    return all(a.get(key) == b.get(key) for key in (
        "name", "type", "session_uid", "matrix", "data", "materials", "shape_keys", "modifiers"))


def storage_rows(mesh_note, arrays):
    result = {}
    for attr in mesh_note.get("native_normal_attributes", []):
        if attr["name"] not in NORMAL_CONFIG:
            continue
        name = attr["name"]
        pack = arrays[attr["array"]] if "array" in attr else None
        result[name] = (attr["domain"], attr["type"], attr["length"], pack)
    return result


def attribute_vertices(domain, changed, arrays):
    if domain == "POINT":
        return changed
    if domain == "CORNER":
        return arrays["loop_vertex"][changed]
    if domain == "EDGE":
        return arrays["edges"][changed].reshape(-1)
    if domain == "FACE":
        starts, totals = arrays["polygon_loop_start"], arrays["polygon_loop_total"]
        loops = np.concatenate([np.arange(starts[n], starts[n]+totals[n]) for n in changed])
        return arrays["loop_vertex"][loops]
    raise ValueError("normal_attribute_domain_not_mapped")


def component_counts(edges, vertex_count, touched):
    if not len(touched):
        return []
    parents = list(range(vertex_count))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for a, b in edges.tolist():
        ra, rb = root(a), root(b)
        if ra != rb:
            parents[max(ra, rb)] = min(ra, rb)
    labels = np.array([root(v) for v in range(vertex_count)])
    counts = np.bincount(labels, minlength=vertex_count)
    return [{"canonical_lowest_vertex_id": int(label), "component_vertices": int(counts[label]),
             "affected_vertices": int(count)}
            for label, count in zip(*np.unique(labels[touched], return_counts=True), strict=True)]


def important_attributes(info_a, arrays_a, info_b, arrays_b):
    old = storage_rows(info_a["mesh"], arrays_a)
    new = storage_rows(info_b["mesh"], arrays_b)
    rows, unbound = [], []
    attributable = []
    for name in sorted(old.keys() | new.keys()):
        a, b = old.get(name), new.get(name)
        if a is None or b is None or a[:3] != b[:3]:
            # Toggle/delete/add a custom layer; actual scope is then supplied by
            # readback of resolved corner normals, not by claiming all absent
            # attribute rows moved a visible surface.
            rows.append({"name": name, "storage_layout_changed": True})
            continue
        if a[3] is None or b[3] is None:
            if (a[3] is None) != (b[3] is None):
                unbound.append(name)
            continue
        try:
            changed = rows_differ(a[3], b[3])
        except ValueError:
            unbound.append(name)
            continue
        if len(changed):
            vertices = attribute_vertices(b[0], changed, arrays_b)
            attributable.extend(vertices.tolist())
            rows.append({"name": name, "storage_layout_changed": False, "domain": b[0],
                         "changed_storage_rows": len(changed), "mapped_vertices": len(set(vertices.tolist()))})
    return rows, np.unique(np.asarray(attributable, dtype=np.int32)), unbound


def compare_target(before, after, target, permitted):
    if not before.capable or not after.capable:
        return {"status": "unknown", "reason": "missing_observed_boundary"}
    if target not in before.meshes or target not in after.meshes:
        return {"status": "unknown", "reason": "owned_target_missing_or_renamed"}
    info_a, a = before.mesh(target)
    info_b, b = after.mesh(target)
    identity = facts_equal_mesh(info_a, info_b)
    mode_ok = info_a["mesh"]["mode"] == info_b["mesh"]["mode"] == "native_mesh"
    ids = equal(a["source_vertex_ids"], b["source_vertex_ids"]) and info_a["mesh"]["stable_source_vertex_ids"] and info_b["mesh"]["stable_source_vertex_ids"]
    topology = bool(ids and mode_ok and all(equal(a[key], b[key]) for key in TOPOLOGY))
    finite = bool(np.isfinite(b["local"]).all())
    if not ids or not finite:
        return {"status": "version_not_comparable", "source_identity_unchanged": identity,
                "native_ids_equal": bool(ids), "vertex_data_finite": finite, "native_topology_equal": topology}
    coordinate_rows = rows_differ(a["local"], b["local"])
    geom = bool(len(coordinate_rows))
    corner_rows = np.empty(0, dtype=np.int32)
    corner_available = bool(topology and equal(a["loop_vertex"], b["loop_vertex"])
                            and np.isfinite(b["corner_normal"]).all())
    if corner_available:
        corner_rows = rows_differ(a["corner_normal"], b["corner_normal"])
    attrs, attr_vertices, attr_uncertain = important_attributes(info_a, a, info_b, b) if topology else ([], np.zeros(0, dtype=np.int32), [])
    normal = bool(len(corner_rows))
    explicit = bool(attrs or attr_uncertain or (mode_ok and
                    info_a["mesh"]["has_custom_normals"] != info_b["mesh"]["has_custom_normals"]))
    # Geometry can change evaluated corner normals even when there is no direct
    # custom-normal edit. Apply protection to authored storage plus visible
    # corner changes in a normals-only edit.
    normal_vertices = b["loop_vertex"][corner_rows] if normal else np.zeros(0, dtype=np.int32)
    if normal:
        na, nb = a["corner_normal"][corner_rows].astype(np.float64), b["corner_normal"][corner_rows].astype(np.float64)
        degrees = np.degrees(np.arctan2(np.linalg.norm(np.cross(na, nb), axis=1), np.sum(na*nb, axis=1)))
    else:
        degrees = np.zeros(0, dtype=np.float64)
    authored_vertices = np.union1d(coordinate_rows, attr_vertices)
    if normal and not geom:
        authored_vertices = np.union1d(authored_vertices, normal_vertices)
    protected = np.flatnonzero(~permitted[authored_vertices]) if permitted is not None else None
    protected_normals = np.flatnonzero(~permitted[normal_vertices]) if permitted is not None else None
    local_vectors = b["local"].astype(np.float64)-a["local"].astype(np.float64)
    rotation_scale = np.asarray(info_a["matrix"], dtype=np.float64)[:3, :3]
    max_delta = float(np.linalg.norm(local_vectors @ rotation_scale.T, axis=1).max(initial=0))
    changed_others = []
    for name in sorted(before.meshes.keys() | after.meshes.keys()):
        if name == target:
            continue
        if name not in before.meshes or name not in after.meshes:
            changed_others.append(name)
            continue
        facts1, data1 = before.mesh(name)
        facts2, data2 = after.mesh(name)
        if not facts_equal_mesh(facts1, facts2) or data1.keys() != data2.keys() or any(
                not equal(data1[key], data2[key]) for key in data1.keys() & data2.keys()):
            changed_others.append(name)
    any_edit = bool(geom or normal or explicit)
    qualified = bool((geom or normal) and identity and topology and corner_available and
                     not attr_uncertain and protected is not None and not len(protected) and not changed_others)
    if qualified:
        status = "effective_scope_qualified"
    elif any_edit:
        status = "nonzero_observed"
    elif not topology or not identity:
        status = "source_changed_or_unproven"
    elif changed_others:
        status = "other_mesh_changed"
    else:
        status = "zero_source_mesh_change"
    classification = ("coordinates_and_authored_normal_storage" if geom and explicit else
                      "coordinates" if geom else "observable_corner_normals" if normal else
                      "normal_storage_only" if explicit else "no_coordinate_or_normal_change")
    return {"status": status, "kind": classification, "coordinate_rows": coordinate_rows.tolist(),
            "max_world_displacement_scene_units": max_delta, "corner_normals_available": corner_available,
            "changed_resolved_corner_rows": len(corner_rows), "exact_authored_normal_storage": attrs,
            "resolved_normal_delta_degrees": {"max": float(degrees.max(initial=0.0)),
                                              "median_changed": float(np.median(degrees)) if len(degrees) else None},
            "unbound_normal_attributes": attr_uncertain, "source_identity_unchanged": identity,
            "native_topology_equal": topology, "changed_other_meshes": changed_others,
            "author_affected_vertex_count": len(authored_vertices),
            "protected_affected_vertex_count": len(protected) if protected is not None else None,
            "protected_visible_normal_corner_count": len(protected_normals) if protected_normals is not None else None,
            "native_connected_components_of_authored_rows": component_counts(b["edges"], len(b["local"]),
                                                                             authored_vertices) if topology else None,
            "viewport_or_scene_view_changed": before.scene["view"] != after.scene["view"],
            "geometry_success_is_not_appearance_score": True}


def domain(path, key, count):
    with np.load(path, allow_pickle=False) as ref:
        permitted = ref[key]
        if permitted.dtype != bool or permitted.shape != (count,):
            raise ValueError("domain_must_be_frozen_native_boolean_rows")
        if key == "near_target_eye":
            masks = [ref[name] for name in ("protected_reference_eye", "protected_nose", "protected_hair_or_fringe")]
            if any(mask.shape != (count,) or mask.dtype != bool for mask in masks):
                raise ValueError("protected_role_must_be_frozen_native_boolean_rows")
            permitted &= ~np.logical_or.reduce(masks)
    return permitted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial", type=Path, required=True)
    parser.add_argument("--timeline", type=Path, nargs="+", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--domain-key", default="near_target_eye")
    parser.add_argument("--out", type=Path, required=True)
    opts = parser.parse_args()
    baseline = Snapshot(opts.initial)
    if not baseline.capable:
        raise ValueError("missing_native_baseline")
    permitted = domain(opts.domain, opts.domain_key, baseline.meshes[opts.target]["mesh"]["vertices"])
    previous = baseline
    rows = []
    for path in opts.timeline:
        latest = Snapshot(path)
        temporal = (latest.receipt["began_ns"] >= previous.receipt["end_ns"]
                    and latest.receipt["expected_pid"] == previous.receipt["expected_pid"])
        if not temporal:
            raise ValueError("timeline_clock_or_owned_process_changed")
        current_effect = compare_target(baseline, latest, opts.target, permitted)
        incremental_effect = compare_target(previous, latest, opts.target, permitted)
        rows.append({"snapshot": pin(path), "binding": latest.receipt["binding"],
                     "absolute_after_baseline": current_effect, "increment_from_previous_capture": incremental_effect,
                     "snapshot_end_ns": latest.receipt["end_ns"], "native_capture_active_cpu_ns":
                         latest.receipt.get("proof", {}).get("native_cpu_ns"),
                     "audit_client_cpu_ns": latest.receipt["client_cpu_ns"],
                     "audit_exchange_ns": latest.receipt["end_ns"] - latest.receipt["began_ns"],
                     "provider_reply_binding_must_be_confirmed": True})
        previous = latest
    save(opts.out, {"status": "observed_versions", "baseline": pin(opts.initial), "domain": pin(opts.domain),
                    "source": pin(__file__), "target": opts.target, "rows": rows})


if __name__ == "__main__":
    main()
