"""Private post-freeze scoring, separate from the Blender and estimator processes.
Only run with the approved release digest. No production or preparation imports.
"""
from argparse import ArgumentParser
from hashlib import sha256
from time import perf_counter
import sys
from pathlib import Path
import numpy as np

sys.dont_write_bytecode=True
from context108 import ROOT,FIX,BRANCHES,VIEW,SUBJECTS,BASE,PRIOR,LAST,pin,save,read,exact,delta,rgb,public,folder


def sha(a):
    return sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def solve_budget(raw,truth):
    # Counts and palette values are obtained only after all outputs are frozen.
    y,x=np.nonzero(np.any(raw!=truth,axis=-1))
    return y,x


NEW_TRUTH="b1a15dc8060e5cc56863916e95d5649622ff4f1114ce591b71be451bfd589952"


def checked_vault(case):
    registry={"new":PRIOR/"vault/NEW_SCORE.json","fresh":LAST/"vault/NEW_SCORE.json","unseen":ROOT/"vault/NEW_SCORE.json"}.get(case,BASE/"vault/SCORE.json")
    assert pin(registry)["sha256"]==(NEW_TRUTH if case=="unseen" else "0c017a98b480e7a4df4130f8fe8e0ed45b6ef1c20004a7045964dd02427b2a95" if case=="fresh" else "e4ff52a7d829bc4faa79d21725a1dfbd2f777f3cf17e3ef5783c11114df1c5be"
           if case=="new" else "49241503724e911895205fbb7c36fd36fef77f2331667fa1706ff611064e48fc")
    declaration=read(registry)
    if isinstance(declaration,dict) and case in declaration:
        assets=declaration[case]
    elif isinstance(declaration,dict) and len(declaration)==1:
        assets=next(iter(declaration.values()))
    else:
        assets=declaration
    current=rgb(exact(assets["current"]))
    clean=rgb(exact(assets["clean"]))
    assert current.shape==clean.shape and current.shape[2]==3
    y,x=solve_budget(current,clean)
    with np.load(exact(assets["indices"]),allow_pickle=False) as annotation:
        expected=annotation["yx"]
    assert len(expected)==len(y) and set(map(tuple,expected))==set(zip(y,x,strict=True))
    public_file,subject,_=public(case)
    assert subject["colour_source"]["current"]["image"]["sha256"]==assets["current"]["sha256"]
    return current,clean,dict(case=case,vault_receipt=pin(registry),private_sources=assets,registered=pin(public_file),
                              annotation_count=len(y),verified_complete_difference=True)


def atlas(old,truth,new,proposal=None):
    assert truth.shape==old.shape==new.shape and old.dtype==new.dtype==truth.dtype==np.uint8
    h,w,_=old.shape
    source_y,source_x=solve_budget(old,truth)
    edit_y,edit_x=solve_budget(old,new)
    # Two complete-image comparisons, then exactly the union of the two nonzero masks.
    # Every omitted channel is identically zero in both absolute-error sums.
    yx=set(zip(source_y.tolist(),source_x.tolist(),strict=True))|set(zip(edit_y.tolist(),edit_x.tolist(),strict=True))
    candidates=set()
    if proposal is not None:
        candidates={(h-1-int(y),int(x)) for x,y in proposal[:,:2]}
        assert len(candidates)==len(proposal)
        yx|=candidates
    indices=sorted(yx)
    y=np.asarray([r[0] for r in indices],int)
    x=np.asarray([r[1] for r in indices],int)
    a,b,t=[data[y,x].astype(np.int32) for data in (old,new,truth)]
    before,after=abs(a-t),abs(b-t)
    change=b-a
    edits=np.any(a!=b,axis=1)
    had_damage=np.any(before>0,axis=1)
    improved=(after<before)
    worse=(after>before)
    more=np.any(worse,axis=1)
    less=np.any(improved,axis=1)
    restored=edits&had_damage&np.all(after==0,axis=1)
    damaged=int(had_damage.sum())
    assert damaged==len(source_y) and int(edits.sum())==len(edit_y)
    prior=int(before.sum())
    final=int(after.sum())
    gate=prior>0 and 10*(prior-final)>=prior
    clean=bool(not np.any(more))
    eligible=bool(gate and clean)
    records=[]
    problems=[]
    for i,(row,col) in enumerate(indices):
        record=dict(xy_bottom=[col,h-1-row],top_left=[col,row],old=a[i].tolist(),tested=b[i].tolist(),truth=t[i].tolist(),
                    before=before[i].tolist(),after=after[i].tolist(),effective_delta=change[i].tolist(),
                    selected=(row,col) in candidates if proposal is not None else None)
        needed=t[i]-a[i]
        moved=change[i]
        record.update(opposite_sign=(needed*moved<0).tolist(),overshot=((needed*moved>0)&(abs(moved)>abs(needed))).tolist(),
                      exact_changed=((needed==0)&(moved!=0)).tolist())
        records.append(record)
        if more[i]:
            problems.append(record)
    out=dict(complete_RGB_texels=h*w,current_hash=sha(old),tested_hash=sha(new),truth_hash=sha(truth),
             before_l1=prior,after_l1=final,reduction_dn=prior-final,reduction_fraction=(prior-final)/prior if prior else None,
             before_per_channel=before.sum(axis=0).tolist(),after_per_channel=after.sum(axis=0).tolist(),
             damaged=damaged,actually_changed=len(edit_y),damaged_left_untouched=int((had_damage&~edits).sum()),
             normal_changed=int(np.count_nonzero(~had_damage&edits)),fully_restored=int(restored.sum()),
             closer_only_partial=int(np.count_nonzero(less&~more&~restored)),closer_only=int(np.count_nonzero(less&~more)),
             mixed=int(np.count_nonzero(less&more)),worse_only=int(np.count_nonzero(~less&more)),
             changed_equal_error=int(np.count_nonzero(edits&~less&~more)),remaining_nonzero=int(np.count_nonzero(after.any(axis=1))),
             better_channels=int(improved.sum()),worse_channels=int(worse.sum()),
             worsened_previously_exact_channels=int(np.count_nonzero(worse&(before==0))),
             max_error_increase_dn=int((after-before).max(initial=0)),ten_percent=gate,no_worse_channel=clean,
             numeric_gate_only=eligible,first_counterexample=(problems[0] if problems else None),all_values=records)
    requested=t-a
    opposed=requested*change<0
    unchanged_correct=(requested==0)&(change!=0)
    over=(requested*change>0)&(np.abs(change)>np.abs(requested))
    out.update(opposed_channels=int(opposed.sum()),opposed_texels=int(opposed.any(axis=1).sum()),
               opposed_per_rgb=opposed.sum(axis=0).tolist(),exact_moved_channels=int(unchanged_correct.sum()),
               crossed_target_channels=int(over.sum()),originally_correct_moved=int(unchanged_correct.any(axis=1).sum()),
               changed_per_rgb=(change!=0).sum(axis=0).tolist(),meeting_target_channels=int(((after==0)&(before>0)).sum()),
               total_applied_l1=int(abs(change).sum()),peak_applied=int(abs(change).max(initial=0)))
    if proposal is not None:
        # Three hindsight ceilings. These do not grant rights or predict rendered images.
        mask=np.asarray([z in candidates for z in indices],bool)
        amount=(before-after).sum(axis=1)
        ceilings={
            "oracle_target_unbounded_on_proposed_texels":int(before[mask].sum()),
            "keep_or_skip_whole_proposals_no_channel_loss":int(amount[edits&~more].sum()),
            "allow_independent_attenuation_toward_truth_within_proposed_channel_magnitude":
                 int(np.sum(np.minimum(before,abs(change))*((t-a)*change>0)))}
        out["hindsight_l1_bounds"]={name:dict(max_reduction_dn=value,max_fraction=(value/prior if prior else None))
                                   for name,value in ceilings.items()}
    return out


def photo(before,after,reference,box=None):
    assert before.shape==after.shape==reference.shape
    h,w,_=before.shape
    y,x=np.nonzero(np.any(before!=reference,axis=2)|np.any(before!=after,axis=2))
    a,b,t=(z[y,x].astype(np.int16) for z in (before,after,reference))
    e0,e1=abs(a-t),abs(b-t)
    different=np.any(a!=b,axis=1)
    bad=(e1>e0)
    good=(e0>e1)
    def summarize(area,pixels):
        changed=different&area
        worse=bad.any(axis=1)&area
        closer=good.any(axis=1)&area
        failure=None
        if worse.any():
            k=int(np.flatnonzero(worse)[0])
            failure=dict(pixel_top=[int(x[k]),int(y[k])],before=a[k].tolist(),after=b[k].tolist(),reference=t[k].tolist(),
                         error_delta=(e1[k]-e0[k]).tolist())
        worse_rows=[dict(pixel_top=[int(x[i]),int(y[i])],before=a[i].tolist(),after=b[i].tolist(),
                       reference=t[i].tolist(),error_delta=(e1[i]-e0[i]).tolist()) for i in np.flatnonzero(worse)]
        return dict(pixels=int(pixels),changed=int(changed.sum()),closer_only=int((closer&~worse).sum()),
                    mixed=int((closer&worse).sum()),farther_only=int((worse&~closer).sum()),worse_channels=int(bad[area].sum()),
                    before_l1=int(e0[area].sum()),after_l1=int(e1[area].sum()),
                    prior_exact_now_off=int((worse&~e0.any(axis=1)).sum()),remaining=int((area&e1.any(axis=1)).sum()),
                    max_error_growth_dn=int((e1-e0)[area].max(initial=0)),first_failure=failure,all_failures=worse_rows,
                    regression_counts_rgb=bad[area].sum(axis=0).tolist())
    out={"whole":summarize(np.ones(len(x),bool),h*w)}
    if box is not None:
        inside=(x>=box["x1"])&(x<box["x2"])&(y>=box["y1"])&(y<box["y2"])
        total=(box["x2"]-box["x1"])*(box["y2"]-box["y1"])
        out.update(inside=summarize(inside,total),outside=summarize(~inside,h*w-total))
    return out
