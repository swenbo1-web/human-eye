"""Render and package independently opened originals and anonymous editable trials."""

import argparse
from pathlib import Path
import secrets
import shutil
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from fixture066 import ROOT, BASE, need, pin, put, read, worker


ROLES = ("portrait", "target_angle", "closeup")


def render(path, source, renderer, registration, optics, digest=None):
    frame, process = worker(path, source, "photographs", object_name=registration["object_name"],
                            renderer=renderer, optics=optics, native_point_sha=digest)
    return {"output": frame, "process": process}


def pixels(first, second):
    with Image.open(first) as a, Image.open(second) as b:
        difference = np.abs(np.asarray(a.convert("RGB"), dtype=np.int16) -
                            np.asarray(b.convert("RGB"), dtype=np.int16))
    maxima = difference.max(axis=2)
    return {"equal_pixels": not np.any(maxima).item(), "max_channel_lsb": int(maxima.max()),
            "any_change_pixels": int(np.count_nonzero(maxima)), "change_at_least_4_lsb": int((maxima >= 4).sum())}


def assemble(panels, output):
    opened = []
    for title, img in panels:
        need(pin(img["path"])["sha256"] == img["sha256"], "Before or trial PNG changed")
        with Image.open(img["path"]) as source:
            opened.append((title, source.convert("RGB")))
    width, height = opened[0][1].size
    need(all(image.size == (width, height) for _, image in opened), "The photo panels have different scales")
    band = 56
    sheet = Image.new("RGB", (width * len(opened), height + band), "#edf0f4")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 24)
    for number, (title, image) in enumerate(opened):
        x = number * width
        draw.text((x + 18, 11), title, fill="#192338", font=font)
        sheet.paste(image, (x, band))
    sheet.save(output)
    return pin(output)


def bilateral(path, src, registration):
    old = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048") / "registration"
    requests = read(old / "RAY_REQUESTS.json")["stages"]["base"]
    axes = {side: next(row["directions_outward"]["own_angle"] for row in requests if row["side"] == side)
            for side in ("reference", "target")}
    result, receipt = worker(path, src, "bilateral", object_name=registration["object_name"],
                             sample_map=pin(old / "BASE_POINTS.json"), front_axis=registration["view_direction_outward"],
                             angle_axes=axes)
    sides = {}
    for side, rows in result["verified_current_same_material_rays"].items():
        def depth(row):
            return (row["outward_depth_mm"] if row and all(row["current_visibility"].values()) else None)

        widths = [[depth(sample) for sample in line] for line in rows]
        middle = widths[len(widths)//2]
        mid = len(middle)//2
        left, center, right = middle[0], middle[mid], middle[-1]
        recess = None if any(x is None for x in (left, center, right)) else .5 * (left+right) - center
        offsets = []
        for row in widths:
            left, right = row[0], row[-1]
            offsets.append([None if any(v is None for v in (left,right,x)) else
                            (left + (right-left) * i/(len(row)-1))-x for i,x in enumerate(row)])
        sides[side] = {"verified_current_samples": sum(v is not None for line in widths for v in line),
                       "denominator": sum(len(line) for line in widths), "center_recess_from_own_chord_mm": recess,
                       "row_offsets": offsets}
    target = sides["target"]["center_recess_from_own_chord_mm"]
    reference = sides["reference"]["center_recess_from_own_chord_mm"]
    paired = sum(a is not None and b is not None for x,y in
                 zip(sides["target"]["row_offsets"], sides["reference"]["row_offsets"], strict=True)
                 for a,b in zip(x, y, strict=True))
    return {"native": pin(path / "NATIVE.json"), "process": receipt,
            "center_difference_target_minus_reference_mm": None if (target is None or reference is None) else target-reference,
            "paired_depth_relative_to_row_chord": paired, "sides": sides}


def copies(results, inputs, runtime, output, *, legacy):
    started = perf_counter_ns()
    output.mkdir(parents=True, exist_ok=False)
    results = [read(path) for path in results]
    need(all(r["status"] == "saved_verified" for r in results), "Presentation requires actually reopened drafts")
    case = results[0]["case"]
    need(all(r["case"] == case for r in results), "Cannot compare different cases on the same strip")
    lane = read(inputs)["lanes"][case]
    reg = read(Path(lane["registration"]["path"]))
    visual = read(Path(lane["visual"]["path"]))
    identity = read(runtime)
    renderer = pin(Path(identity["path"]) / "human_eye_plugin/local_refine_visual.py")
    need(renderer["sha256"] == next(x["sha256"] for x in identity["product"]["identity"]["source_files"]
                                    if x["path"] == "human_eye_plugin/local_refine_visual.py"), "Renderer not in frozen product")
    anonymous = output / "open"
    anonymous.mkdir()
    references = [("修前", lane["asset"]["path"], None, None)]
    if legacy:
        references.append(("既有稿", str(BASE / "ordinary/candidate_001/delivery/lift-bounded-visibility-052.blend"), None, None))
    secrets.SystemRandom().shuffle(results)
    blind = {}
    for number, result in enumerate(results, 1):
        selected = result["delivery"]
        copy = anonymous / f"{number:02}.blend"
        with copy.open("xb") as out, Path(selected["path"]).open("rb") as src:
            shutil.copyfileobj(src, out)
        need(pin(copy)["sha256"] == selected["sha256"], "Anonymous editable file has changed bytes")
        name = f"稿件 {number}"
        references.append((name, str(copy), result["reopen"]["native"]["native_point_sha"], result))
        blind[name] = {"draft": pin(copy), "ordinary_source": selected, "method": result["variant"]}
    frames, metrics, originals_check = {}, {}, {}
    for index, (label, source, digest, result) in enumerate(references):
        photos = render(output / f"frames_{index:02}", source, renderer, reg, visual, digest)
        frames[label] = photos
        if result is not None:
            checks = {role: pixels(photos["output"]["images"][role]["path"],
                                    result["pictures"][role + "_preview"]["file"]["path"]) for role in ROLES}
            originals_check[label] = checks
        if legacy:
            metrics[label] = bilateral(output / f"bilateral_{index:02}", source, reg)
    combined = {}
    pixels_change = {}
    first = frames["修前"]["output"]["images"]
    for role in ROLES:
        groups = [(label, item["output"]["images"][role]) for label, item in frames.items()]
        camera = first[role]["camera"]
        need(all(photo["camera"] == camera for _, photo in groups), "Render viewpoint varied")
        combined[role] = assemble(groups, anonymous / f"{role}.png")
        pixels_change[role] = {label: pixels(first[role]["path"], img["path"]) for label,img in groups if label != "修前"}
    put(output / "PRIVATE_MAPPING.json", blind)
    put(output / "PRESENTATION.json", {"editable_drafts": {name: row["draft"] for name,row in blind.items()},
        "figures": combined, "same_pose_photo_receipts": frames, "pixels_vs_before": pixels_change,
        "pixels_closed_file_vs_ordinary_draft": originals_check, "independent_bilateral": metrics,
        "wall_ns": perf_counter_ns() - started, "frame_differences": "compare the same locked pose only"})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("inputs", type=Path)
    cli.add_argument("runtime", type=Path)
    cli.add_argument("results", type=Path, nargs="+")
    cli.add_argument("--legacy", action="store_true")
    args = cli.parse_args()
    copies(args.results, args.inputs, args.runtime, args.output, legacy=args.legacy)
