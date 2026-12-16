"""Create a release aggregate from an already closed local run.

Only scalar counts, measurement summaries and methodological labels leave
the local evidence store. This script never follows a pin outside that store.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys


def check(ok):
    if not ok:
        raise ValueError("unverified measurement")


def aggregate(base):
    def get(name):
        p=base/name
        check(p.resolve(strict=True)==p and p.is_relative_to(base))
        return json.loads(p.read_bytes())
    seal=get("anonymous_001/SEALED.json")
    groups=get("scores_001/SUMMARY.json")["summary"]
    diag=get("comparison_002/DESCRIPTIVE.json")
    partition=get("distance_001/GROUPS.json")
    blind={}
    for g in "ABC":
        first=seal["summary"][g]
        d=groups[g]
        changed=d["changed"]
        check(changed["cases"]==64 and d["controls"]["cases"]==16)
        check(first["total"]==80 and first["registration_rejected"]==10 and not first["alerts"])
        check(first["confirmed_profiles"]==changed["measured"]+d["controls"]["measured"])
        check(changed["raw"]["any"]==sum(p["any"] for p in partition["groups"][g].values()))
        blind[g]=dict(profile=first,raw_per_64=changed["raw"],both_per_32=d["pairs"]["both"],
                      completed_changed=changed["measured"],issued_changed=changed["delivered"],
                      at_hit={k:changed[k] for k in ("station_hits","fit_at_hit","stable_sign_at_hit",
                               "median_fit_magnitude_at_hit","median_threshold_at_hit")},
                      same_pixels=diag["groups"][g]["repeated_screen_positions"],
                      posthoc_absolute_y_mm=partition["groups"][g])
    rings=get("ring_check_001/CHECKS.json")["summary"]
    rings["withheld_profile"]=rings.pop("witheld_profile")
    check(rings["station_rays"]==2*sum(row["profile"]["stations"] for row in blind.values()))
    calls={}
    for name in ("live_001","live_controls_001","paired_001","release_001","joint_001","empty_001"):
        raw=[get(f"{name}/{k}/RESULT.json") for k in get(f"{name}/PLAN_LOCK.json")["plans"]] if (
            name!="empty_001") else [get("empty_001/CHECKED.json")]
        calls[name]=dict(sessions=len(raw),m4=sum(f["calls"]["m4"] for f in raw),
                         m6=sum(f["calls"]["m6"] for f in raw),writes=sum(f["writes"] for f in raw))
    check(not sum(s["writes"] for s in calls.values()) and sum(s["sessions"] for s in calls.values())==26)
    check(get("release_check_001/VERIFIED.json")==get("release_check_002/VERIFIED.json"))
    release={k:dict(status=v["status"],stage=v.get("stage"),reason=v.get("reason"),seconds=v["seconds"])
             for k,v in get("release_check_001/VERIFIED.json").items()}
    joint=get("joint_check_001/VERIFIED.json")
    check(joint["current_equal"] and not joint["edits"])
    controls={}
    for k in ("none","toward","away"):
        v=joint["sessions"][k]
        row={a:b for a,b in v.items() if a in ("seconds","host_calls","m4_calls","m6_calls",
                      "faces","vertices","boundary","fraction","primary_delta_mm","status")}
        # This peak is the error on current re-observation, not proposed movement.
        row["max_recheck_error_mm"]=v["peak_mm"]
        decision=get(f"joint_001/{k}/workspace/REGION.json")["reference"]
        if k=="none":
            check(decision is None)
        else:
            check(not decision["writes"] and not decision["trial_authorized"])
            trial=decision["candidate"]
            check(v["fraction"]==trial["fraction"] and v["residual"]==trial["reference_residual"])
            row.update(estimated_peak_mm=trial["peak_mm"],estimated_total_mm=trial["total_mm"],
                       reference_residual=v["residual"])
        controls[k]=row
    comparison=get("audit_scope_003/AREA.json")
    box=comparison["box"]
    extent=dict(fully_outside_faces=len(box["fully_outside"]),
                fraction_outside=box["fraction_outside"])
    matched=get("matched_001/MATCHED.json")
    region=get("release_001/profile/workspace/REGION.json")["reference"]
    check(not region["writes"] and not region["trial_authorized"] and
          region["candidate"]["reference_residual"]["status"]=="partial_only_under_limits")
    values=comparison["results"]
    edges=get("seam_002/TRANSITIONS.json")["cases"]["lee"]["versions"]
    results={}
    for key in ("current","saved112","full","budget","continuous","area_only","area_and_gradient"):
        version=values[key] if key in values else matched["conditions"][key]
        scores=version["scores"]
        row=dict(peak=version["peak_mm"],total=version["total_mm"],bend_deg=version["bend_deg"],
                 fixed67=scores["fixed"],affected40=scores["affected"])
        if "without_probe_faces" in scores:
            row["fixed63"]=scores["without_probe_faces"]
        data=edges.get("estimate" if key=="full" else key)
        if data:
            for k in ("inside","ring"):
                measure=data[k]["angle_error_deg"]
                row[k]=dict(edges=data[k]["edges"],improved=measure["improved"],worse=measure["worse"],
                            angular_error_rms_deg=measure["length_weighted_rms"])
        results[key]=row
    graph_index=get("edge_001/graphs/INDEX.json")["rows"]
    proof=get("edge_cert_001/PROOF.json")["cases"]
    two=get("edge_cert_002/BOUNDS.json")["results"]
    experiments=[]
    for k,entry in graph_index.items():
        body=get(f"edge_001/graphs/{k}.json")
        states=body["states"]
        trial=states.get("projected")
        state=entry["status"]
        evidence=bool(proof.get(k,{}).get("proven_incompatible") or two.get(k,{}).get("positive_gap"))
        check((trial is not None and not trial["reject"]) != evidence)
        experiments.append(dict(case=k,first_status=state,proved_incompatible=evidence,
                        delta_mm=trial["max_absolute_reallocation_mm"] if trial else None,
                        rms_gain_mm=states["uniform"]["score"]["rms_mm"]-trial["score"]["rms_mm"]
                        if trial else None))
    check(len(experiments)==12)
    for key in ("lee","equal"):
        first=get(f"edge_001/seen/{key}.json")
        second=get(f"edge_002/{key}.json")
        for name,s in second["states"].items():
            check(first["states"][name]["world_digest"]==s["world_digest"] and not s["reject"])
    cleanup=get("cleanup_114_receipts/REMOVED.json")
    post=get("cleanup_114_receipts/POST_CLEAN.json")
    stop=get("cleanup_114_receipts/POST.json")
    check(not stop["running"] and not stop["listeners"] and not stop["reused"])
    return dict(schema="m6.114.published_counts.v1",writes=0,trial_authorized=False,
                blind=blind,paired_a_c=diag["paired_a_c"],rays=rings,independent_sessions=calls,
                release_checks=release,paired_current=controls,no_primary=get("empty_001/CHECKED.json"),
                conditional_lee=region,lee_projection=extent,lee_domains=results,
                posthoc_numerical_controls=experiments,
                cleanup=dict(files=cleanup["files"],bytes=cleanup["logical_bytes"],ports=len(stop["ports"]),
                    blend_copies=len(get("cleanup_114_receipts/COLD_BLENDER.json")["files"]),
                    png=len(post["images"]),archives=len(post["packages"]),compressed_details=len(post["details"])))


if __name__=="__main__":
    outputs=aggregate(Path(sys.argv[1]).resolve(strict=True))
    raw=(json.dumps(outputs,indent=2,ensure_ascii=True,allow_nan=False,sort_keys=True)+"\n").encode("ascii")
    with Path(sys.argv[2]).open("xb") as handle:
        handle.write(raw)
    print(sha256(raw).hexdigest())
