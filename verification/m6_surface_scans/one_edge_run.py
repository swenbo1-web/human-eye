"""One-edge and matched neighbouring control, post hoc diagnostic."""
from pathlib import Path
from fractions import Fraction as F
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,save,loaded,read,sources_lock,verify_sources,ensure_isolated,HERE
from coherence import Atlas
from lattice import Layout
import one_edge as edge
import agreement_run as dr
import transition_search as search
import normal_run
import energy_support as energy
import paired_inputs as pi
import stroke_run
import cones
import intake


def freeze(root,dest):
    old=pin(root/'coherent01/RESULTS.json')
    need(old["sha256"]=='abc20e2ea01a472783360199c9ce982cdb97882a0e35b5869136e394c7cfe73a')
    rows=loaded(old)
    code=loaded(rows["lock"])["scripts"]
    verify_sources(code)
    code.update(sources_lock(HERE/f for f in ("ONE_EDGE.md","one_edge.py","one_edge_run.py")))
    chosen={}
    for label,table in rows['cases'].items():
        source=table['1/16']
        record=loaded(source)
        if record['status']!='excluded':
            continue
        jobs,_,_=dr.pair(root,*label.split('-'))
        m=Atlas(jobs,edge.R)
        layout=Layout(m)
        need(record["native_layout"]==layout.receipt)
        need(m.bounds(record["dual"]["price"],layout)==record["dual"]["upper"])
        chosen[label]=dict(input=source,choice=edge.pick(m,layout))
    need(len(chosen)==4)
    return save(dest/'CHOICES.json',dict(origin=old,cases=chosen,scripts=code,time_ns=time.time_ns(),
                controls=["selected","control"],widths=["0","1/32"]))


def one(root,dest,item,name,arm,spread,view):
    t=time.perf_counter()
    chosen=item["choice"][arm]
    prior=loaded(item["input"])
    jobs,_,_=dr.pair(root,*name.split('-'))
    m=Atlas(jobs,edge.R)
    r=edge.Single(jobs,chosen,spread)
    guard=edge.preserves_certificate(m,prior,chosen,spread)
    result=dict(edge=chosen,spread=str(spread),role=arm,prior_survives=guard,faces=sorted(r.special),
                status="unresolved",geometry_edit_authorized=False)
    if guard['valid']:
        result.update(status="excluded",upper_mm=prior['dual']['upper']['upper_mm'])
    else:
        high=search.outer(r,n=512)
        result.update(dual=high,upper_mm=high['upper']['upper_mm'])
        if result["upper_mm"]<=.021:
            result["status"]="excluded"
        else:
            a,y=search.inner(r,high["guard"],256)
            result['generation']=a
            if y is not None:
                p=a['state']['minimum_gain_mm']
                need(not r.violations(y) and p<=result["upper_mm"]+1.e-12)
                label=name+'_'+arm+'_'+str(spread.denominator)
                result["numeric"]=normal_run.save_keys(dest/(label+".npz"),jobs[0],{"D":y})
                if p>.021:
                    proof=energy.certify(m,y)
                    result.update(wider_energy=proof,old_violations=m.violations(y))
                    if proof['proof']['verified']:
                        need(r.edge==tuple(chosen)and len(result["old_violations"])>0)
                        result["visibility"]=[stroke_run.endpoint(j,view,y)for j in jobs]
                        if all(p["ok"]for p in result["visibility"]):
                            result["status"]="constructed"
    result.update(elapsed_s=time.perf_counter()-t)
    return result


def study(root,dep,folder):
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    dest=root/folder
    lock=pin(dest/'CHOICES.json')
    config=loaded(lock)
    verify_sources(config["scripts"])
    results={}
    for name,r in config['cases'].items():
        view=pi.current(root,name.split('-')[0])
        results[name]={}
        for arm in config['controls']:
            for width in config['widths']:
                tag=arm+"_"+str(F(width).denominator)
                value=one(root,dest,r,name,arm,F(width),view)
                results[name][tag]=save(dest/(name+'_'+tag+'.json'),value)
                print(name,arm,width,value['status'],value.get('upper_mm'),
                      value.get('generation',{}).get('state',{}).get('minimum_gain_mm'),
                      round(value['elapsed_s'],2),flush=True)
    verify_sources(config["scripts"])
    return save(dest/'RESULTS.json',dict(lock=lock,cases=results))


if __name__=='__main__':
    ensure_isolated()
    root=Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2]=='freeze':
        dest=root/sys.argv[3]
        dest.mkdir()
        print(freeze(root,dest))
    else:
        print(study(root,Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
