"""Resolve a restricted geometric instruction on one current world capture."""
from fractions import Fraction
import re
import unicodedata

from .active_observation import bounds, bounds_overlap, signed_area
from .active_observation_images import _meshes_from_objects
from .surface_proximity import _rank_surface_results
from .task_query import _surface_pair_measurement


_TEXT_BYTES = 1024
_REFERENCE_LIMIT = 32
_CANDIDATE_ROWS = 12
_FOOTPRINT_FACES = 4096
_FOOTPRINT_CHECKS = 8192
_FOOTPRINT_CELLS = 256
_NUMBER = r'(?:[0-9]{1,12}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})'
_LENGTH = rf'{_NUMBER}(?:mm|m)?'
_DIMENSIONS = rf'{_LENGTH}×{_LENGTH}×{_LENGTH}'
_BOX_WORD = r'(?:世界轴(?:向)?|世界)?(?:外包(?:盒|围盒)?|包围盒|aabb)(?:尺寸|大小)?(?:为|是|等于|=|:)?'
_PLATE = r'(?:水平)?(?:平板|板件|板)'
_PART = r'(?:导轨|构件|部件|零件|模块|板件|参照件|参考件|物体|对象)'
_ACT = r'(?:观察|观测|查看|检查|查找|找出|选择|测量|量测|计算|寻找|确定)'
_NEAREST = r'(?:最近|最靠近|最接近)'
_MEASURE = r'(?:表面(?:最短)?(?:间隙|距离)|(?:最短|最近)?距离|间隙)'
_SIDE = re.compile(r'(?:世界(?:轴(?:向)?)?)?(?:(正|负|[+-])([xyz])|([xyz])(?:轴)?(正|负|[+-]))'
                   r'(?:轴)?(?:一侧|侧|方向|边)(?:上)?')


def _length(text):
    parsed = re.fullmatch(rf'({_NUMBER})(mm|m)?', text)
    return (Fraction(parsed[1]), parsed[2]) if parsed else (None, None)


def _length_in_metres(text):
    number, unit = _length(text)
    return None if unit is None else number / (1000 if unit == 'mm' else 1)


def _dimensions(text):
    lengths = [_length(value) for value in text.split('×')]
    explicit = {unit for _, unit in lengths if unit}
    if not explicit or len(explicit) > 1 and any(unit is None for _, unit in lengths):
        return None
    default = next(iter(explicit)) if len(explicit) == 1 else None
    return tuple(number / (1000 if (unit or default) == 'mm' else 1) for number, unit in lengths)


def parse_task_focus(instruction):
    """A fully consumed geometric grammar, with no names or inferred roles."""
    if len(instruction.encode('utf8')) > _TEXT_BYTES:
        return None
    text = unicodedata.normalize('NFKC', instruction).lower()
    text = re.sub(r'\s+', '', text).translate(str.maketrans({'。':'.','；':';','，':',','−':'-','*':'×'}))
    for source, replacement in (('世界坐标系', '世界'), ('世界坐标', '世界'), ('毫米','mm'), ('米','m')):
        text = text.replace(source, replacement)
    text = re.sub(r'(?<=[0-9m])x(?=[0-9.])', '×', text)
    text = text.strip('.,;')
    tolerance = Fraction(0)
    tolerance_clauses = list(re.finditer(rf'(?:^|[,.;])(?:尺寸)?(?:容差|公差|允差)(?:为|是|=|:)?±?({_LENGTH})(?=$|[,.;])', text))
    if len(tolerance_clauses) > 1:
        return None
    if tolerance_clauses:
        part, = tolerance_clauses
        tolerance = _length_in_metres(part[1])
        if tolerance is None:
            return None
        text = (text[:part.start()] + text[part.end():]).strip('.,;')
    sides = list(_SIDE.finditer(text))
    if len(sides) != 1 or len(re.findall(_NEAREST, text)) != 1:
        return None
    side, = sides
    before = text[:side.start()]
    after = text[side.end():]
    before = re.sub(rf'^(?:请|先|请先)?{_ACT}(?:一下)?(?:世界(?:中|里|下))?', '', before, count=1)
    before = re.sub(rf'[,.;]*(?:(?:并|再|然后)?{_ACT})?(?:(?:它|其|该板|这块板|此板)(?:与|和|及)?'
                    rf'|(?:与|和|及)(?:它|其|该板|这块板|此板)?)?'
                    rf'(?:{_NEAREST}(?:的)?(?:一根|一个|一件)?)?$', '', before, count=1)
    square = re.fullmatch(rf'(?:边长(?:为|是|=)?({_LENGTH})的水平正方形(?:板|板件)'
                          rf'|水平正方形(?:板|板件)(?:的)?边长(?:为|是|=)?({_LENGTH}))', before)
    if square:
        side_m = _length_in_metres(square[1] or square[2])
        if side_m is None or side_m <= 0:
            return None
        focal = dict(criterion='filled_horizontal_square', side_m=str(side_m))
    elif re.fullmatch(r'(?:水平(?:平板|板(?:件)?)(?:中|里)(?:实际|真实)?(?:xy)?投影(?:占地)?(?:面积)?最大(?:的)?(?:那块|一块)?(?:水平)?(?:板|板件)'
                       r'|(?:实际|真实)?(?:xy)?投影(?:占地)?(?:面积)?最大(?:的)?(?:那块|一块)?水平(?:平板|板(?:件)?))', before):
        focal = dict(criterion='largest_horizontal_projected_area')
    else:
        first = re.fullmatch(rf'{_BOX_WORD}({_DIMENSIONS})(?:的)?({_PLATE})', before)
        last = re.fullmatch(rf'({_PLATE})(?:的)?{_BOX_WORD}({_DIMENSIONS})', before)
        if first is None and last is None:
            return None
        numbers, noun = (first[1], first[2]) if first else (last[2], last[1])
        dims = _dimensions(numbers)
        if dims is None:
            return None
        focal = dict(criterion='world_aabb_dimensions', dimensions_m=list(map(str, dims)),
                     horizontal=noun.startswith('水平'))

    after = re.sub(rf'^(?:的)?(?:{_NEAREST})?(?:的)?(?:一根|一个|一件)?', '', after, count=1)
    after = re.sub(rf'(?:[,.;](?:并|再)?{_ACT}(?:两者|它们)(?:的)?|(?:之间)?的){_MEASURE}$', '', after, count=1)
    ref_first = re.fullmatch(rf'(?:{_BOX_WORD})?({_DIMENSIONS})(?:的)?{_PART}', after)
    ref_last = re.fullmatch(rf'{_PART}(?:的)?{_BOX_WORD}({_DIMENSIONS})', after)
    ref_separate = re.fullmatch(rf'{_PART}(?:之间的|的){_MEASURE}[,.;]{_PART}(?:的)?{_BOX_WORD}({_DIMENSIONS})', after)
    ref = ref_first or ref_last or ref_separate
    ref_dims = _dimensions(ref[1]) if ref else None
    if ref_dims is None:
        return None
    pole = side[1] or side[4]
    return dict(focal=focal, reference=dict(dimensions_m=list(map(str, ref_dims)),
        axis=(side[2] or side[3]).upper(), side='negative' if pole in ('-', '负') else 'positive',
        ranking='whole_object_surface_proximity'), dimension_tolerance_m=str(tolerance))


def _role(status, rows=(), selected=None, **fields):
    return dict(status=status, candidate_count=len(rows), candidates=list(rows[:_CANDIDATE_ROWS]),
                selected=selected, **fields)


def task_focus_resolution(spec=None, binding=None, ordered_sha=None):
    result = dict(schema='active-task-focus-v1', status='unknown', reason='unsupported_instruction',
                  focal=_role('not_evaluated'), reference=_role('not_evaluated'))
    if spec is not None:
        result['constraints'] = spec
    if binding is not None:
        result['binding'] = {key: binding[key] for key in
            ('capture_state', 'document_epoch', 'scene_revision', 'source_binding_sha256')}
        result['binding']['ordered_geometry_sha256'] = ordered_sha
    return result


def task_focus_unknown(resolution, binding=None):
    return {'result_kind': 'active_observation', 'observation_status': 'task_focus_unresolved',
            'status': 'unknown', 'facts': {'task_focus': resolution}, 'frames': [], 'constructed_frames': [],
            'read_only': True, 'execution_authority': False,
            'work': {'raster_attempts': 0, 'raster_completed': 0}, 'stages': {},
            **({'binding': binding} if binding is not None else {})}


class _FootprintLimit(Exception):
    pass


def _projected_union(mesh, work, check_budget):
    from .observation_focus import _side_channel_subtract, _SideChannelLimit

    if work['footprint_source_faces'] + len(mesh['faces']) > _FOOTPRINT_FACES:
        raise _FootprintLimit
    points = {}
    occupied = []
    for indices in mesh['faces']:
        check_budget('task_focus_projected_face')
        work['footprint_source_faces'] += 1
        for index in indices:
            if index not in points:
                points[index] = tuple(map(Fraction, mesh['vertices'][index][:2]))
        triangle = tuple(points[i] for i in indices)
        area = signed_area(triangle)
        if not area:
            continue
        fragments = [triangle if area > 0 else triangle[::-1]]
        for previous in occupied:
            remaining = []
            extent = bounds(previous)
            for fragment in fragments:
                check_budget('task_focus_projected_union')
                if work['footprint_clip_checks'] >= _FOOTPRINT_CHECKS:
                    raise _FootprintLimit
                work['footprint_clip_checks'] += 1
                if bounds_overlap(extent, bounds(fragment)):
                    try:
                        remaining.extend(_side_channel_subtract(fragment, previous))
                    except _SideChannelLimit as error:
                        raise _FootprintLimit from error
                else:
                    remaining.append(fragment)
                if len(remaining) + len(occupied) > _FOOTPRINT_CELLS:
                    raise _FootprintLimit
            fragments = remaining
            if not fragments:
                break
        occupied.extend(fragments)
        if len(occupied) > _FOOTPRINT_CELLS:
            raise _FootprintLimit
    return sum(map(signed_area, occupied))


def _turn(a, b, c):
    return (b[0]-a[0]) * (c[1]-a[1]) - (b[1]-a[1]) * (c[0]-a[0])


def _horizontal_surface(mesh, work, check_budget):
    z = mesh['vertices'][mesh['faces'][0][0]][2]
    for face in mesh['faces']:
        check_budget('task_focus_horizontal_surface')
        if work['horizontal_source_faces'] >= _FOOTPRINT_FACES:
            raise _FootprintLimit
        work['horizontal_source_faces'] += 1
        if any(mesh['vertices'][i][2] != z for i in face):
            return False
    return True


def _square_hull_area(mesh, side, tolerance, work, check_budget):
    if work['square_hull_source_faces'] + len(mesh['faces']) > _FOOTPRINT_FACES:
        raise _FootprintLimit
    points = set()
    for face in mesh['faces']:
        check_budget('task_focus_square_hull')
        work['square_hull_source_faces'] += 1
        triangle = [tuple(map(Fraction, mesh['vertices'][i][:2])) for i in face]
        if signed_area(triangle):
            points.update(triangle)
    points = sorted(points)

    def hull_half(rows):
        hull = []
        for p in rows:
            while len(hull) >= 2 and _turn(hull[-2], hull[-1], p) <= 0:
                hull.pop()
            hull.append(p)
        return hull[:-1]
    hull = hull_half(points) + hull_half(reversed(points))
    if len(hull) != 4:
        return None
    edges = [(b[0]-a[0], b[1]-a[1]) for a,b in zip(hull, hull[1:]+hull[:1], strict=True)]
    squares = [sum(x*x for x in e) for e in edges]
    if (len(set(squares)) != 1 or not max(Fraction(0), side-tolerance)**2 <= squares[0] <= (side+tolerance)**2
            or any(a[0]*b[0]+a[1]*b[1] for a,b in zip(edges,edges[1:]+edges[:1], strict=True))):
        return None
    return squares[0]


def _box(mesh):
    # Extrema of the current evaluated world coordinates, before exact subtraction.
    xyz = zip(*mesh['vertices'], strict=True)
    return tuple((Fraction(min(axis)), Fraction(max(axis))) for axis in xyz)


def _size(box):
    return tuple(high-low for low,high in box)


def _matches(actual, requested, tolerance):
    return all(abs(a-Fraction(b)) <= tolerance for a,b in zip(actual,requested,strict=True))


def _object_mesh(capture, binding, index):
    row = capture['meshes'][index]
    obj = binding['objects'][index]
    mesh, = _meshes_from_objects(((row['vertices'], row['faces'],
                                  (obj['host_id'], obj['instance_id']), obj['object_name']),))
    return mesh


def _exact_squared(result):
    n, d, e = result['_exact_distance_sq']
    return str(Fraction(n << e, d) if e >= 0 else Fraction(n, d << -e))


def _rounded(value):
    try:
        return float(value)
    except OverflowError:
        return None


def resolve_task_focus(capture, spec, binding, display, ordered_sha, cache, check_budget):
    """Return public role evidence plus the already computed winning surface witness."""
    result = task_focus_resolution(spec, binding, ordered_sha)
    work = dict(footprint_source_faces=0, footprint_clip_checks=0, square_hull_source_faces=0,
                horizontal_source_faces=0,
                surface_pair_count=0, surface_pair_cache_hits=0)
    if binding['capture_state'] is None or display.get('status') != 'captured':
        result['reason'] = 'current_role_scope_unavailable'
        return result, None, work
    boxes = []
    for mesh in capture['meshes']:
        check_budget('task_focus_world_bounds')
        boxes.append(_box(mesh))
    tolerance = Fraction(spec['dimension_tolerance_m'])
    rule = spec['focal']
    mode = rule['criterion']
    candidates, ranks = [], {}
    for i, (mesh, box, obj) in enumerate(zip(capture['meshes'], boxes, binding['objects'], strict=True)):
        check_budget('task_focus_focal_candidate')
        # The focal role is an observation target. Hidden meshes may still
        # qualify as complete geometric references.
        if display['participation_mask'][i] is not True:
            continue
        dims = _size(box)
        if mode == 'world_aabb_dimensions' and rule['horizontal']:
            if dims[2] != 0 or min(dims[:2]) <= 0:
                continue
        row = dict(obj, dimensions_m=list(map(_rounded, dims)))
        if mode == 'world_aabb_dimensions':
            if not _matches(dims, rule['dimensions_m'], tolerance):
                continue
        else:
            expected = None
            try:
                if dims[2] != 0 and not _horizontal_surface(mesh, work, check_budget):
                    continue
                if mode == 'filled_horizontal_square':
                    expected = _square_hull_area(mesh, Fraction(rule['side_m']), tolerance, work, check_budget)
                    if expected is None:
                        continue
                area = _projected_union(mesh, work, check_budget)
            except _FootprintLimit:
                result.update(reason='projected_footprint_budget', focal=_role('unknown', candidates))
                return result, None, work
            if not area or expected is not None and area != expected:
                continue
            row['projected_area_m2'] = _rounded(area)
            row['projected_area_m2_exact'] = str(area)
            ranks[i] = area
        candidates.append(row)
    if mode == 'largest_horizontal_projected_area' and ranks:
        highest = max(ranks.values())
        winners = [r for r in candidates if ranks[r['object_index']] == highest]
    else:
        winners = candidates
    if len(winners) != 1:
        reason = 'ambiguous_focal' if winners else 'unmatched_focal'
        missing = {'reason': 'no_literal_square'} if not winners and mode == 'filled_horizontal_square' else {}
        result.update(reason=reason, focal=_role('ambiguous' if winners else 'unmatched', candidates,
            tied_object_indices=[row['object_index'] for row in winners][:_CANDIDATE_ROWS], **missing))
        return result, None, work
    target, = winners
    target_index = target['object_index']
    result['focal'] = _role('resolved', candidates, target)
    rule = spec['reference']
    axis = 'XYZ'.index(rule['axis'])
    positive = rule['side'] == 'positive'
    focal_box = boxes[target_index]
    refs = []
    for i, box in enumerate(boxes):
        check_budget('task_focus_reference_candidate')
        lo, hi = box[axis]
        separated = lo > focal_box[axis][1] if positive else hi < focal_box[axis][0]
        dims = _size(box)
        if i != target_index and separated and _matches(dims, rule['dimensions_m'], tolerance):
            lower = sum(max(Fraction(0), a0-b1, b0-a1)**2 for (a0,a1),(b0,b1) in zip(focal_box,box,strict=True))
            refs.append(dict(binding['objects'][i], dimensions_m=[float(x) for x in dims],
                             aabb_lower_squared_m2=str(lower)))
    if not refs or len(refs) > _REFERENCE_LIMIT:
        result.update(reason='reference_candidate_budget' if refs else 'unmatched_reference',
                      reference=_role('unknown' if refs else 'unmatched', refs))
        return result, None, work
    focal_mesh = _object_mesh(capture, binding, target_index)
    measurements = {}
    mesh_cache = {'__sealed_query_meshes__': True}
    witness_capture = {key: result['binding'][key] for key in
                       ('document_epoch', 'capture_state', 'ordered_geometry_sha256')}
    for row in refs:
        check_budget('task_focus_reference_measurement')
        diagnostics = {}
        measures = _surface_pair_measurement(focal_mesh, _object_mesh(capture, binding, row['object_index']),
            cache, check_budget, source=capture['source'], diagnostics=diagnostics, retain_exact_rank=True,
            witness_capture=witness_capture, _mesh_cache=mesh_cache)
        work['surface_pair_count'] += diagnostics['surface_pair_count']
        work['surface_pair_cache_hits'] += int(diagnostics['surface_pair_cache_hit'])
        measurements[row['object_index']] = measures
    ranked = _rank_surface_results(measurements, check_budget)
    for row in refs:
        i = row['object_index']
        if i in ranked['unresolved']:
            row.update(status='unknown', reason=ranked['unresolved'][i])
        else:
            row.update(status='measured', distance_m=measurements[i]['distance_m'],
                       exact_squared_m2=_exact_squared(measurements[i]))
    groups = ranked['ordered_object_id_groups']
    if ranked['unresolved'] or not groups:
        result.update(reason='reference_surface_rank_unavailable', reference=_role('unknown', refs))
        return result, None, work
    best = groups[0]
    if len(best) != 1:
        result.update(reason='ambiguous_reference', reference=_role('ambiguous', refs,
                                                                   tied_object_indices=best[:_CANDIDATE_ROWS]))
        return result, None, work
    ref, = (row for row in refs if row['object_index'] == best[0])
    result.update(status='resolved', reason=None, reference=_role('resolved', refs, ref))
    return result, measurements[best[0]], work
