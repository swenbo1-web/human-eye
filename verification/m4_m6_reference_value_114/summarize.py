"""Cross-check the two independently locked reads; only publish aggregate numbers."""
from collections import Counter
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import load, require, pin, save
from score import ARMS


def crosscheck(scored, other):
    require(len(other)==240, "receiver denominator")
    differences=[]
    peaks=[]
    for key,row in other.items():
        code,arm=key.split("-")
        r=scored["results"][code]
        attr=r["attributes"]
        local=r[arm]
        require(row["group"]==arm and row["id"]==code and row["density"]==attr["target_faces"]
                and row["source"]==attr["source"] and row["site"]==attr["site"]
                and row["direction"]==attr["depth_sign"], "different condition")
        if row["status"]=="not_issued":
            require(local["status"]=="registration_rejected" and not local["m6_calls"],"wrong rejection")
            continue
        require(local["confirmed"]==(row["status"]=="confirmed") and
                row["calls"]==[local["m4_calls"],local["m6_calls"]] and
                len(row["actual_mm"])==len(local.get("values_mm",[])), "different delivery")
        peaks.append(abs(row["peak_mm"]-local["peak_mm"]))
        differences.extend(abs(x-y) for x,y in zip(local.get("values_mm",[]),row["actual_mm"]))
        indices=[i for i,good in enumerate(local.get("qualifying",[])) if good]
        adj=[[i,i+1] for i in indices if i+1 in indices]
        unique=[[i,j] for i,j in adj if local["faces"][i]!=local["faces"][j]]
        require(row["raw"]==dict(adjacent=adj,distinct=unique,indices=indices,primary=2 in indices,
                                 any=bool(indices)), "different station credit")
    require(max(differences+peaks)<1e-8,"different signed magnitudes")
    return dict(planned=len(other),peak_comparisons=len(peaks),stations=len(differences),
                largest_station_diff_mm=max(differences),largest_peak_diff_mm=max(peaks))


def summarize(root, other, summary_sha, points_sha):
    value=pin(root/"VALUE.json")
    local=load(value)
    ref=pin(other/"SUMMARY.json")
    receipt=pin(other/"POINTS.json")
    require(ref["sha256"]==summary_sha and receipt["sha256"]==points_sha,"different receiver report")
    summary=load(ref)
    require(summary["per_case"]["sha256"]==points_sha and summary["reveal"]==local["reveal"]["sha256"]
            and summary["seal"]==load(local["reveal"])["receiver_seal"],"different disclosure")
    check=crosscheck(local,load(receipt))
    technical=load(local["technical"])["results"]
    checks={}
    for arm in ARMS:
        rows=[v for name,v in technical.items() if name.endswith("-"+arm)]
        closed=[r for r in rows if r["confirmed"]]
        cases=local["results"]
        base={}
        sequence={}
        for code, v in cases.items():
            key=code+"-"+arm
            item=technical[key]
            if not item["confirmed"]:
                continue
            data=load(root/"runs"/key/"workspace"/"PROFILE.json")
            line=tuple(tuple(x["point"]["pixel"]) for x in data["profile"]["stations"])
            attr=v["attributes"]
            if not attr["depth_sign"]:
                base[attr["source"],attr["target_faces"]]=line
            else:
                sequence[code]=(line,(attr["source"],attr["target_faces"]))
        repeat=[code for code,(line,key) in sequence.items() if line==base.get(key)]
        checks[arm]=dict(
            n=len(rows), delivered=len(closed),
            incomplete=Counter(x["reason"] for x in rows if not x["confirmed"]),
            calls={k:sum(r[k] for r in rows) for k in ("m4_calls","m6_calls","host_calls")},
            verified_current_points=sum(r["verified_stations"] for r in rows),
            p50_complete_s={k:round(median(r[k] for r in closed)/1e9,6)
                            for k in ("m4_elapsed_ns","review_ns","elapsed_ns","driver_ns")},
            full_process_time_s=round(sum(r["driver_ns"] for r in rows)/1e9,3),
            peak_first_layer_mm=max(r.get("independent_peak_mm",0) for r in rows),
            peak_native_mm=max(r.get("host_peak_mm",0) for r in rows),
            peak_m4_m6_mm=max(r.get("primary_mm",0) for r in rows),
            unchanged_line=dict(changed_with_profile=len(sequence),also_clean=sum(key in base for _,key in sequence.values()),
                                same_pixels=len(repeat), hit_two=sum(cases[c][arm]["adjacent"] for c in repeat)),
            m6_locked={k:v for k,v in summary["summary"][arm]["changed"].items()
                       if k in ("fit_at_hit","median_fit_magnitude_at_hit","median_threshold_at_hit",
                                "station_hits","stable_sign_at_hit","review","confirmed")})
    methods=load(root/"FREEZE.json")
    installs={arm:load(load(next(v for n,v in methods["tasks"].items() if n.endswith("-"+arm)))["installation"])
              for arm in ARMS}
    provenance={k:dict(runtime=v["source_sha256"],wheel=v["wheel"]["sha256"],version=v["version"],
                         commit=v["commit"],python_files=v["installed"]) for k,v in installs.items()}
    proof=dict(freeze=pin(root/"FREEZE.json")["sha256"],dispatch=pin(root/"RUN_FINISHED.json")["sha256"],
               current_receipts=pin(root/"FOR_M6.json")["sha256"],truth=load(methods["setup"])["truth"]["sha256"],
               review=local["technical"]["sha256"],reveal=local["reveal"]["sha256"],
               values=value["sha256"],independent_summary=summary_sha,independent_points=points_sha)
    return dict(schema="m4.current_value_114", checks=checks, paired=local["summary"],
                agreement=check, receipts=proof, versions=provenance)


if __name__=="__main__":
    path=Path(sys.argv[1])/"formal"
    result=summarize(path,Path(sys.argv[2]),sys.argv[3],sys.argv[4])
    print(save(path/"PUBLIC.json", result))
    print(result["agreement"])
    for arm,row in result["checks"].items():
        print(arm,row["calls"],row["unchanged_line"],row["p50_complete_s"])
