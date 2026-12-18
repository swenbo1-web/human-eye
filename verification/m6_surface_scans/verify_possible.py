"""Check positive continuations and individual rejected synthetic assignments."""
from pathlib import Path
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,loaded,need,save,ensure_isolated
import possible_margin as pm
import possible_extra as pe
import early_verify as ev
from possible_extra import pc,ck,BASE,REF
import proof_io as io

LAST='1a99f163efb029bcaec859f3be3171c2ee3cbe9fdab420153db06661221231c7'
MARGIN='f8fd4190ccfea67d944b5ae1c235b72e279e1babea33bd18bb2bc4c6bf6c6aab'


def row(j,note):
    answers=dict(note['reply'])
    need(len(answers)==len(note['reply'])and set(answers)==set(ck.admissible(j)))
    m=pc.ps.model(j,dict(sorted(answers.items())))
    target=m.jobs[0]
    case=note['validation']
    # The rounded reply is itself one possible center, not a recovered truth.
    q=ev.geometric(j,target,answers,case)
    need(q['status']==case['status'])
    if q['status']=='constructed':
        return dict(status='constructed',nominal=case['row']['nominal'],
             key=case['row']['key']['sha256'],record=q)
    return q


def tighter():
    p=pin(HERE/'MARGIN.json')
    need(p['sha256']==MARGIN)
    b=loaded(p)
    a,j,m,q,y=pm.item()
    record=b['energy']
    need(b['key']==q['key']['sha256'])
    proof=pm.fc.verify(pm.mixed(m),pm.cv.Band(m.jobs,[]),y,record['receipt'])
    need(proof['verified']and proof==record['proof'])
    g=m.check(y)
    need(g['feasible_normals']and g['monotone']and g==b['guard']and b['visibility']['ok'])
    result=ev.vl.vb.vu.measure(y,m.jobs,q['nominal'])
    need(b['nominal']['verified'] and abs(q['nominal']-b['nominal']['minimum_gain_mm'])<1.e-10)
    return dict(status='constructed',nominal=q['nominal'],key=b['key'],motion=result,
                margin_mm4=proof['margin_mm4'],proof=MARGIN)


def inspect():
    a=io.unbox(HERE/'prospect.json.gz',ck.CHARTS)
    summary={}
    counts=Counter()
    positives={}
    for tag,digest in [('possible',BASE),('refined',REF),('extra_possible',LAST)]:
        b=io.unbox(HERE/(tag+'.json.gz'),digest)
        need(b['purpose']=='counterfactual')
        summary[tag]={}
        for name,cell in b['cases'].items():
            j=pc.job(a,name)
            group=[]
            for note in cell['attempts']:
                result=row(j,note)
                counts[result['status']]+=1
                group.append(result)
                if result['status']=='constructed':
                    need(name not in positives)
                    positives[name]=result
            summary[tag][name]=group
    need(pm.K not in positives)
    positives[pm.K]=tighter()
    return dict(history=summary,prior_counts=dict(counts),counterfactuals=positives,
                unresolved=sorted(set(summary['possible'])-set(positives)))


if __name__=='__main__':
    ensure_isolated()
    results=inspect()
    print(results['prior_counts'],list(results['counterfactuals']),results['unresolved'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),results))
