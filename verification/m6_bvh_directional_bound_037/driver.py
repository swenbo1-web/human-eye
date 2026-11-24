"""Record one cold paired offline pass on each previously frozen source."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
from types import ModuleType, SimpleNamespace

from shadow import Shadow, overlay, perf_counter_ns


HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND")
BASE = "6c93f2375d1073b33e721a168f1fcf610ac6dbdc"
RELATIVE = "human_eye_plugin/surface_proximity.py"
BASELINE_AUDIT = Path("D:/HumanEye/runs/M6-036-POST032-PROFILE/slots/d48_A_01/D48/client/AUDIT.jsonl")
D48_SHA = "8729d98bcbcc774b36b69e7df73ac48c5ec09553df27e55bb24b6fbce28bc431"
IDENTITY = RAW/"identity/INSTALL.json"


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    p = Path(path).resolve(strict=True)
    with p.open("rb") as reader:
        return {"path":str(p), "bytes":p.stat().st_size, "sha256":hashlib.file_digest(reader,"sha256").hexdigest()}


def save(path, data):
    path = Path(path).resolve()
    assert path.is_relative_to(RAW.resolve())
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(data,stream,indent=2,ensure_ascii=False,allow_nan=False)
        stream.write("\n")
    return pin(path)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name,path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def baseline():
    path=HERE.parent/"m6_post032_profile_036/runtime_prepare.py"
    prior=load_module("_037_readonly_install_verifier",path)
    assert Path(sys.executable).resolve()==prior.PYTHON.resolve()
    if IDENTITY.exists():
        record=read(IDENTITY)
        assert all(pin(ref["path"])==ref for ref in record["installation"]["refs"].values())
        for ref in record["installation"]["installed_sources"]:
            assert pin(ref["path"])=={k:ref[k] for k in ("path","bytes","sha256")}
    else:
        mark=perf_counter_ns()
        installation=prior.verify_installation()
        assert installation["source_count"]==143 and installation["baseline_commit"]==BASE
        args=[*prior.prefix(),"identity"]
        actual_completed=subprocess.run(args,capture_output=True,check=True,cwd=RAW)
        actual=json.loads(actual_completed.stdout)
        assert actual["runtime_identity"]["source_sha256"]==prior.SOURCE_SHA
        assert actual["runtime_identity"]["distribution_version"]=="9.7.2+b32g"
        assert Path(actual["python"]).resolve()==prior.PYTHON.resolve()
        record={"installation":installation,"actual_launch_identity":actual,"command":args,
                "elapsed_ns":perf_counter_ns()-mark,"verifier":pin(path),"status":"pass"}
        save(IDENTITY, record)
    sys.path.insert(0,str(prior.RELEASE/"site-packages"))
    from human_eye_plugin import surface_proximity as kernel
    assert Path(kernel.__file__).resolve()==(prior.RELEASE/"site-packages"/RELATIVE).resolve()
    source=subprocess.check_output(["git","show",f"{BASE}:{RELATIVE}"],cwd=HERE)
    assert source==Path(kernel.__file__).read_bytes()
    return kernel, source.decode("utf8")


def shadow_module(source):
    monitor=ModuleType("human_eye_plugin._m6_037_shadow_only")
    monitor.__dict__.update(__package__="human_eye_plugin",Shadow=Shadow,perf_counter_ns=perf_counter_ns,
                            _shadow_037_collect=[])
    text=overlay(source)
    labeled=RAW/"identity/SHADOW_SURFACE_PROXIMITY.py"
    if labeled.exists():
        assert labeled.read_bytes()==text.encode()
    else:
        labeled.write_bytes(text.encode())
    exec(compile(text,str(labeled),"exec"),monitor.__dict__)
    return monitor


class Checkpoint:
    """Same real 30-s cooperative clock and checks in both offline arms."""
    def __init__(self):
        self.started=perf_counter_ns()
        self.deadline=self.started+30_000_000_000
        self.checks=0
        self.labels={}
        self.digest=hashlib.sha256()

    def __call__(self, stage):
        if perf_counter_ns()>=self.deadline:
            raise TimeoutError(stage)
        self.checks+=1
        encoded=self.labels.get(stage)
        if encoded is None:
            encoded=self.labels[stage]=stage.encode("ascii")+b"\n"
        self.digest.update(encoded)


def check_rows_frozen(snapshot, kind):
    if "objects" not in snapshot:
        raise ValueError("missing complete native directory")
    source=snapshot.get("source",{})
    rows=snapshot["objects"]
    by_name={row["name"]:row for row in rows}
    assert len(by_name)==len(rows)
    if kind=="D48":
        assert len(rows)==48
        sha=source.get("asset_sha256",source.get("blend_sha256"))
        if sha:
            assert sha==D48_SHA
        focal="Target"
        others=sorted(set(by_name)-{focal},key=object_id)
    else:
        assert len(rows)==24
        focal="Obj_014"
        others=["Obj_003"]
    pairs=[]
    for name in [focal,*others]:
        row=by_name[name]
        if "evaluated" in row:
            evaluated=row["evaluated"]
            vertices=evaluated["vertices_world_m"]
            faces=evaluated["triangles"]
            assert row.get("object_id",object_id(name))==object_id(name)
        else:
            assert kind=="D48" and "unit_scale_m" in snapshot
            vertices=row["vertices_world"]
            faces=row["triangles"]
        assert all(len(element)==3 for element in vertices) and all(len(face)==3 for face in faces)
        pairs.append(SimpleNamespace(name=name,vertices=vertices,faces=faces))
    return pairs[0],pairs[1:]


def object_id(name):
    # Same literal host directory key for these non-library, non-instance fixture rows.
    return "blender:"+hashlib.sha256(json.dumps(["",name],
                    separators=(",",":"),ensure_ascii=False).encode("utf8")).hexdigest()


def exact_rank(key):
    x,y,e=key
    return Fraction(x,y)*Fraction(2)**e


def historical_d48_counts():
    events=[json.loads(line) for line in BASELINE_AUDIT.read_bytes().splitlines()]
    cold,=[row for row in events if row.get("event")=="observe" and row.get("task_work",{}).get("kernel_calls")==47]
    return {oid: row["surface_work"] for oid,row in cold["task_work"]["pairs"].items()}


def execute(kernel, focal, others, retain_triangles):
    clock=Checkpoint()
    rows=[]
    for right in others:
        clock("before_surface_nearest_pair")
        start=perf_counter_ns()
        measured=kernel.measure_surface_proximity(focal,right,clock,retain_exact_rank=True,
                                                  retain_witness_triangles=retain_triangles)
        spent=perf_counter_ns()-start
        rows.append({"name":right.name,"solved_ns":spent,"result":measured})
        clock("after_surface_nearest_pair")
    valid=[row for row in rows if row["result"]["measurement_valid"]]
    selected=[] if not valid else min(exact_rank(row["result"]["_exact_distance_sq"]) for row in valid)
    names=[row["name"] for row in valid if exact_rank(row["result"]["_exact_distance_sq"])==selected]
    clock("surface_nearest_complete")
    return {"sequence_ns":perf_counter_ns()-clock.started,"rows":rows,"winners":names,
            "exact_winner_sq_m":str(selected) if names else None,
            "checkpoints":{"count":clock.checks,"order_sha256":clock.digest.hexdigest()}}


def compare(a, p, shadow, kind):
    assert a["checkpoints"]==p["checkpoints"] and a["winners"]==p["winners"]
    assert a["exact_winner_sq_m"]==p["exact_winner_sq_m"]
    assert len(a["rows"])==len(p["rows"])==len(shadow)
    joined=[]
    for ar,pr,sr in zip(a["rows"],p["rows"],shadow):
        assert ar["name"]==pr["name"]
        assert json.dumps(ar["result"],sort_keys=True)==json.dumps(pr["result"],sort_keys=True)
        assert ar["result"]["measurement_valid"] and ar["result"]["work"]["tree_builds"]==2
        joined.append({"name":ar["name"],**sr})
    stages=Counter()
    costs=Counter()
    work=Counter()
    descendants_ns=0
    for row in joined:
        stages.update(row["stats"])
        costs.update(row["probe_cost_ns"])
        for event in row["root_receipts"]:
            descendants_ns+=event["baseline_inclusive_spans_ns"]
            work.update(event["baseline_descendants"])
    delta=p["sequence_ns"]-a["sequence_ns"]
    gate=abs(delta)<=min(30_000_000,a["sequence_ns"]*.05)
    detection_ns=10_000_000 if kind=="D48" else 2_000_000
    proof_cost=costs["candidate_proof_including_checks"]+costs["check"]
    net_liberal_max = descendants_ns-proof_cost
    # The A return is the replay inner denominator, not the ordinary business
    # window. A stricter D48 normal request comparison uses registered 036.
    necessary=4468.2003e6*.2 if kind=="D48" else a["sequence_ns"]*.2
    potentially_promotable=(gate and stages["new_root_exclusions"]>0 and
        net_liberal_max>=necessary and net_liberal_max>=max(detection_ns,abs(delta)))
    return {"status":"shadow_equal_original", "A_ns":a["sequence_ns"],"shadow_ns":p["sequence_ns"],
            "delta_ns":delta,"perturbation_pass":gate,"noise_threshold_ns":max(detection_ns,abs(delta)),
            "probe_counts":dict(stages),"proof_cost_ns":dict(costs),"baseline_descendant_work":dict(work),
            "tagged_baseline_inclusive_spans_ns":descendants_ns,
            "bound_scope":"disjoint original spans including old probe overhead; hypothetical simultaneous saving and future credit are unproven",
            "liberal_observed_net_ns":net_liberal_max,"necessary_minimum_ns":necessary,
            "worth_prototype_on_this_scene":potentially_promotable,
            "winners":a["winners"],"exact_winner_sq_m":a["exact_winner_sq_m"],"pair_rows":joined}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity",action="store_true")
    parser.add_argument("--scene",choices=("D48","Rotated"))
    parser.add_argument("--snapshot",type=Path)
    parser.add_argument("--oracle",type=Path)
    parser.add_argument("--tag",default="initial")
    args=parser.parse_args()
    kernel,src=baseline()
    diagnostic=shadow_module(src)
    if args.identity:
        print(json.dumps({"identity":pin(IDENTITY),"shadow_overlay":pin(RAW/"identity/SHADOW_SURFACE_PROXIMITY.py")}))
        return
    assert args.scene and args.snapshot and args.oracle
    oracle=read(args.oracle)
    assert oracle["status"]=="pass"
    oracle_plan=read(oracle["plan"]["path"])
    assert pin(oracle["plan"]["path"])==oracle["plan"]
    assert oracle_plan["native_snapshot_sha256"]==pin(args.snapshot)["sha256"], "oracle must pin evaluated source"
    focal,others=check_rows_frozen(read(args.snapshot),args.scene)
    assert args.tag in {"initial","recovery_01"}
    root=RAW/"offline"/args.scene/args.tag
    root.mkdir(parents=True,exist_ok=False)
    save(root/"FROZEN.json",{"snapshot":pin(args.snapshot),"oracle":pin(args.oracle),"policy":pin(HERE/"TASK.md"),
                             "driver":pin(Path(__file__)),"shadow":pin(HERE/"shadow.py"),"identity":pin(IDENTITY),
                             "run_order":["A","shadow"],"baseline":"offline original exact kernel, no live performance claim",
                             "frame_and_truth_frozen_before_probe":True,"timing_role":"cold independent pure-kernel replay",
                             "pairs":[[focal.name,other.name] for other in others]})
    a=execute(kernel,focal,others,args.scene!="D48")
    save(root/"A.json",a)
    truth=oracle["winner_fraction_oracle"] if args.scene=="D48" else oracle["oracle"]
    expected_name=oracle["strict_unique_global_winner"] if args.scene=="D48" else "Obj_003"
    assert a["winners"]==[expected_name]
    row,=[row for row in a["rows"] if row["name"]==expected_name]
    assert Fraction(a["exact_winner_sq_m"])==Fraction(truth["distance_squared"])
    assert row["result"]["distance_m"]==truth["correctly_rounded_distance_m"]
    intervals_checked=0
    if args.scene=="D48":
        d48_directory=Path("D:/he_b32g_release_acceptance/matrix/B_D48/INITIAL.json")
        aliases={item["name"]:item["logical_id"] for item in read(d48_directory)["objects"]}
        intervals={item["candidate"]:item for item in oracle["candidate_intervals"]}
        assert len(intervals)==47
        for item in a["rows"]:
            envelope=intervals[aliases[item["name"]]]
            squared=exact_rank(item["result"]["_exact_distance_sq"])
            assert Fraction(envelope["distance_lower_m"])**2<=squared<=Fraction(envelope["distance_upper_m"])**2,item["name"]
            intervals_checked+=1
        # Global-nearest publication normally omits triangle IDs. Independent,
        # untimed A-only witness replay checks the same immutable winner.
        right,=[other for other in others if other.name==expected_name]
        canonical=kernel.measure_surface_proximity(focal,right,Checkpoint(),
            retain_exact_rank=True,retain_witness_triangles=True)
    else:
        canonical=row["result"]
    indices=canonical.get("witness_triangle_indices",canonical.get("exact_witness_triangles",{}).get("indices"))
    assert indices==truth["canonical_native_triangle_rows"], (indices,truth["canonical_native_triangle_rows"])
    save(root/"BASELINE_TRUTH.json",{"status":"pass","winner":expected_name,
        "distance_squared_m":a["exact_winner_sq_m"],"native_rows":indices,"other_certified_candidate_intervals_checked":intervals_checked,
        "baseline_points_m":[canonical["point_a_world"],canonical["point_b_world"]],
        "exact_rank_bits_and_face_rows_match_independent_truth":True,
        "independent_point_note":truth["point_representative_limit"],
        "canonical_witness_QA_outside_timing":args.scene=="D48"})
    if args.scene=="D48":
        prior=historical_d48_counts()
        names={row["name"]:row["result"]["work"] for row in a["rows"]}
        mismatches=[label for label,work in names.items() if prior[object_id(label)]!=work]
        save(root/"032_COMPARISON.json",{"actual_036_audit":pin(BASELINE_AUDIT),"matches":len(names)-len(mismatches),
             "mismatches":mismatches,"cold_product_request":False})
    p=execute(diagnostic,focal,others,args.scene!="D48")
    save(root/"SHADOW_RAW.json",p)
    detail=[entry.receipt() for entry in diagnostic._shadow_037_collect]
    outcome=compare(a,p,detail,args.scene)
    status=save(root/"RESULT.json",outcome)
    print(json.dumps({"receipt":status,"stats":outcome["probe_counts"],"net_ns":outcome["liberal_observed_net_ns"]}))


if __name__=="__main__":
    main()
