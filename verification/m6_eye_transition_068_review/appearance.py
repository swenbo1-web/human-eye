"""Test appearance against stable, native first hits, including contrast across real mesh edges."""

import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068')
LAB = ROOT / 'appearance/factorial_001'
ARMS = ['g21_n21', 'g21_n22', 'g22_n21', 'g22_n22', 'repeat_g21_n21']


def read(path):
    return json.loads(path.read_bytes())


def adjacency(polygons):
    owners = defaultdict(list)
    for face, vertices in enumerate(polygons):
        for a, b in zip(vertices, vertices[1:] + vertices[:1]):
            owners[tuple(sorted((a, b)))].append(face)
    count = len(polygons)
    return np.array(sorted(min(f)*count + max(f) for f in owners.values() if len(f) == 2 and f[0] != f[1]))


def edge_contrast(hits, mask, edges, images, material):
    count = len(material)
    parts = {arm: [] for arm in ARMS}
    native_edges = []
    for axis in [0, 1]:
        earlier = [slice(None), slice(None)]
        later = earlier.copy()
        earlier[axis], later[axis] = slice(None, -1), slice(1, None)
        a, b = tuple(earlier), tuple(later)
        lo, hi = np.minimum(hits[a], hits[b]), np.maximum(hits[a], hits[b])
        ids = lo.astype(np.int64)*count + hi
        keep = mask[a] & mask[b] & (lo != hi) & np.isin(ids, edges)
        keep &= material[lo.clip(0)] == material[hi.clip(0)]
        native_edges.extend(ids[keep].tolist())
        for arm, pixels in images.items():
            parts[arm].append(np.abs(pixels[a]-pixels[b]).max(axis=-1)[keep])
    values = {arm: np.concatenate(samples) for arm, samples in parts.items()}
    assert np.array_equal(values['g21_n21'], values['repeat_g21_n21'])
    return {'pixel_pairs': len(native_edges), 'native_edges': len(set(native_edges)),
            'max_rgb_step_dn': {arm: {'mean': float(v.mean()), 'p90': float(np.quantile(v, .9)),
                                    'at_least_4': int((v>=4).sum())} for arm,v in values.items() if len(v)}}


def main():
    settings = read(LAB/'FROZEN.json')['recipe']
    original, swapped = [read(LAB/arm/'ACTUAL.json') for arm in ['g21_n21','g22_n21']]
    z = np.load(LAB/'read_v21/NATIVE.npz')
    vertices = z['corners'].tolist()
    polygons = [vertices[s:s+n] for s,n in zip(z['start'], z['total'])]
    edges = adjacency(polygons)
    eligible = set(settings['transition_ids']) - set(settings['lid_ids']) - set(settings['contralateral_ids'])
    permitted = np.array([set(p).issubset(eligible) for p in polygons])
    hard_lid = np.array([set(p).issubset(settings['lid_ids']) for p in polygons])
    material = z['slots']
    rings = {}
    for label, anchor in settings['anchors'].items():
        seed = set(z['faces'][anchor['triangle']])
        rings[label] = [n for n, vs in enumerate(polygons) if seed.intersection(vs)]
    records = {}
    for view, camera in settings['views'].items():
        info = original['rays'][view]
        rect = info['query_box']
        assert rect == swapped['rays'][view]['query_box']
        x0,y0,x1,y1 = rect
        y,x = np.mgrid[y0:y1,x0:x1]
        images = {}
        for arm in ARMS:
            with Image.open(LAB/arm/f'{view}.png') as im:
                images[arm] = np.array(im.convert('RGB').crop(rect), dtype=np.int16)
        assert np.array_equal(images['g21_n21'], images['repeat_g21_n21'])
        hits, alt = [np.load(LAB/arm/f'{view}_polygons.npy') for arm in ['g21_n21','g22_n21']]
        common = (hits>=0) & (hits==alt) & np.isin(material[hits.clip(0)],settings['skin_slots'])
        samples = {}
        for label, neighbors in rings.items():
            px,py = info['hits'][label]['pixel']
            radius = 2*settings['size'] / (camera['scale']*1000)
            mask = common & np.isin(hits, neighbors) & ((x+.5-px)**2+(y+.5-py)**2<=radius**2)
            visible = hits[mask]
            rgb = {arm: np.abs(v-images['g21_n21']).max(axis=-1)[mask] for arm,v in images.items()}
            samples[label] = {'pixels': int(mask.sum()),'all_face_vertices_in_geometric_transition': int(permitted[visible].sum()),
                              'all_face_vertices_in_hard_lid': int(hard_lid[visible].sum()),
                              'rgb_diff_at_least_3': {arm: int((delta>=3).sum()) for arm,delta in rgb.items()},
                              'paired_edge_contrast': edge_contrast(hits, mask, edges, images, material)}
        records[view] = samples
    out = {'method': 'Same native first polygon under both geometries inside the registered 2 mm disk and corner-incident polygon ring. Exploratory contrast uses horizontal/vertical native-resolution pixel pairs crossing a manifold polygon edge in that disk. Numerical values use maximum absolute RGB channel in 8-bit codes. No aesthetic rating.', 'views': records}
    (HERE/'APPEARANCE.json').write_text(json.dumps(out, indent=2)+'\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
