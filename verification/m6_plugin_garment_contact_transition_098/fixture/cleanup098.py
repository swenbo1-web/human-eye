"""Close 098 scratch ownership after all actual and independent evidence is fixed."""
from argparse import ArgumentParser, Namespace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
VERIFY = HERE.parents[1]
prior_desc = spec_from_file_location("cleanup096", VERIFY / "m6_plugin_pose_local_garment_repair_096/fixture/cleanup096.py")
prior = module_from_spec(prior_desc)
prior_desc.loader.exec_module(prior)
base = prior.base
ROOT = base.RUNS / "M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098"
REPORT = "cleanup_098_receipts"
base.ROOT, base.REPORT = ROOT, REPORT
base.REFERENCE_ROOTS = (base.RUNS / "M6-PLUGIN-POSED-GARMENT-CONTACT-095",
                        base.RUNS / "M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096",
                        base.RUNS / "M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097")


def ordinary_restoration(root):
    groups = ("a_release_001/midpose", "b_anchor_001/anchor_bend",
              "b_transition_current_001/midpose","b_transition_shifted_002/shifted")
    evidence = []
    for group in groups:
        p = root/"engineering"/group
        result = base.read(p/"RESULT.json")
        before = Path(result["initial"]["path"])
        if "native_after_revert" in result:
            closure = result["native_after_revert"]
            final = Path(closure["path"])
            assert base.pin_is(final,closure)
        else:
            final = p / "NATIVE_AFTER_REFUSAL.json"
            archive = result["refused_native"]["archive"]
            assert base.pin_is(Path(archive["path"]),archive)
        assert base.pin_is(before,result["initial"]) and result["restored"]
        assert base.record(before) == base.record(final)
        evidence.append({"case": group, "before": base.issued(before,root), "actual_after_restore": base.issued(final,root)})
    rig = base.issued(root/"fixture/SHIFT_PRIVATE_001.json", root)
    return {"same_actual_native_before_after": evidence, "time_translated_native_source_proof":rig,
            "ordinary_no_b_delivery": True}


def candidates(root, files, closure, sources, builds, protected):
    result = prior.original_candidates(root, files, closure, sources, builds, protected)
    residual = root/"fixture/B_RESIDUAL_FINITE_001.json"
    summary = base.read(residual)
    assert summary["summary"]["matched_current_shifted_native_world_rows"] == 860
    for name in ("b_refused_replay_001", "b_shifted_refused_replay_001"):
        base_dir = root/"fixture"/name
        bind_file = base_dir/"BINDING.json"
        recorded = base.read(bind_file)
        stamp = recorded["single_rebuilt_scratch_file"]
        reg = base.path_inside(Path(stamp["path"]),root)
        cold_file = base_dir/"cold/COLD.json"
        cold = base.read(cold_file)
        assert not recorded["active_positive_slot_delivered"] and recorded["all_ordinary_readback_weights_bit_exact"]
        assert reg.parent == base_dir and reg.name == "ORACLE_RECONSTRUCTED_REFUSED.blend" and base.pin_is(reg,stamp)
        assert cold["actual_cold_file"] == stamp and recorded["actual_ordinary_wire"] == cold["producer_live_wire"]
        assert reg in files and reg not in protected
        recipe = HERE/"replay098.py"
        result.append((reg, "same_ordinary_wire_independent_scratch_reconstruction",
                       {"recipe": {"path": str(recipe), **base.record(recipe)}, "binding": base.issued(bind_file,root),
                        "independent_dense_cold": base.issued(cold_file,root),
                        "residual_finite_certificate": base.issued(residual,root)}))
    return result


base.candidate_files = candidates


def gather(root):
    _, files = base.inventory(root)
    hosts = sorted({p.parent for p in files if p.name == "SPAWN.json" and p.parent.name == "native"})
    slots = [p.parent/"RESULT.json" for p in hosts]
    assert len(slots) == 10 and all(x in files for x in slots)
    sources = sorted({base.check_ref(Path(base.read(host/"CONFIG.json")["asset"]),root) for host in hosts})
    manifests = sorted(p for p in files if p.name == "PRODUCT.json" and p.parent.parent == root)
    protected = [p for p in files if p.suffix.lower() in (".blend",".png") and (
        p.is_relative_to(root/"fixture/release_001") or p.is_relative_to(root/"fixture/shift_001") or
        "delivery" in p.relative_to(root).parts or "qa_cold_candidate" in p.relative_to(root).parts or
        p.is_relative_to(root/"adjacent_curve_001"))]
    return base.make_plan(root,Namespace(result=slots,gui_exit=[],build=manifests,copy_of=sources,keep=sorted(protected)))


def reopen_without_defining_connectivity(root,plan,folder):
    checked = base.reopens(root,plan,folder)
    pids = [item["new_pid"] for item in checked if item["kind"]=="cold_blender_reopen"]
    evidence_names = ["fixture/SHIFT_PRIVATE_001.json", "fixture/baseline_001/BASELINE.json",
                      "fixture/independent_001/ROUNDING_AND_FINITE.json", "fixture/B_RESIDUAL_FINITE_001.json",
                      "fixture/AFTER_GUARD_CURRENT.json","fixture/AFTER_GUARD_SHIFTED.json"]
    updated = [{**base.issued(root/name,root),"evidence_only":True} for name in evidence_names]
    actual_photos = {}
    for relative, label in (("fixture/release_001/PUBLIC.json","midpose"),("fixture/shift_001/PUBLIC.json","shifted")):
        case = base.read(root/relative)["cases"][label]
        current = []
        for photos in case["photos"].values():
            for signed in photos.values():
                p = base.check_ref(Path(signed["path"]),root)
                base.need(base.pin_is(p,signed),"Shifted original image binding changed")
                current.append({"path":str(p),**base.record(p)})
        actual_photos[label] = current
    proc = plan["resource_release"]
    final = base.probe(root,{**proc,"pids":sorted(set(pids)|set(proc["pids"]))})
    return {"reopened":checked,"saved_originals_external_byte_verified":actual_photos,
            "important_readback_receipts":updated,"owned_final_census":final}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("plan","apply"))
    parser.add_argument("--approved-plan-sha256")
    args=parser.parse_args()
    root=base.real(ROOT)
    folder=root/REPORT
    folder.mkdir(exist_ok=True)
    plan_file=folder/"PLAN.json"
    if args.action=="plan":
        actual=gather(root)
        base.save(folder/"LIVE_RESTORE_AUDIT.json",ordinary_restoration(root))
        base.save(plan_file,actual)
        print({"plan":base.issued(plan_file,root),"before":actual["before"],"removable_files":len(actual["actions"]),
               "removable_bytes":sum(r["file"]["bytes"] for r in actual["actions"]),
               "retained_media":len(actual["keep_and_reopen"])})
        return
    base.need(base.record(plan_file)["sha256"]==args.approved_plan_sha256,"Unapproved or altered exact cleanup list")
    plan=base.read(plan_file)
    counts=base.unlink_plan(root,plan,folder/"ACTUAL_DELETIONS.jsonl")
    base.save(folder/"COUNTS.json",counts)
    final=reopen_without_defining_connectivity(root,plan,folder)
    receipt=folder/"CLEANUP_RESULT.json"
    base.save(receipt,{"scope":"098 approved reproducible bytes only","counts":counts,"post_clean":final,
                      "approved_plan":base.issued(plan_file,root),
                      "live_restoration_audit":base.issued(folder/"LIVE_RESTORE_AUDIT.json",root)})
    print(base.issued(receipt,root))


if __name__=="__main__":
    main()
