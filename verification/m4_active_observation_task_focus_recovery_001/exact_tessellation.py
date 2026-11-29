"""Independently prove the disclosed subdivisions cover exactly each prior rail face."""
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import capture_contract as stock

PRIOR = 'M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001'
PLAN_SHA = 'a7b4e276292b37e0375541afea52883423c886eeb1e6b2e006466ae79bed20a4'
CUSTODY_SHA = '7289ed8ffe5aad39f07e6b444579ace2d81b97a9b5aa385eb0551d7a5ac00acc'
ORIGINAL_CAPTURE_SHA = '621dd1793e6ed4e30bb8e8d58e305f4ca87c5e1eb06acea467bf517913e6bc6c'
VARIANTS = {'M21':'floor_with_tessellated_l_plate', 'M05':'floor_with_tessellated_ring'}


def verified(record):
    path = Path(record['path']).resolve(strict=True)
    stock.require(stock.pin(path) == record, 'sealed_file_changed/'+str(path))
    return path


def area2(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def sides(triangle):
    return zip(triangle, (*triangle[1:],triangle[0]), strict=True)


def separated(a, b):
    return any(all(area2(u, v, x) <= 0 for x in candidate)
               for boundary, candidate in ((a,b),(b,a)) for u,v in sides(boundary))


def proof(original, derived):
    p, q = original['vertices'], derived['vertices']
    # Native audited coordinates are dyadic binary64. A common integer grid
    # preserves each side test and signed double area exactly.
    denominator = max(float(x).as_integer_ratio()[1] for v in (*p,*q) for x in v)
    def integer(v):
        coords = [float(x).as_integer_ratio() for x in v]
        return tuple(n * (denominator//d) for n,d in coords)
    p, q = (list(map(integer, v)) for v in (p,q))
    assert len({v[2] for v in (*p,*q)}) == 1
    assert q[:len(p)] == p
    af, bf = original['faces'], derived['faces']
    assert len(bf) == 64 * len(af)
    children = []
    total = 0
    overlap_tests = 0
    for i,row in enumerate(af):
        basis = tuple(p[v] for v in row)
        parent = area2(*basis)
        assert parent > 0
        head, tail = 64*i,64*(i+1)
        part = [tuple(q[v] for v in face) for face in bf[head:tail]]
        signed = [area2(*child) for child in part]
        assert all(a>0 for a in signed) and sum(signed) == parent
        assert all(area2(u,v,x)>=0 for child in part for x in child for u,v in sides(basis))
        for left,right in combinations(part,2):
            assert separated(left,right)
            overlap_tests+=1
        children.append({'parent_row':i,'ordered_child_row_range':[head,tail],
                         'exact_area_m2':str(Fraction(parent,2*denominator**2))})
        total += parent
    # All cross-parent combinations inherit the disjoint interiors of the
    # unchanged original surface partition.
    basis = [tuple(p[v] for v in face) for face in af]
    assert all(separated(a,b) for a,b in combinations(basis,2))
    bounds = [(min(v[i] for v in q),max(v[i] for v in q)) for i in (0,1)]
    area = str(Fraction(total,2*denominator**2))
    aabb = str(Fraction((bounds[0][1]-bounds[0][0])*(bounds[1][1]-bounds[1][0]),denominator**2))
    return {'original_rows':len(af),'dense_rows':len(bf),'common_dyadic_denominator':denominator,
            'exact_xy_material_union_m2':area,'xy_aabb_m2':aabb,
            'checked_same_parent_positive_overlap_pairs':overlap_tests,'positive_overlap_pairs':0,
            'parent_child_rows':children,'child_vertex_face_edge_sha256':stock.digest(
                {k:derived[k] for k in ('vertices','faces','edges')})}


def source_inputs(root):
    p = root/'preflight'
    a = root.parent/PRIOR
    root_plan = stock.pinned(p/'ADMIN_PLAN.md',PLAN_SHA)
    admission = stock.pin(p/'ADMIN_ADMISSION.json')
    admin = stock.read(verified(admission))
    assert admin['plan_sha256'] == PLAN_SHA
    original = stock.pinned(a/'slots/rail_B/input.blend',admin['original_assets']['rail'])
    capture = stock.pinned(a/'slots/rail_B/initial_capture.json',ORIGINAL_CAPTURE_SHA)
    close_pin = stock.pin(a/'slots/rail_B/HOST_CLOSED.json')
    close = stock.read(verified(close_pin))
    assert close['raw_host_geometry_unchanged'] and close['initial'] == capture
    custody = stock.pinned(a/'preflight/INSTALL_CUSTODY.json',CUSTODY_SHA)
    installed = stock.read(verified(custody))
    assert installed['candidate_commit']==admin['product']['commit']
    files = {}
    for label,row in admin['disclosed_cases'].items():
        files[label]=stock.pinned(root/'review/disclosed_inputs'/row['file'],row['sha256'])
    return dict(plan=root_plan,admission=admission,asset=original,original_capture=capture,
                original_closure=close_pin,baseline=custody,disclosed=files)


def expected(root):
    from copy import deepcopy
    pins = source_inputs(root)
    original = stock.read(verified(pins['original_capture']))
    combined = deepcopy(original)
    proof_rows = {}
    disclosed = pins['disclosed']
    def note(name):
        return stock.read(verified(disclosed[name]))
    for object_name,label in VARIANTS.items():
        variation = note(label)['capture']
        assert stock.stock_order(original) == stock.stock_order(variation)
        changes=[]
        for i,(old,variant) in enumerate(zip(original['meshes'],variation['meshes'],strict=True)):
            if old == variant:
                continue
            assert variant['name'] == old['name'] == object_name
            assert {k for k in old if old[k]!=variant[k]}=={'vertices','faces','edges'}
            proof_rows[object_name]=proof(old,variant)
            changes.append(i)
            combined['meshes'][i]=variant
        assert len(changes)==1
    args = note(VARIANTS['M05'])['arguments']
    assert args == note(VARIANTS['M21'])['arguments']
    assert proof_rows['M21']['exact_xy_material_union_m2']=='7/4' and proof_rows['M21']['xy_aabb_m2']=='4'
    assert proof_rows['M05']['exact_xy_material_union_m2']=='448' and proof_rows['M05']['xy_aabb_m2']=='1024'
    return pins, original, combined, {'original':note('role01')['arguments'],'dense':args}, proof_rows


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve(strict=True)
    pins,original,combined,arguments,proof_rows=expected(root)
    print({k:(p['original_rows'],p['dense_rows'],p['exact_xy_material_union_m2']) for k,p in proof_rows.items()})
