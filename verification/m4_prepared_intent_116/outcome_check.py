"""Verify optional origin labels against real R2 requests, old frozen rows and M6 numbers."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from verification.m4_prepared_intent_116.audit import (
    read, pin, check, need, source, tight, audit_kit)
from verification.m4_prepared_intent_116.profile_boundary import line_proof
from verification.m4_prepared_intent_116.scope_audit import audit as check_scope, CASES


def local_digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")).hexdigest()


def verify(base):
    fresh=base/"release2"
    site=Path(read(fresh/"package/installed/INSTALL.json")["installation"])
    sys.path.insert(0,str(site))
    from human_eye_plugin import prepared_review as engine
    need(Path(engine.__file__).resolve().parents[1]==site,"wrong_installation")

    def compared(work,summary,live):
        intent=read(work/"INTENT.json")
        observation=work/"m4_actual/OBSERVATION.json"
        t=read(observation)
        end=read(work/"REVIEWED.json")
        need(t["work"]["selection"]["choice"]==intent["choice"]==end["choice"] and
             end["intent_sha256"]==pin(work/"INTENT.json")["sha256"] and
             end["observation_sha256"]==pin(observation)["sha256"],"wrong_selection")
        rendered=engine._contextual_summary(intent,t,summary)
        if live:
            need(local_digest(rendered)==end["summary_sha256"],"different_facts")
        added=rendered.pop("focus")
        need(rendered==summary and summary["calls"]==end["calls"] and summary["writes"]==0 and
             summary["health"]=="unknown" and summary["trial_authorized"] is
             summary["geometry_edit_authorized"] is False,"changed_brief")
        need(set(added)<={"choice","selected_by","outcome","comparison"} and
             added["choice"]==end["choice"] and
             added["selected_by"]==("callback" if intent["method"]=="ask" else "registered_comparison"),
             "different_selector")
        if "comparison" in added:
            lookup=intent["comparison"]
            need(added["comparison"]==dict(reason=lookup["reason"],comparable=lookup["eligible"],
                    centres=25,for_location_only=True),"private_comparison")
        if summary["status"]=="measured":
            expected="measured"
        elif intent["choice"]=="skip":
            expected="choice_skipped" if intent["method"]=="ask" else "within_recheck_resolution"
        else:
            need(t["work"]["profile_rejections"]=={"profile_occlusion":1},"different_stop")
            expected="profile_occlusion"
        need(expected==added["outcome"],"wrong_outcome")
        return dict(focus=added, calls=summary["calls"],base_reason=summary.get("reason"),
                    bytes_added=tight(dict(rendered,focus=added))-tight(summary))

    rows={}
    # The seven second-kit controls use the first kit's unchanged captured inputs.
    independent=check_scope(fresh)
    need(independent==read(HERE/"SCOPE.json"),"different_physical_result")
    for name in CASES:
        origin=base/"scope"/name
        now=fresh/"scope"/name
        for rel in ("PAGES.json","workspace/REGION.json"):
            a,b=(read(w/rel) for w in (origin,now))
            if rel.endswith("REGION.json"):
                a,b=a["numbers"],b["numbers"]
            need(a==b,"different_numerical_record")
        rows[name]=compared(now/"workspace",read(now/"PAGES.json")["summary"],True)

    for name in ("blocked","clear","decline"):
        path=fresh/("micro_"+name)/"cold"
        audit=audit_kit(path,"profile")
        w=path/"workspace"
        original=read(w/"BRIEF.json")["summary"]
        row=compared(w,original,True)
        need(read(w/"ASSISTANT.json")==dict(original,focus=row["focus"]) and
             audit["m6_calls"]==row["calls"]["m6"]==(10 if name=="clear" else 0),"live_context")
        rows[name]=row
    cases=read(fresh/"between/CASES.json")
    current,arrays=source(cases["blocked"])
    section=line_proof(arrays,current,(6,6))
    breaks=section["gaps"]
    need(len(breaks)==2 and all(i["also_first_oblique"] for i in section["offline_front_stations"]),
         "unexpected_point_visibility")
    width=(breaks[1]["along_fraction"]-breaks[0]["along_fraction"])*352*4/13
    need(.05<width<.052 and all(b["between_zero_based"]==[1,2] for b in breaks),"wrong_width")
    # Replay only this pure formatting function. No call to a selector or Blender.
    replays={}
    for arm in ("agent","designated"):
        counts=Counter()
        total=0
        for case in sorted(read(base/"study"/(arm.upper()+"_LOCK.json"))["records"]):
            work=base/"study"/arm/case/"cold/workspace"
            record=compared(work,read(work/"BRIEF.json")["summary"],False)
            counts[record["focus"]["outcome"]]+=1
            total+=record["bytes_added"]
        replays[arm]=dict(rows=sum(counts.values()),outcomes=dict(counts),bytes_added=total)
    return dict(r2_live=rows,r2_scope_equal_to_r1=len(CASES),r1_offline_format_only=replays,
                occluder=dict(width_px=width,**section),
                m4_calls=sum(r["calls"]["m4"] for r in rows.values()),
                m6_calls=sum(r["calls"]["m6"] for r in rows.values()),writes=0)


if __name__=="__main__":
    data=verify(Path(sys.argv[1]).resolve(strict=True))
    out=Path(sys.argv[2])
    if out.exists():
        need(read(out)==data,"different_report")
    else:
        with out.open("x",encoding="utf8",newline="\n") as f:
            json.dump(data,f,sort_keys=True,allow_nan=False,indent=2)
            f.write("\n")
    print(data["m4_calls"],data["m6_calls"],data["occluder"]["width_px"],data["r1_offline_format_only"])
