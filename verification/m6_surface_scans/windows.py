"""Continuous support in a discrete search. Points alone are never scores for boxes."""
from fractions import Fraction as F
from math import lcm
from time import perf_counter

import numpy as np

from chart import edges
from box_audit import Oracle
from paths import need

TICKS = 10**10                         # mm^-1, for prioritization, not a tolerance
BAD = -(1<<57)
GOOD = -BAD
KINDS = ("common","independent")


def axes(coordinates):
    den = lcm(*(x.denominator for x in coordinates))
    return den, [v.numerator*(den//v.denominator) for v in coordinates]


def integers(mesh):
    # Units (one column, one row) = half a pixel. All integers arbitrary precision here.
    keys = sorted(mesh.vertices)
    m,xy = axes([2*v for k in keys for v in mesh.vertices[k][:2]])
    n,ab = axes([v for k in keys for v in mesh.vertices[k][2:]])
    return m,n,{k:(xy[2*j],xy[2*j+1],ab[2*j],ab[2*j+1]) for j,k in enumerate(keys)}


def determinant(dx,dy,x,y):
    return dx*y-dy*x


def minima(p, jump):
    # Four equal squares, possibly overlapping. Min is idempotent.
    return np.minimum(np.minimum(p[:-jump,:-jump], p[jump:,:-jump]),
                      np.minimum(p[:-jump,jump:], p[jump:,jump:]))


class Windows:
    """Each cell gets all possible extrema of every triangle clipped by the closed cell.

    Classes of points are original vertices, line/edge crossings and interior grid nodes.
    Mark every cell touched by a domain edge unsafe, including ties and parallel edges.
    """
    def __init__(self,mesh):
        self.mesh = mesh
        m,n,q = integers(mesh)
        low = [min(v[i] for v in q.values())//m - 2 for i in (0,1)]
        high = [max(v[i] for v in q.values())//m + 3 for i in (0,1)]
        self.x0,self.y0 = low
        width,height = high[0]-low[0], high[1]-low[1]
        need(max(width,height)<=740 and width*height<=160000, "chart resource bound")
        need(all(abs(x)*TICKS < GOOD*n//16 for v in q.values() for x in v[2:]))
        cell = np.full((height,width,6),GOOD,dtype=np.int64)
        contact = np.zeros((height,width),dtype=bool)
        self.nodes = {}
        self.events = 0
        xx,yy = [],[]
        records = []

        def visit(x,y,a,b,d,rim=False):
            # x/(dm), y/(dm) are half-pixel units. a/(dn), b/(dn) are depths.
            self.events += 1
            i,rx = divmod(x,d*m)
            j,ry = divmod(y,d*m)
            i -= low[0]
            j -= low[1]
            u,v,h = a*TICKS,b*TICKS,n*d
            values = (u//h,-u//h,v//h,-v//h,(u-v)//h,(v-u)//h)
            for row in ((j,) if ry else (j-1,j)):
                for col in ((i,) if rx else (i-1,i)):
                    if rim:
                        contact[row,col] = True
                    xx.append(col)
                    yy.append(row)
                    records.append(values)

        rim_points = {u for u,_ in mesh.rim}
        exterior = {tuple(sorted(e)) for e in mesh.rim}
        for u,(x,y,a,b) in q.items():
            visit(x,y,a,b,1,u in rim_points)
        for edge in sorted({tuple(sorted(e)) for t in mesh.faces.values() for e in edges(t)}):
            for axis in (0,1):
                p,r = (q[k] for k in edge)
                if p[axis]>r[axis]:
                    p,r = r,p
                d = r[axis]-p[axis]
                if d:
                    for grid in range(p[axis]//m+1,(r[axis]-1)//m+1):
                        w = grid*m-p[axis]
                        x,y,a,b = ((d-w)*l+w*h for l,h in zip(p,r))
                        visit(x,y,a,b,d,edge in exterior)
        iterations = 0
        for face,tri in mesh.faces.items():
            a,b,c = [q[k] for k in tri]
            x,y = a[:2]
            ux,uy = b[0]-x,b[1]-y
            vx,vy = c[0]-x,c[1]-y
            det = determinant(ux,uy,vx,vy)
            sg = 1 if det>0 else -1
            den = abs(det)
            irange = range(min(x,b[0],c[0])//m+1,(max(x,b[0],c[0])-1)//m+1)
            jrange = range(min(y,b[1],c[1])//m+1,(max(y,b[1],c[1])-1)//m+1)
            iterations += len(irange)*len(jrange)
            need(iterations<=4_000_000, "event resource bound")
            for j in jrange:
                dy = j*m-y
                for i in irange:
                    dx = i*m-x
                    w1 = determinant(dx,dy,vx,vy)*sg
                    w2 = determinant(ux,uy,dx,dy)*sg
                    w0 = den-w1-w2
                    if min(w0,w1,w2)<=0:
                        continue
                    l = w0*a[2]+w1*b[2]+w2*c[2]
                    r = w0*a[3]+w1*b[3]+w2*c[3]
                    visit(i*m*den,j*m*den,l,r,den)
                    if min(w0,w1,w2)*8>=den:
                        key = (j-low[1],i-low[0])
                        need(key not in self.nodes,"repeated interior")
                        self.nodes[key] = (face,(w0,w1,w2),den,l-r,n*den)
        np.minimum.at(cell, (yy,xx), np.array(records,dtype=np.int64))
        cell[contact | (cell[:,:,0]==GOOD)] = BAD
        self.blocks = [cell]
        while 2**len(self.blocks) <= min(width,height):
            self.blocks.append(minima(self.blocks[-1], 2**(len(self.blocks)-1)))
        self.threshold = mesh.tau.numerator*TICKS//mesh.tau.denominator
        self.shape = height,width
        self.valid_cells = int(np.count_nonzero(cell[:,:,0]!=BAD))

    def candidates(self,peak):
        permitted = np.zeros(self.shape,dtype=bool)
        limit,tau = abs(peak.gap)/2,self.mesh.tau
        for k,(_,weights,den,num,d) in self.nodes.items():
            permitted[k] = (abs(num)*limit.denominator>=d*limit.numerator and
                            abs(num)*tau.denominator>d*tau.numerator)
        return permitted

    def spot(self, k):
        face,w,d,_,_ = self.nodes[k]
        p = self.mesh.at(face, tuple(F(i,d) for i in w))
        need(p.data[0]*2==k[1]+self.x0 and p.data[1]*2==k[0]+self.y0)
        return p

    def query(self,r,kind):
        need(kind in KINDS and r>=1 and 2*r<=min(self.shape))
        k = (2*r).bit_length()-1
        block = self.blocks[k]
        extra = 2*r-2**k
        b = block if not extra else minima(block,extra)
        if kind=="common":
            return np.maximum(b[:,:,4],b[:,:,5])
        return np.maximum(b[:,:,0]+b[:,:,3],b[:,:,1]+b[:,:,2])

    def feasible(self,r,kind,oracle,permitted):
        # U is a *strict* upper error in ticks. Ties at either boundary go to the exact oracle.
        u = 1 if kind=="common" else 2
        arr = self.query(r,kind)
        possible = arr+u > self.threshold
        if permitted is None:
            return bool(possible.any())
        h,w = arr.shape
        possible &= permitted[r:r+h,r:r+w]
        if ((arr>self.threshold) & possible).any():
            return True
        for j,i in zip(*np.nonzero(possible)):
            spot = self.spot((j+r,i+r))
            exact = oracle.at(spot,r)
            need(exact["inside"])
            if exact[kind]>self.mesh.tau:
                return True
        return False

    def last(self,kind,oracle,permitted):
        lo,hi = 0,min(self.shape)//2+1
        while hi-lo>1:
            r = (hi+lo)//2
            if self.feasible(r,kind,oracle,permitted):
                lo = r
            else:
                hi = r
        return lo

    def optimize(self,kind,peak,oracle,permitted):
        baseline = oracle.max_radius(peak,kind)
        if baseline<0:
            # An uncreditable centre can never guarantee every point in the box.
            need(not permitted.any(), "peak inconsistency")
            return peak,-1,None
        unrestricted = self.last(kind,oracle,None)
        radius = self.last(kind,oracle,permitted)
        need(unrestricted>=radius)
        # Snap arbitrary centre to half-pixel grid (loss <= .25 px) then floor radius (< .5 px).
        upper = unrestricted/2+.75
        if baseline>radius or not radius:
            return peak,baseline,upper
        arr = self.query(radius,kind)
        h,w = arr.shape
        mask = permitted[radius:radius+h,radius:radius+w]
        best_tick = int(np.max(arr[mask]))
        u = 1 if kind=="common" else 2
        indices = np.nonzero(mask & (arr+u>max(best_tick,self.threshold)))
        pool = []
        if baseline==radius:
            pool.append((peak,oracle.at(peak,radius)[kind]))
        for j,i in zip(*indices):
            s = self.spot((j+radius,i+radius))
            a = oracle.at(s,radius)
            need(a["inside"] and int(arr[j,i]) <= a[kind]*TICKS < int(arr[j,i])+u, "range check")
            if a[kind]>self.mesh.tau:
                pool.append((s,a[kind]))
        need(pool, "no verified candidate")
        # Top to bottom, left to right, then face index if exact ties remain.
        chosen = max(pool,key=lambda e:(e[1],abs(e[0].gap),-e[0].data[1],-e[0].data[0],-e[0].face))[0]
        return chosen,radius,upper


def choose(mesh, peak=None):
    """Select and independently remeasure A (peak), C (coincident) and B (independent)."""
    peak = peak or mesh.peak()
    t0 = perf_counter()
    oracle = Oracle(mesh)
    grid = Windows(mesh)
    prepared = perf_counter()
    allowed = grid.candidates(peak)
    picks = {"A":peak}
    upper, proof = {},{}
    for label,kind in (("C","common"),("B","independent")):
        selected,r,upper[kind] = grid.optimize(kind,peak,oracle,allowed)
        picks[label] = selected
        proof[label] = kind,r
    end = perf_counter()
    # The pilot exposed a change of sign at a better location. Keep the pre-fixed
    # unconstrained B and also price a separate, direction-preserving sensitivity check.
    signed = allowed.copy()
    for k,(_,_,_,n,_) in grid.nodes.items():
        if n*peak.gap<=0:
            signed[k] = False
    selected,r,_ = grid.optimize("independent",peak,oracle,signed)
    picks["S"] = selected
    proof["S"] = "independent",r
    need(not peak.gap or selected.gap*peak.gap>0)
    signed_end = perf_counter()
    results = {}
    for label,p in picks.items():
        data = p.public()
        data["ordered_vertices"] = list(mesh.faces[p.face])
        data["retained"] = float(abs(p.gap/peak.gap)) if peak.gap else None
        data["radii"] = {}
        need(2*abs(p.gap)>=abs(peak.gap))
        for kind in KINDS:
            row = oracle.explain(p,kind)
            data["radii"][kind] = row
            if upper[kind] is not None and row["half_width_px"] is not None:
                need(row["half_width_px"]<upper[kind])
            if label in proof and kind == proof[label][0]:
                r = proof[label][1]
                need(row["half_width_px"] == (r/2 if r>=0 else None),"certificate did not close")
        results[label] = data
    return dict(centres=results, continuous_upper_exclusive_px=upper, step_px=.5,
                alignment="independent_sensitivity_is_not_material_correspondence",
                shape=list(grid.shape),eligible=int(allowed.sum()),cells=grid.valid_cells,
                events=grid.events, exact_queries=oracle.calls, prepare_s=prepared-t0,
                select_s=end-prepared, sign_check_s=signed_end-end, audit_s=perf_counter()-signed_end)
