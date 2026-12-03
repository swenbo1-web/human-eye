"""Render the three frozen Wind endpoints with the original registered eye views."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from time import perf_counter_ns, process_time_ns


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048" / "visual"
REGISTERED = RUNS / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021" / "fixture"
SOURCE_021 = REGISTERED / "REGISTRATION_EVIDENCE.json"
SOURCE_041 = RUNS / "M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041" / "deliverables/DELIVERABLES.json"
SOURCE_017 = RUNS / "M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017" / "wind/fixture/generation_001/audit_reopened/front.png"
RENDERER = HERE.parent / "m6_plugin_fengchi_native_refine_016/render_common.py"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
BLENDER_SHA256 = "284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb"
BEFORE_SHA256 = "0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"
GRAPHIC_SIZE = 1440
CASES = {"before": "修前", "subtle": "轻微档", "light": "轻档"}
SIDE_NAMES = {"reference": "左眼下 · 参照", "target": "右眼下 · 核对"}
SIDE_COLOR = {"reference": (39, 127, 190), "target": (206, 108, 37)}
BOX = {"reference": (133, 302, 313, 488), "target": (368, 302, 548, 488)}
VIEWS = {"front_material": ("front", "material"), "front_neutral": ("front", "neutral"),
         "reference_angle_neutral": ("reference_angle", "neutral"), "target_angle_neutral": ("target_angle", "neutral")}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as data:
        return {"path": str(path), "bytes": path.stat().st_size, "sha256": file_digest(data, "sha256").hexdigest()}


def put(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as output:
        json.dump(value, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")


def digest_matches(a, b):
    return (a["sha256"], a["bytes"]) == (b["sha256"], b["bytes"])


def checked(receipt):
    path = Path(receipt["path"])
    need(pin(path) == receipt, "Frozen archive receipt changed")
    return path


def matrix_close(a, b):
    return len(a) == len(b) == 4 and all(abs(x - y) <= 1e-7 for aa, bb in zip(a, b, strict=True)
                                       for x, y in zip(aa, bb, strict=True))


def source_state(scene, obj):
    from hashlib import sha256
    import bpy
    import numpy as np

    actual = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = actual.data
    points = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    mesh.vertices.foreach_get("co", points.ravel())
    mesh.calc_loop_triangles()
    faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces.ravel())
    blocks = obj.data.shape_keys
    return {"object": obj.name, "frame": [scene.frame_current, scene.frame_subframe],
            "units_m": scene.unit_settings.scale_length, "points": len(points), "triangles": len(faces),
            "evaluated_points_sha256": sha256(points.tobytes()).hexdigest(),
            "triangles_sha256": sha256(faces.tobytes()).hexdigest(),
            "world_matrix": [list(row) for row in actual.matrix_world],
            "key_values": {key.name: key.value for key in blocks.key_blocks} if blocks else {}}


def sanitize_png(source, destination):
    """Remove render path comments while preserving the original pixel chunks."""
    import struct

    data = source.read_bytes()
    magic = b"\x89PNG\r\n\x1a\n"
    need(data.startswith(magic), "Blender source is not PNG")
    with destination.open("xb") as out:
        out.write(magic)
        start = 8
        while start + 12 <= len(data):
            size, kind = struct.unpack_from(">I4s", data, start)
            end = start + size + 12
            need(end <= len(data), "Truncated Blender PNG")
            if kind not in {b"tEXt", b"zTXt", b"iTXt", b"tIME"}:
                out.write(data[start:end])
            if kind == b"IEND":
                need(end == len(data), "Unexpected Blender PNG tail")
                return
            start = end
    raise ValueError("Missing PNG endpoint")


def render_worker(job_path):
    import bpy

    began, cpu = perf_counter_ns(), process_time_ns()
    job = read(job_path)
    directory = job_path.parent
    need(pin(bpy.data.filepath) == job["owned_copy"], "A different Blender byte source was opened")
    module_path = checked(job["renderer"])
    spec = importlib.util.spec_from_file_location("wind048_registered_render", module_path)
    render = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(render)
    scene = bpy.context.scene
    obj = scene.objects[job["subject"]]
    base = source_state(scene, obj)
    need(base["frame"] == job["registered_frame"] and obj.type == "MESH"
         and not obj.hide_render and base["units_m"] == job["units_m"], "Wind native camera scope or pose changed")
    if job["stage"] == "before":
        need(not base["key_values"], "Baseline contains a draft shape key")
    else:
        need(base["key_values"].get("Human Eye · Local Lift") == 1.0, "Saved draft's editable layer not active")
    images = {}
    requested = ([("front_archive_check", "front", "material", 720)] if job["stage"] == "before" else [])
    requested += [(label, role, style, job["size"]) for label, (role, style) in VIEWS.items()]
    for pixels in sorted({size for _, _, _, size in requested}):
        render.SIZE = pixels
        with render.studio() as (studio, camera):
            studio.collection.objects.link(obj)
            # 017 built a fresh studio scene with one registered mesh.
            # Preserve that lighting recipe and the actual authored materials.
            for label, role, style, size in requested:
                if size != pixels:
                    continue
                raw = directory / (label + ".blender.png")
                public = directory / (label + ".png")
                metadata = render.render_view(studio, camera, role, style, raw)
                if role == "front":
                    original = job["registered_camera"]
                    need(matrix_close(metadata["world_camera"], original["world_camera"])
                         and metadata["scale"] == original["scale"], "The archived front camera moved")
                sanitize_png(raw, public)
                images[label] = {**metadata, "native_render": pin(raw), "file": pin(public),
                                 "engine": "EEVEE original diagnostic light rig" if style == "material"
                                 else "Workbench neutral studio with cavity disabled"}
    need(source_state(scene, obj) == base and pin(bpy.data.filepath) == job["owned_copy"],
         "Read-only image generation changed native shape state or input bytes")
    put(directory / "RENDERED.json", {"pid": os.getpid(), "blender": bpy.app.version_string, "native": base,
        "rendered_only_registered_subject_mesh": True, "images": images,
        "owned_copy": job["owned_copy"], "worker_wall_ns": perf_counter_ns() - began,
        "worker_cpu_ns": process_time_ns() - cpu, "saved_blender_files": 0})


def render_case(output, plan, stage, source):
    from tempfile import TemporaryDirectory

    output.mkdir()
    current = checked(source)
    local = output / "input.blend"
    with current.open("rb") as original, local.open("xb") as writable:
        shutil.copyfileobj(original, writable)
    copy = pin(local)
    need(digest_matches(copy, source), "Owned render input differs from the frozen file")
    job = output / "JOB.json"
    put(job, {"owned_copy": copy, "stage": stage, "renderer": plan["renderer"], "subject": plan["subject"],
              "registered_frame": plan["registered_frame"], "units_m": plan["units_m"],
              "registered_camera": plan["registered_camera"], "size": plan["render_size"]})
    process_args = [str(BLENDER), "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
                    str(local), "--python-exit-code", "17", "--python", str(Path(__file__).resolve()), "--", str(job)]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    launched = perf_counter_ns()
    timed_out = False
    with TemporaryDirectory(prefix="profile_", dir=output) as temp, (output / "BLENDER.log").open("xb") as log:
        for key in ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES", "APPDATA",
                    "LOCALAPPDATA", "TMP", "TEMP"):
            env[key] = temp
        child = subprocess.Popen(process_args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 cwd=output, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            child.wait(timeout=140)
        except subprocess.TimeoutExpired:
            timed_out = True
            child.kill()
            child.wait(timeout=8)
    unchanged = pin(local) == copy and pin(current) == source
    put(output / "PROCESS.json", {"pid": child.pid, "exit_code": child.returncode, "timed_out": timed_out,
        "elapsed_ns": perf_counter_ns() - launched, "private_profile_removed": not Path(temp).exists(),
        "source_and_copy_unchanged": unchanged, "argv": process_args})
    need(child.returncode == 0 and not timed_out and not Path(temp).exists() and unchanged,
         f"Actual private Blender did not finish cleanly: {output}")
    result = read(output / "RENDERED.json")
    need(result["pid"] == child.pid and result["owned_copy"] == copy, "An unexpected renderer produced the images")
    return result


def freeze():
    registered = read(SOURCE_021)
    final = read(SOURCE_041)
    reg_file = REGISTERED / "REGISTRATION.json"
    native = read(reg_file)
    base = registered["current_blend"]
    need(pin(checked(base))["sha256"] == BEFORE_SHA256, "Unexpected Wind input")
    tool = pin(BLENDER)
    need(tool["sha256"] == BLENDER_SHA256, "Actual Blender executable differs from the 041 verification binary")
    sources = {"before": base, **{stage: final["samples"][stage]["blend"] for stage in ("subtle", "light")}}
    for source in sources.values():
        checked(source)
    camera = registered["registered_camera"]
    need(camera["view"] == "front" and camera["resolution"] == [720, 720] and camera["scale"] == .112,
         "Frozen front registration changed")
    return {"registered_receipt": pin(SOURCE_021), "published_041": pin(SOURCE_041), "region": pin(reg_file),
            "before_017_source_png": pin(SOURCE_017), "renderer": pin(RENDERER), "blender": tool, "sources": sources,
            "registered_camera": camera, "subject": native["object_name"], "registered_frame": native["frame"],
            "units_m": native["units_m"], "display_orig_resolution_boxes": BOX, "render_size": GRAPHIC_SIZE,
            "matched_sides": SIDE_NAMES, "role_styles": VIEWS,
            "crop_purpose": "Display only. Positional correspondence and same-layer coverage are separately tested."}


def rgb_difference(old, new):
    from PIL import Image
    import numpy as np

    with Image.open(old) as original, Image.open(new) as after:
        a, b = (np.asarray(p.convert("RGB"), dtype=np.int16) for p in (original, after))
    need(a.shape == b.shape, "Comparison requires matching native dimensions")
    diff = np.max(np.abs(a - b), axis=2)
    return {"exact_rgb": not bool(diff.any()), "pixels_compared": int(diff.size),
            "different_rgb_pixels": int((diff > 0).sum()), "max_channel_delta_8bit": int(diff.max(initial=0))}


def open_rgb(receipt):
    from PIL import Image

    with Image.open(checked(receipt)) as picture:
        return picture.convert("RGB")


def text_face(pixels, bold=False):
    from PIL import ImageFont

    return ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc", pixels)


def board(output, results, plan, style):
    from PIL import Image, ImageDraw

    is_slanted = style == "neutral_oblique"
    w, h = ((313 - 133) * 2, (488 - 302) * 2)
    margin, label_width, gutter, top = 22, 122, 15, 132
    color = (21, 29, 42)
    slate = (67, 83, 99)
    frame = Image.new("RGB", (margin * 2 + label_width + 2 * w + gutter,
                             top + 3 * (h + 16) + 48), "white")
    draw = ImageDraw.Draw(frame)
    title = {"material": "风持双眼下方对照", "neutral": "风持双眼下方 · 中性表面",
             "neutral_oblique": "风持双眼下方 · 中性斜视"}[style]
    draw.text((margin, 16), title, font=text_face(32, True), fill=color)
    note = {"material": "正面 · 原登记光照 · 两眼同尺度",
            "neutral": "正面 · 同机位与尺度 · 无贴图和凹槽增强",
            "neutral_oblique": "左右各用原登记斜角 · 正交尺度相同 · 无贴图"}[style]
    draw.text((margin, 59), note, font=text_face(20), fill=slate)
    side_x = {side: margin + label_width + i * (w + gutter) for i, side in enumerate(SIDE_NAMES)}
    panels = {}
    for side, x in side_x.items():
        draw.text((x, 97), SIDE_NAMES[side], font=text_face(24, True), fill=SIDE_COLOR[side])
    for pos, (stage, label) in enumerate(CASES.items()):
        images = results[stage]["images"]
        y = top + pos * (h + 16)
        draw.text((margin, y + (h - 27) // 2), label, font=text_face(26, True), fill=color)
        panels[stage] = {}
        for side, x in side_x.items():
            role = (("reference_angle" if side == "reference" else "target_angle") + "_neutral"
                    if is_slanted else "front_" + style)
            photo = images[role]
            src = open_rgb(photo["file"])
            if is_slanted:
                u, v = photo["eyes"][side]
                box = (round(u) - w // 2, round(v) - 104, round(u) + w // 2, round(v) + h - 104)
            else:
                box = tuple(i * 2 for i in BOX[side])
            need(box[0] >= 0 and box[1] >= 0 and box[2] <= src.width and box[3] <= src.height,
                 "Display crop exceeds the native render")
            crop = src.crop(box)
            need(crop.size == (w, h), "Side crops have a different displayed scale")
            frame.paste(crop, (x, y))
            draw.rectangle((x - 2, y - 2, x + w + 1, y + h + 1), outline=SIDE_COLOR[side], width=2)
            panels[stage][side] = {"source": photo["file"], "crop": box, "physical_scale": photo["scale"]}
    span = plan["units_m"] * 1000 * (.118 if is_slanted else .112)
    bar = round(GRAPHIC_SIZE * 5 / span)
    y = top + 3 * (h + 16) + 7
    x = side_x["reference"]
    draw.line((x, y + 7, x + bar, y + 7), fill=slate, width=3)
    draw.text((x + bar + 10, y - 4), "5 mm", font=text_face(18), fill=slate)
    draw.text((side_x["target"], y - 4), "画面用于定位和对照", font=text_face(18), fill=slate)
    with output.open("xb") as f:
        frame.save(f, format="PNG")
    return {"file": pin(output), "panels": panels}


def locator(output, before):
    from PIL import ImageDraw

    photo = open_rgb(before["images"]["front_material"]["file"])
    draw = ImageDraw.Draw(photo)
    for side, box in BOX.items():
        pixels = tuple(x * 2 for x in box)
        draw.rectangle(pixels, outline=SIDE_COLOR[side], width=5)
        text = SIDE_NAMES[side]
        font = text_face(24, True)
        u, v = pixels[0], pixels[1]
        width = draw.textbbox((0, 0), text, font=font)[2]
        draw.rectangle((u, v - 33, u + width + 16, v), fill=SIDE_COLOR[side])
        draw.text((u + 8, v - 31), text, font=font, fill="white")
    with output.open("xb") as f:
        photo.save(f, format="PNG")
    return pin(output)


def main(generation):
    need(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]*", generation), "Invalid visual generation")
    destination = ROOT / generation
    destination.mkdir(parents=True, exist_ok=False)
    start = perf_counter_ns()
    plan = freeze()
    put(destination / "FROZEN.json", plan | {"runner": pin(Path(__file__))})
    stages = {stage: render_case(destination / stage, plan, stage, plan["sources"][stage]) for stage in CASES}
    matrices = {role: stages["before"]["images"][role]["world_camera"] for role in VIEWS}
    for stage, result in stages.items():
        need(all(matrix_close(result["images"][role]["world_camera"], matrices[role]) for role in VIEWS)
             and result["native"]["triangles_sha256"] == stages["before"]["native"]["triangles_sha256"]
             and result["native"]["world_matrix"] == stages["before"]["native"]["world_matrix"],
             "The actual files disagree about common cameras, mesh or world pose")
    old = checked(plan["before_017_source_png"])
    new = checked(stages["before"]["images"]["front_archive_check"]["file"])
    compare = rgb_difference(old, new)
    views = {style: board(destination / (style + "_comparison.png"), stages, plan, style)
             for style in ("material", "neutral", "neutral_oblique")}
    views["location"] = locator(destination / "front_location.png", stages["before"])
    put(destination / "RESULT.json", {"status": "pass", "source_comparison_720": compare, "figures": views,
        "raw_stage_frames": {stage: {"receipt": pin(destination / stage / "RENDERED.json"),
                                     "process": pin(destination / stage / "PROCESS.json")}
                             for stage in CASES}, "wall_ns": perf_counter_ns() - start,
        "models": 0, "new_strokes": 0, "saved_blender_files": 0})


if __name__ == "__main__":
    if "--" in sys.argv:
        render_worker(Path(sys.argv[sys.argv.index("--") + 1]).resolve(strict=True))
    else:
        cli = argparse.ArgumentParser(description=__doc__)
        cli.add_argument("--generation", required=True)
        main(cli.parse_args().generation)
