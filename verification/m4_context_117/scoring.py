"""Blind evaluation is independent of selection. No transport, Blender or model access."""
from collections import Counter
import importlib.util
import json
from os import environ
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paired import PREV, check, load, need, opened, pin
from measure import add_text, expanded, save
# The shared 113 optical audit also uses the module name 'audit'.
spec=importlib.util.spec_from_file_location("prepared_audit",PREV/"audit.py")
prior=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
read=prior.read
METRICS=("primary","any","adjacent","adjacent_distinct")
ARMS=("full","region")


def codecs(root):
    sys.path.insert(0,str(root/"tools/python"))
    environ["TIKTOKEN_CACHE_DIR"]=str(root/"tools/encodings")
    import tiktoken
    return [tiktoken.get_encoding(k) for k in ("o200k_base","cl100k_base")]


def validate(location, geometry, view, enc):
    row,_=prior.outcome(location,"agent",*geometry)
    adapter=location/"interaction"
    prompt=read(adapter/"QUESTION.json")
    wire=read(adapter/"WIRE.json")
    out=read(adapter/"TEXT.json")
    original=location/"cold/workspace"
    nums=read(original/"REGION.json")["numbers"]
    brief=read(original/"BRIEF.json")["summary"]
    receipt=read(original/"INTENT.json")
    main=json.loads(out["main"]["text"])
    line=json.loads(out["line"]["text"])
    need(wire["preview"]==view and wire["format"]==out["format"]==row["format"]
         and wire["pixels"]==(640 if view=="full" else 352)**2
         and len(check(wire["image"]))>0 and row["writes"]==0, "view_or_source")
    need(main["primary"]==brief["primary"] and main["focus"]["choice"]==row["choice"]
         and main["focus"]==line["focus"] and expanded(line.get("current"))==nums["current"]
         and all(main[k]==line[k]==nums[k] for k in ("status","reason","health","read_only",
             "writes","reference","estimate","geometry_edit_authorized","trial_authorized")),
         "changed_data")
    need(receipt["choice"]==row["choice"] and not (adapter/"PREVIEW.png").exists(),"receipt")
    stats=Counter({k:wire[k] for k in ("png_bytes","pixels","model_bytes")})
    for key,val in (("prompt",prompt["text"]), ("schema",prompt["schema"]), ("main",out["main"]["text"]),
                    ("line",out["line"]["text"]), ("numbers",nums), ("answer",read(adapter/"ANSWER.json"))):
        if val is not None:
            add_text(stats,key,val,enc)
    result={k:row[k] for k in ("status","choice","format","calls","host_calls","writes")}
    result.update({k:row.get(k,False) for k in METRICS})
    result.update(signed_delta_mm=row.get("signed_delta_mm"), meets=row.get("meets"),
                  main_wire_bytes=out["main"]["wire_bytes"], host_s=row["host_s"], cost=dict(stats))
    return result


def summarize(rows):
    counts = Counter()
    for row in rows:
        status = row["status"]
        counts.update({"inputs":1, "registered":int(status=="measured"),
            "skipped":int(row.get("choice")=="skip"),"incomplete":int(status=="incomplete"),
            "m4":row["calls"][0],"m6":row["calls"][1]})
        counts.update({k:int(row.get(k,False)) for k in METRICS})
    return dict(counts)


def aggregate(entries):
    report={}
    for mode in ARMS:
        arm=[v[mode] for v in entries]
        cost=Counter()
        for v in arm:
            cost.update(v.get("cost",{}))
        report[mode]=dict(overall=summarize(arm),cost=dict(cost),
            **{group:summarize(v[mode] for v in entries if test(v))
               for group,test in (("unchanged",lambda v:not v["sign"]),
                                  ("changed",lambda v:bool(v["sign"])),
                                  ("scan_changed",lambda v:v["sign"] and v["family"]=="scan"),
                                  ("analytic_changed",lambda v:v["sign"] and v["family"]=="analytic"),
                                  ("first_changed",lambda v:v["sign"] and v["first"]==mode),
                                  ("first_unchanged",lambda v:not v["sign"] and v["first"]==mode))})
    report["paired"]={k:dict(Counter(str(int(bool(v["full"].get(k))))+str(int(bool(v["region"].get(k))))
                            for v in entries if v["sign"])) for k in METRICS}
    report["same_label"]=sum(v["full"].get("choice")==v["region"].get("choice") for v in entries)
    return report


def score(root, digest):
    state=load(root/"LOCKED.json",digest)
    lock=load(root/"SCHEDULE.json",state["schedule"])
    jobs=[job for group in lock["batches"] for job in group]
    need(len(jobs)==len(state["methods"])==80,"missing_windows")
    for job, sig in zip(jobs,state["methods"],strict=True):
        expected=root/"windows"/(job["q"]+".done")
        need(sig==pin(expected),"wrong_receipt")
        done=opened(sig)
        check(done["log"])
        for entry in done["files"]:
            check(entry)
        job["exit"]=done["code"]
    # Open the key only after all requests, labels and replies have been locked.
    base=root/"study"
    vault=read(base/"inputs/CASES.json")
    mapping=read(base/"OWNER_MAP.json")
    truth=read(base/"inputs/EVALUATOR_ONLY.json")
    enc=codecs(root)
    rows=[]
    for label in sorted(mapping):
        geom=prior.material(vault,mapping,label)
        mesh=geom[0][1]
        data=truth[label]
        ref=truth[mapping[label]]
        need(ref["carrier"]==data["carrier"] and ref["sign"]==0 and
             (geom[3]==0)==(data["sign"]==0) and not (geom[2]*data["sign"]<0).any(),"wrong_target")
        pair=[v for v in jobs if v["key"]==label]
        need(len(pair)==2 and {v["preview"] for v in pair}==set(ARMS),"pair")
        item=dict(id=label, family="scan" if len(data["carrier"])==1 else "analytic",
                  sign=data["sign"],peak_mm=geom[3],first=pair[0]["preview"],
                  vertices=len(mesh["world"]), triangles=len(mesh["triangles"]))
        for job in pair:
            mode=job["preview"]
            loc=root/"windows"/job["q"]
            if job["exit"]!=0:
                item[mode]=dict(status="incomplete",exit=job["exit"],calls=[0,0])
                need(not (loc/"cold/workspace").exists(),"audit_incomplete_calls_separately")
            else:
                item[mode]=validate(loc,geom,mode,enc)
        rows.append(item)
    totals=aggregate(rows)
    save(dict(schedule_sha256=state["schedule"],lock_sha256=digest, cases=rows,results=totals),
         root/"SCORE.json")
    return totals


if __name__=="__main__":
    root=Path(sys.argv[1]).resolve()
    if sys.argv[2]=="development":
        dev=root/"dev"
        enc=codecs(root)
        for file in sorted(dev.glob("*/cold/RESULT.json")):
            slot=file.parents[1]
            view,key,_=slot.name.split("-")
            geom=prior.material(read(dev/"inputs/CASES.json"),read(dev/"OWNER_MAP.json"),key)
            print(slot.name, validate(slot,geom,view,enc)["status"])
    else:
        print(json.dumps(score(root, sys.argv[2])))
