"""Describe actual paired photographs around the frozen guide projection."""
import argparse
from pathlib import Path
import sys

import numpy as np
from PIL import Image

import run046

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.local_refine_sparse import project_pixel


def band_mask(shape, line, radius):
    mask = np.zeros(shape, dtype=bool)
    height, width = shape
    for start, end in zip(line[:-1], line[1:], strict=True):
        margin = radius + 1
        low = np.maximum(0, np.floor(np.minimum(start, end) - margin).astype(int))
        high = np.minimum([width, height], np.ceil(np.maximum(start, end) + margin).astype(int))
        x0, y0 = low
        x1, y1 = high
        ys, xs = np.mgrid[y0:y1, x0:x1]
        xy = np.stack((xs, ys), axis=-1) + .5
        ray = end - start
        length = float(ray @ ray)
        assert length > 0
        u = np.clip(((xy - start) @ ray) / length, 0., 1.)
        distance = np.linalg.norm(xy - start - u[..., None] * ray, axis=-1)
        mask[y0:y1, x0:x1] |= distance <= radius
    return mask


def report(arm_a, arm_b, public, output):
    specimen = run046.read(public)
    guide = run046.read(run046.checked(specimen["transition_guide"]))
    registration = run046.read(run046.checked(specimen["registration"]))
    with np.load(arm_a/"cold_base/NATIVE.npz",allow_pickle=False) as a, \
         np.load(arm_b/"cold_base/NATIVE.npz",allow_pickle=False) as b:
        assert np.array_equal(a["world"], b["world"])
        corners = a["world"][guide["vertices"]]
    a, b = (run046.read(path/"STAGE.json") for path in (arm_a, arm_b))
    cameras = a["active_target"]["target_evidence"]["cameras"]
    assert cameras == b["active_target"]["target_evidence"]["cameras"]
    rows = {}
    for role in ("target_angle", "portrait"):
        camera = cameras[role]
        line = np.asarray([project_pixel(camera, v)[0] for v in corners])
        px_per_mm = camera["full_resolution"][0] / float(np.float32(camera["scale"])) / (registration["units_m"] * 1000.)
        pics = []
        for path in (arm_a, arm_b):
            pics.append([path/"photos"/f"{role}_{part}.png" for part in ("before", "preview")])
        before, after_a, before_b, after_b = [np.asarray(Image.open(f).convert("RGB"),dtype=np.int16)
                                              for f in pics[0]+pics[1]]
        assert np.array_equal(before, before_b)
        focal = band_mask(before.shape[:2], line, px_per_mm)
        rows[role] = {"guide_projected_pixels": line.tolist(), "radius_mm": 1.,
                      "count_band_pixels": int(focal.sum()), "source_pngs": [run046.pin(f) for f in pics[0]+pics[1]]}
        for label, old, new in (("A_before_to_preview",before,after_a),("B_before_to_preview",before,after_b),
                                ("A_to_B",after_a,after_b)):
            delta = np.max(np.abs(new-old),axis=-1)[focal]
            rows[role][label] = {"median_max_channel_levels": float(np.median(delta)),
                                  "count_at_least_four_levels": int((delta >= 4).sum()),
                                  "maximum_channel_levels": int(delta.max(initial=0))}
    run046.put(output, {"status":"pass","scope":"descriptive RGB within 1 mm projected rim; no face/lighting causality or preference",
                        "settings":run046.pin(public),"views":rows,"models":0,"renders":0})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("A", "B", "public", "output"):
        cli.add_argument(name,type=Path)
    a=cli.parse_args()
    report(a.A,a.B,a.public,a.output)
