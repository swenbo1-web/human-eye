"""Check how a real foreground sample caused the second camera, using independent topology, rational planes and full-scene optical depth."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from patch_inputs import prior
from edge_certificate import candidate_geometry, dot, face_component, frame_sources, proof as original_proof, vec
from scope_optics import raster


def reached(eligible, adjacency, faces, seed):
    assert seed in eligible
    pending = [seed]
    seen = {seed}
    for row in pending:
        triangle = faces[row]
        for a, b in zip(triangle, triangle[1:] + triangle[:1]):
            neighbours = adjacency[tuple(sorted((a,b)))] & eligible
            pending.extend(neighbours - seen)
            seen.update(neighbours)
    return seen


def sample_pose(capture, facts, candidate):
    owners, sources, depths, _ = raster(capture, candidate['pose'])
    wanted = (facts['object']['object_index'], facts['primary_source_triangle_index'])
    positions, hits, foreground = set(), 0, Counter()
    for sample in candidate['samples']:
        y, x = sample['row'], sample['column']
        assert 0 <= y < owners.shape[0] and 0 <= x < owners.shape[1] and (y,x) not in positions
        positions.add((y,x))
        owner, source = int(owners[y,x]), int(sources[y,x])
        assert (sample['owner_object_index'], sample['owner_source_triangle_index']) == (
            owner if owner >= 0 else None, source if source >= 0 else None)
        if owner >= 0:
            assert abs(sample['depth_m'] - depths[y,x]) < 1e-9
            foreground[capture['meshes'][owner]['name']] += 1
        else:
            assert sample['depth_m'] is None
        assert sample['target_hit'] == ((owner, source) == wanted)
        hits += int(sample['target_hit'])
    assert hits == candidate['hits']
    return dict(hits=hits, probes=len(positions), owners_at_sampled_addresses=dict(foreground),
                full_scene_source_pixels=int(((owners == wanted[0]) & (sources == wanted[1])).sum()))


def proof(cap, prod):
    whole = prod.get('focus_occluder_edge')
    if not whole or 'patch_fallback' not in whole:
        baseline = original_proof(cap, prod)
        if not baseline:
            return None
        return dict(route='whole', initial_foreground=[c['name'] for c in baseline['source_components']],
                    selected=baseline['selected'], candidates=baseline['candidates'],
                    local_points=baseline['max_total_extra'], first_addresses=baseline['first_sampled_addresses'])

    facts = prod['facts']['focus']
    stage = prod['stages']['focus_view_direction_selection']
    work = prod['work']
    seeds = frame_sources(cap, prod, whole)
    patch = whole['patch_fallback']
    assert patch['schema'] == 'strict-forward-seed-patch-v1'
    assert patch['row_check_limit'] == 1024 and 0 <= patch['rows_checked'] <= 1024
    assert whole['support_checks'] == patch['support_checks'] <= whole['support_check_limit'] == 24576
    target_mesh = cap['meshes'][facts['object']['object_index']]
    target_face = target_mesh['faces'][facts['primary_source_triangle_index']]
    normal = vec(facts['front_normal_world'])
    target_plane = max(dot(normal, vec(target_mesh['vertices'][v])) for v in target_face)
    parents, eligible_rows, partial = {}, {}, {}
    used_rows = 0
    for index, rec in enumerate(whole['components']):
        if 'source_triangle_indices' not in rec:
            continue
        owner, seed = rec['object_index'], rec['seed_source_triangle_index']
        assert seeds[rec['frame_point_index']] == (owner, seed)
        mesh = cap['meshes'][owner]
        all_rows, adj = face_component(mesh['faces'], seed)
        assert set(rec['source_triangle_indices']) == all_rows and len(rec['source_triangle_indices']) == len(all_rows)
        parents[index] = all_rows, adj
        if rec['state'] == 'no_strict_axial_clearance' and used_rows + len(all_rows) <= patch['row_check_limit']:
            guards = Fraction(rec['axial_guard_exact'])
            h = {v: dot(normal, vec(mesh['vertices'][v])) - target_plane for row in all_rows for v in mesh['faces'][row]}
            assert min(h.values()) == Fraction(rec['axial_clearance_exact']) <= guards
            eligible_rows[index] = {row for row in all_rows if min(h[v] for v in mesh['faces'][row]) > guards}
            used_rows += len(all_rows)
    assert used_rows == patch['rows_checked']

    for index, local in enumerate(patch['components']):
        if local['state'] == 'row_limit':
            continue
        owner, seed = local['object_index'], local['seed_source_triangle_index']
        parent_idx = local['parent_component_index']
        parent = whole['components'][parent_idx]
        assert parent['state'] == 'no_strict_axial_clearance' and owner == parent['object_index']
        assert seeds[local['frame_point_index']] == (owner, seed)
        assert Fraction(local['target_plane_support_exact']) == target_plane
        assert Fraction(local['classification_guard_exact']) == Fraction(parent['axial_guard_exact'])
        mesh = cap['meshes'][owner]
        rows = reached(eligible_rows[parent_idx], parents[parent_idx][1], mesh['faces'], seed)
        assert rows == set(local['source_triangle_indices']) and len(rows) == len(local['source_triangle_indices'])
        assert rows < parents[parent_idx][0]
        partial[index] = rows

    evidence = {}
    counts = {}
    for label, section in [('whole', whole), ('patch', patch)]:
        counts[label] = 0
        for name, cand in section['candidates'].items():
            assert cand['pose']['name'] == name
            idx = cand['component_index']
            local = section['components'][idx]
            parent_idx = local['parent_component_index'] if label == 'patch' else idx
            rows = partial[idx] if label == 'patch' else parents[idx][0]
            geometry = candidate_geometry(cap, facts, section, local, cand, rows)
            edge = tuple(cand['edge_vertex_indices'])
            if label == 'patch':
                neighbours = parents[parent_idx][1][edge]
                assert set(cand['edge_incident_component_source_indices']) == neighbours
                assert set(cand['edge_incident_patch_source_indices']) == neighbours & rows
            optic = sample_pose(cap, facts, cand)
            counts[label] += optic['probes']
            evidence[name] = dict(**geometry, **optic, parent_rows=len(parents[parent_idx][0]),
                                  foreground_name=cap['meshes'][local['object_index']]['name'])
        assert section['nominated_directions'] == len(section['candidates'])
    assert len(evidence) <= 4 and patch['view_limit'] == 4 - len(whole['candidates'])
    earlier = whole['previous_local_samples']
    assert earlier == ((stage.get('rectangular_channel') or {}).get('localized_probe') or {}).get('samples_checked', 0)
    assert earlier + counts['whole'] == patch['previous_local_samples']
    assert counts['patch'] == patch['edge_local_samples'] == work['focus_occluder_patch_probe_samples']
    assert sum(counts.values()) == whole['edge_local_samples'] == work['focus_occluder_edge_probe_samples']
    total = earlier + sum(counts.values())
    assert total <= 64 and work['focus_total_probe_samples'] == work['focus_view_probe_samples'] + total
    chosen = whole.get('selected_candidate')
    if chosen:
        assert patch['state'] == whole['state'] == 'matched' and patch['selected_candidate'] == stage['chosen_candidate'] == chosen
        assert evidence[chosen]['hits'] >= 16
        assert prod['frames'][0]['pose'] == dict(patch['candidates'][chosen]['pose'], name='FOCUS')
    return dict(route='patch', initial_foreground=sorted({cap['meshes'][o]['name'] for o,_ in seeds.values()}),
                selected=chosen, candidates=evidence, first_addresses=len(whole['frame_points']), local_points=total,
                regular_probe_points=work['focus_view_probe_samples'], rows_checked=used_rows,
                retained_rows=[len(rows) for rows in partial.values()])


def controls(cap, p):
    actions = {}
    def attempt(name, alter):
        bad = deepcopy(p)
        alter(bad, bad['focus_occluder_edge'], bad['focus_occluder_edge']['patch_fallback'])
        try:
            proof(cap, bad)
        except (AssertionError, KeyError, ValueError, IndexError) as exc:
            actions[name] = type(exc).__name__
        else:
            raise AssertionError('accepted ' + name)
    def winner(s):
        return s['candidates'][s['selected_candidate']]
    attempt('source ordinal at the first foreground pixel', lambda d,w,s: w['frame_points'][0].update(owner_source_triangle_index=-1))
    attempt('patch assigned to another captured frame', lambda d,w,s: w['first_frame'].update(image_ref='unrelated'))
    attempt('missing an eligible connected face', lambda d,w,s: s['components'][0]['source_triangle_indices'].pop())
    def add_strut(d,w,s):
        c = s['components'][0]
        parent = w['components'][c['parent_component_index']]
        c['source_triangle_indices'].append(next(iter(set(parent['source_triangle_indices']) - set(c['source_triangle_indices']))))
    attempt('strut inserted into local patch', add_strut)
    attempt('guard changed without changing scene',lambda d,w,s: s['components'][0].update(classification_guard_exact='3'))
    attempt('incorrect supporting edge',lambda d,w,s: winner(s).update(edge_vertex_indices=[0,0]))
    attempt('edge from wrong current source face',lambda d,w,s: winner(s).update(edge_source_triangle_index=-1))
    attempt('wrong sparse depth at a claimed hit',lambda d,w,s: winner(s)['samples'][0].update(depth_m=-2))
    attempt('fake hit count',lambda d,w,s: winner(s).update(hits=100))
    attempt('budget undercount',lambda d,w,s: s.update(edge_local_samples=s['edge_local_samples']-1))
    return actions


def main():
    cases = {}
    for k in prior.read(HERE/'holdout_inputs/INDEX.json'):
        cap = prior.source(k,HERE)['capture']
        p = prior.read(HERE/'holdout_runs/B'/k/'PRODUCER.json')
        cases[k] = proof(cap,p)
    corr = controls(prior.source('p01w',HERE)['capture'], prior.read(HERE/'holdout_runs/B/p01w/PRODUCER.json'))
    prior.write(HERE/'PATCH_CERTIFICATES.json',dict(cases=cases, altered_evidence=corr))
    print('verified',len(cases),'altered',len(corr))

if __name__ == '__main__':
    main()
