"""Deterministic, outcome-blind geometric preparation on six public scans.

No UVs are used. Shared XYZ indices are identified only within new untextured
specimens prior to registration. The originals are never edited.
"""
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import ensure_isolated, need, save, pin, hashed, sources_lock, loaded
from decode import bridge, get_mesh, summary
from obtain import entries


def candidates(key, v, faces, seed):
    """96 draws proportional to scanned area, before forming any pair."""
    a, b, d = v[faces].transpose(1, 0, 2)
    n = np.cross(b-a, d-a)
    w = np.linalg.norm(n, axis=1)
    need(np.min(w)>0, "degenerate input")
    n /= w[:, None]
    centres = (a+b+d)/3
    median = float(np.median(np.linalg.norm(b-a, axis=1)))
    offsets = (np.arange(96)+seed.random(96))/96
    cumulative = w.cumsum()
    draw = np.searchsorted(cumulative, cumulative[-1]*offsets)
    need(len(set(draw)) == len(draw), "repeat face")
    samples = []
    for i in draw:
        delta = centres-centres[i]
        dist2 = np.sum(delta*delta, axis=1)
        close = np.argpartition(dist2, 63)[:64]
        close = np.sort(close)
        length = float(np.median(np.concatenate([np.linalg.norm(u[close]-v0[close], axis=1)
                                                 for u,v0 in [(a,b),(b,d),(d,a)]])))
        need(length>0, "collapsed edges")
        angle = np.degrees(np.arccos(np.clip(n[close] @ n[i], -1., 1.)))
        score = float(np.quantile(angle, .9))
        samples.append((score, int(i), length, close))
    samples.sort(key=lambda p:(p[0],p[1]))
    selected, rows = [], []
    for sequence, rank in enumerate((15, 47, 79), 1):
        indices = sorted(range(96), key=lambda i:(abs(i-rank), i))
        index = next(i for i in indices if all(np.linalg.norm(centres[samples[i][1]]-centres[j])
                                               > 18*median for j in selected))
        score, face, edge, group = samples[index]
        selected.append(face)
        # Scan-local normal, only neighbours on the primary side contribute.
        near = group[n[group]@n[face]>.25]
        normal = w[near] @ n[near]
        normal = normal/np.linalg.norm(normal)
        origin = centres[face]
        u = np.cross(np.eye(3)[np.argmin(abs(normal))], normal)
        u /= np.linalg.norm(u)
        v0 = np.cross(normal, u)
        axes = np.stack([u, v0, normal])
        need(abs(np.linalg.det(axes)-1)<1e-10, "orientation")
        scale = 1.26/edge
        local = ((v-origin) @ axes.T)*scale
        centers = local[faces].mean(axis=1)
        chosen = np.flatnonzero((centers**2).sum(axis=1) < 25.5**2)
        keep, inv = np.unique(faces[chosen].ravel(), return_inverse=True)
        xmin = local[keep]
        # The model retains the ordered triangles. Only exact repeated positions
        # are merged. No remeshing, smoothing, fitted surface or hole filling.
        _, first, indices0 = np.unique(v[keep].astype('<f4'), axis=0, return_index=True, return_inverse=True)
        indices0 = indices0.reshape(-1)
        f = indices0[inv].reshape(-1,3).astype('<i4')
        xyz = (xmin[first]/1000).astype('<f4')
        need(np.array_equal(xyz[f], (local[faces[chosen]]/1000).astype('<f4')), "changed material corners")
        info = dict(source=key, site=sequence, raw_face=face, selected_quantile_index=index,
                    pose_origin=origin.tolist(), axes=axes.tolist(), scale_mm_per_unit=scale,
                    local_p90_degrees=score, programmed_rank=rank, source_vertices=len(keep),
                    exact_coincidences=int(len(keep)-len(first)), triangles=len(chosen), vertices=len(xyz),
                    unordered_repeats=len(f)-len(np.unique(np.sort(f, axis=1), axis=0)),
                    face_at_anchor=int(np.searchsorted(chosen,face)),
                    anchors_mm_separation_from_other_sites_min=18*median*scale,
                    geometry_sha256=hashed(xyz.tobytes()+f.tobytes()))
        rows.append((info, dict(xyz=xyz, faces=f, raw_faces=chosen.astype('<i4'),
                                raw_verts=keep[first].astype('<i4'))))
    return rows, [[i,score] for score,i,*_ in samples]


def main(binary, folder, dest):
    ensure_isolated()
    dest.mkdir(exist_ok=False)
    controls = [HERE/f for f in ("PLAN.md", "sources.json", "decode.py", "obtain.py", "paths.py", "specimens.py")]
    seed = 83046512
    prelock = save(dest/"START.json", dict(files=sources_lock(controls), seed=seed,
                    sources={k:pin(folder/(k+".glb")) for k in entries()}))
    dll = bridge(binary)
    records, sites = {}, {}
    for idx, name in enumerate(entries(), 1):
        xyz, faces = get_mesh(folder, name, dll)
        batches, sample = candidates(name, xyz.astype(float), faces, np.random.default_rng([seed, idx]))
        records[name] = dict(model=summary(xyz,faces), selection=sample)
        for item, data in batches:
            ident = "G%d%d" % (idx,item['site'])
            path = dest/(ident+".npz")
            with path.open("xb") as stream:
                np.savez_compressed(stream, **data)
            sites[ident] = dict(data=pin(path), **item)
            print(ident, name, item["raw_face"], round(item["local_p90_degrees"], 2),
                  len(data["xyz"]),len(data["faces"]),item["unordered_repeats"], flush=True)
    need(len(sites)==18)
    save(dest/"SITES.json", dict(plan=prelock, sites=sites, records=records))


if __name__ == '__main__':
    main(*(Path(x).resolve() for x in sys.argv[1:]))
