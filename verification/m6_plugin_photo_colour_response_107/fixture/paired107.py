"""Regrade frozen 106 A and full-step records and match the same original poses in 107."""
import sys
from pathlib import Path
from time import perf_counter
import numpy as np
from context107 import ROOT, PRIOR, FIX, read, save, pin, exact, public, delta, VIEW
from score107 import checked_vault,atlas
from gradient107 import grid
from oracle107 import decode
from channel107 import validate,decision
from seal107 import verified


def checked_archive():
    file=PRIOR/"RAW_INVENTORY.json"
    assert pin(file)["sha256"]=="7f61b05c85db44de89d923e2100fd1e59d07e31fd7424261b4910a338c30a356"
    lookup={Path(row["path"]):row for row in read(file)["files"]}
    def verify(source):
        path=Path(source).resolve(strict=True)
        assert exact(lookup[path])==path
        return read(path)
    return verify


def audit(case,directory,arm,first,old,new_packet):
    path=directory/"DIAGNOSTIC.json"
    checker=checked_archive() if old else read
    d=checker(path)
    proof=checker(exact(d["measured"]))
    receipt=checker(exact(d["ordinary"]["original"]))["value"]
    descriptor=checker(exact(d["backing"]))
    spec=public(case)[1]
    assert spec["blend"]==proof["source"]
    assert d["actual_case"]==case
    context=checker(exact(d["job"]))
    assert context["entry"]["native"]==spec["native"]
    target=receipt["footprint"]["proposed"]
    before,truth,_=checked_vault(case)
    rows=decode(target,len(before),descriptor["delta_field"])
    if old:
        for role in VIEW:
            for evidence in d["registered"][role].values():
                exact(evidence)
    trial,clipped=delta(before,rows)
    if proof["role"]=="actual_native_cold_open":
        exact(proof["delivery"])
        with np.load(directory/"OUTPUT/ACTUAL.npz",allow_pickle=False) as packed:
            actual=packed["actual"]
        assert np.array_equal(trial,delta(before,actual)[0])
    assert clipped==d['clamp_channels']
    actual=atlas(before,truth,trial,rows)
    for name in ("before_l1","after_l1","normal_changed","worse_channels","fully_restored","tested_hash"):
        assert actual[name]==d["atlas"][name]
    grad=grid(before,truth,trial)
    assert grad["all"]==d["neighbour_totals"]
    channel=validate(d["registered"],spec,proof,receipt,descriptor["reconstruct_full_step"])
    match=None
    if first and new_packet:
        active=new_packet["footprint"].get("proposed",[])
        if active:
            comparison=decode(active,len(before),"full_delta_rgb" if "full_delta_rgb" in active[0] else "delta_rgb")
            assert {tuple(r) for r in rows}=={tuple(r) for r in comparison}
            assert {tuple(c["texel_top_left"]):sorted(c["native_faces"]) for c in target}=={
                tuple(c["texel_top_left"]):sorted(c["native_faces"]) for c in active}
        stage=new_packet["surround_reference"]
        pre=(stage.get('uniform_half') or {}).get('initial_views')
        if pre:
            crossed=validate(d["registered"],spec,proof,new_packet,True)
            assert crossed['union']==channel['union']
            match={"both_actual_rgb_full_frames_equal":True,"new_first":crossed,"rule":decision(crossed,new_packet)}
        elif active:
            crossed=validate(d["registered"],spec,proof,new_packet,False)
            match={"both_actual_rgb_full_frames_equal":True,"new_first":crossed,"rule":decision(crossed,new_packet)}
    return dict(case=case,stage="full" if first else "final",arm=arm,source=pin(path),verified_support=proof["native_support"],
        observed=pin(exact(d["measured"])),measured_original=proof["role"],color={k:v for k,v in actual.items() if k!="all_values"},
        gradient=grad,photo=channel,qualified_numerically=d["numerical_and_projection_conditions"],
        replay_of_original=old,first_to_current=match,original_delivery=proof["delivery"])


def go(case,approved,name,forecast=None,prior_only=False,first_folder=None,final_folder=None,release="SCORING_LOCK.json"):
    start=perf_counter()
    receipt=verified(approved,release)
    path=(ROOT/forecast).resolve(strict=True) if forecast else None
    packet=read(path)["value"] if path is not None else None
    rows=[]
    if case!="fresh":
        rows.append(audit(case,PRIOR/"fixture"/("F_"+case+"_001"),"106",True,True,packet))
        rows.append(audit(case,PRIOR/"fixture"/("D_"+case+"_001"),"106",False,True,None))
    if not prior_only:
        if first_folder:
            rows.append(audit(case,FIX/first_folder,"107",True,False,packet))
        if final_folder:
            rows.append(audit(case,FIX/final_folder,"107",False,False,None))
    save(FIX/name,dict(scorer=receipt,evidence=rows,seconds=perf_counter()-start,actual_request=pin(path) if path else None))
    print(case,[(z["arm"],z["stage"],z["color"]["after_l1"],z["gradient"]["all"]["after"],z['photo']['union']) for z in rows])


if __name__=="__main__":
    from argparse import ArgumentParser
    cli=ArgumentParser()
    cli.add_argument('case',choices=("artec","lee","holdout","new","fresh"))
    cli.add_argument('approved')
    cli.add_argument('name')
    cli.add_argument('--prior-only',action="store_true")
    for k in ("first-folder","final-folder","forecast","release"):
        cli.add_argument("--"+k,default="SCORING_LOCK.json" if k=="release" else None)
    go(**vars(cli.parse_args()))
