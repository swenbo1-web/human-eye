"""Freeze task-only public requests and their independently verified geometric meaning."""
from pathlib import Path
from fractions import Fraction
from itertools import combinations
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import task_geometry_truth as geom

REVIEW = HERE.parent
RAIL = '观察世界轴外包为2×2×0米的水平板，量测它与世界负X侧最近的一根外包为1×11×6米的导轨之间的表面间隙。'
VARIANT = '在水平板中，找出世界轴外包尺寸为2000×2000×0毫米的那块。观察它与世界负X侧外包为1000×11000×6000毫米的导轨之间最小的表面间隙。'
TEXT = {
    'rail_panel': RAIL,
    'rail_floor': '观察水平平板中实际投影占地面积最大的那块板，量测它与世界正X侧最近的一根导轨之间的间隙。导轨的世界轴外包尺寸为1×11×6米。',
    'rail_none': '观察世界轴外包为2×2×0米的水平板，查找它世界正X侧最近的外包为1×11×6米的导轨，量测两者的表面间隙。',
    'assembly_panel': geom.GOALS['assembly_panel']['text'],
    'rail_literal_square': geom.RAIL_GOAL,
}

def save(path, obj):
    with path.open('x', encoding='utf8', newline='\n') as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')

def request(text):
    return {'query': {'mode': 'active_observation'}, 'task_instruction': text, 'include_image': True, 'response_detail': 'full'}

def turn(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

def twice_area(poly):
    return sum((a[0]*b[1]-a[1]*b[0] for a,b in zip(poly, poly[1:] + poly[:1])), Fraction(0))

def clip(poly, a, b):
    out = []
    for start, end in zip(poly, poly[1:] + poly[:1]):
        f = turn(a, b, start)
        g = turn(a, b, end)
        if (f >= 0) != (g >= 0):
            t = f/(f-g)
            out.append(tuple(x+t*(y-x) for x,y in zip(start,end)))
        if g >= 0:
            out.append(end)
    return out

def occupied(mesh):
    vertices = [tuple(map(Fraction, v)) for v in mesh['vertices']]
    assert len({v[2] for v in vertices}) == 1
    triangles = [[vertices[i][:2] for i in face] for face in mesh['faces']]
    for tri in triangles:
        assert len(tri) == 3 and twice_area(tri) != 0
        if twice_area(tri) < 0:
            tri.reverse()
    for left, right in combinations(triangles, 2):
        intersection = list(left)
        for a,b in zip(right, right[1:] + right[:1]):
            intersection = clip(intersection, a, b)
        assert twice_area(intersection) == 0, 'source triangles overlap over positive area'
    return sum((twice_area(t)/2 for t in triangles), Fraction(0))

def main():
    cap = geom.get_rail()
    footprint = {}
    for m in cap['meshes']:
        _, _, d = geom.bounds(m)
        if d[2] == 0 and min(d[:2]) > 0:
            footprint[m['name']] = d[0]*d[1]
    material = {name: occupied(geom.mesh_by_name(cap, name)) for name in ('M05', 'M21')}
    assert material == {'M05':448, 'M21':Fraction(7,4)}
    assert footprint['M21'] == 4 and footprint['M05'] == 1024
    assert all(upper < 4 for n, upper in footprint.items() if n not in material)
    profile = dict(horizontal_positive_extents=len(footprint),
                   xy_box_area_m2={n:str(x) for n,x in footprint.items()},
                   verified_xy_material_m2={n:str(x) for n,x in material.items()},
                   pairwise_positive_triangle_overlaps=0,
                   literal_two_metre_filled_square_requires_area_m2='4',
                   notes='Measured M21 has an L-shaped material footprint. M05 is an open-centre rectangular ring. Other horizontal objects have projected bounding area below 4 m2.')
    save(HERE/'RAIL_SHAPES.json', profile)
    old = geom.read(REVIEW/'KNOWN_TASKS.json')
    explicit = geom.read(HERE/'EXPLICIT_BASELINE.json')
    known = {}
    for name, text in TEXT.items():
        if name == 'rail_literal_square':
            answer = dict(status='no_literal_square', clarification_acceptable=True)
        else:
            answer = old['truth'][name]
        known[name] = dict(asset=old['goals'].get(name,{'domain':'rail'})['domain'],
                           arguments=request(text), expected=answer)
        if name in explicit:
            assert explicit[name]['witness']['exact_squared_m2'] == answer['distance_squared_m2']
            known[name]['installed_explicit_control'] = explicit[name]
    save(REVIEW/'TASK_MATRIX.json', dict(cases=known, rail_shape_proof=profile,
         assets=old['asset_sha256'],rail_rx_sha256=old['rail_capture_rx_sha256'],
         assembly_capture_sha256=old['assembly_capture_sha256']))
    old_index = geom.read(HERE/'reserved/INDEX.json')
    new = HERE/'reserved_tasks'
    new.mkdir(exist_ok=False)
    index = {}
    for label, row in old_index.items():
        raw = HERE/'reserved'/(label+'.json')
        assert geom.sha(raw)==row['sha256']
        c = geom.read(raw)['capture']
        text = VARIANT if label=='role01' else RAIL
        args = request(text)
        target = new/(label+'.json')
        save(target, dict(capture=c,arguments=args))
        answer = row['truth']
        if label in explicit:
            assert explicit[label]['witness']['exact_squared_m2']==answer['distance_squared_m2']
        index[label] = dict(file_sha256=geom.sha(target),status=answer['status'],truth=answer,
                            explicit_control=explicit.get(label),source_before_refining_wording=row['sha256'])
    save(new/'INDEX.json',index)
    print('rail shape',material,'public',[(k,r['expected']['status']) for k,r in known.items()],
          'admin',[v['status'] for v in index.values()])

if __name__ == '__main__':
    main()
