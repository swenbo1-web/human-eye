"""Bind immutable native 021/012 arrays without traversing any contact domain."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FINCH = ROOT / "verification/m6_finch_skin_attribution_021"
SPOT = ROOT / "verification/m6_local_repair_pair_012"
CONTRACT = "7da1793d9bade35d14bcc6bb43ea757d3bc98f34:docs/M6_SHARED_CANDIDATE_TRAVERSAL_022_TASK.md"
CONDITIONS = ("original", "historical", "smooth")
POSES = ("neutral", "arms_up", "reach_forward")
ANCHORS = {
    "finch": "4ac9fbc3cb100b326897050710325e88643d7bcc720f7968c97bb3c53255da0a",
    "spot": "218b116ee1385591afc3dad19458bcf2dfb623911eb3fa2ba8de3716420431c7",
}


def identity(path):
    path = Path(path).resolve()
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            h.update(block)
    return dict(path=str(path), bytes=path.stat().st_size, sha256=h.hexdigest())


def _read(path):
    return json.loads(Path(path).read_bytes())


def _same(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def _array_id(a):
    a = np.ascontiguousarray(a)
    return dict(dtype=str(a.dtype), shape=list(a.shape), sha256=hashlib.sha256(a.tobytes()).hexdigest())


def _pairs(left, right):
    a, b = set(map(int, left)), set(map(int, right))
    shared = len(a & b)
    return len(a) * len(b) - shared * (shared + 1) // 2


def _keys(packet):
    ids = packet["source_ids"]
    return [(int(p), *sorted(map(int, ids[f]))) for p, f in
            zip(packet["triangle_polygon_ids"], packet["faces"], strict=True)]


def _unique_map(packet):
    keys = _keys(packet)
    count = Counter(keys)
    return {key: i for i, key in enumerate(keys) if count[key] == 1}


def _valid_exact(vertices, faces):
    """Exact zero-area check on the saved binary64 values; no contact scan."""
    ratios = [[float(x).as_integer_ratio() for x in point] for point in vertices]
    denominator = max(d for point in ratios for _, d in point)
    points = [tuple(n * (denominator // d) for n, d in point) for point in ratios]
    result = []
    for i, j, k in faces:
        a, b, c = points[int(i)], points[int(j)], points[int(k)]
        u = tuple(b[t] - a[t] for t in range(3))
        v = tuple(c[t] - a[t] for t in range(3))
        result.append(bool(u[1]*v[2]-u[2]*v[1] or u[2]*v[0]-u[0]*v[2] or u[0]*v[1]-u[1]*v[0]))
    return np.asarray(result, dtype=bool)


class Archive:
    def __init__(self, directory, ledger, sources):
        self.directory, self.ledger, self.sources = directory, ledger, sources

    def path(self, value):
        path = Path(value["path"] if isinstance(value, dict) else value)
        if not path.is_absolute():
            path = self.directory / path
        path = path.resolve()
        if not path.is_relative_to(self.directory.resolve()):
            raise ValueError("read_outside_authorized_archive: " + str(path))
        expected = self.ledger.get(str(path))
        actual = identity(path)
        if expected is None or any(actual[k] != expected[k] for k in ("bytes", "sha256")):
            raise ValueError("archive_ledger_identity_changed: " + str(path))
        if isinstance(value, dict) and any(actual[k] != value[k] for k in ("bytes", "sha256")):
            raise ValueError("archive_reference_identity_changed: " + str(path))
        self.sources[str(path)] = actual
        return path

    def json(self, value):
        return _read(self.path(value))

    def arrays(self, value):
        with np.load(self.path(value), allow_pickle=False) as data:
            return {k: data[k] for k in data.files}


def _archives(sources):
    index_path = FINCH / "INDEX.json"
    manifest_path = SPOT / "MANIFEST.json"
    for path, expected in ((index_path, ANCHORS["finch"]), (manifest_path, ANCHORS["spot"])):
        descriptor = identity(path)
        if descriptor["sha256"] != expected:
            raise ValueError("fixed_archive_anchor_changed: " + str(path))
        sources[str(path)] = descriptor
    index = _read(index_path)
    inventory_path = FINCH / "private/INVENTORY.json"
    seal_path = FINCH / "private/SEALED.json"
    for path, key in ((inventory_path, "hash_of_private_inventory"), (seal_path, "hash_of_private_seal")):
        descriptor = identity(path)
        if descriptor["sha256"] != index[key]:
            raise ValueError("021_private_seal_changed")
        sources[str(path)] = descriptor
    rows = _read(inventory_path)["members"]
    finch_ledger = {str(Path(row["path"]).resolve()): row for row in rows}
    # The public index separately seals the closeout metadata itself.
    finch_ledger.update({str(p): sources[str(p)] for p in (index_path, inventory_path, seal_path)})
    rows = _read(manifest_path)["files"]
    spot_ledger = {str((SPOT / row["path"]).resolve()): row for row in rows}
    return Archive(FINCH, finch_ledger, sources), Archive(SPOT, spot_ledger, sources)


def _common_scene(reference, versions, groups, domain_rows, label):
    """Select a common certified native identity domain, retaining all exclusions."""
    fixed = ("source_ids", "poly_offsets", "poly_vertices", "matrix_world")
    for item in versions:
        if any(not _same(reference[k], item[k]) for k in fixed):
            raise ValueError("source_or_native_polygon_identity_changed: " + label)
        if item["vertices"].dtype != np.float64 or not np.isfinite(item["vertices"]).all():
            raise ValueError("finite_original_binary64_vertices_required")
    ref_keys, lookup = _keys(reference), [_unique_map(v) for v in versions]
    ref_counts = Counter(ref_keys)
    registered = np.asarray(sorted(set().union(*[set(map(int, v)) for v in groups.values()])), dtype=np.int64)
    ref_valid = _valid_exact(reference["vertices"], reference["faces"])
    native_valid = [_valid_exact(v["vertices"], v["faces"]) for v in versions]
    stable = []
    exclusion = Counter()
    for row in registered:
        key = ref_keys[int(row)]
        if not ref_valid[row]:
            exclusion["canonical_rest_degenerate_faces"] += 1
        elif ref_counts[key] != 1 or any(key not in m for m in lookup):
            exclusion["nonunique_or_changed_native_tessellation_faces"] += 1
        elif any(not valid[m[key]] for valid, m in zip(native_valid, lookup)):
            exclusion["pose_degenerate_in_at_least_one_version_faces"] += 1
        else:
            stable.append(int(row))
    stable = np.asarray(stable, dtype=np.int64)
    row_to_primitive = {int(row): i for i, row in enumerate(stable)}
    actual_rows = np.asarray([[m[ref_keys[int(row)]] for row in stable] for m in lookup], dtype=np.int64)
    canonical_faces = reference["faces"][stable].copy()
    vertices = np.stack([v["vertices"] for v in versions])
    dirty_vertices = np.any(vertices.view(np.uint64) != vertices[0].view(np.uint64), axis=2)
    dirty_faces = np.any(dirty_vertices[:, canonical_faces], axis=2)
    arrays = dict(vertices=vertices, faces=canonical_faces, polygon_ids=reference["triangle_polygon_ids"][stable],
        source_ids=reference["source_ids"], reference_triangle_rows=stable, native_triangle_rows=actual_rows,
        native_faces=np.stack([v["faces"] for v in versions]),
        native_polygon_ids=np.stack([v["triangle_polygon_ids"] for v in versions]),
        dirty_vertices=dirty_vertices, dirty_faces=dirty_faces,
        reference_faces=reference["faces"], reference_polygon_ids=reference["triangle_polygon_ids"],
        registered_reference_triangle_rows=registered, reference_exact_valid=ref_valid)
    stable_groups = {}
    for name, rows in groups.items():
        stable_groups[name] = np.asarray([row_to_primitive[int(r)] for r in rows if int(r) in row_to_primitive], dtype=np.int64)
        arrays["group__" + name] = stable_groups[name]
    domains = []
    for row in domain_rows:
        name, left, right = row["name"], row["left_group"], row["right_group"]
        raw = _pairs(groups[left], groups[right])
        full = _pairs([r for r in groups[left] if ref_valid[r]], [r for r in groups[right] if ref_valid[r]])
        count = _pairs(stable_groups[left], stable_groups[right])
        if "expected_eligible_pair_count" in row and full != row["expected_eligible_pair_count"]:
            raise ValueError("archived_eligible_pair_domain_changed")
        domains.append(dict(name=name, left_group=left, right_group=right,
            raw_declared_pair_count=raw, full_declared_pair_count=full, stable_pair_count=count,
            outside_stable_unknown_pair_count=full-count,
            excluded_rest_degenerate_pair_count=raw-full))
    metadata = dict(label=label, groups=list(groups), domains=domains, original_native_face_count=len(ref_keys),
        registered_face_count=len(registered), stable_face_count=len(stable), excluded_face_counts=dict(exclusion),
        dirty_vertex_counts=dirty_vertices.sum(axis=1).tolist(), dirty_face_counts=dirty_faces.sum(axis=1).tolist(),
        stable_identity="native polygon row and sorted full source vertex tuple unique in canonical source and every same-pose version; exact nondegenerate in every version",
        unknown_semantics="outside_stable_unknown is within the archived eligible pair domain; raw minus eligible rest-degenerate pairs are separately retained and must never support a full-scene pass",
        geometry_frame="native_mesh_local_centimetres" if label.startswith("finch") else "saved_world_source_units")
    return dict(metadata=metadata, arrays=arrays, lookup=lookup, row_to_primitive=row_to_primitive, ref_keys=ref_keys)


def _finch(archive):
    seal = archive.json("private/SEALED.json")
    plan = archive.json(seal["plan"])
    execution = archive.json(seal["executed"])
    reference = archive.arrays(plan["baseline_snapshot"])
    registration = archive.json(plan["evaluation_registration"])
    evaluation = archive.json(seal["full_metrics"])
    witnesses = archive.json(seal["actual_intersection_witness"])
    if witnesses["pairs_unchanged_inputs"]["sha256"] != seal["full_metrics"]["sha256"]:
        raise ValueError("021_witness_and_metrics_not_bound_to_same_original_arrays")
    groups = {k: np.asarray(v, dtype=np.int64) for k, v in registration["intersection_groups"].items()}
    domain_rows = [dict(name=name, left_group=d["left_group"], right_group=d["right_group"],
        expected_eligible_pair_count=d["pair_domain"]) for name, d in evaluation["frozen_intersection_domains"].items()]
    versions = {pose: [] for pose in POSES}
    receipts = {}
    for condition in CONDITIONS:
        lane = execution["conditions"][condition]
        archive.path(lane["saved"])
        writer = archive.json(lane["write"])
        reader = archive.json(lane["independent_evaluation"])
        if (writer["output_blend"] != lane["saved"] or reader["input_blend"] != lane["saved"]
                or not reader["input_unchanged_on_disk"] or not reader["no_save_performed"]
                or not all(reader["baseline_checks"].values())
                or not reader["fresh_native_weights_exact_to_requested_float32"]):
            raise ValueError("021_actual_saved_reopen_provenance_failed")
        write_process = archive.json(Path(lane["write"]["path"]).parent / "PROCESS.json")
        read_process = archive.json(Path(lane["independent_evaluation"]["path"]).parent / "PROCESS.json")
        if writer["process_id"] == reader["process_id"] or any(
                p["returncode"] != 0 for p in (write_process, read_process)):
            raise ValueError("021_writer_reader_not_independent_completed_processes")
        receipts[condition] = dict(writer_pid=writer["process_id"], reader_pid=reader["process_id"])
        by_pose = {p["pose"]: p for p in reader["poses"]}
        if set(by_pose) != set(POSES):
            raise ValueError("021_pose_set_changed")
        for pose in POSES:
            row = by_pose[pose]
            if not row["evaluated_original_index_mapping_preserved"] or not row["archived_skin_matrices_exact"]:
                raise ValueError("021_pose_or_vertex_source_mapping_unverified")
            item = archive.arrays(row["arrays"])
            if not np.array_equal(item["vertices"], item["vertices_local"].astype(np.float64)):
                raise ValueError("021_evaluated_native_precision_changed")
            versions[pose].append(item)
    scenes = {}
    for pose in POSES:
        scene = _common_scene(reference, versions[pose], groups, domain_rows, "finch_" + pose)
        scene["metadata"].update(condition_order=list(CONDITIONS), pose=pose, independent_processes=receipts,
            source_identity=dict(asset="021_Finch", native_rest=plan["baseline_snapshot"]["sha256"],
                source_ids=_array_id(reference["source_ids"]), native_polygon_offsets=_array_id(reference["poly_offsets"]),
                native_polygon_vertices=_array_id(reference["poly_vertices"])),
            predicate_context=dict(pose=pose, coordinate_frame="saved_mesh_local_native_cm", unit="native_centimetres",
                matrix_world=_array_id(reference["matrix_world"]), adjacency="shared_source_simplex"))
        scenes[pose] = scene
    named = []
    for ci, condition in enumerate(CONDITIONS[1:], 1):
        for pi, pose in enumerate(POSES):
            scene = scenes[pose]
            for domain_index, domain_name in enumerate(evaluation["frozen_intersection_domains"]):
                confirmed = witnesses["results"][condition][pose]["by_domain"][domain_name]["new_proper_triangles_exact_on_actual_before_and_after"]
                records = evaluation["comparisons_to_original"][condition][pose]["intersection_domains"][domain_name]["definite_new"]
                proper = {tuple(item["after"]["triangle_rows"]): item["after"] for item in records
                          if item["after"]["proper_transverse_crossing"]}
                for pair in confirmed:
                    recorded = proper[tuple(pair)]
                    keys = [scene["ref_keys"][int(r)] for r in pair]
                    explicit = [(int(p), *sorted(map(int, tri))) for p, tri in zip(
                        recorded["native_polygon_rows"], recorded["source_triangle_vertex_ids"], strict=True)]
                    if keys != explicit or any(key not in scene["lookup"][j] for key in keys for j in (0, ci)):
                        raise ValueError("021_named_witness_not_unique_in_actual_before_and_after")
                    stable = [scene["row_to_primitive"].get(int(r), -1) for r in pair]
                    named.append(dict(condition_index=ci, pose_index=pi, domain_index=domain_index,
                        reference_triangle_rows=pair, native_keys=keys,
                        native_before_rows=[scene["lookup"][0][key] for key in keys],
                        native_after_rows=[scene["lookup"][ci][key] for key in keys],
                        stable_rows=stable, in_common_stable=min(stable) >= 0))
    if len(named) != 1010:
        raise ValueError("021_registered_1010_named_witness_count_changed")
    witness_arrays = {k: np.asarray([r[k] for r in named], dtype=bool if k == "in_common_stable" else np.int64)
                      for k in named[0]}
    return scenes, witness_arrays, dict(named_count=1010,
        common_three_way_count=sum(r["in_common_stable"] for r in named),
        excluded_from_common_three_way_count=sum(not r["in_common_stable"] for r in named),
        condition_order=list(CONDITIONS), pose_order=list(POSES), domain_order=list(evaluation["frozen_intersection_domains"]),
        native_identity_verified=True, exact_classification_recomputed=False,
        evidence="All named pair keys verified against archived definite_new metadata and unique actual native before/after triangle keys; excluded pairs remain named in the witness NPZ")


def _spot(archive):
    seal = archive.json("SEALED_PAIR.json")
    assessment = archive.json("ASSESSMENT.json")
    before, after = seal["sources"]["initial"], seal["candidates"]["A"]
    reader_pids = []
    for endpoint in (before, after):
        receipt = archive.json(endpoint["receipt"])
        process = archive.json(endpoint["monitor"])
        archive.path(endpoint["blend"])
        if (receipt["status"] != "read_actual_saved_blend" or receipt["input_unchanged"] is not True
                or receipt["writer_arrays_or_receipts_read"] is not False
                or receipt["input_blend"] != endpoint["blend"] or receipt["readback_npz"] != endpoint["readback"]
                or process["returncode"] != 0 or process["pid"] != endpoint["process"]["pid"]):
            raise ValueError("012_independent_saved_readback_evidence_failed")
        reader_pids.append(process["pid"])
    writer = archive.json(after["saved"]["monitor"])
    if writer["returncode"] != 0 or writer["pid"] == reader_pids[1]:
        raise ValueError("012_A_writer_and_reader_must_be_different_processes")
    first, last = archive.arrays(before["readback"]), archive.arrays(after["readback"])
    public = archive.arrays(seal["public_packet"])
    for item in (first, last):
        item["vertices"] = item["vertices_world"]
    changed = np.any(first["vertices_local"].view(np.uint32) != last["vertices_local"].view(np.uint32), axis=1)
    if changed.sum() != 93 or not _same(first["faces"], last["faces"]):
        raise ValueError("012_nonzero_control_identity_changed")
    active_ids = np.union1d(public["I_ids"], first["source_ids"][changed])
    active = np.flatnonzero(np.isin(first["source_ids"][first["faces"]], active_ids).any(axis=1))
    inactive = np.setdiff1d(np.arange(len(first["faces"])), active)
    raw = assessment["candidates"]["A"]["technical_QA"]["raw_geometry"]["self_intersection"]
    for phase in ("before", "after"):
        scan = raw[phase]
        if (not scan["scan_complete"] or scan["pair_domain"] != 1993680 or scan["unknown_pairs"]
                or set(scan["affected_face_ids"]) != set(active.tolist())):
            raise ValueError("012_declared_active_pair_domain_or_archived_scan_changed")
    if raw["original_extra_pair_count"] != 0 or raw["after_extra_pair_count"] != 0:
        raise ValueError("012_archived_nonzero_pass_control_not_clear")
    groups = dict(active=active, inactive=inactive)
    domains = [dict(name="active__active", left_group="active", right_group="active"),
               dict(name="active__inactive", left_group="active", right_group="inactive")]
    if sum(_pairs(groups[d["left_group"]], groups[d["right_group"]]) for d in domains) != 1993680:
        raise ValueError("012_domain_union_count_not_1993680")
    scene = _common_scene(first, [first, last], groups, domains, "spot_A")
    scene["arrays"]["active_source_ids"] = active_ids
    scene["metadata"].update(condition_order=["damaged_initial", "A"], pose="static",
        archived_nonzero_control=dict(changed_native_points=93, reader_pids=reader_pids,
            candidate_writer_pid=writer["pid"], before_pair_count=1993680, after_pair_count=1993680,
            before_extra_pairs=0, after_extra_pairs=0,
            domain="unordered face pairs with at least one face incident to I union actual changed source IDs; active-active plus active-inactive are disjoint"),
        source_identity=dict(asset="012_Spot_A", native_rest=before["readback"]["sha256"],
            source_ids=_array_id(first["source_ids"]), native_polygon_offsets=_array_id(first["poly_offsets"]),
            native_polygon_vertices=_array_id(first["poly_vertices"])),
        predicate_context=dict(pose="static", coordinate_frame="actual_saved_world", unit="source_native",
            matrix_world=_array_id(first["matrix_world"]), adjacency="shared_source_simplex"))
    return scene


def _output_dir(output_dir):
    directory = Path(output_dir or HERE / "private/inputs").resolve()
    if not directory.is_relative_to((HERE / "private").resolve()):
        raise ValueError("022_private_outputs_only")
    return directory


def bind_inputs(output_dir=None):
    """Freeze three Finch pose groups and one independently reopened Spot control."""
    directory = _output_dir(output_dir)
    output = directory / "INPUT_BINDING.json"
    if output.exists():
        load_inputs(output, verify_sources=True)
        return _read(output)
    started, cpu = time.perf_counter(), time.process_time()
    sources = {}
    finch_archive, spot_archive = _archives(sources)
    finch, witnesses, witness_metadata = _finch(finch_archive)
    spot = _spot(spot_archive)
    contract = subprocess.check_output(["git", "show", CONTRACT], cwd=ROOT)
    directory.mkdir(parents=True, exist_ok=True)
    datasets = {}
    for name, scene in [*(('finch_' + p, finch[p]) for p in POSES), ("spot", spot)]:
        path = directory / (name + ".npz")
        with path.open("xb") as stream:
            np.savez_compressed(stream, **scene["arrays"])
        datasets[name] = dict(archive=identity(path), metadata=scene["metadata"],
            arrays={k: _array_id(v) for k, v in scene["arrays"].items()})
    path = directory / "finch_named_witnesses.npz"
    with path.open("xb") as stream:
        np.savez_compressed(stream, **witnesses)
    manifest = dict(cycle_id="M6-SHARED-CANDIDATE-TRAVERSAL-022", status="inputs_frozen",
        epoch=time.time(), contract=CONTRACT, contract_sha256=hashlib.sha256(contract).hexdigest(),
        implementation=identity(__file__), sources=list(sources.values()), datasets=datasets,
        witnesses=dict(archive=identity(path), metadata=witness_metadata,
                       arrays={k: _array_id(v) for k, v in witnesses.items()}),
        superseded_009_preflight=dict(scope="file-name lookup only, no QUALITY or geometry opened, no traversal", numerical_runs=0),
        work=dict(wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu,
            broad_phase_runs=0, contact_domain_traversals=0, Blender_processes=0, candidates_generated=0),
        domain_semantics="Every path must preserve stable and outside-unknown denominators. Domain counts can overlap and are not globally additive.")
    with output.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return manifest


def load_inputs(manifest_path=None, *, verify_sources=False):
    """Load frozen arrays. All dirty flags use actual binary64 geometry bytes."""
    path = Path(manifest_path or HERE / "private/inputs/INPUT_BINDING.json")
    manifest = _read(path)
    if manifest["status"] != "inputs_frozen" or manifest["implementation"] != identity(__file__):
        raise ValueError("input_binding_implementation_or_status_changed")
    if verify_sources:
        for row in manifest["sources"]:
            if identity(row["path"]) != row:
                raise ValueError("upstream_source_changed_after_binding")
    result = dict(finch={}, manifest=manifest)
    for name, row in [*manifest["datasets"].items(), ("witnesses", manifest["witnesses"])]:
        if identity(row["archive"]["path"]) != row["archive"]:
            raise ValueError("frozen_input_archive_changed")
        with np.load(row["archive"]["path"], allow_pickle=False) as archive:
            arrays = {k: archive[k] for k in archive.files}
        if {k: _array_id(v) for k, v in arrays.items()} != row["arrays"]:
            raise ValueError("frozen_input_array_changed")
        for value in arrays.values():
            value.setflags(write=False)
        groups = {k[7:]: v for k, v in arrays.items() if k.startswith("group__")}
        item = dict(arrays, metadata=row["metadata"], groups=groups,
                    domains=row["metadata"].get("domains", []))
        if name.startswith("finch_"):
            result["finch"][name[6:]] = item
        else:
            result[name] = item
    return result


def verify_archived_witnesses(manifest_path=None, output_path=None):
    """Exactly classify only the 1010 named before/after pairs; no broad phase."""
    from classification import NativeTriangles, PairClassifier, SharedExactCache
    import classification
    begin, cpu = time.perf_counter(), time.process_time()
    data = load_inputs(manifest_path, verify_sources=True)
    witness = data["witnesses"]
    records, totals = [], Counter()
    classifiers = {}
    cache = SharedExactCache()
    for pi, pose in enumerate(POSES):
        scene = data["finch"][pose]
        for ci in range(3):
            native = NativeTriangles(scene["native_faces"][ci], scene["source_ids"],
                scene["native_polygon_ids"][ci], source_identity=scene["metadata"]["source_identity"],
                predicate_context=scene["metadata"]["predicate_context"])
            classifiers[pi, ci] = PairClassifier(scene["vertices"][ci], native, cache=cache)
    for ordinal in range(len(witness["condition_index"])):
        pi, ci = int(witness["pose_index"][ordinal]), int(witness["condition_index"][ordinal])
        a = classifiers[pi, 0].classify(*map(int, witness["native_before_rows"][ordinal]))
        b = classifiers[pi, ci].classify(*map(int, witness["native_after_rows"][ordinal]))
        records.append(dict(ordinal=ordinal, before=a, after=b,
            in_common_three_way_stable=bool(witness["in_common_stable"][ordinal])))
    result = dict(cycle_id="M6-SHARED-CANDIDATE-TRAVERSAL-022", status="named_witnesses_recomputed",
        input_binding=identity(manifest_path or HERE / "private/inputs/INPUT_BINDING.json"),
        implementation=identity(__file__), classifier=identity(classification.__file__),
        named_pair_count=len(records), exact_pair_calls=2*len(records), broad_phase_runs=0,
        records=records, wall_s=time.perf_counter()-begin, CPU_s=time.process_time()-cpu)
    path = Path(output_path or HERE / "private/inputs/NAMED_WITNESS_RECHECK.json").resolve()
    if not path.is_relative_to((HERE / "private").resolve()):
        raise ValueError("022_private_outputs_only")
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("bind", "status", "verify-witnesses"))
    args = parser.parse_args()
    if args.phase == "bind":
        result = bind_inputs()
        print(json.dumps(dict(status=result["status"], datasets=list(result["datasets"]),
            witnesses=result["witnesses"]["metadata"], work=result["work"])))
    elif args.phase == "status":
        result = load_inputs(verify_sources=True)
        print(json.dumps(dict(status="verified", datasets=list(result["manifest"]["datasets"]))))
    else:
        result = verify_archived_witnesses()
        print(json.dumps(dict(status=result["status"], named_pair_count=result["named_pair_count"])))
