"""Post-unblinding scores. No surface proposals or changes to a consumer answer."""
import itertools
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import load, save, checked, pin, require


METRICS=("primary", "any", "adjacent", "adjacent_distinct")
ARMS=("A","B","C")


def compare(positive, negative):
    same=set(negative)&set(positive)
    return dict(both=len(same),only_first=len(set(positive)-same),
                only_second=len(set(negative)-same),neither=64-len(set(positive)|set(negative)))


def label(arrays, neutral):
    for key in ("triangles","polygons","triangle_loops","material_slots"):
        require(np.array_equal(arrays[key],neutral[key]),"different original surface")
    require(np.array_equal(arrays["world"][:,:2],neutral["world"][:,:2]),"non-axial change")
    return 1000.*(neutral["world"][:,2]-arrays["world"][:,2])


def qualify(signed, peak, change, faces):
    ok=[bool(change and d*change>0. and abs(d)>=peak/2. and abs(d)>.008) for d in signed]
    adj=[j for j in range(4) if ok[j] and ok[j+1]]
    unique=[j for j in adj if faces[j]!=faces[j+1]]
    return dict(qualifying=ok,primary=ok[2],any=any(ok),adjacent=bool(adj),
                adjacent_distinct=bool(unique),neighbors_only=not ok[2] and any(ok),
                pairs=len(adj), distinct_pairs=len(unique))


def one(current, delta, condition, answer, technical):
    peak=float(np.max(np.abs(delta)))
    require(condition["generated"] and (not peak)==(not condition["depth_sign"]) and
            (delta*condition["depth_sign"]>=0).all(),"unrealized change")
    result=dict(peak_mm=peak,status=technical["status"],observed=technical["observed"],
                confirmed=technical["confirmed"],m6_calls=technical["m6_calls"],
                m4_calls=technical["m4_calls"],verified_stations=technical["verified_stations"],
                primary_verified=technical["primary_verified"],reason=technical.get("reason"))
    if not technical["confirmed"]:
        return dict(result, **{k:False for k in (*METRICS,"neighbors_only")},pairs=0,distinct_pairs=0)
    require(technical["profile"]==answer["sha256"],"not the verified profile")
    stations=load(answer)["profile"]["stations"]
    faces=[s["point"]["triangle"] for s in stations]
    values=[]
    for s in stations:
        p=s["point"]
        tri=current["triangles"][p["triangle"]]
        weights=p["barycentric"]
        require(p["ordered_vertices"]==tri.tolist() and
                np.linalg.norm(weights @ current["world"][tri]-p["world_m"])<1e-9, "wrong material")
        values.append(float(weights @ delta[tri]))
    return dict(result, values_mm=values, faces=faces,
                **qualify(values,peak,condition["depth_sign"],faces))


def group(rows):
    keys = (*METRICS,"neighbors_only","observed","confirmed","primary_verified","m4_calls",
            "m6_calls","verified_stations","pairs","distinct_pairs")
    return dict(n=len(rows), **{k:sum(row[k] for row in rows) for k in keys})


def stability(collection, n):
    result={k:0 for k in METRICS}
    for key,rows in collection.items():
        require(len(rows)==n,"incomplete density/sign group")
        for k in result:
            result[k]+=int(all(r[k] for r in rows))
    return dict(n=len(collection),**result)


def summarize(results):
    all_rows={arm:[] for arm in ARMS}
    for code, case in results.items():
        for arm in ARMS:
            all_rows[arm].append(dict(case[arm],key=code,**case["attributes"]))
    summary={}
    for arm, rows in all_rows.items():
        changes=[x for x in rows if x["depth_sign"]]
        clean=[x for x in rows if not x["depth_sign"]]
        require(len(changes)==64 and len(clean)==16,"base denominators")
        both,quartets={},{}
        for r in changes:
            k=(r["source"], r["site"])
            both.setdefault(k+(r["depth_sign"],),[]).append(r)
            quartets.setdefault(k,[]).append(r)
        accessible=[x for x in changes if x["status"]!="registration_rejected"]
        summary[arm]=dict(changed=group(changes),registered=group(accessible),clean=group(clean),
            per_source={name:group([r for r in changes if r["source"]==name]) for name in "ABCDEFGH"},
            paired=stability(both,2),quartet=stability(quartets,4),
            by_faces={str(n):group([r for r in changes if r["target_faces"]==n]) for n in (14000,28000)},
            by_sign={str(n):group([r for r in changes if r["depth_sign"]==n]) for n in (-1,1)})
    paired={}
    for a,b in itertools.combinations(ARMS,2):
        paired[a+b]={k:compare([x["key"] for x in all_rows[a] if x[k]],
                               [x["key"] for x in all_rows[b] if x[k]]) for k in METRICS}
    base,extra,center=(summary[k] for k in ARMS)
    wins=sum(extra["per_source"][s]["adjacent"]>base["per_source"][s]["adjacent"] for s in "ABCDEFGH")
    decisions=dict(more_adjacent=extra["changed"]["adjacent"]>max(base["changed"]["adjacent"],center["changed"]["adjacent"]),
                   more_paired=extra["paired"]["adjacent"]>base["paired"]["adjacent"] and
                               extra["paired"]["adjacent"]>=center["paired"]["adjacent"],
                   source_majority=wins>4,unmodified=extra["clean"]["confirmed"]<=base["clean"]["confirmed"])
    return dict(arms=summary,transitions=paired,sources_improved_over_A=wins,
                criteria=decisions,eligible_for_further_validation=all(decisions.values()))


def score(root, reveal_hash):
    reveal=pin(root/"REVEAL.json")
    require(reveal["sha256"]==reveal_hash,"different unblinding")
    info=load(reveal)
    path=pin(root/"TECHNICAL.json")
    require(path["sha256"]==info["technical_sha256"] and
            pin(root/"FOR_M6.json")["sha256"]==info["input_sha256"], "different adjudication")
    audit=load(path)["results"]
    revealing=info["cases"]
    clean={(x["source"],x["target_faces"]):key for key,x in revealing.items() if not x["depth_sign"]}
    source=load(root/"REGISTERED.json")
    profiles=load(root/"FOR_M6.json")["cases"]

    def mesh(k):
        with np.load(checked(load(source[k]["source"])["native"]),allow_pickle=False) as m:
            return dict(m)

    result={}
    for key, meta in revealing.items():
        original=clean[meta["source"],meta["target_faces"]]
        arrays=mesh(key)
        delta=label(arrays,mesh(original))
        item=dict(attributes=meta)
        for arm in ARMS:
            which=key+"-"+arm
            item[arm]=one(arrays,delta,meta,profiles.get(which,{}).get("PROFILE"),audit[which])
        result[key]=item
    summary=summarize(result)
    return save(root/"VALUE.json",dict(summary=summary,results=result,technical=path,
                reveal=reveal,method=pin(Path(__file__))),)


if __name__=="__main__":
    print(score(Path(sys.argv[1])/"formal",sys.argv[2]))
