"""Cold Blender controls on fixed first L items. Not a product write path."""
from pathlib import Path
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import loaded,pin,read,need,save,verify_sources,ensure_isolated,hashed,HERE
import validation_run as run
import scope_shift
import bench
import intake
import agreement as ag
import question_cuts
from coherence import Atlas


def first(selection):
    eligible,positive={},{}
    for site,p in loaded(selection["choices"])['sites'].items():
        for arm,q in loaded(p)['cases'].items():
            tag=site+'-'+arm
            if loaded(q)["status"]=="robust_constructed":
                eligible[tag]=q
    for tag,answer in selection['answers'].items():
        q=answer["conditions"]["B"]
        if q['status']=='constructed':
            positive[tag]=q['evidence']
    return {k:(dict(tag=min(v),evidence=v[min(v)])if v else None)
            for k,v in (("without_answer",eligible),("with_answer",positive))}


def drive(root,which,h,label):
    dest=root/'validation'
    answers=pin(dest/which/'RESULTS.json')
    need(answers["sha256"]==h)
    selection=loaded(answers)
    decisions=loaded(selection['choices'])
    code=loaded(decisions["lock"])["frozen"]
    verify_sources(code)
    intake.install(read(root/'runtime/DEPLOY.json'))
    out=dest/label
    out.mkdir()
    chosen=first(selection)
    lock=save(out/'LOCK.json',dict(answers=answers,selection=chosen,time_ns=time.time_ns()))
    visits={}
    for group,what in chosen.items():
        if not what:
            continue
        tag=what["tag"]
        place,arm=tag.split('-')
        note=loaded(what['evidence'])
        info=loaded(decisions['sites'][place])["registration"]
        _,_,anchor=run.reopen(info['origin'])
        jobs=tuple(run.get_job(info["inputs"][k],anchor) for k in ('base',arm))
        j=jobs[0]
        if group=="with_answer":
            key,model=note['key'],question_cuts.Together(jobs,tuple(note['edge']))
            data=note
            need(data["wider_energy"]["proof"]["verified"] and data["outside"])
        else:
            data=note["local"]
            key,model=data['saved_numeric'],Atlas(jobs,run.R)
            need(data["energy"]["proof"]["verified"])
        state=data["generation"]["state"]
        d=scope_shift.read_keys(dict(keys=key,D=state),j)
        need(ag.state(jobs,d)==state and state["verified"]and state['minimum_gain_mm']>.021)
        need(all(v["ok"]for v in data["visibility"]) and not model.violations(d))
        src=dest/'trial01'/place/'sources'
        plan=dict(experiment='axial_self_generated',site=place,formula=pin(root/'FORMULA.json'),
                  source=what["evidence"],current=pin(src/'current/SOURCE.json'),
                  target=pin(src/'base/SOURCE.json'),second=arm,keys=key,pair_label=tag,
                  active=np.flatnonzero(j.moving).tolist(),free=j.free.tolist(),
                  worker=pin(HERE/'native_probe.py'),render=True,methods=['D'],keep='D',
                  signatures={"D":state["key_sha"]})
        for k0,j0 in [('current',plan["current"]),('base',plan["target"])]:
            meta=loaded(loaded(info["inputs"]["base"]["pair"])["registration"])
            registered=loaded(meta['input'])['sources']['current' if k0=='current' else 'historical']
            for attr in ("native","source"):
                need(registered[attr]==loaded(j0)[attr])
        host=bench.one(root,out/group,place,lock,plan)
        result=bench.assess(host)
        u=j.xyz.astype('<f4')
        u[:,2]=u[:,2]+(d-u[:,2])
        need(hashed(u.tobytes())==result['arms']['D']['world_sha256'])
        other=read(src/arm/'SOURCE.json')
        cold=loaded(loaded(host)['runs']['cold']['actual'])
        compare={k:bench.evaluate_view(loaded(plan['current'])['views'][k]['file'],i,
                                      other['views'][k]['file'])for k,i in cold["cold_images"].items()}
        visits[group]=dict(bench=host,tag=tag,checked=result,second_views=compare)
    verify_sources(code)
    return save(out/'SUMMARY.json',dict(lock=lock,examples=visits))


if __name__=='__main__':
    ensure_isolated()
    print(drive(Path(sys.argv[1]).resolve(strict=True),*sys.argv[2:]))
