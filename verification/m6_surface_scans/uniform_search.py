"""Cover the severity interval with counterexamples on the 18 known reversals."""
from pathlib import Path
import sys,time,os
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import several as ms,sky_challenge as sc,mixture_seek,verify_sky as vs
import uniform_lamp as ul
import pack
from paths import need,HERE,pin,sources_lock,save,ensure_isolated,verify_sources


def prior():
    pair,sky,larger,_,_=vs.load()
    cases={}
    for k,s in sorted(pair.items()):
        last=s['rows'][-1]
        if last['claim']=='adverse':
            x=last['data']['search']
        elif k+'_3'in larger and larger[k+'_3']['status']=='adverse':
            x=larger[k+'_3']['record']
        else:
            continue
        cases[k]=dict(lights=x['lights'],flags=x['flags'])
    need(len(cases)==18)
    return cases


def search(row,first):
    markers=[first]
    attempts=[]
    for i in range(10):
        proof=ul.certify(row,markers)
        attempts.append(proof)
        if proof['status']=='excluded':
            break
        key=proof['location']
        j=row[2]
        val=j.xyz+key*(row[4]-j.xyz)
        hypo=row[:4]+(val,)+row[5:]
        g=ms.trial(hypo,False)
        new=mixture_seek.seek(g,3,False,steps=6)
        if new['value']>=-1.e-5:
            # Multiple directions can defeat a stroke where no pair
            # found by this search was sufficient.
            sol=sc.choose(hypo,3,[new['flags']])
            if sol['record']['value']<new['value']:
                new=sol['record']
        if new['value']>=0.:
            break
        markers.append(dict(lights=new['lights'],flags=new['flags']))
    return dict(witnesses=markers,attempts=attempts,proof=attempts[-1])


def run(q,d):
    need(d.parent==q and d.name.startswith('uniform_'))
    d.mkdir()
    sources=sources_lock([HERE/f for f in ('scalar_stop.py','uniform_lamp.py','uniform_search.py',
            'verify_sky.py','mixed_bounds.py','mixture_seek.py','sky_challenge.py')])
    cases=prior()
    head=save(d/'BEGIN.json',dict(known=list(cases),sources=sources,prior=vs.SOURCES))
    bank={}
    for row in ms.cases():
        k=row[0]
        if k in cases:
            t=time.perf_counter()
            z=search(row,cases[k])
            proof=z['proof']
            bank[k]=z
            save(d/(k+'.json'),z)
            print(k,len(z['witnesses']),proof['status'],proof.get('location',proof.get('leaves')),
                  round(time.perf_counter()-t,3),flush=True)
    verify_sources(sources)
    path=d/'uniform.json.gz'
    pack.export(path,dict(schema=1,units='metres',prior=vs.SOURCES,source=head['sha256'],cases=bank))
    print(pin(path))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    run(q,q/sys.argv[2])
