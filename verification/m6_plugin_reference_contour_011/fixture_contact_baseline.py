"""Bind pre-existing healthy cloth-contact facts to the frozen native source."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

from fixture_prepare import REG, pin, read, save


def stable(faces, polygons, row):
    return int(polygons[row]), tuple(sorted(int(v) for v in faces[row]))


def key_of(faces, polygons, ids):
    return tuple(sorted(stable(faces, polygons, row) for row in ids))


def ledger(truth_path):
    truth_path = Path(truth_path)
    truth = read(truth_path)
    evidence = read(truth["native_contact_proof"]["path"])
    assert evidence["before"]["scan_complete"] and evidence["after"]["scan_complete"]
    archived = REG.with_name("arrays.npz")
    names = ("Yanyite_SkinRegion","Yanyite_ClothRegion")
    normal = next(slot for slot in truth["slots"].values() if not slot["changed"] and not slot["clutter"])
    with np.load(normal["fixture_native"]["path"]) as native, np.load(archived) as masks:
        for left,right in (("local","co"),("world","world"),("loops","loops"),("polys","polygons"),("edges","edges")):
            assert np.array_equal(native[left],masks["m0_"+right]), left
        faces, polygons = native["triangles"], native["polygon_ids"]
        damaged = {tuple(row["pair"]) for row in evidence["after"]["intersections"]}
        known = []
        for row in evidence["before"]["intersections"]:
            pair = row["pair"]
            surfaces = []
            for face in pair:
                poly = native["polys"][polygons[face]]
                offsets = slice(poly[0],poly[0]+poly[1])
                values = [masks["m0_mask_"+name][offsets] for name in names]
                shares = {name:float(np.mean(v)) for name,v in zip(names,values,strict=True)}
                surfaces.append(shares)
            cloth_pair = all(s[names[1]]>s[names[0]] for s in surfaces)
            known.append(dict(key=key_of(faces, polygons, pair), source_triangles=pair,
                              relation=row["relation"], visible_surface_region_means=surfaces,
                              both_predominantly_cloth=cloth_pair, retained_after_fixture_distortion=tuple(pair) in damaged))
    return save(truth_path.with_name("HEALTHY_CONTACT_BASELINE.json"),
        dict(status="sealed_before_candidate_scoring", prior_truth=pin(truth_path), source_masks=pin(archived),
            source_masks_bound_to_exact_original_native_rows=True, pair_count=len(known),
            known_healthy_pairs=known,
            rule="A pair reappearing after repair is separately reported as restoration of existing normal-scene cloth contact only if its stable native faces and transverse/contact relation match and both faces are predominantly cloth by frozen source corner masks. All other added pairs remain rejectable. Exact pair-domain unknown still yields unknown."))


if __name__=="__main__":
    print(ledger(sys.argv[1]))
