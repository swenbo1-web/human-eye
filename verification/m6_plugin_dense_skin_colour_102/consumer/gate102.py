"""Join the ordinary receipts, independent grid enumeration, and cold Blender checks before go."""
from app102 import ROOT, read, put, pin, PRODUCT

E = ROOT/"engineering"
F = ROOT/"fixture"


def gate():
    truth = read(F/"ORDER_001/TRUTH.json")
    own = read(E/"ORDINARY_102.json")
    slots = {}
    check_path = []
    for row in own["actual_ordinary_windows"]:
        path = E.parent / row["result"]["path"]
        assert pin(path) == row["result"] and path.is_relative_to(E)
        body = read(path)
        assert body["source_unchanged"] and body["owned_close"]["process_reaped"]
        assert not body["owned_close"]["released_port"]["any_listener"]
        if path.parents[1].name.startswith('a_'):
            assert body["status"]=="driver_failure" and not row["wire"]
            assert "local_refine_colour_trusted_scope_required" in (path.parent/'production/STDERR.txt').read_text()
            continue
        assert read(body["product"]["path"])["product"]["commit"]==PRODUCT
        slots[path.parents[1].name[2:-4]]=(body["status"],path.parent)
    assert len(slots)==15
    for key in ["width","healthy","missing","uv"]:
        assert slots[key][0]=="guards_no_edit"
    for key,expected in dict(lock="strict_lock_retained", strict="strict_pretrial_refusal",
                             ticket="rejected_tickets_and_legacy_downgrade",stale="stale_predicted_inputs_refused").items():
        assert slots[key][0]==expected
    checked={}
    for key in ["save","revert","strict"]:
        folder=slots[key][1]
        forecast=read(folder/"FORECAST.json")["value"]
        assert forecast["read_only"] and forecast["trial_unused"] and not forecast["writes"]
        assert forecast["protection_choice"]["selected"] is None
        field=forecast["footprint"]
        assert field["coverage_complete"]
        assert field["proposed_texels"]==truth["counts"]["kept"]
        for name in ("candidate_sha256","clipped_sha256"):
            assert field["dense_scan"][name]==truth[name]
        for name,val in field["visible_whole_footprints"].items():
            scan=truth["counts"]["views"][name]
            work=val["work"]
            assert val["candidate_parts"]==truth["counts"]["clipped"]
            assert work["box_rows"]==scan["bounds"] and work["exact_pairs"]==scan["pairs"]
            for metric in ("box_rows","exact_pairs","clip_units"):
                assert work[metric]<=work[metric+"_cap"]
        assert sorted(r["texel_top_left"] for r in field["retained"])==[[2311,1385],[2311,1386],[2312,1386]]
        assert all(r["hit_face"]==r["face"] and r["texel_top_left"]!=r["hit_texel_top_left"] for r in field["retained"])
        views=forecast["surround_reference"]["views"]
        if key=="save":
            baseline=views
        assert views==baseline
        if key=="strict":
            stop=read(folder/"STRICT_DECISION.json")["value"]
            assert stop["trial_unused"] and not stop["writes"] and not stop["temporary_live_colour_write"]
            assert stop["reason"]=="original_light_pixels_changed_outside_box"
            continue
        assert len(read(folder/"DRAFT_ORIGINALS.json")["value"]["originals_delivery"]["files"])==4
        assert slots[key][0]==("trial_reverted" if key=="revert" else "trial_saved_verified")
    for key in ["save","revert","legacy","lee","foreground","shared","APP"]:
        path=F/(("E_" if key!="APP" else "")+key+"_001")/"COLD_CHECK.json"
        cold=read(path)
        assert cold["all_actual_owners_inside"] and cold["same_state_and_active_layer_pixels_exact"]
        assert not any(cold["zero_bounce_and_base_only_outside"].values())
        assert cold["native_changed"]=={"lee":195,"foreground":193}.get(key,truth["counts"]["kept"])
        if key in ["APP","save","revert"]:
            for view,v in cold["camera_readback"].items():
                assert v["all_views_decoded_and_matched"] and v["registered_reference_equals_separately_hidden_healthy"]
                w=v["cold_recomputed_deviations"]["whole"]["readback"]
                assert w["changed_pixels"]==w["closer_only"]>0 and not w["previously_equal_now_different"]
                assert not w["max_error_increase_dn"]
                for name,val in baseline[view]["regions"]["whole"].items():
                    if name in w:
                        assert val==w[name]
        checked[key]=pin(path)
    check_path=[E/"ORDINARY_102.json",F/"ORDER_001/TRUTH.json",ROOT/"source/CHECKS.json",
                ROOT/"source/SOURCE_AUDIT.json",ROOT/"intake/INDEX.json"]
    return {"candidate":PRODUCT, "ordinary_status":{k:r[0] for k,r in slots.items()},
            "evidence":list(map(pin,check_path)),"cold":checked,"whole_and_surround":baseline,
            "validated_zero_model":True}


if __name__=="__main__":
    print(put(ROOT/"intake/ENGINEERING_GATE.json",gate()))
