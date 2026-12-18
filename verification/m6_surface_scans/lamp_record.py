"""Post-disclosure lighting diagnostic. Does not change a stroke or a threshold."""
from pathlib import Path
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,pin,loaded,need,ensure_isolated,sources_lock,verify_sources
import lighting_sources as ls
import lamp_proof as lp
import lamp_search
import lamp_challenge as lc
import light_derivative as ld
import numpy as np
import pack

KEY='8a8461c9eed794018bb36a886ae5fd1bcfc062545c4c4b0d1b579de2a20a6a61'
FOUR=((-1,0,1),(1,0,1),(0,-1,1),(0,1,1))
STUDY=dict(axis=((0,0,1),),five=((0,0,1),)+FOUR,
           disk_45=lp.box(1),square_1=lp.box(1),square_3=lp.box(3))


class Claim:
    def __init__(self,xyz,on,goal,patch,query,exact):
        self.fields=(xyz,on,goal,patch,query)
        self.tab,self.unit=lp.face_table(*self.fields,exact)
        self.exact=exact
        noise=np.zeros(len(goal))
        if not exact:
            noise.fill(.008)
            noise[list(query)]=.0005
        self.guess=lamp_search.Trial(xyz,on,goal,patch,noise)
        self.axis_done=None

    def challenge(self,L,disk,points):
        tile=3 if L==3 else 1
        trials=[]
        if points is not None:
            trials=list(points)
        elif disk:
            trials=[(int(r*np.cos(t)),int(r*np.sin(t)),1000)for r in (0,100,200,400,600,800,900,1000)
                    for t in np.linspace(0.,2*np.pi,145)]
        else:
            if self.exact and L==3:
                trials=[(-11,0,4)]
            trials.append(self.guess.seek(L,self.exact,seed=16)['point'])
        if not trials:
            return None
        z={}
        for i in range(0,len(trials),128):
            batch=trials[i:i+128]
            q,m=self.guess.estimate(batch,0 if self.exact else 3)
            n=int(q.argmin())
            if q[n]<min(-1.e-10,z.get('value',0.)):
                z=dict(point=batch[n],value=float(q[n]),flags=m[n].tolist())
        if not z:
            return
        exact=lc.inspect(*self.fields,tile,z,self.exact)
        p,q,r=z['point']
        need(not disk or p*p+q*q<=r*r)
        return dict(status='counterexample',sample=z,**exact)

    def decide(self,name,scope):
        disk=name=='disk_45'
        lim=3 if name=='square_3'else 1
        finite=name in ('axis','five')
        frames=[(p,)*4 for p in scope] if finite else [scope]
        small=[]
        for tile in frames:
            note=lp.check(self.tab,self.unit,tile,depth=0 if finite else 10,quota=2048,disk=disk)
            steps=dict(first=note['cells'])
            if note['status']!='covered':
                check=self.challenge(lim,disk,[tile[0]]if finite else None)
                if check:
                    return check
                solve=ld.Resolve(self.tab,self.unit,disk,0 if finite else 7 if lim==3 else 5)
                note=lp.check(self.tab,self.unit,tile,depth=0 if finite else 14,quota=4200,bridge=True,
                              assist=solve,disk=disk,level=6 if finite else 0)
                steps.update(refined=note['cells'],attempts=solve.visited,smaller=solve.cells,
                             closed=len(solve.accepted))
            small.append(dict(status=note['status'],lower_pm=note['lower_pm'],cost=steps))
        ok=all(k['status']=='covered'for k in small)
        return dict(status='covered'if ok else 'open',
                    lower_pm=min(k['lower_pm'] for k in small)if ok else None,regions=small)


def one(j,query,on,truth,exact):
    then=time.perf_counter()
    center,radius=ls.interval(j,query)
    need(np.all(abs(truth[:,2]-center[:,2])*1000<=radius))
    check=Claim(j.xyz,on,truth if exact else center,j.patch,query,exact)
    given={k:check.decide(k,d)for k,d in STUDY.items()}
    return dict(decision=given,seconds=time.perf_counter()-then,faces=len(check.tab))


def run(root,sub):
    need(sub.startswith('luminous_')and Path(sub).name==sub)
    dest=root/sub
    dest.mkdir()
    measured=pin(root/'lamps_001/SUMMARY.json')
    need(measured['sha256']==KEY)
    inputs=ls.strokes()
    files=sources_lock([p for p in HERE.glob('*.py') if p.name.startswith(('lamp_','light_','lighting_'))])
    started=save(dest/'INPUT.json',dict(steps=STUDY,records=list(inputs),methods=files,control=measured))
    out={}
    for key,args in inputs.items():
        row={n:one(*args,q) for n,q in [('observed',False),('disclosed',True)]}
        out[key]=save(dest/(key+'.json'),row)
        print(key,*[''.join(v['status'][:2]if v['status']!='counterexample' else '--'for v in data['decision'].values())
                  for data in row.values()],flush=True)
    verify_sources(files)
    summary=save(dest/'SUMMARY.json',dict(plan=started,records=out))
    cases={k:loaded(v)for k,v in out.items()}
    totals={m:{metric:dict(Counter(z[m]['decision'][metric]['status']for z in cases.values()))
                  for metric in STUDY} for m in ('observed','disclosed')}
    print(totals)
    pack.export(dest/'lamps.json.gz',dict(schema=1,units='metres',cases=cases,modes=STUDY,
                totals=totals,original=summary['sha256'],images=measured['sha256']))
    return pin(dest/'lamps.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),sys.argv[2]))
