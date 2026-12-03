"""Independent 052 box oracle and actual old/new native visibility replay."""
from __future__ import annotations

import argparse
import ast
from base64 import b64decode
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns
from types import ModuleType

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_live_opposite_eye_050"))
from audit050 import Wire, capture, digest_arrays, pin, read, require, same_fields

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051")
FROZEN = PRIOR / "audit/FROZEN.json"
SCANS = PRIOR / "ordinary/candidate_003/states"
OLD_SOURCE = PRIOR / "candidate_b1083ba0/src"
COMPARISON_BOX_CAP = 30_000_000
PRIOR_BOX_ROWS = 27_565_920
OLD_COORDINATE_FORECAST = "6ad1a8faa482dd7b0fe97949773ef01c27cfca9844ce0fd70fd701d6fb5f4cf2"
POSITION_M = .000002


def put(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def unit_ray(registration):
    ray = registration["visibility_ray"]
    d = np.asarray(ray["direction_world"], dtype=float)
    d /= np.linalg.norm(d)
    return dict(origin=ray["origin_world"], direction=d, reach=ray["max_distance_world"],
                tolerance=POSITION_M / registration["units_m"], metres=registration["units_m"])


def interval_bounds(points, matrix, face):
    """Enclose each exact affine coordinate using outward binary64 arithmetic."""
    lo = np.broadcast_to(matrix[:3, 3], points.shape).copy()
    hi = lo.copy()
    for axis in range(3):
        projection = points[:, [axis]] * matrix[:3, axis]
        lo = np.nextafter(lo + np.nextafter(projection, -np.inf), -np.inf)
        hi = np.nextafter(hi + np.nextafter(projection, np.inf), np.inf)
    return lo[face].min(axis=1), hi[face].max(axis=1)


def ray_projection(block, direction, axis):
    """Conservative original screen boxes, independent of both product routes."""
    lo, hi = interval_bounds(block["points"], block["matrix"], block["triangles"])
    require(np.array_equal(lo, block["lower"]) and np.array_equal(hi, block["upper"]),
            "independent world boxes disagree with captured native interval bounds")
    axes = [i for i in range(3) if i != axis]
    near = np.array(lo[:, axis]) if direction[axis] < 0 else -hi[:, axis]
    far = np.array(hi[:, axis]) if direction[axis] < 0 else -lo[:, axis]
    screen_lo, screen_hi = lo[:, axes].copy(), hi[:, axes].copy()
    for i, other in enumerate(axes):
        relative = Fraction(float(direction[other])) / Fraction(float(direction[axis]))
        if not relative:
            continue
        c = float(relative)
        edges = (np.nextafter(c, -np.inf), np.nextafter(c, np.inf))
        products = np.stack([edge * bound[:, axis] for edge in edges for bound in (lo, hi)])
        screen_lo[:, i] = np.nextafter(lo[:, other] - np.nextafter(products.max(axis=0), np.inf), -np.inf)
        screen_hi[:, i] = np.nextafter(hi[:, other] - np.nextafter(products.min(axis=0), -np.inf), np.inf)
    return screen_lo, screen_hi, near, far


def oracle(snapshot, subject, changed, ray):
    """Compute the entire dense eligibility stream from actual source arrays."""
    if snapshot.get("issues") or snapshot.get("local_refine_capture_unknown") or subject not in snapshot["meshes"]:
        return None
    meshes = snapshot["meshes"]
    direction = ray["direction"]
    axis = int(np.argmax(np.abs(direction)))
    step = abs(Fraction(float(direction[axis])))
    high = Fraction(float(ray["origin"][axis])) * (1 if direction[axis] < 0 else -1)
    low = high - step * Fraction(float(ray["reach"]))
    slab_low, slab_high = np.nextafter(float(low), -np.inf), np.nextafter(float(high), np.inf)
    epsilon = np.nextafter(float(step * Fraction(float(ray["tolerance"]))), np.inf)
    boxes = {identity: ray_projection(block, direction, axis) for identity, block in meshes.items()}
    targets = np.flatnonzero(changed[meshes[subject]["triangles"]].any(axis=1))
    lo, hi, near, _ = boxes[subject]
    frame_lo, frame_hi = lo[targets].min(axis=0), hi[targets].max(axis=0)
    survivor_count = sum(int((((a <= frame_hi) & (b >= frame_lo)).all(axis=1)).sum()) for a, b, _, _ in boxes.values())
    handoff = []
    # The requested endpoints use nondegenerate target surfaces entirely
    # inside the registered depth slab. Check that premise independently.
    block = meshes[subject]
    world = block["points"] @ block["matrix"][:3, :3].T + block["matrix"][:3, 3]
    other_axes = [i for i in range(3) if i != axis]
    xy = world[:, other_axes] - world[:, [axis]] * (direction[other_axes] / direction[axis])
    slices = xy[block["triangles"][targets]]
    a, b = slices[:, 1] - slices[:, 0], slices[:, 2] - slices[:, 0]
    depth = world[block["triangles"][targets], axis] * (1 if direction[axis] < 0 else -1)
    require(np.all(a[:, 0] * b[:, 1] != a[:, 1] * b[:, 0]) and np.all(depth >= slab_low) and np.all(depth <= slab_high),
            "oracle scope has unresolved target degeneracy or out-of-slab source")
    for target in targets:
        close = max(slab_low, np.nextafter(near[target] - epsilon, -np.inf))
        for identity, (a, b, ext_near, ext_far) in boxes.items():
            included = ((a <= hi[target]) & (b >= lo[target])).all(axis=1)
            included &= (ext_far >= close) & (ext_near <= slab_high)
            if identity == subject:
                included[target] = False
            rows = np.flatnonzero(included).tolist()
            handoff.append((int(target), identity, tuple(rows)))
    total = sum(len(value[0]) for value in boxes.values())
    estimate = 2 * len(targets) + 3 * total + survivor_count + len(targets) * survivor_count
    return {"received_blocks": handoff, "targets": targets.tolist(), "total_triangles": total,
            "survivors": survivor_count, "dense_rows": len(targets) * total, "bounded_rows": estimate}


class _Instrument(ast.NodeTransformer):
    """Observe original row identities without changing masks, iteration, or accounting."""
    def __init__(self):
        self.pair_hooks = self.handoff_hooks = 0

    def visit_For(self, node):
        node = self.generic_visit(node)
        if ast.unparse(node.target) == "(index, blocker_row)" and ast.unparse(node.iter) == "enumerate(rows)":
            self.handoff_hooks += 1
            extra = ast.parse("_audit_handoff(int(target_row), blocker_id, tuple(int(i) for i in "
                              "(source_rows[rows] if locals().get('source_rows') is not None else rows)))").body[0]
            return [ast.copy_location(extra, node), node]
        return node

    def visit_Expr(self, node):
        if ast.unparse(node) == "work.pair()":
            self.pair_hooks += 1
            extra = ast.parse("_audit_pair(int(target_row), blocker_id, int(blocker_row))").body[0]
            return [node, ast.copy_location(extra, node)]
        return node


class Engine:
    def __init__(self, source, label):
        source = (source / "human_eye_plugin").resolve(strict=True)
        stem = f"_audit052_{label}"
        package = ModuleType(stem)
        package.__path__ = [str(source)]
        sys.modules[stem] = package
        path = source / "local_refine_occlusion.py"
        spec = importlib.util.spec_from_file_location(stem + ".local_refine_occlusion", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        self.received_blocks = []
        self.exact = []
        module._audit_handoff = lambda *items: self.received_blocks.append(items)
        module._audit_pair = lambda *items: self.exact.append(items)
        transformer = _Instrument()
        syntax = transformer.visit(ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path)))
        require(transformer.handoff_hooks == transformer.pair_hooks == 1, "visibility audit found changed narrow-loop hook shape")
        exec(compile(ast.fix_missing_locations(syntax), str(path), "exec"), module.__dict__)
        self.module = module
        self.pin = pin(path)

    def vector(self, snapshot, identity, moving, ray, *, spent=0, bounded=False):
        self.received_blocks.clear()
        self.exact.clear()
        allowance = self.module._Allowance()
        allowance.box_rows = spent
        require(self.module.MAX_BOX_ROWS == COMPARISON_BOX_CAP, "product box allowance differs")
        if bounded:
            option = {"prefilter": True}
        else:
            option = {}
        started, cpu = perf_counter_ns(), process_time_ns()
        def deadline():
            if perf_counter_ns() - started > 30_000_000_000:
                raise TimeoutError("independent offline guard expired")
        row = self.module.check(snapshot, identity, moving, **ray, guard=deadline, allowance=allowance, **option)
        elapsed = perf_counter_ns() - started
        cpu_ns = process_time_ns() - cpu
        require(spent <= allowance.box_rows <= COMPARISON_BOX_CAP, "one allowance exceeded the native work cap")
        require(len(self.exact) == row["work"]["exact_pairs"], "trace exact admissions differ from charged exact work")
        return {"state": row, "hops": self.received_blocks.copy(), "exact_stream": self.exact.copy(),
                "allowance_before": spent, "allowance_after": dict(vars(allowance)),
                "offline_wall_ns_including_trace": elapsed, "offline_cpu_ns_including_trace": cpu_ns}


def mesh(points, matrix, tri, loops=None, polygons=None):
    points, matrix, tri = np.asarray(points, dtype=float), np.asarray(matrix, dtype=float), np.asarray(tri, dtype=np.int32)
    loops = np.arange(3 * len(tri), dtype=np.int32).reshape(-1, 3) if loops is None else loops
    polygons = np.arange(len(tri), dtype=np.int32) if polygons is None else polygons
    low, high = interval_bounds(points, matrix, tri)
    return {"points": points, "matrix": matrix, "triangles": tri, "loops": loops, "polygons": polygons,
            "lower": low, "upper": high}


def archive(leaf):
    native, path = read(leaf / "NATIVE.json"), leaf / "NATIVE.npz"
    require(native["array_file"] == pin(path), "archived native arrays do not match source pin")
    owner = ("object", native["object"])
    meshes = {}
    with np.load(path, allow_pickle=False) as raw:
        def block(prefix):
            return mesh(*(raw[prefix + key] for key in ("local", "matrix", "triangles", "triangle_loops", "polygons")))
        meshes[owner] = block("")
        for key, meta in native["occluder_arrays"].items():
            instance = meta["persistent_instance_id"]
            identity = ("instance", meta["source"], *map(int, instance.split(":"))) if instance else ("object", meta["source"])
            meshes[identity] = block(key + "__")
    return {"meshes": meshes, "issues": native["uncaptured_surface_reasons"]}, owner



def _stream_pin(rows):
    packed = json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return {"records": len(rows), "sha256": sha256(packed).hexdigest()}


def _nonempty(rows):
    return [row for row in rows if row[2]]


def compare(old, new, label, snapshot, subject, changed, ray, *, spent, status=None, bill=True):
    expected = oracle(snapshot, subject, changed, ray)
    # The exhaustive reference uses the original cap with a fresh offline
    # allowance. This models the original narrow semantics, not available
    # work in a real 051/052 request.
    full = old.vector(snapshot, subject, changed, ray)
    bounded = new.vector(snapshot, subject, changed, ray, spent=spent, bounded=True)
    a, b = full["state"], bounded["state"]
    for key in ("status", "reason", "coverage", "witness", "confirmed_blockers", "incomplete_reason"):
        require(a[key] == b[key], f"{label} exact state/source differs at {key}: {a[key]!r}, {b[key]!r}")
    if status is not None:
        require(b["status"] == status, f"{label} expected {status}, observed {b['status']}")
    want = _nonempty(expected["received_blocks"]) if expected is not None else []
    original_rows = _nonempty(full["hops"])
    bounded_rows = _nonempty(bounded["hops"])
    require(want == original_rows == bounded_rows, f"{label} candidate handoff order/native ID differs")
    actual_want = [(target, identity, row) for target, identity, rows in want for row in rows]
    require(actual_want == full["exact_stream"] == bounded["exact_stream"],
            f"{label} exact check admission differs from exhaustive native list")
    require(all(a["work"][key] == b["work"][key] for key in (
                "exact_pairs", "clip_units", "cleared_faces", "occluded_faces", "unknown_faces")),
            f"{label} narrow-phase charges differ")
    charged = bounded["allowance_after"]["box_rows"] - spent
    require(charged == b["work"]["box_rows"], f"{label} actual net work differs from endpoint receipt")
    envelope = None
    if expected is not None:
        envelope = {key: value for key, value in expected.items() if key != "received_blocks"}
        if bill:
            require(spent + expected["dense_rows"] > COMPARISON_BOX_CAP and charged == expected["bounded_rows"],
                    f"{label} bounded work does not include the full charge: {charged} vs {expected['bounded_rows']}")
            pre = b["work"]["prefilter"]
            required = {
                "target_envelope_rows": 2 * len(expected["targets"]),
                "scene_scan_rows": expected["total_triangles"],
                "ordinal_scan_rows": 2 * expected["total_triangles"],
                "retained_pack_rows": expected["survivors"],
                "per_target_comparison_rows": len(expected["targets"]) * expected["survivors"],
                "gross_box_rows": expected["dense_rows"],
            }
            require(all(pre[k] == v for k, v in required.items()), f"{label} bounded receipt stages differ: {pre}")
        else:
            require(charged == expected["dense_rows"] and not b["work"].get("prefilter"),
                    f"{label} originally affordable dense path was needlessly changed")
    else:
        require(charged == 0 and not bounded["exact_stream"], f"{label} incomplete source used geometry")
    return {"old_dense_oracle": {key: value for key, value in full.items() if key not in {"hops", "exact_stream"}},
            "new_shared_allowance": {key: value for key, value in bounded.items() if key not in {"hops", "exact_stream"}},
            "fixed_target_support": envelope,
            "received_native_candidate_blocks": _stream_pin(want),
            "exact_native_candidate_order": _stream_pin(actual_want),
            "foreign_candidates": sum(identity != subject for _, identity, _ in actual_want)}, {
                "dense_blocks": full["hops"], "bounded_blocks": bounded["hops"], "oracle_blocks": want,
                "dense_exact": full["exact_stream"], "bounded_exact": bounded["exact_stream"]}


def synthetic_edge():
    def tri(depth, uv):
        return [[depth, y, z] for y, z in uv]
    points = np.array([p for row in range(8) for p in tri(0., [(0, row * 3.), (1, row * 3.), (0, row * 3. + 1.)])])
    polygons = np.arange(len(points), dtype=np.int32).reshape(-1, 3)
    border = 1.0
    near = np.nextafter(border, np.inf)
    fixed = [*tri(1., [(1, 0), (2, 0), (1, 1)]), *tri(1., [(near, 3), (2, 3), (near, 4)])]
    remote = [p for row in range(104) for p in tri(1., [(10, row * 3.), (11, row * 3.), (10, row * 3. + 1.)])]
    occluders = np.array([*fixed, *remote])
    native = ("object", "edge-test-skin")
    owner = ("instance", "closed-edge-foreground", 0, 1)
    other = ("object", "disjoint-controls")
    snapshot = {"issues": [], "meshes": {
        native: mesh(points, np.eye(4), polygons),
        owner: mesh(occluders[:6], np.eye(4), np.arange(6, dtype=np.int32).reshape(-1, 3)),
        other: mesh(occluders[6:], np.eye(4), np.arange(3*104, dtype=np.int32).reshape(-1, 3))}}
    return snapshot, native, np.ones(len(points), dtype=bool), dict(origin=[5, 0, 0], direction=np.array([-1., 0, 0]),
                                                                  reach=8., tolerance=POSITION_M, metres=1.)


def frozen_cases():
    previous = PRIOR / "ordinary/candidate_003"
    stages = {label: archive(SCANS / label / "after_read") for label in ("base", "subtle", "light")}
    registration = read(previous / "LIVE_BALANCE_051.json")["local_refine"]["registration"]
    ray = unit_ray(registration)
    source, native = stages["base"]
    alive, _ = stages["light"]
    changed = (source["meshes"][native]["points"] != alive["meshes"][native]["points"]).any(axis=1)
    scope = read(FROZEN)
    require(np.flatnonzero(changed).tolist() == scope["moving_native_vertices"], "old scopes differ from fixed 57")
    combination = PRIOR / "ordinary/foreground_001/states/blocked_base/before_plan"
    with_foreground, target = archive(combination)
    require(target == native and same_fields(with_foreground["meshes"][native], source["meshes"][native],
                                             source["meshes"][native]), "real foreground case touched target subject")
    complete = changed.copy()
    previous_plan = read(previous / "BALANCE_PLAN.json")["body"]["visible_support"]
    complete[previous_plan["suppressed_vertices"]] = True
    return [(label, scene, owner, changed, ray, PRIOR_BOX_ROWS, None, True) for label, (scene, owner) in stages.items()] + [
        ("physical_foreground", with_foreground, native, changed, ray, PRIOR_BOX_ROWS, "occluded", True),
        ("same_mesh_foremost", source, native, complete, ray, PRIOR_BOX_ROWS, "occluded", True),
        ("dense_when_covered", alive, native, changed, ray, 0, "clear", False),
        ("uncaptured_surface", {**source, "issues": [{"why": "test injected unproven evaluated surface"}]},
         native, changed, ray, PRIOR_BOX_ROWS, "unknown", True),
        ("closed_edge_and_one_ulp_near", *synthetic_edge(), COMPARISON_BOX_CAP - 620, "unknown", True),
    ]


def run_archives(old, new, destination):
    destination.mkdir(parents=True, exist_ok=False)
    rows = {}
    issues = {}
    for label, snapshot, subject, changed, ray, spent, status, bill in frozen_cases():
        try:
            result, traces = compare(old, new, label, snapshot, subject, changed, ray,
                                     spent=spent, status=status, bill=bill)
            if label == "closed_edge_and_one_ulp_near":
                exact = traces["bounded_exact"]
                require(any(row[1][0] == "instance" and row[2] == 0 for row in exact),
                        "closed touching boundary omitted actual instance triangle")
                require(any(row[1][0] == "instance" and row[2] == 1 for row in exact),
                        "inclusive conservatively rounded box omitted adjacent one-ULP instance triangle")
            if label == "same_mesh_foremost":
                witness = result["new_shared_allowance"]["state"]["confirmed_blockers"]
                require("same_object" in witness, "historic mesh fold not observed by the bounded path")
            put(destination / (label.upper() + "_NATIVE_TRACE.json"), traces)
            result["raw_native_trace"] = pin(destination / (label.upper() + "_NATIVE_TRACE.json"))
            rows[label] = result
        except (ArithmeticError, IndexError, KeyError, OSError, TimeoutError, TypeError, ValueError) as error:
            issues[label] = str(error)
    _, scene, owner, changed, ray, *_ = frozen_cases()[2]
    capped = new.vector(scene, owner, changed, ray, spent=COMPARISON_BOX_CAP - 1, bounded=True)
    verdict = capped["state"]
    if verdict["status"] != "unknown" or capped["exact_stream"] or "work_limit" not in verdict["reason"]:
        issues["insufficient_remaining_budget"] = "bounded path failed closed budget requirement"
    rows["insufficient_remaining_budget"] = capped
    put(destination / "RESULT.json", {"status": "pass" if not issues else "fail", "issues": issues,
         "checks": rows, "frozen_old_visibility_source": old.pin, "bounded_candidate_visibility_source": new.pin,
         "scope": "offline test-only ordered loop instrumentation; no Blender or production timing"})
    if issues:
        raise SystemExit(json.dumps(issues, ensure_ascii=False))



def contact_capture(leaf):
    folder = leaf / "post_write_contact"
    identity = read(folder / "SNAPSHOT.json")
    record = dict(identity["snapshot"])
    record["meshes"] = {}
    with np.load(folder / "SNAPSHOT.npz", allow_pickle=False) as data:
        for row in identity["meshes"]:
            key = tuple(row["identity"])
            require(key not in record["meshes"], "duplicated actual native geometry owner")
            record["meshes"][key] = {field: data[row["prefix"] + field] for field in row["fields"]}
        moving = data["moving"]
    require(identity["fresh_capture_matches_product_endpoint"] is True and not record.get("issues"),
            "actual contact capture is not the complete current product endpoint")
    return record, tuple(identity["subject"]), moving, identity


def _semantic(value):
    if isinstance(value, dict):
        return {key: _semantic(child) for key, child in value.items() if key != "wall_ns"}
    if isinstance(value, list):
        return [_semantic(child) for child in value]
    return value


def actual(old, new, leaf, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    snapshot, owner, moving, meta = contact_capture(leaf)
    stage = leaf / "states/balanced/after_read"
    geometry = capture(stage)
    world = snapshot["meshes"][owner]
    require(moving.dtype == np.dtype(bool) and np.flatnonzero(moving).tolist() == read(FROZEN)["moving_native_vertices"]
            and snapshot["triangle_count"] == sum(len(mesh["triangles"]) for mesh in snapshot["meshes"].values())
            and int(moving.sum()) == 57, "exact actual evaluated move/support or scene face inventory differs")
    require(meta["geometry_sha256"] == geometry[3]
            and np.array_equal(world["points"], geometry[1]["local"])
            and np.array_equal(world["matrix"], geometry[1]["matrix"])
            and np.array_equal(world["triangles"], geometry[1]["triangles"])
            and np.array_equal(world["polygons"], geometry[1]["polygons"])
            and np.array_equal(world["loops"], geometry[1]["triangle_loops"]),
            "replayed contact geometry is not the exact captured actual after state")
    wire = Wire(leaf)
    preview, preview_cost = wire.match("BALANCED_PREVIEW")
    plan, plan_cost = wire.match("BALANCE_PLAN")
    p = preview["body"]
    support = plan["body"]["visible_support"]
    require(not preview["is_error"] and p["status"] == "previewed" and p["preview_ref"] == meta["preview_ref"]
            and p["evaluated_geometry_sha256"] == geometry[3] and p["scope_ref"] == meta["scope_ref"]
            and meta["work_already_spent_box_rows"] == PRIOR_BOX_ROWS,
            "actual raw wire preview/source/allowance not tied to native post-write export")
    require(support["support_geometry_sha256"] == digest_arrays(geometry[1]["local"]) == OLD_COORDINATE_FORECAST,
            "actual geometry diverges from the unique 051 round-out forecast")
    require(p["deformation_visibility"]["phase"] == "actual_endpoints" and p["deformation_visibility"]["after"]["status"] == "clear",
            "ordinary endpoint gate not completed after actual write")
    ray = unit_ray(meta["registration"])
    result, traces = compare(old, new, "actual_post_write", snapshot, owner, moving, ray,
                             spent=meta["work_already_spent_box_rows"], status="clear")
    observed = p["deformation_visibility"]["after"]
    replayed = result["new_shared_allowance"]["state"]
    for key in ("status", "coverage", "witness", "confirmed_blockers", "work"):
        require(_semantic(observed[key]) == _semantic(replayed[key]),
                f"actual bounded execution differs from exhaustive verified replay at {key}")
    trace_path = destination.with_name(destination.stem + "_NATIVE_TRACE.json")
    put(trace_path, traces)
    put(destination, {"status": "pass", "phase": "actual_post_write_replay",
                      "native_capture_metadata": pin(leaf / "post_write_contact/SNAPSHOT.json"),
                      "native_capture_arrays": pin(leaf / "post_write_contact/SNAPSHOT.npz"),
                      "identical_051_forecast_coordinate_digest": support["support_geometry_sha256"],
                      "actual_ordinary_plan": plan_cost, "actual_ordinary_preview": preview_cost,
                      "actual_live_visibility": observed, "all_actual_source_rows": pin(trace_path), **result})


def no_write_control(leaf, destination):
    wire = Wire(leaf)
    outcome = read(leaf / "RESULT.json")
    preview, cost = wire.match("BALANCED_PREVIEW")
    status = preview["body"]
    before = capture(leaf / "states/subtle/after_read")
    after = capture(leaf / "states/restored_subtle/after_refused_preview")
    require(status["status"] == "no_repair" and status["transiently_written"] is True
            and status["selected_draft_restored_exactly"] is True
            and outcome["status"] in {"refused_or_rolled_back_preview", "unknown_or_refused_rolled_back"}
            and before[1].keys() == after[1].keys() and same_fields(before[1], after[1], before[1])
            and before[2]["shape_keys"] == after[2]["shape_keys"] and before[3] == after[3],
            "actual/injected rollback did not restore prior editable geometry")
    require("save" not in outcome and not list((leaf / "delivery").glob("*.blend*")),
            "unknown post-write state somehow generated a user delivery")
    put(destination, {"status": "pass", "phase": "actual_prior_051_budget_control" if leaf.is_relative_to(PRIOR)
                      else "postwrite_evidence_control", "preview": cost, "result": status,
                      "original_selected_native_geometry_sha256": before[3], "ordinary_deliveries": 0})


def live_foreground(old, new, leaf, destination):
    receipt = read(leaf / "RESULT.json")
    wire = Wire(leaf)
    reply, cost = wire.match("ORIGINAL_BLOCKED_PLAN")
    body = reply["body"]
    require(receipt["status"] == "physical_control_pass" and receipt["preview_requests"] == receipt["trial_attempts"] == 0
            and body["status"] == "no_repair" and body["wrote_shape_key"] is False and body["read_only"] is True
            and body["visible_support"]["before"]["status"] == "occluded" and not body["trial_attempt_consumed"],
            "physical control was not rejected at ordinary native planning before write")
    before = leaf / "states/blocked_base/before_plan"
    after = leaf / "states/blocked_base/after_plan"
    a, b = capture(before), capture(after)
    require(a[1].keys() == b[1].keys() and same_fields(a[1], b[1], a[1]) and a[2]["shape_keys"] == b[2]["shape_keys"],
            "physical control changed geometry or key state despite ordinary refusal")
    source, owner = archive(before)
    old_source, old_owner = archive(PRIOR / "ordinary/foreground_001/states/blocked_base/before_plan")
    require(owner == old_owner and list(source["meshes"]) == list(old_source["meshes"])
            and all(same_fields(source["meshes"][key], old_source["meshes"][key], source["meshes"][key]) for key in source["meshes"]),
            "052 ordinary narrow panel differs from original fixed physical geometry")
    proof = read(leaf / "LIVE_BALANCE_051.json")["local_refine"]["registration"]
    moving = np.zeros(len(source["meshes"][owner]["points"]), dtype=bool)
    moving[read(FROZEN)["moving_native_vertices"]] = True
    verified, traces = compare(old, new, "current_physical_foreground", source, owner, moving, unit_ray(proof),
                               spent=PRIOR_BOX_ROWS, status="occluded")
    require(verified["foreign_candidates"] == 4, "real narrow instance comparisons lost")
    trace_path = destination.with_name(destination.stem + "_NATIVE_TRACE.json")
    put(trace_path, traces)
    put(destination, {"status": "pass", "ordinary_early_native_refusal": cost, "ordinary_preview_requests": 0,
                      "offline_counterpart_on_same_real_raw_scene": verified, "native_shape_untouched": True,
                      "native_arrays": pin(before / "NATIVE.npz"), "native_trace": pin(trace_path)})


def interrupted(new, destination):
    scene, owner, moving, ray = synthetic_edge()
    allowance = new.module._Allowance()
    allowance.box_rows = COMPARISON_BOX_CAP - 620
    steps = 0
    new.exact.clear()
    class Interrupted(Exception):
        pass
    def stop():
        nonlocal steps
        steps += 1
        if steps == 7:
            raise Interrupted("simulated host cancellation while building the finite screen envelope")
    try:
        new.module.check(scene, owner, moving, **ray, guard=stop, allowance=allowance, prefilter=True)
    except Interrupted:
        pass
    else:
        raise ValueError("bounded scan ignored simulated host cancellation")
    spent = allowance.box_rows - (COMPARISON_BOX_CAP - 620)
    require(steps == 7 and 0 < spent < 620 and not new.exact, "interrupted scan admitted unchecked geometry")
    put(destination, {"status": "pass", "phase": "offline_control_injected_existing_guard",
                      "guard_checks": steps, "charged_rows_before_abort": spent,
                      "exact_candidate_checks": len(new.exact), "result_published": False})


def saved_delivery(leaf, destination):
    sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_center_nose_balance_051"))
    from audit051 import candidate_geometry, ortho_registration

    wire = Wire(leaf)
    selected = capture(leaf / "states/balanced/after_read")
    cold = leaf / "COLD_BALANCED"
    reopened = capture(cold)
    reopened_meta = read(cold / "NATIVE_REOPEN.json")
    closed = read(cold / "CLOSED.json")
    result = read(leaf / "RESULT.json")
    saved = result["save"]
    file = Path(saved["path"])
    require(result["status"] == "saved_verified" and reopened_meta["input"] == pin(file)
            and saved["saved_sha256"] == reopened_meta["input"]["sha256"]
            and closed["source_unchanged"] and closed["exit_code"] == 0
            and reopened[2]["pid"] != selected[2]["pid"] == closed.get("owner_pid", selected[2]["pid"]),
            "saved file was not read by a distinct clean Blender worker")
    require(same_fields(selected[1], reopened[1], reopened[1].keys())
            and selected[2]["shape_keys"] == reopened[2]["shape_keys"],
            "reopened disk shape or key weights differ from approved live draft")
    aliases = {"points": "local", "base": "native_base", "native_triangles": "triangles",
               "triangle_loops": "triangle_loops", "native_polygons": "polygons",
               "triangle_material_slots": "material_slots", "evaluated_corner_normals": "corner_normals",
               "authored_corner_normals": "authored_normals", "matrix_world": "matrix"}
    normal_archive = Path(reopened_meta["mesh_input_arrays"]["path"])
    require(pin(normal_archive) == reopened_meta["mesh_input_arrays"], "independent reopened normal archive altered")
    current_arrays = dict(reopened[1])
    with np.load(normal_archive, allow_pickle=False) as raw:
        require(all(np.array_equal(raw[k], selected[1][v]) for k, v in aliases.items()),
                "independent reopened normals or native identity differs from live draft")
        current_arrays.update({v: raw[k] for k, v in aliases.items() if v.endswith("normals")})
    expected_toggle = read(Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041/engineering/"
                         "candidate_001/wind_open_light/cold_scene/NATIVE_REOPEN.json"))["key_exercise"]
    actual_toggle = reopened_meta["key_exercise"]
    require(actual_toggle["disabled_value_used"] == 0 and actual_toggle["restored_value"] == 1
            and actual_toggle["restored_geometry_exact"]
            and actual_toggle["zero_weight_geometry_sha256"] == expected_toggle["zero_weight_geometry_sha256"],
            "reopened shape key failed to switch off to source and back to active geometry")
    native_keys = Path(reopened_meta["key_coordinates"]["path"])
    require(pin(native_keys) == reopened_meta["key_coordinates"], "reopened key-array pin changed")
    with np.load(native_keys, allow_pickle=False) as raw:
        require(all(np.array_equal(a, selected[1][f"shape_key_{i}"])
                    for i, a in enumerate(raw["key_coordinates"])), "editable key point arrays differ by native ID")

    ancestry = {label: capture(leaf / "states" / label / "after_read") for label in ("base", "subtle", "light")}
    candidate = candidate_geometry(ortho_registration(), ancestry,
                                   (reopened[0], current_arrays, reopened[2], selected[3]), read(FROZEN))
    require(candidate["status"] == "pass", "reopened candidate no longer satisfies independent 051 geometry")
    reply, media_cost = wire.match("BALANCED_HQ")
    payload = reply["body"]
    interchange = wire.rx[media_cost["request_id"]][0]["result"]["content"]
    require(payload["evaluated_geometry_sha256"] == selected[3] and not reply["is_error"],
            "actual ordinary high-quality pictures do not identify the saved geometry")
    media = []
    for photo in payload["images"]:
        item = interchange[photo["content_index"]]
        data = b64decode(item["data"], validate=True)
        require(item["type"] == "image" and item["mimeType"] == "image/png"
                and len(data) == photo["bytes"] and sha256(data).hexdigest() == photo["sha256"],
                "actual ordinary high-quality photo bytes differ from the bound photo receipt")
        media.append({"role": photo["role"], "sha256": photo["sha256"], "bytes": photo["bytes"],
                      "evaluated_geometry_sha256": photo["evaluated_geometry_sha256"], "camera": photo["camera"]})
    put(destination, {"status": "pass", "saved_file": pin(file), "fresh_pid": reopened[2]["pid"],
                      "native": pin(cold / "NATIVE.npz"), "authored_evaluated_arrays": pin(normal_archive),
                      "key_toggle": actual_toggle, "saved_geometry_exact": True, "independent_saved_run": candidate,
                      "ordinary_hq_media_receipt": media_cost, "ordinary_hq_images": media})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("archives", "actual", "rollback", "saved", "foreground", "interrupt"))
    parser.add_argument("--old-source", type=Path, default=OLD_SOURCE)
    parser.add_argument("--new-source", type=Path)
    parser.add_argument("--leaf", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.phase == "rollback":
        no_write_control(args.leaf, args.out)
        return
    if args.phase == "saved":
        saved_delivery(args.leaf, args.out)
        return
    if args.new_source is None:
        parser.error("archives and actual need the fixed --new-source directory")
    old, new = Engine(args.old_source, "old"), Engine(args.new_source, "candidate")
    if args.phase == "archives":
        run_archives(old, new, args.out)
    elif args.phase == "foreground":
        live_foreground(old, new, args.leaf, args.out)
    elif args.phase == "interrupt":
        interrupted(new, args.out)
    else:
        actual(old, new, args.leaf, args.out)


if __name__ == "__main__":
    main()

