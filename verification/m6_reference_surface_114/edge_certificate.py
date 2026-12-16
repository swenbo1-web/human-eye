"""After scoring: exact lower bounds for blocked transition controls.

An edge normal uses a square root. Divide its jump by projected edge length
before forming rational inequalities. Combine the inequalities with *any*
positive weights. Even a poor choice cannot produce a false contradiction:
minimize that one linear form exactly by filling the cheapest vertices first.
No production imports or additional displacement candidates.
"""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import os
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from edge_control import disclose, graphs, check, read
from edge_projection import slope_rows


def replay_weights(G,jump,t,uniform,caps,rounds):
    # Regenerate a candidate separating vector only, not a feasibility test.
    # The exact verifier below treats it as untrusted input.
    count=len(uniform)
    limit=(1-t*.5)*abs(jump)
    M=np.vstack((G,-G,np.eye(count),-np.eye(count)))
    h=np.r_[limit-jump,limit+jump,caps,np.zeros(count)]
    A=M-M.mean(axis=1)[:,None]
    length=np.sqrt((A*A).sum(axis=1))
    keep=length>1.e-13
    b=(h-M@uniform)[keep]/length[keep]
    A=np.ascontiguousarray(A[keep]/length[keep,None])
    dual=np.zeros(len(A))
    d=np.zeros(count)
    for i in range(rounds):
        for k in np.flatnonzero((dual>0)|(A@d>b)):
            earlier=dual[k]
            dual[k]=max(0.,earlier+float(A[k]@d)-b[k])
            d+=(earlier-dual[k])*A[k]
        if i%100==99:
            d=-(dual@A)
    values=np.zeros(len(M))
    values[keep]=dual/length[keep]
    return values[:2*len(G)].reshape(2,-1)


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]


def relative(x,y):
    return x[0]-y[0],x[1]-y[1]


def edge_row(xyz,z,tri,pair,movable,sign):
    # Coordinates and displacement units here are mm.
    a,b,left,right,ring=map(int,pair)
    v=relative(xyz[b],xyz[a])
    row={}
    constant=F()
    for face,side in ((left,1),(right,-1)):
        p,=[int(q) for q in tri[face] if q!=a and q!=b]
        w=relative(xyz[p],xyz[a])
        cross=v[0]*w[1]-v[1]*w[0]
        u=dot(v,w)/dot(v,v)
        for vertex,s in ((p,F(1)),(a,u-1),(b,-u)):
            g=side*s/cross
            constant+=g*z[vertex]
            if vertex in movable:
                row[vertex]=row.get(vertex,F())+sign*g
    return row,constant,max(map(abs,v))


def f64(x):
    return F.from_float(float(x))


def proof(inputs,weights):
    cur,target,tri,pairs,ids,faces,ring,t,peak,_=inputs
    xyz=[(f64(x)*1000,f64(y)*1000) for x,y in cur[:,:2]]
    z=[(f64(a)-f64(b))*1000 for a,b in zip(cur[:,2],target[:,2])]
    s=1 if z[ids[0]]<0 else -1
    check(all(s*z[v]<0 for v in ids),"sign")
    check(np.array_equal(cur[:,:2],target[:,:2]),"axis")
    coeff={i:F() for i in ids}
    rhs=F()
    witness=[]
    local=[]
    moving=set(ids)
    tol=F(1,100000000)
    for i,pair in enumerate(pairs):
        row,boundary,edge_lb=edge_row(xyz,z,tri,pair,moving,s)
        # The positive factor converts an approximate multiplier. The resulting
        # binary rational is just one allowed nonnegative weight.
        u=pair[:2]
        length=np.linalg.norm(cur[u[0],:2]-cur[u[1],:2])*1000
        if (boundary and all(v*boundary>=0 for v in row.values())
            and abs(boundary)*f64(t)/2 > tol/edge_lb):
            local.append([int(a) for a in u])
        for k,direction in enumerate((1,-1)):
            weight=f64(weights[k,i]*length)
            check(weight>=0,"negative_dual")
            if not weight:
                continue
            witness.append([int(i),direction,str(weight)])
            # Relax by 1e-8 in slope. The true length is at least edge_lb.
            rhs+=weight*((1-f64(t)/2)*abs(boundary)-direction*boundary+tol/edge_lb)
            for p,x in row.items():
                coeff[p]+=weight*direction*x
    # Minimize the combined linear objective subject only to the common
    # amount and per-vertex bounds, even loosening both by 1e-8 mm.
    remaining=f64(t)*sum(abs(z[i]) for i in ids)
    cap={i:min(abs(z[i]),f64(peak))+tol for i in ids}
    minimum=F()
    for i in sorted(ids,key=coeff.get):
        fill=min(remaining,cap[i])
        minimum+=coeff[i]*fill
        remaining-=fill
        if remaining==0:
            break
    check(remaining==0,"empty_box")
    minimum-=max(abs(x) for x in coeff.values())*tol
    difference=minimum-rhs
    return dict(positive_weight_rows=witness,exact_positive_difference=bool(difference>0),
                minimum_minus_rhs_approx=float(difference),individually_incompatible=local,
                proven_incompatible=bool(difference>0 or local))


def run(home):
    entries={}
    for group in ("seen","graphs"):
        first=home/"edge_001"/group
        index=read(first/"INDEX.json")
        if group=="graphs":
            cases=graphs()
        else:
            cases=((name,disclose(home/phase,name)) for name,phase in
                   [("deeper","release_001"),("higher","release_001"),
                    ("toward","joint_001"),("away","joint_001")])
        for label,inputs in cases:
            data=(first/(label+".json")).read_bytes()
            check(sha256(data).hexdigest()==index["rows"][label]["sha256"],"different_score")
            solver=json.loads(data)["solver"]
            if solver["status"] not in ("incompatible","iteration_limit"):
                continue
            cur,target,tri,pairs,ids,_,_,t,peak,_=inputs
            G,jump=slope_rows(cur,target,tri,pairs,ids)
            distance=abs(cur[ids,2]-target[ids,2])*1000
            weights=replay_weights(G,jump,t,distance*t,np.minimum(peak,distance),solver["iterations"])
            row=proof(inputs,weights)
            entries[label]=dict(first_status=solver["status"],**row)
    return dict(rounds_added=0,edits=0,mathematical_control_only=True,
                target="uniform_fraction_half_slope_improvement",cases=entries)


if __name__=="__main__":
    result=run(Path(sys.argv[1]).resolve(strict=True))
    with Path(sys.argv[2]).open("x",encoding="ascii") as out:
        json.dump(result,out,allow_nan=False,indent=2)
    print(json.dumps({k:[v["proven_incompatible"],len(v["individually_incompatible"]),
                         v["minimum_minus_rhs_approx"]] for k,v in result["cases"].items()}))
