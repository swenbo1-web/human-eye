"""Tight proposals for slopes on clipped domains.

A cut by an edge interval introduces long straight sides with no
intermediate vertices. Sampling just their midpoints is unreliable for
a smooth concave response. Retain a separate grid on these sides.
"""
from pathlib import Path
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,HERE,loaded,read,save,sources_lock,verify_sources,ensure_isolated
import edge_leaves as el
import numpy as np

ed=el.ed
sq=ed.sq
ec=ed.ec
et=el.et


class Dense(ed.Branch):
    def store(self,cells):
        super().store(cells)
        for f,cloud in self.parts.items():
            extra=[]
            for a,b in zip(cloud,np.roll(cloud,1,axis=0)):
                step=b-a
                m=int(np.ceil(np.linalg.norm(step)*14500.))
                if m>1:
                    extra.append(a+np.linspace(0.,1.,m+1)[:,None]*step)
            if not extra:
                continue
            pts=np.vstack(extra)
            self.X[f]=np.vstack([self.X[f],pts])
            self.Y[f]=np.vstack([self.Y[f],self.v.effects(f,pts)])
            self.R[f]=sq.squared(self.X[f])
            self.S[f]=np.zeros(len(self.X[f]),bool)


def solve(j,s,b,orig,route,clip=.008,passes=5,trials=19,profile=False):
    v,states,y=ed.initial(j,s,b,orig)
    history=[]
    for i in range(passes):
        v.lights(states)
        model=Dense(v,clip,route)
        model.h.setOptionValue('primal_feasibility_tolerance',1.e-9)
        model.h.setOptionValue('dual_feasibility_tolerance',1.e-9)
        w,y,note=model.propose_all(trials)
        loss,add=ed.challenge(v,states,y)
        history.append(dict(data=note,price=w,y=y.tolist(),loss=loss,add=add))
        if profile:
            print(round((note['guess']-.021)*1.e6,3),round(1.e6*loss,3),len(add),flush=True)
        states.extend(add)
        v.probes(sq.ex.stroke.encode(v.j,y),y)
        if (not add and i>=2)or(i>=1 and note['guess']<.02098):
            break
    return v,history


def cost(root,dep,dest,tasks):
    need(dest.parent==root and dest.name.startswith('dense_edges_'))
    dest.mkdir()
    start=time.perf_counter()
    methods=sources_lock([HERE/q for q in ('edge_design.py','edge_cover.py','edge_refine.py','edge_leaves.py')])
    j,a,current=el.sp.remaining()
    el.ui.cones.runtime(dep)
    base=et.baseline(root)
    records={}
    for label in tasks:
        number,code=label.split('_')
        ix=int(number)
        route=el.route(code)
        b=current[ix]
        s=el.ep.switch(a,b)
        leaf=dest/label
        leaf.mkdir()
        t=time.perf_counter()
        allp=[]
        best=None
        for attempt,clip in enumerate((.008,.002)):
            try:
                v,history=solve(j,s,b,base[ix],route,clip,passes=5,trials=21+attempt*4)
            except ArithmeticError as er:
                allp.append(save(leaf/f'FAIL_{attempt}.json',dict(error=str(er))))
                continue
            approx=min(el.score(row)for row in history)
            proof=None
            if approx<.021014:
                info=et.verify(v,history,route,settings=(750,24000,7)if approx>.02099 else (6300,14000,6))
                proof=save(leaf/f'CERT_{attempt}.json',info)
                best=info['bound'].get('upper_pm',0)
            allp.append(save(leaf/f'SERIES_{attempt}.json',dict(guess=approx,series=history,proof=proof)))
            print(label,round((approx-.021)*1.e6,3),best,round(time.perf_counter()-t,2),flush=True)
            if best is not None and best<=el.BUDGET:
                break
        records[label]=save(leaf/'RESULT.json',dict(route=route,entries=allp,seconds=time.perf_counter()-t))
    verify_sources(methods)
    print(save(dest/'END.json',dict(sources=methods,parent=et.PARENT,rows=records,
                elapsed_s=time.perf_counter()-start)))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    cost(q,Path(sys.argv[2]).resolve(),(q/sys.argv[3]).resolve(),sys.argv[4:])
