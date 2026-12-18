"""Optional conic search. Candidate coordinates have to pass certificate.test."""
from __future__ import annotations
import time, math
import numpy as np
import clarabel as cl
from scipy import sparse as sp
import plate as p
import certificate as ce


class Cones:
    def __init__(self,n):
        self.n = n
        self.blocks = []
        self.linears = []
        self.P = np.zeros((n,n))
        self.q = np.zeros(n)

    def lin(self,b,A):
        self.linears.append((np.atleast_1d(b),np.atleast_2d(A)))

    def cone(self,b,A):
        self.blocks.append((np.array(b),np.array(A)))

    def run(self):
        base = np.concatenate([f[0] for f in self.linears])
        pane = np.vstack([f[1] for f in self.linears])
        cones = [cl.NonnegativeConeT(len(base))]
        cones.extend(cl.SecondOrderConeT(len(b)) for b,a in self.blocks)
        b = np.concatenate([base]+[v for v,_ in self.blocks])
        # Each block is expressed as b+A x in the cone.
        A = -np.vstack([pane]+[v for _,v in self.blocks])
        cfg = cl.DefaultSettings()
        cfg.verbose = False
        cfg.max_iter = 160
        cfg.max_threads = 1
        cfg.tol_gap_abs = 1e-10
        cfg.tol_gap_rel = 1e-10
        cfg.tol_feas = 1e-10
        cfg.time_limit = 4.
        sol = cl.DefaultSolver(sp.triu(sp.csc_matrix(200*self.P),format='csc'),
                                100*self.q,sp.csc_matrix(A),b,cones,cfg).solve()
        return np.array(sol.x),str(sol.status)


def optimizer(b,model,gate,angle=None):
    r = b.r if model!='mean' else 0.
    slots = gate['groups']
    k = len(slots)
    U = np.zeros((p.N,k))
    for c,(indices,sgn,cap) in enumerate(slots):
        U[indices,c] = sgn
    maps = {}
    for f in p.ACTIVE:
        mat = -p.H[f]@U
        if np.any(mat):
            maps[f] = mat
    box = model=='box'
    aux = p.N if box else 1 if r>0 else 0
    m = k+len(maps)+aux
    E = np.eye(m)
    job = Cones(m)
    scale = p.WEIGHT@U
    job.P[:k,:k] = U.T@scale
    job.q[:k] = -2*scale.T@b.e
    if box:
        widths = ce.box_widths(b.radius).astype(float)/p.TICK
        job.q[-aux:] = 2*widths
        for sg in (-1,1):
            job.lin(np.zeros(aux),E[-aux:]+sg*scale@E[:k])
    elif r>0:
        job.q[-1] = 2*r
        job.cone(np.zeros(1+p.N),np.vstack((E[-1],p.TRSAFE.T@scale@E[:k])))
    job.lin(np.zeros(k),E[:k])
    job.lin(np.array([slot[2]/p.TICK for slot in slots]),-E[:k])
    job.lin(16.,-abs(U).sum(axis=0)@E[:k])
    for j,(f,mat) in enumerate(maps.items()):
        base = b.v[f]
        arm = b.u[f]
        length = np.linalg.norm(base)
        Z = np.zeros((3,m))
        Z[:2,:k] = mat
        q = E[k+j]
        job.cone(np.r_[length,base],np.vstack((q,Z)))
        change = Z-np.outer(arm,q)
        if angle is not None:
            ca = math.cos(math.radians(angle))
            job.lin(length*(1-ca), arm@Z-ca*q)
        if box:
            ids = np.flatnonzero(np.any(p.H[f],axis=0))
            import itertools
            for sg in itertools.product((-1,1),repeat=len(ids)):
                tgt = b.w[f].copy()
                tgt[:2] -= p.H[f][:,ids]@(widths[ids]*sg)
                job.lin(0.,tgt@change)
        elif r>0:
            job.cone(np.zeros(3),np.vstack((b.w[f]@change,
                                          r*p.FACE_FACTOR[f]@change[:2])))
        else:
            job.lin(0.,b.w[f]@change)
    x,status = job.run()
    p.require(np.all(np.isfinite(x)),'nonfinite candidate')
    return U@x[:k],status


def store(v,alpha):
    return np.rint(v*p.TICK*alpha).astype(np.int64).tolist()


def limit(b,v):
    """Propose one scale by bisection. The stored result is rechecked."""
    peak,total = abs(v).max(),abs(v).sum()
    cap = min(1.,.6/max(peak,1e-10),16/max(total,1e-10))
    vv = np.zeros_like(b.now)
    vv[p.IN] = v
    def ok(a):
        return p.changes(b.now,b.now+a*vv,b.pitch).max()<=7.9996
    if ok(cap):
        return cap
    lo,hi = 0.,cap
    for _ in range(22):
        step = (lo+hi)/2
        if ok(step):
            lo = step
        else:
            hi = step
    return lo


def stored_test(b,s,model,all_errors=True):
    proof = ce.test(b,s,model,all_errors=all_errors)
    if model=='joint' and 'area' in proof['failed'] and len(proof['failed'])==1:
        import gain
        rec = gain.prove(b,s)
        if rec:
            proof.update(ok=True,failed={},quadratic=rec,
                         guaranteed=rec['goal'][0]/rec['goal'][1])
    return proof


def construct(b,model,conservative=False):
    p.require(model in ('joint','box','mean'))
    t0 = time.perf_counter()
    gate = ce.necessary(b,0 if model=='mean' else None,box=model=='box')
    out = dict(sites=gate['sites'],forced_faces=len(gate['pins']),upper=gate['upper'],
               proposals=[],model=model)
    if gate['excluded']:
        out.update(result='excluded',seconds=time.perf_counter()-t0)
        return out
    best = None
    for angle in ([None,3.98] if conservative else [None]):
        v,tag = optimizer(b,model,gate,angle)
        a = limit(b,v)
        row = dict(status=tag,scale=a,attempted=0,angle=angle)
        out['proposals'].append(row)
        for k,shrink in enumerate((1.,.9998,.998,.99,.96,.9,.8,.65,.5,.25,.125)):
            s = store(v,a*shrink)
            proof = stored_test(b,s,model,all_errors=(k==0))
            row['attempted'] += 1
            if k==0:
                row['first'] = proof
                row['first_move'] = s
            if proof['ok']:
                if best is None or best['certificate']['guaranteed']<proof['guaranteed']:
                    best = dict(move=s,certificate=proof,shrink=shrink,angle=angle)
                break
            if sum(abs(i) for i in s)==0 or list(proof['failed'])==['area']:
                break
        if best and (angle is not None or a>=.9998):
            break
    out.update(result='construct' if best else 'unknown',seconds=time.perf_counter()-t0)
    if best:
        out.update(best)
    return out
