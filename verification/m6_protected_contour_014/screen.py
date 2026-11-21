"""Screen the one fixed 005 v2 facts contour intervention without Blender."""

import argparse
import hashlib
import math
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
import numpy as np

CYCLE = "M6-PROTECTED-CONTOUR-014"
BASE = "661b54938b36b043f6228bf8f795e5d8a0a1075c"
CONTRACT_OBJECT = "032d33ec203aa31dc5022772baab121672e8348c:docs/M6_PROTECTED_CONTOUR_014_TASK.md"
OLD = HERE.parent / "m6_image_correspondence_005"
REF = HERE.parent / "m6_reference_refine_001"
STATIONS = "private/annotation/STATION_SOURCE_MAPPING.json"
SESSION = "private/sessions/v2_repair_facts"
STRUCTURE = ("source_ids", "matrix_world", "faces", "poly_offsets", "poly_vertices", "triangle_polygon_ids")
LABELS = ("unchanged", "original", "hard_lock", "half_ring")
LIMITS = dict(support_reduction_min=.30, maximum_loss_vs_original=.02, normal_editable_RMS_m=.00010,
              minimum_outside_line_RMS_reduction_relative_to_hard=.10, ring_multiplier=.50)


def ids(value):
    return np.asarray(value, dtype=np.int64)


def exact(a, b):
    return a.shape == b.shape and a.dtype == b.dtype and a.tobytes() == b.tobytes()


def absolute(path):
    path = (HERE / path).resolve()
    return dict(identity(path), path=str(path))


def require(ref):
    path = (HERE / ref["path"]).resolve()
    if not any(path.is_relative_to(root) for root in (HERE, OLD, REF)):
        raise ValueError("evidence_outside_registered_scope")
    now = absolute(path)
    if any(now[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("changed_bound_file_" + path.name)
    return path


def once(name, contents):
    path = HERE / name
    if path.exists():
        raise FileExistsError("prior_evidence_already_exists_" + path.name)
    write(path, contents)


def packet(ref):
    with np.load(require(ref), allow_pickle=False) as data:
        return {name: data[name] for name in data.files}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=HERE.parents[1])


def historical_inventory(root):
    path = root / "MANIFEST.json"
    committed = git("show", BASE + ":" + path.relative_to(HERE.parents[1]).as_posix())
    if path.read_bytes() != committed:
        raise ValueError("historical_manifest_changed_" + root.name)
    return {r["path"]: r for r in read(path)["files"]}


def archive_ref(root, inventory, ref, *, open_bytes=True):
    if isinstance(ref, str):
        ref = inventory[ref]
    raw = ref["path"]
    path = (root / raw).resolve()
    rel = path.relative_to(root).as_posix()
    stored = inventory[rel]
    if any(stored[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError("historical_receipt_and_manifest_disagree_" + rel)
    normalized = dict(stored, path=str(path))
    if open_bytes:
        require(normalized)
    return normalized


def actual_source(read_receipt, saved, readback, scene):
    details = read(require(read_receipt))
    if (details["status"] != "read_actual_saved_blend" or not details["input_unchanged"]
            or details["writer_arrays_or_receipts_read"] is not False):
        raise ValueError("saved_reader_is_not_an_independent_readback")
    for key, ref in (("input_blend", saved), ("readback_npz", readback), ("scene_signature_json", scene)):
        if require(details[key]) != require(ref):
            raise ValueError("reader_record_not_bound_to_expected_" + key)


def bind():
    begin, cpu = time.perf_counter(), time.process_time()
    if (HERE / "CONTRACT.md").read_bytes() != git("show", CONTRACT_OBJECT):
        raise ValueError("fixed_014_contract_changed")
    oldlist, reflist = historical_inventory(OLD), historical_inventory(REF)
    b = lambda ref, **opts: archive_ref(OLD, oldlist, ref, **opts)
    case_binding = b("CASE_BINDING.json")
    final_verification = b("FINAL_VERIFICATION_v2.json")
    oldcase = read(require(case_binding))
    final = next(row for row in read(require(final_verification))["sessions"] if row["session"] == "v2_repair_facts")
    v2 = read(require(b(SESSION + "/session.json")))
    op = v2["operations"]
    if v2["route"] != "facts" or v2["stage"] != "v2" or v2["version"] != 1 or len(op) != 1:
        raise ValueError("wrong_historical_session_or_operation")
    if op[0]["status"] != "saved_and_independently_read" or final["technical_status"] != "pass":
        raise ValueError("original_saved_facts_route_not_verified")
    payload_row, = [row for path, row in oldlist.items() if path.startswith(SESSION + "/payloads/")
                    and row["sha256"] == op[0]["payload_sha256"]]
    source = dict(case_binding=case_binding, final_verification=final_verification,
        initial_blend=b(oldcase["current_blend"]), initial=b(oldcase["actual_initial_readback"]),
        initial_scene=b("private/cases/repair/fresh_scene.json"),
        initial_receipt=b("private/jobs/read_fixed_current/receipt.json"),
        public=b(oldcase["public_initial"]), baseline_scene=b("private/cases/repair/baseline_scene.json"),
        spec=b("private/cases/repair/spec.json"), final_blend=b(final["saved_model"]),
        final=b(final["artifacts"]["fresh_readback"]), final_scene=b(final["artifacts"]["scene"]),
        final_receipt=b(final["artifacts"]["reader_receipt"]),
        old_quality=b(final["artifacts"]["quality"]), original_payload=b(payload_row),
        original_operation=b(SESSION + "/versions/001/OPERATION.json"),
        original_session=b(SESSION + "/session.json"), session_initial_blend=b(SESSION + "/before.blend"),
        session_final_reopen=b(op[0]["readback"]),
        target=b(oldcase["private_score_target"], open_bytes=False),
        historical_score=b(final["artifacts"]["private_score"], open_bytes=False),
        mapping=archive_ref(REF, reflist, STATIONS), historical_scoring_code=b("score.py"))
    if (source["session_initial_blend"]["sha256"] != source["initial_blend"]["sha256"]
            or source["session_final_reopen"]["sha256"] != source["final"]["sha256"]):
        raise ValueError("005_session_and_fresh_archives_differ")
    for prefix in ("initial", "final"):
        actual_source(source[prefix+"_receipt"], source[prefix+"_blend"], source[prefix], source[prefix+"_scene"])
    if source["target"] != b(final["artifacts"]["private_target"], open_bytes=False):
        raise ValueError("005_case_and_assessment_targets_differ")
    annotation_commit = git("log", "-1", "--format=%H", BASE, "--",
        (REF / "MANIFEST.json").relative_to(HERE.parents[1]).as_posix()).strip().decode()
    source_commit = git("log", "-1", "--format=%H", BASE, "--",
        (OLD / "MANIFEST.json").relative_to(HERE.parents[1]).as_posix()).strip().decode()
    subprocess.run(["git", "merge-base", "--is-ancestor", annotation_commit, source_commit],
                   check=True, cwd=HERE.parents[1])
    # Expose only ordered IDs and weights to the contour builder.
    raw_stations = read(require(source["mapping"]))["stations"]
    public = {"stations": [{key: row[key] for key in ("source_ids", "barycentric_weights")} for row in raw_stations]}
    once("STATION_IDS_ONLY.json", public)
    once("PLAN.json", dict(cycle_id=CYCLE, baseline=BASE, epoch=time.time(),
        contract=absolute(HERE/"CONTRACT.md"), code=[absolute(p) for p in sorted(HERE.glob("*.py"))],
        ledgers=dict(facts_005=absolute(OLD/"MANIFEST.json"), reference_refine=absolute(REF/"MANIFEST.json")),
        source=source, marker_archive_commit=annotation_commit, facts_archive_commit=source_commit,
        public_station_ids_only=absolute(HERE/"STATION_IDS_ONLY.json"), thresholds=LIMITS,
        registration_scope="One simulation of a pre-existing contour constraint on this known development asset; no 005 normal geometry, mask, payload errors, or marked world coordinates guide the line.",
        treatments=dict(original="unchanged actual saved v2 facts native coordinates", hard_lock="restore original initial native coordinates on the I-clipped line",
            half_ring="on top of hard lock halve the original movement of adjacent editable vertices in the one-ring, then round to native float32",
            unchanged="damaged initial beside the three treatments"),
        constraints="Only source-world ranked shortest paths through the actual entire triangular mesh; fixed input payload, one immutable output set, no tune or alternate case.",
        budget=dict(treatments=3, unchanged_controls=1, model_sessions=0, training=0, new_paid_API=0, deployment=0),
        wall_s=time.perf_counter()-begin, CPU_s=time.process_time()-cpu))
    print({"status":"bound", "mapping":source["mapping"]["sha256"], "saved_005":source["final"]["sha256"]})


def verify_plan():
    plan = read("PLAN.json")
    if plan["cycle_id"] != CYCLE or plan["baseline"] != BASE or plan["thresholds"] != LIMITS:
        raise ValueError("unexpected_014_registration")
    for ref in (*plan["code"], plan["contract"], plan["public_station_ids_only"], *plan["ledgers"].values()):
        require(ref)
    return plan


def actual_geometry(source):
    initial, public, saved = [packet(source[key]) for key in ("initial", "public", "final")]
    for field in (*STRUCTURE, "vertices_local", "vertices_world"):
        if not exact(initial[field], public[field]):
            raise ValueError("005_public_packet_differs_from_actual_" + field)
    if any(not exact(initial[k], saved[k]) for k in STRUCTURE):
        raise ValueError("005_final_structure_does_not_match_initial")
    n = len(initial["source_ids"])
    if n != 27304 or not np.array_equal(initial["source_ids"], np.arange(n)) or len(initial["faces"]) != 53264:
        raise ValueError("fixed_source_domain_or_topology_changed")
    if initial["vertices_local"].dtype != np.float32 or saved["vertices_local"].dtype != np.float32:
        raise ValueError("historical_native_dtype_must_be_float32")
    I, F = public["I_ids"], public["F_source_ids"]
    if (len(I), len(F)) != (274,410) or len(np.unique(I)) != len(I) or not np.isin(I,F).all():
        raise ValueError("fixed_public_F_I_changed")
    outside = np.setdiff1d(initial["source_ids"], I)
    if not exact(initial["vertices_local"][outside], saved["vertices_local"][outside]):
        raise ValueError("005_actual_displacement_outside_I")
    return initial, public, saved


def compose():
    from contour import build_contour

    start,cpu=time.perf_counter(),time.process_time()
    plan = verify_plan()
    initial, public, saved = actual_geometry(plan["source"])
    a, b = initial["vertices_local"], saved["vertices_local"]
    marked = read(require(plan["public_station_ids_only"]))
    graph_start,graph_cpu=time.perf_counter(),time.process_time()
    contour = build_contour(initial["vertices_world"], initial["faces"], public["I_ids"], marked)
    contour.update(world_path_wall_s=time.perf_counter()-graph_start, world_path_CPU_s=time.process_time()-graph_cpu)
    once("CONTOUR.json", contour)
    line, ring = ids(contour["line"]), ids(contour["ring"])
    if (not np.isin(np.r_[line,ring],public["I_ids"]).all() or len(np.intersect1d(line,ring))
            or len(np.unique(line)) != len(line) or len(np.unique(ring)) != len(ring)):
        raise ValueError("line_and_ring_must_be_disjoint_editable_sets")
    locked=b.copy()
    locked[line]=a[line]
    half=locked.copy()
    delta = b[ring].astype(np.float64)-a[ring].astype(np.float64)
    half[ring]=(a[ring].astype(np.float64)+LIMITS["ring_multiplier"]*delta).astype(np.float32)
    root=HERE/"private"
    root.mkdir(exist_ok=True)
    path=root/"fixed_native_trials.npz"
    with path.open("xb") as stream:
        np.savez_compressed(stream, source_ids=initial["source_ids"], unchanged=a, original=b,
                           hard_lock=locked, half_ring=half)
    once("NUMERIC_FREEZE.json",dict(cycle_id=CYCLE,status="sealed",epoch=time.time(), plan=absolute(HERE/"PLAN.json"),
        contour=absolute(HERE/"CONTOUR.json"), trial_native_arrays=absolute(path), labels=list(LABELS),
        private_truth_opened_for_generation=False, new_Blender_processes=0,
        wall_s=time.perf_counter()-start, CPU_s=time.process_time()-cpu))
    print(dict(status="sealed", anchors=contour["anchors"], line=len(line), ring=len(ring)))


def to_world(coords, matrix):
    homogeneous = np.column_stack((coords.astype(np.float64), np.ones(len(coords))))
    return (matrix @ homogeneous.T).T[:, :3]


def rmser(values):
    return float(np.sqrt(np.mean(values**2)))


def stats(values, domain):
    values = values[domain]
    if not len(values):
        return dict(points=0, RMS_m=None, p95_m=None, maximum_m=None, worst_source_id=None, changed=0, square_sum_m2=0.)
    maximum=float(values.max())
    return dict(points=len(values), RMS_m=rmser(values), p95_m=float(np.quantile(values, .95)),
        maximum_m=maximum, worst_source_id=int(domain[values==maximum].min()) if maximum else None, changed=int((values>1e-12).sum()),
        square_sum_m2=float(np.dot(values, values)))


def reference_delta(before, after):
    reduction = None if before is None or before==0 else (before-after)/before
    return dict(before=before, after=after, reduction_fraction=reduction)


def assess():
    start,cpu=time.perf_counter(),time.process_time()
    if (HERE / "RESULTS.json").exists():
        raise FileExistsError("retain_first_fixed_result")
    plan = verify_plan()
    sealed=read("NUMERIC_FREEZE.json")
    if sealed["status"]!="sealed" or require(sealed["plan"])!=HERE/"PLAN.json" or sealed["labels"]!=list(LABELS):
        raise ValueError("numeric_candidates_must_be_frozen_before_private_scoring")
    contour=read(require(sealed["contour"]))
    trials=packet(sealed["trial_native_arrays"])
    initial, public, saved=actual_geometry(plan["source"])
    I,F = public["I_ids"],public["F_source_ids"]
    private_open_epoch=time.time()
    target = packet(plan["source"]["target"])
    original_score=read(require(plan["source"]["historical_score"]))
    S=target["support_ids"]
    if (len(S)!=47 or not np.isin(S,I).all() or not exact(target["source_ids"],public["source_ids"])
            or not exact(target["F_source_ids"],F) or not exact(target["I_ids"],I)
            or not exact(target["initial_vertices_world"],initial["vertices_world"])):
        raise ValueError("private_005_scoring_target_fields_mismatch")
    N=np.setdiff1d(I,S)
    NF=np.setdiff1d(F,S)
    line,ring=ids(contour["line"]),ids(contour["ring"])
    scope=dict(normal_editable=N, normal_ROI=NF, normal_editable_line=np.intersect1d(N,line),
        normal_editable_outside_line=np.setdiff1d(N,line), normal_ROI_outside_line=np.setdiff1d(NF,line))
    before=initial["vertices_world"]
    clean=target["clean_vertices_world"]
    base_error=np.linalg.norm(before-clean,axis=1)
    base_S,base_F=stats(base_error,S),stats(base_error,F)
    outside=np.setdiff1d(public["source_ids"],I)
    results={}
    spec=read(require(plan["source"]["spec"]))
    if not exact(trials["unchanged"],initial["vertices_local"]) or not exact(trials["original"],saved["vertices_local"]):
        raise ValueError("unchanged_or_original_trial_not_bitwise_bound")
    for key in LABELS:
        native=trials[key]
        if key in ("unchanged","original"):
            final = initial["vertices_world"] if key=="unchanged" else saved["vertices_world"]
        else:
            final=to_world(native,initial["matrix_world"])
        error=np.linalg.norm(final-clean,axis=1)
        change=np.linalg.norm(final-before,axis=1)
        changed=np.any(native.view(np.uint32)!=initial["vertices_local"].view(np.uint32),axis=1)
        restore={label:stats(error,domain) for label,domain in (("support",S),("ROI",F))}
        improve_S=(base_S["RMS_m"]-restore["support"]["RMS_m"])/base_S["RMS_m"]
        improve_F=(base_F["RMS_m"]-restore["ROI"]["RMS_m"])/base_F["RMS_m"]
        regular={label:stats(change,domain) for label,domain in scope.items()}
        numeric=dict(outside_I_bitwise_preserved=not bool(changed[outside].any()), finite=bool(np.isfinite(final).all()),
            within_original_displacement_budget=bool(change.max()<=min(spec["max_operation_displacement_m"],spec["max_cumulative_displacement_m"])),
            structure_inherited_from_same_unchanged_mesh=True)
        quality=dict(S_RMSE_at_least_30_percent=improve_S>=LIMITS["support_reduction_min"],
            ROI_RMSE_strictly_decreases=improve_F>0,
            normal_editable_RMS_at_most_0_10_mm=regular["normal_editable"]["RMS_m"]<=LIMITS["normal_editable_RMS_m"])
        results[key]=dict(provenance="historical_actual_saved_reopen" if key=="original" else (
            "historical_actual_saved_initial" if key=="unchanged" else "new_numeric_native_float32_trial_no_blender"),
            S=restore["support"],ROI=restore["ROI"],support_RMSE_reduction_fraction=improve_S,ROI_RMSE_reduction_fraction=improve_F,
            normals=regular, changed_native=int(changed.sum()), changed_world_above_1e12_m=int((change>1e-12).sum()),
            changed_support=int(changed[S].sum()), changed_normal_editable=int(changed[N].sum()), outside_I_changed=int(changed[outside].sum()),
            maximum_motion_m=float(change.max()), quality_checks=quality, numeric_invariants=numeric,
            numeric_minimum_pass=all(quality.values()) and all(numeric.values()))
    o,h,r=[results[label] for label in ("original","hard_lock","half_ring")]
    if not all(math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-14) for a,b in (
        (o["S"]["RMS_m"],original_score["metrics"]["support_47"]["after"]["RMSE_m"]),
        (o["ROI"]["RMS_m"],original_score["metrics"]["observation_410"]["after"]["RMSE_m"]),
        (o["normals"]["normal_editable"]["RMS_m"],original_score["normal_editable_misedit"]["RMSE_m"]),
        (o["support_RMSE_reduction_fraction"],original_score["metrics"]["support_47"]["RMSE_reduction_fraction"])
    )) or o["changed_world_above_1e12_m"]!=original_score["changed_vertices_world_above_1e_12_m"]:
        raise ValueError("original_005_saved_metrics_do_not_reproduce")
    outside_key="normal_editable_outside_line"
    hard_out,hyp_out=h["normals"][outside_key],r["normals"][outside_key]
    rms_compare=reference_delta(hard_out["RMS_m"],hyp_out["RMS_m"])
    for name,x in (("hard_lock",h),("half_ring",r)):
        loss=o["support_RMSE_reduction_fraction"]-x["support_RMSE_reduction_fraction"]
        x["repair_support_loss_vs_original_fraction"]=loss
        x["repair_comparable"]=bool(loss<=LIMITS["maximum_loss_vs_original"] and x["quality_checks"]["S_RMSE_at_least_30_percent"] and x["quality_checks"]["ROI_RMSE_strictly_decreases"])
    r["additional_checks"]=dict(
        outside_RMS_reduction_at_least_10_percent=rms_compare["reduction_fraction"] is not None
            and rms_compare["reduction_fraction"]>=LIMITS["minimum_outside_line_RMS_reduction_relative_to_hard"],
        outside_peak_does_not_increase=hard_out["maximum_m"] is not None and hyp_out["maximum_m"]<=hard_out["maximum_m"])
    h["selectable"]=h["numeric_minimum_pass"] and h["repair_comparable"]
    r["selectable"]=r["numeric_minimum_pass"] and r["repair_comparable"] and all(r["additional_checks"].values())
    winner="hard_lock" if h["selectable"] else "half_ring" if r["selectable"] else None
    line_effect={}
    for label in ("normal_editable_line",outside_key):
        previous,next_stat=o["normals"][label],h["normals"][label]
        line_effect[label]=dict(RMS=reference_delta(previous["RMS_m"],next_stat["RMS_m"]),
            removed_squared_motion_m2=previous["square_sum_m2"]-next_stat["square_sum_m2"],
            changed_points_before=previous["changed"],changed_points_after=next_stat["changed"])
    overlap={}
    for label,domain in (("line",line),("ring",ring)):
        selected=np.intersect1d(domain,S)
        normal=np.intersect1d(domain,N)
        overlap[label]=dict(points=len(domain),support_overlap_ids=selected.tolist(),support_points=len(selected),
            normal_editable_points=len(normal),original_active_points=int(np.any(trials["original"][domain].view(np.uint32)!=trials["unchanged"][domain].view(np.uint32),axis=1).sum()))
    once("RESULTS.json",dict(cycle_id=CYCLE,status="numeric_candidate_selected" if winner else "stopped_at_numeric_screen",
        selected=winner, accept_actual_blender_run_only_if_selected=True, original_reproduced=True,
        numeric_freeze=absolute(HERE/"NUMERIC_FREEZE.json"), private_target_open_epoch=private_open_epoch,
        scope="One fixed development case. No actual new model save at this stage. The existing artwork preference and real marker time are unknown.",
        denominators=dict(F=len(F),I=len(I),S=len(S),normal_editable=len(N),normal_ROI=len(NF),
            normal_editable_outside_line=len(scope[outside_key]),normal_ROI_outside_line=len(scope["normal_ROI_outside_line"])),
        original_initial=dict(S=base_S,ROI=base_F), variants=results, line_and_ring_overlap=overlap,
        hard_lock_vs_original=line_effect, half_ring_vs_hard_outside_normal_RMS=rms_compare,
        thresholds=LIMITS, wall_s=time.perf_counter()-start, CPU_s=time.process_time()-cpu))
    print(dict(status=read("RESULTS.json")["status"], selected=winner, checks={name:row["quality_checks"] for name,row in results.items()}))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("bind","compose","assess"))
    args=p.parse_args()
    {"bind":bind,"compose":compose,"assess":assess}[args.phase]()


if __name__ == "__main__":
    main()
