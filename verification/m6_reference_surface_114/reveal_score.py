"""After the anonymous seal, independently recover change at approved current stations.

Use only the explicit released files, never any path found in an inner receipt.
Neither the baseline nor the meaning of the source ids is passed to a selector.
"""
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path
import gzip
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from receive_current import decode, direct, encode, h, require, save
from score_points import evaluate

INDEX = "191f1059bfbd89633e03cb8b440d9b0ebef62025d7136745948ed17039e138b2"
OUTPUT = "4f592da834be21ecb1b19c8e44e23342a6c466232d4ff7fa7cf7695409f16a42"
SEALED = "848babf2739f9deb9fa80838b5c73eba32ed57d5d671106cc9d9609387eaf69c"
REVEAL = "60226ece71af09b161cd84a22a96737bbeb3503067685372fa652048b5391a82"
KINDS = ("primary","any","adjacent","distinct")


def locked(file, sha):
    raw=file.read_bytes()
    require(h(raw)==sha,"changed_input")
    return decode(raw)


def readback(index, revealed, root):
    original=locked(index,INDEX)
    seal=locked(root/"SEALED.json",SEALED)
    result=locked(root/"RECEIPT.json",OUTPUT)
    truth=locked(revealed,REVEAL)
    require(truth["input_sha256"]==result["index"]==INDEX and truth["receiver_seal"]==SEALED
            and truth["receiver_receipt"]==seal["results_sha256"]==OUTPUT
            and h((Path(__file__).resolve().parent/"score_points.py").read_bytes())==
            "8b1a7607ea5a6f7fcf2c260f201da60a48be7fb2432698c16763d00421759f2d","different_study")
    return original, result["cases"], truth["cases"]


def per_case(index, released, root):
    batches,record,labels = readback(index,released,root)
    meshes,baseline = {},{}
    for name,item in labels.items():
        key=item["source"],item["target_faces"]
        if item["depth_sign"]==0:
            require(key not in baseline, "duplicate_control")
            baseline[key]=name
        ids=[name+"-"+g for g in "ABC"]
        if all(k in batches["not_issued"] for k in ids):
            continue
        pins=[batches["cases"][k]["NATIVE"] for k in ids]
        require(all(v==pins[0] for v in pins),"not_same_mesh_across_arms")
        with np.load(BytesIO(direct(index.parent.resolve(),pins[0])),allow_pickle=False) as src:
            meshes[name]={k:src[k] for k in src.files}
    require(len(meshes)==70 and len(labels)==80 and len(baseline)==16,"denominator")
    out = {}
    for name,item in labels.items():
        sign=item["depth_sign"]
        ref=baseline[item["source"], item["target_faces"]]
        require((ref in meshes)==(name in meshes),"different_registration")
        if name in meshes:
            current,prior=meshes[name],meshes[ref]
            xyz,old=current["world"],prior["world"]
            require(all(np.array_equal(v,prior[k]) for k,v in current.items() if k!="world")
                    and np.array_equal(xyz[:,:2],old[:,:2]),"not_same_triangle_material")
            delta=1000*(old[:,2]-xyz[:,2])
        for group in "ABC":
            tag=name+"-"+group
            row=out[tag]=dict(id=name,group=group,source=item["source"],site=item["site"],
                              density=item["target_faces"],direction=sign)
            if tag not in record:
                require(tag in batches["not_issued"],"lost_arm")
                row["status"]="not_issued"
                continue
            result=record[tag]
            p=result["detail"]
            require(Path(p["name"]).name==p["name"],"bad_name")
            raw=(root/p["name"]).read_bytes()
            require(len(raw)==p["bytes"] and h(raw)==p["sha256"],"detail_mismatch")
            context=decode(gzip.decompress(raw))
            points=result.get("points",[])
            for pt in points:
                require(current["triangles"][pt["triangle"]].tolist()==pt["ordered_vertices"],
                        "changed_station_face")
            status=batches["status"][tag]
            row.update(status="confirmed" if points else
                       "no_primary" if status["m4"]=="unknown" else "m6_unconfirmed",
                       calls=status["calls"], cost_ns=result["elapsed_ns"])
            score=evaluate(context,points,delta,direction=sign)
            steps=[]
            for ii,(p,q,v) in enumerate(zip(points,context["stations"],score["actual_mm"],strict=True)):
                w=np.array(p["barycentric"])
                tri=current["triangles"][p["triangle"]]
                d=(w@old[tri,2]-w@xyz[tri,2])*1000
                hit=bool(sign and sign*d>=score["peak_mm"]/2 and abs(d)>.008)
                require(abs(d-v)<1e-9 and hit==(ii in score["raw"]["indices"]), "different_truth")
                state=q.get("reason",q["status"])
                fitted="fits" in q
                steps.append(dict(state=state,hit=hit,fitted=fitted,
                      same_sign_stable=bool(fitted and sign and min(sign*x["centre_delta_mm"]
                                                                  for x in q["fits"])>0),
                      fit_range_mm=q.get("centre_range_mm"), centre_mm=q.get("centre_minus_fit_mm"),
                      threshold_mm=q.get("threshold_mm"), fraction_of_peak=float(abs(v)/score["peak_mm"])
                      if sign else None))
            row.update(**score,steps=steps)
    return out


def describe(rows):
    """Keep attempted, delivered and measured denominators separate."""
    measured=[q for q in rows if q["status"]=="confirmed"]
    status=Counter(q["status"] for q in rows)
    summary=dict(cases=len(rows),delivered=len(rows)-status["not_issued"], measured=len(measured),
                 statuses=dict(status), calls=[sum(q.get("calls",[0,0])[i] for q in rows) for i in [0,1]])
    for label in ("raw","review","confirmed"):
        summary[label]={k:sum(bool(q[label][k]) for q in measured) for k in KINDS}
    trials=[s for r in measured for s in r["steps"]]
    hits=[v for v in trials if v["hit"]]
    summary.update(stations=len(trials),station_hits=len(hits),hit_conditions=dict(Counter(v["state"] for v in hits)),
                   fit_at_hit=sum(v["fitted"] for v in hits),
                   stable_sign_at_hit=sum(v["same_sign_stable"] for v in hits),
                   median_fit_magnitude_at_hit=median([abs(v["centre_mm"]) for v in hits if v["fitted"]]),
                   median_threshold_at_hit=median([v["threshold_mm"] for v in hits if v["fitted"]]))
    return summary


def median(values):
    return float(np.median(values)) if values else None


def pairs(rows):
    by=defaultdict(dict)
    for r in rows:
        by[r["source"],r["site"],r["direction"]][r["density"]]=r
    require(all(set(pair)=={14000,28000} for pair in by.values()),"density_pairs")
    def met(q,k):
        return bool(q.get("raw",{}).get(k))
    return dict(planned=len(by),
                delivered_both=sum(all(q["status"]!="not_issued" for q in p.values()) for p in by.values()),
                measured_both=sum(all(q["status"]=="confirmed" for q in p.values()) for p in by.values()),
                both={k:sum(all(met(q,k) for q in p.values()) for p in by.values()) for k in KINDS},
                either={k:sum(any(met(q,k) for q in p.values()) for p in by.values()) for k in KINDS})


def summary(out):
    final={}
    for group in "ABC":
        q=[r for r in out.values() if r["group"]==group]
        changes=[r for r in q if r["direction"]]
        control=[r for r in q if not r["direction"]]
        require(len(changes)==64 and len(control)==16,"planned")
        rec=final[group]=dict(changed=describe(changes),controls=describe(control),pairs=pairs(changes))
        for field in ("source","site","density","direction"):
            rec[field]={str(x):describe([r for r in changes if r[field]==x])
                        for x in sorted(set(r[field] for r in changes))}
    return final


def main(src, revealed, root, out):
    raw=per_case(src,revealed,root)
    scores=summary(raw)
    out.mkdir(exist_ok=False)
    cases=save(out/"POINTS.json",encode(raw))
    recap=save(out/"SUMMARY.json",encode(dict(summary=scores,per_case=cases,seal=SEALED,reveal=REVEAL)))
    short={g:[r["changed"]["raw"],r["pairs"]["both"],r["changed"]["station_hits"],
              r["changed"]["fit_at_hit"],r["changed"]["stable_sign_at_hit"]] for g,r in scores.items()}
    print(encode(dict(pin=recap,tallies=short)).decode("ascii"))


if __name__=="__main__":
    main(*[Path(f).resolve() for f in sys.argv[1:]])
