"""Independent fixed-centre oracle. No event grid, toleranced clipping or raster samples."""
from fractions import Fraction as F
from functools import lru_cache
from paths import need


def square(x, y, r):
    return (x-r,x+r,y-r,y+r)


def touches(u,v,box):
    start,stop = F(0),F(1)
    for i in (0,1):
        d = v[i]-u[i]
        low,high = box[2*i:2*i+2]
        if d:
            a,b = (low-u[i])/d,(high-u[i])/d
            start,stop = max(start,min(a,b)),min(stop,max(a,b))
        elif not low<=u[i]<=high:
            return None
        if start>stop:
            return None
    return tuple(x+start*(y-x) for x,y in zip(u,v))


def crop(poly,box):
    """Orthogonal half-plane clipping. Include all ties and zero area contacts."""
    for d,limit in enumerate(box):
        axis,side = d//2,1 if d%2==0 else -1
        if not poly:
            return []
        prev = poly[-1]
        d0 = (prev[axis]-limit)*side
        out = []
        for p in poly:
            d1 = (p[axis]-limit)*side
            if (d0<0<d1) or (d1<0<d0):
                t = d0/(d0-d1)
                out.append(tuple(x+t*(y-x) for x,y in zip(prev,p)))
            if d1>=0:
                out.append(p)
            d0,prev = d1,p
        poly = out
    return poly


def area2(poly):
    return abs(sum(p[0]*poly[i-1][1]-p[1]*poly[i-1][0] for i,p in enumerate(poly)))


def extrema(chart, spot, radius):
    """For an interior centre, failure to stay strictly inside wins over a numerically good gap."""
    x,y = spot.data[:2]
    if radius == 0:
        return {"inside":True,"common":abs(spot.gap),"independent":abs(spot.gap),
                "common_where":[spot.data],"independent_where":[spot.data,spot.data],
                "area":F(0),"faces":1}
    box = square(x,y,radius)
    for a,b in chart.rim:
        p = touches(chart.vertices[a],chart.vertices[b],box)
        if p is not None:
            return dict(inside=False, boundary=p)
    covered = 0
    pts, count = [],0
    for tri in chart.tris.values():
        if any(max(p[d] for p in tri)<box[2*d] or min(p[d] for p in tri)>box[2*d+1]
               for d in (0,1)):
            continue
        poly = crop(tri,box)
        if poly:
            pts.extend(poly)
            covered += area2(poly)
            count += 1
    need(pts and covered == 8*radius**2, "incomplete square")
    sg = 1 if spot.gap>0 else -1
    common = min(pts,key=lambda p:sg*(p[2]-p[3]))
    a = min(pts,key=lambda p:sg*p[2])
    b = max(pts,key=lambda p:sg*p[3])
    return dict(inside=True, common=sg*(common[2]-common[3]), independent=sg*(a[2]-b[3]),
                common_where=[common], independent_where=[a,b],area=covered/2,faces=count)


def verdict(values, kind, tau):
    return values["inside"] and values[kind]>tau


def compact(values, kind, tau):
    if not values["inside"]:
        return dict(valid=False, reason="touches_support_boundary", xy=list(map(float,values["boundary"][:2])))
    val = values[kind]
    return dict(valid=val>tau, worst_gap_mm=float(val), worst_exact_mm=str(val),
                pixel_area=float(values["area"]),faces=values["faces"],
                xy_and_depths=[list(map(float,x)) for x in values[kind+"_where"]])


class Oracle:
    def __init__(self, chart):
        self.chart = chart
        self.calls = 0
        self.memo = {}

    def at(self, p, halfsteps):
        k = p,halfsteps
        if k not in self.memo:
            self.calls += 1
            self.memo[k] = extrema(self.chart,p,F(halfsteps,2))
        return self.memo[k]

    def max_radius(self, p, kind):
        ok = lambda r: verdict(self.at(p,r),kind,self.chart.tau)
        if not ok(0):
            return -1
        a,b = 0,1
        while ok(b):
            a,b = b,2*b
        while a+1<b:
            mid = (a+b)//2
            if ok(mid):
                a = mid
            else:
                b = mid
        return a

    def explain(self,p,kind,r=None):
        if r is None:
            r = self.max_radius(p,kind)
        here, outer = self.at(p,max(0,r)),self.at(p,r+1)
        need((r>=0)==verdict(here,kind,self.chart.tau) and
             not verdict(outer,kind,self.chart.tau),"unverified optimum")
        return dict(half_width_px=None if r<0 else r/2,
                    current=compact(here,kind,self.chart.tau),next_step=compact(outer,kind,self.chart.tau))
