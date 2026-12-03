"""Locate both measured nasal sites in the fixed rendered view and crop the same pixels."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from visual052 import pin, read, write


def projected_site(pose, point, capture):
    inverse = np.linalg.inv(np.asarray(pose["world_camera"]))
    world_point = np.asarray(point["world"])
    camera_point = world_point @ inverse[:3, :3].T + inverse[:3, 3]
    width, height = pose["full_resolution"]
    pixels_per_unit = width / pose["scale"]
    pixels = [.5*width + camera_point[0]*pixels_per_unit, .5*height - camera_point[1]*pixels_per_unit]
    with np.load(capture, allow_pickle=False) as native:
        world = native["world"]
        triangles = native["triangles"]
        points = world @ inverse[:3, :3].T + inverse[:3, 3]
        a, b, c = points[triangles].transpose(1, 0, 2)
    u, v, d = b-a, c-a, camera_point-a
    det = u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0]
    use = np.flatnonzero(np.abs(det) >= 1e-14)
    wb = (d[use, 0]*v[use, 1]-d[use, 1]*v[use, 0]) / det[use]
    wc = (u[use, 0]*d[use, 1]-u[use, 1]*d[use, 0]) / det[use]
    z = a[use, 2] + wb*u[use, 2] + wc*v[use, 2]
    valid = (wb >= -1e-7) & (wc >= -1e-7) & (1-wb-wc >= -1e-7) & (z < -.01) & (z > -8.)
    visible_rows = use[valid]
    depths = z[valid]
    if len(depths) == 0:
        raise ValueError("Neither the measured skin nor a foreground surface is visible")
    top = depths.max()
    ties = visible_rows[depths >= top-1e-6]
    return {"full_image_xy": pixels, "native_row": point["source_triangle"],
            "nearest_rows": ties.tolist(), "site_to_first_surface_mm": float((top-camera_point[2])*1000),
            "source_matches_first_surface": int(point["source_triangle"]) in ties}


def peak_comparison(case, presentation):
    result = read(presentation / "RESULT.json")
    photos = result["images"]["closeup"]["individual_originals"]
    camera = result["images"]["closeup"]["camera"]
    score_path = case / "INDEPENDENT_BEFORE_SAVE.json"
    score = read(score_path)
    frozen = read(score["frozen"]["path"])
    raw = case / "states"
    places = {
        "original_peak_in_base": projected_site(camera, frozen["original_nasal_peak"]["point"],
                                                raw / "base/before_read/NATIVE.npz"),
        "original_peak_site_in_balanced": projected_site(camera, score["original_nasal_locus"],
                                                         raw / "balanced/before_read/NATIVE.npz"),
        "new_peak_in_balanced": projected_site(camera, score["candidate"]["target"]["nasal_peak"],
                                               raw / "balanced/before_read/NATIVE.npz"),
    }
    if not all(site["source_matches_first_surface"] and abs(site["site_to_first_surface_mm"]) < .002
               for site in places.values()):
        raise ValueError("One of the measured peak sites lacks a first-surface image witness")
    xy = np.array([site["full_image_xy"] for site in places.values()])
    box = tuple(np.r_[np.floor(xy.min(axis=0))-100, np.ceil(xy.max(axis=0))+100].astype(int))
    images = {}
    for key, photo in photos.items():
        file = Path(photo["path"])
        if pin(file)["sha256"] != photo["sha256"]:
            raise ValueError("Fixed comparison image changed")
        with Image.open(file) as full:
            if not (0 <= box[0] < box[2] <= full.width and 0 <= box[1] < box[3] <= full.height):
                raise ValueError("Peak crop lies outside the fixed optics")
            images[key] = full.crop(box).convert("RGB")
    width, height = images["base"].size
    sheet = Image.new("RGB", (4*width, height+38), "#eceff2")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 19)
    for i, (key, title) in enumerate(zip(("base", "subtle", "light", "balanced"),
                                         ("修前", "轻微档", "轻档", "本轮联合稿"), strict=True)):
        sheet.paste(images[key], (i*width, 38))
        draw.text((i*width+12, 5), title, fill="#18252e", font=font)
        for site, color in (("original_peak_in_base", "#aa4a18"), ("new_peak_in_balanced", "#315b9e")):
            x = i*width + places[site]["full_image_xy"][0]-box[0]
            draw.line((x, 30, x, 37), fill=color, width=3)
    original = presentation / "nasal_peak_comparison.png"
    sheet.save(original)
    final = np.asarray(images["balanced"], dtype=np.int16)
    contrasts = {}
    for key in ("base", "subtle", "light"):
        difference = np.max(np.abs(final-np.asarray(images[key], dtype=np.int16)), axis=2)
        contrasts[key] = {"pixels": int(difference.size), "difference_at_least_4_per_255": int((difference >= 4).sum()),
                          "maximum_per_channel_of_255": int(difference.max())}
    write(presentation / "NASAL_PEAK_VISUAL.json", {"status": "pass", "score": pin(score_path), "sites": places,
          "crop_xyxy": list(map(int, box)), "unscaled_comparison": pin(original), "difference_from": contrasts,
          "header_marks": {"orange": "base peak x", "blue": "balanced peak x"},
          "interpretation": "Current images and native points in one view; pixel difference is not damage or preference."})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case", type=Path)
    cli.add_argument("presentation", type=Path)
    opts = cli.parse_args()
    peak_comparison(opts.case, opts.presentation)
