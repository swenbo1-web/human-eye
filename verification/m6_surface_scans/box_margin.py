"""Positive radiance by splitting a remaining shared height, not its incident faces.

At a very small angular cell the derivative of the gain with respect to
a single uncertain height need not have constant sign. Finer angular
resolution does not necessarily resolve a kink. Subdivide a shared
height interval simultaneously at *all* incident triangles. Other
heights still vary independently. All tests are closed at both ends.
"""
from paths import need
import audit_lamp as al
import lighting_sources as ls
import proof_io as io


def multiply(vec,h):
    return tuple(v*h for v in vec)


def scaled(p,span):
    return al.Piece(multiply(p.old,span),multiply(p.new,span),
                    multiply(p.raw,span),[multiply(v,span)for v in p.effects],p.ids)


def restrict(p,i,side):
    # Keep the original area weights by retaining the scale. The
    # translation and the half-size are represented exactly.
    if i not in p.ids:
        return p
    pos=p.ids.index(i)
    q=p.effects[pos]
    if not any(q):
        return p
    need(all(a%2==0 for a in q))
    h=tuple(a//2 for a in q)
    row=p.effects[:]
    row[pos]=h
    return al.Piece(p.old,p.new,al.plus(p.raw,multiply(h,side)),row,p.ids)


def remaining(parts):
    weight={}
    for f in parts:
        for i,h in zip(f.ids,f.effects):
            if any(h):
                weight[i]=weight.get(i,0)+sum(map(abs,h))
    return weight


def prove(j,answers,key,limit=22000):
    z=j.xyz.copy()
    z[:,2]=io.endpoint(j,key)
    center,_=ls.interval(j,answers)
    data,unit=al.prepare(j,z,center,answers,False)
    span=1<<11
    data=[scaled(f,span)for f in data]
    work=[(-3,3,-3,3,1,0,data)]
    cells=cuts=tries=trees=total=0
    weakest=10**36
    use=set()
    def lower(p):
        return al.lower(p,pts,sizes)
    def attempt(state,height):
        nonlocal cuts,tries,trees,total,weakest
        # First check the entire cell. Eliminate monotone dimensions
        # at their exact adverse endpoints before branching.
        amount=lower(state)
        total+=1
        if total>limit:
            raise ValueError('exhausted')
        if amount<=0 and depth>=6 and depth%2==0:
            for _ in range(4):
                before=remaining(state)
                if not before:
                    break
                state=al.cut(state,pts,sizes)
                cuts+=1
                if len(remaining(state))==len(before):
                    break
                amount=lower(state)
                if amount>0:
                    break
        if amount>0:
            lower_pm=10**18*amount//(8*al.S**2*unit**2*span*scale*al.B)
            weakest=min(weakest,lower_pm)
            return True,state
        if depth>=11 and height<8:
            active=remaining(state)
            if 0<len(active)<=3:
                tries+=1
                i=max(active,key=active.get)
                for sign in (-1,1):
                    child=[restrict(f,i,sign)for f in state]
                    if not attempt(child,height+1)[0]:
                        return False,state
                trees+=1
                use.add(i)
                return True,state
        return False,state
    while work:
        a,b,c,d,m,depth,parts=work.pop()
        pts=[(x,y,m)for x in (b,a)for y in (c,d)]
        sizes=[sum(map(abs,p))for p in pts]
        scale=max(al.proj(p,p)for p in pts)
        cells+=1
        ok,next_parts=attempt(parts,0)
        if ok:
            continue
        need(depth<20,('open',pts,remaining(next_parts)))
        for x,y in ((a+b,b*2),(a*2,b+a)):
            for l,h in ((2*c,c+d),(c+d,2*d)):
                work.append((x,y,l,h,2*m,depth+1,next_parts))
    need(0<weakest<10**36)
    return dict(minimum_pm=weakest,cells=cells,partitions=tries,cuts=cuts,resolved=trees,
                height_splits=sorted(use),total=total)
