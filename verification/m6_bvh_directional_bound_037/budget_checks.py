"""037 independent tiny interval, finite-arithmetic and ledger audits.

No candidate/product imports, native inputs, traversal, Blender or workload
timings. This is mathematical/control evidence, not a prototype budget proof.
"""
from __future__ import annotations
import hashlib,json,math,subprocess
from fractions import Fraction as Q
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
RAW=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/budget/revision_002')
PIN='6c93f2375d1073b33e721a168f1fcf610ac6dbdc'
def ref(path):
    p=Path(path).resolve();b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def interval(box,axis):
    lo,hi=box
    return (sum(n*(a if n>=0 else b)for a,b,n in zip(lo,hi,axis)),
            sum(n*(b if n>=0 else a)for a,b,n in zip(lo,hi,axis)))
def union(children,axis):
    values=[interval(c,axis)for c in children]
    return min(x[0]for x in values),max(x[1]for x in values)
def parent(children):
    return tuple(min(c[0][k]for c in children)for k in range(3)),tuple(max(c[1][k]for c in children)for k in range(3))
def gap(a,b):return max(a[0]-b[1],b[0]-a[1],0)
def cutoff(axis,best):
    norm=sum(n*n for n in axis);return math.isqrt((norm*best.numerator)//best.denominator)
def squared_box_gap(a,b):return sum(max(a[0][k]-b[1][k],b[0][k]-a[1][k],0)**2 for k in range(3))
def point_box(x):return x,x
class LocalLimit(ValueError):pass
def checked_add(a,b,cap=512):
    if max(abs(a).bit_length(),abs(b).bit_length())+1>cap:raise LocalLimit('addition_precheck')
    return a+b
def checked_mul(a,b,cap=512):
    if abs(a).bit_length()+abs(b).bit_length()>cap:raise LocalLimit('multiplication_precheck')
    return a*b
def checked_dot(point,axis):
    total=0
    for x,n in zip(point,axis):total=checked_add(total,checked_mul(x,n))
    return total
def run():
    tests=[]
    def check(name,condition,**evidence):
        assert condition,name;tests.append(dict(name=name,status='pass',**evidence))
    # Same-source-node partition has disjoint row membership, even if boxes overlap.
    left=[point_box((0,0,0)),point_box((2,2,0))];right=point_box((3,1,0));axis=(1,-1,0)
    child=union(left,axis);outer=interval(parent(left),axis);other=interval(right,axis);best=Q(3,2)
    check('strict_increment_beyond_parent_and_original_AABB',
        child==(0,0) and outer==(-2,2) and other==(2,2)
        and squared_box_gap(parent(left),right)==1 and not gap(outer,other)>cutoff(axis,best)
        and gap(child,other)>cutoff(axis,best),axis=axis,child=child,parent=outer,reference=other,
        best_squared=str(best),cutoff=cutoff(axis,best),actual_member_squared_min=2)
    for sign in (1,-1):
        n=tuple(sign*x for x in axis);a=union(left,n);b=interval(right,n)
        check('strict_sign_'+str(sign),gap(a,b)**2*best.denominator>sum(x*x for x in n)*best.numerator)
    equal=Q(2);g=gap(child,other)
    check('exact_equality_keeps_later_canonical_witness',not g>cutoff(axis,equal),gap=g,cutoff=cutoff(axis,equal),
        scope='only proves equality is not excluded; canonical triangle witness order is independent oracle responsibility')
    below=Q.from_float(math.nextafter(2.,-math.inf));above=Q.from_float(math.nextafter(2.,math.inf))
    check('one_ULP_strict_below_and_above',g>cutoff(axis,below) and not g>cutoff(axis,above),below=str(below),above=str(above))
    check('zero_closed_contact',gap((0,1),(1,2))==0 and not 0>cutoff(axis,Q(0)))
    # Deterministic small exhaustive endpoint/corner check, all8sign/octant choices.
    boxes=[((-3,-2,-1),(2,4,3)),((1,-5,0),(3,2,7))]
    count=0
    for n in ((x,y,z)for x in (-2,2)for y in (-1,1)for z in (-3,3)):
        u=union(boxes,n);p=interval(parent(boxes),n)
        for box in boxes:
            for point in ((x,y,z)for x in (box[0][0],box[1][0])for y in (box[0][1],box[1][1])for z in (box[0][2],box[1][2])):
                value=sum(a*b for a,b in zip(point,n));assert u[0]<=value<=u[1];count+=1
        assert p[0]<=u[0]<=u[1]<=p[1]
    check('all_child_corner_members_in_envelope',True,corner_checks=count)
    check('single_axis_parent_envelope_same',all(union(boxes,n)==interval(parent(boxes),n)for n in ((1,0,0),(-1,0,0),(0,7,0),(0,0,-2))))
    directions=((1,-1,0),(2,1,-3),(-2,3,4),(0,1,0))
    box_checks=0
    for a in [*boxes,*left,parent(left)]:
        for b in [*boxes,right,parent(boxes)]:
            for n in directions:
                g=gap(interval(a,n),interval(b,n))
                assert g*g<=sum(x*x for x in n)*squared_box_gap(a,b);box_checks+=1
    check('directional_AABB_bound_never_exceeds_Euclidean_AABB',True,exact_box_direction_checks=box_checks,
        implication='new strict node-envelope exclusion cannot directly remove baseline narrow/plane/leaf-projection calls inside its domain; eventual leaf-node original AABB rejects')
    # Exact integer equivalence, including noninteger squared cutoffs.
    comparisons=0
    for norm in range(1,18):
        for numerator in range(0,23):
            for denominator in range(1,9):
                c=math.isqrt((norm*numerator)//denominator)
                for g in range(0,19):assert (g>c)==(g*g*denominator>norm*numerator);comparisons+=1
    check('integer_cutoff_matches_cross_multiplication',True,comparisons=comparisons)
    # Existing512scratch guard permits this three-term sum and rejects larger locals.
    n=(2**127-1,)*3;x=(2**380-1,)*3
    value=checked_dot(x,n);check('finite_512_guard_positive',value==sum(a*b for a,b in zip(x,n))and value.bit_length()<=512,value_bits=value.bit_length())
    try:checked_dot((2**4095,0,0),n)
    except LocalLimit:limited=True
    else:limited=False
    check('original4096_domain_can_exceed_optional512',limited,required_behavior='local no-proof fallback; do not change original unknown/domain limits')
    # Abstract ledger counterexample, not a new solver/algorithm: local admission
    # affordability cannot prove dominance relative to the existing032 path.
    lost_nodes=6;baseline_credit=lost_nodes;new_credit=0
    eligible_old_proof_cost=5;old_strict_prune_floor=35
    baseline_spend=3*lost_nodes+eligible_old_proof_cost
    new_narrow_cost=old_strict_prune_floor
    check('local_credit_affordability_not_original032_dominance',
        new_credit<eligible_old_proof_cost<=baseline_credit and new_narrow_cost>baseline_spend,
        omitted_descendant_nodes=6,optimistic_new_proof_cost=0,lost_original_saved_bound_credits=6,
        baseline_node_work=18,later_fully_warm_original_032_admission=5,
        baseline_node_plus_later_proof_cost=23,counterfactual_later_narrow_floor=35,
        scope='abstract original operation/ledger illustration; not an asserted native geometry or timing claim')
    # Native node sets may nest; never add their descendant counts/times.
    outer=set(range(12));nested=set(range(3));sibling=set(range(12,17))
    check('shadow_native_domains_need_union',len(outer|nested|sibling)==17 and len(outer)+len(nested)+len(sibling)==20,
        naive=20,union=17,antichain=17)
    # Interleaved descendants are disjoint original events, not one wall span.
    descendant_intervals=[(0,2),(7,10)];unrelated_interval=(2,7)
    check('shadow_bounding_interval_includes_unrelated_work',sum(b-a for a,b in descendant_intervals)==5 and 10-0==10,
        exact_descendant_duration=5,bounding_duration=10,unrelated_duration=5)
    RAW.mkdir(parents=True,exist_ok=False)
    source=subprocess.check_output(['git','show',PIN+':human_eye_plugin/surface_proximity.py'],cwd=ROOT)
    (RAW/'032_surface_proximity.py').write_bytes(source)
    result=dict(schema='m6-037-independent-budget-math-v1',status='pass',tests=tests,source=ref(__file__),
        baseline_source=dict(git=PIN+':human_eye_plugin/surface_proximity.py',**ref(RAW/'032_surface_proximity.py')),
        production_budget_proved=False,stage2_admissibility='unproved; tests do not authorize a product prototype',
        workload_results_read=0,candidate_imports=0,product_calls=0,Blender_started=0,timed_workloads=0,
        interpretation='Mathematical interval/cutoff controls and counterexamples only; separate actual member/canonical oracle required')
    with (RAW/'RESULT.json').open('x',encoding='utf8',newline='\n')as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(ref(RAW/'RESULT.json')))
if __name__=='__main__':run()
