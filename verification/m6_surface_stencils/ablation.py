"""Post-lock forensic recheck. Emphasize the distinction between
changes to angle proofs, the set of amplitudes and the moved domain.
"""
from pathlib import Path
from collections import Counter
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_signed as test
import judge as j
from crosscheck import demand

CLOSED={
    "original": "726b2e08fdee3ee65925805b6786fd2dc32a8787b94fc5b00c582abec888589c",
    "fold": "3a460c484145e849bf78ea7b0b7b5090d3897aac3fdb530d5668d310af0f756f",
    "cone": "48d9ff6e4311b6d9d76df15a76f2eeff4e66eb448a1c78a2a1d45713cb36bcfc",
    "blend": "10ce462c79bf14689217aea7cf9c9951d634a83542d6b45007f50cd90b4c17ab",
    "contour": "bd52ad250f0be19bf646988118fee05c193e6343fff2aaa05360f110cb808613"
}
PIN='07b46607c20935de5909b0e672f300d573e1e5dfb704cd1e514bfc9c2287a1fb'


def load_method(root,name):
    d=root/(name+'_001')
    r=j.load(d/'CLOSED.json',CLOSED[name])
    demand(r['exit']==0)
    started=j.load(d/'START.json',r['start'])
    demand(started['method']==name and started['lock']==j.LOCK)
    for src,pin in started['extra'].items():
        j.valid(j.HERE/src,pin)
    answers=json.loads(gzip.decompress(j.valid(d/'OUTPUT.gz',r['results'])))
    rows=gzip.decompress(j.valid(d/'WIRE.gz',r['wire'])).splitlines()
    demand(rows[0]==b'<"ready"')
    sent={}
    i=1
    for g in j.PINS:
        for k in r['group'][g]:
            demand(rows[i][:1]==b'>'and rows[i+1][:1]==b'<')
            demand(answers[k]==json.loads(rows[i+1][1:]))
            demand(k not in sent)
            sent[k]=json.loads(rows[i][1:])
            i+=2
    demand(i==len(rows) and set(sent)==set(answers))
    return answers,sent


def verify(root):
    original=j.load(root/'SCORES_001.json',PIN)
    reports={}
    inputs=None
    for name in CLOSED:
        items,sent=load_method(root,name)
        demand(inputs is None or sent==inputs)
        inputs=sent
        reports[name]=items
    out={}
    for group in j.PINS:
        meta,reg,keys,healthy,bank,times=j.archives(root,group,False)
        before=original[group]['cases']
        z={uid:j.raw(q)for uid,q in healthy.items()}
        counts=Counter()
        data={}
        for k,(uid,tag,_,_)in keys.items():
            r=bank['adaptive'][k]
            rows,box=inputs[k]
            demand(box==r['survey']['limits'])
            current=dict(zip(j.ALL,map(tuple,rows)))
            demand(current==r['points'])
            limit=dict(zip(j.ALL,box))
            baseline=r['decision']['plan']
            demand(reports['original'][k]['plan']==baseline)
            stage=[]
            added=None
            for name in CLOSED:
                p=reports[name][k]['plan']
                if baseline['status']!='unresolved':
                    demand(baseline==p,k)
                counts[(name,p['status'])]+=1
                if p['status']=='candidate':
                    if not stage:
                        added=name
                    else:
                        demand(p==reports[stage[-1]][k]['plan'])
                    stage.append(name)
            last=reports['contour'][k]['plan']
            proof=test.verify(z[uid],current,limit,last)
            if added=='original':
                demand(before[k]['evidence']==proof)
            data[k]=dict(uid=uid,kind=tag,first=added,status=last['status'],
                         evidence=proof,scale=last.get('scale'),sum_mm=last.get('total_mm'),
                         peak_mm=last.get('peak_mm'))
        table={name:{key:v for (t,key),v in counts.items()if name==t}for name in CLOSED}
        print(group,table,flush=True)
        out[group]=dict(table=table,records=data)
    return out


if __name__=='__main__':
    root=Path(sys.argv[1])
    records=verify(root)
    p=root/'FOLLOW_SCORE.json'
    if '--create'in sys.argv:
        print(j.save(p,records))
    else:
        demand(records==j.load(p))
        print('post-reveal ablations verified')
