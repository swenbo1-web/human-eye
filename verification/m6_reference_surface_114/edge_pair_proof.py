"""Check two opposed inequalities found after the operator's original iteration limit.

Use stored graph coordinates, the two original face pairs and exact arithmetic.
No numerical optimizer or change in proposal rules. The bound is conditional on
both the footprint and the previously specified per-edge target.
"""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from edge_control import graphs, check, read
from edge_certificate import edge_row, f64


def bounds(inputs):
    cur,target,tri,pairs,ids,_,_,ratio,peak,_ = inputs
    xy = [(f64(x)*1000,f64(y)*1000) for x,y in cur[:,:2]]
    z = [(f64(a)-f64(b))*1000 for a,b in zip(cur[:,2],target[:,2])]
    sign = 1 if z[ids[0]]<0 else -1
    check(all(z[i]*sign<0 for i in ids),"direction")
    terms = []
    tolerance = F(1,10**8)
    for idx in (38,71):
        orientation = -1 if sign==-1 else 1
        row,e,lb = edge_row(xy,z,tri,pairs[idx],set(ids),sign)
        row = {k:g*orientation for k,g in row.items() if g}
        check(set(row)=={207,231} and lb>0,"not_the_same_variables")
        # p*x207 + q*x231 <= rhs. x207 denotes the nonnegative axial travel.
        p,q = row[207],row[231]
        rhs = (1-f64(ratio)/2)*abs(e)-orientation*e + tolerance/lb
        # Divide by |p|. Charge any roundoff in the opposite coefficient against
        # a relaxed physical travel bound on 231, in the favourable direction.
        allowance = (abs(p+q)*(f64(peak)+tolerance)+rhs)/abs(p)
        terms.append(dict(edge=pairs[idx,:2].tolist(),index=idx,
                          exact_bound=str(allowance if p>0 else -allowance),
                          kind="max" if p>0 else "min"))
    check({t["kind"] for t in terms}=={"min","max"},"not_opposed")
    constraints = {t["kind"]:F(t["exact_bound"]) for t in terms}
    gap = constraints["min"]-constraints["max"]
    return dict(original_status="iteration_limit", displacement="travel_207_minus_231_mm",
                terms=terms, lower=float(constraints["min"]),upper=float(constraints["max"]),
                positive_gap=bool(gap>0),exact_gap=str(gap),gap=float(gap))


if __name__=="__main__":
    root=Path(sys.argv[1])/"edge_001/graphs"
    index=read(root/"INDEX.json")["rows"]
    results={}
    for k,inputs in graphs():
        if index[k]["status"]=="iteration_limit":
            raw=(root/(k+".json")).read_bytes()
            check(sha256(raw).hexdigest()==index[k]["sha256"],"changed_score")
            results[k]=bounds(inputs)
    check(len(results)==2,"expected_two_controls")
    with Path(sys.argv[2]).open("x",encoding="ascii") as file:
        json.dump(dict(results=results,added_trials=0,added_iterations=0,post_hoc=True),
                  file,allow_nan=False,indent=2)
    print(json.dumps({k:[r["lower"],r["upper"],r["gap"]] for k,r in results.items()}))
