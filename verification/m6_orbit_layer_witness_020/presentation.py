"""Create a real-RGB layer witness sheet and clean coordinate crops.

Only the parent's frozen crops and projected markers are accepted. No new
correspondence, image generation, geometry processing, or result selection occurs.
The technical receipt belongs outside the display directory.
"""

import argparse
import ctypes
import hashlib
import json
import math
import numbers
from pathlib import Path
import struct
import sys
import time
import zlib

PILLOW_SITE = Path(
    "C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages"
)
sys.path.insert(0, str(PILLOW_SITE))
from PIL import Image, ImageDraw, ImageFont, __version__ as PILLOW_VERSION

HERE = Path(__file__).resolve().parent
CYCLE = "M6-ORBIT-LAYER-WITNESS-020"
KEYS = ("full", "main", "thin")
LABELS = ("完整外观", "主层单显", "薄层合显")
DEFAULT_FONT = Path("C:/Windows/Fonts/msyhbd.ttc")
SITE_COLOR = {"A": (218, 112, 0), "B": (0, 109, 180)}
STATE_TEXT = {"candidate": "", "hypothetical": "假设", "ambiguous": "歧义"}
SLOTS = (("B", "L"), ("A", "L"), ("A", "R"), ("B", "R"))


def identity(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return dict(path=str(path), bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def verified(ref):
    path = Path(ref["path"]).resolve(strict=True)
    actual = identity(path)
    if any(actual[key] != ref[key] for key in ("bytes", "sha256")):
        raise ValueError("bound_display_input_changed")
    return path


def _fresh_path(value):
    path = (HERE / value).resolve()
    if not path.is_relative_to(HERE) or path == HERE or path.exists() or path.is_symlink():
        raise ValueError("display_output_must_be_a_fresh_subdirectory_of_020")
    return path


def _rgb_png(ref):
    path = verified(ref)
    if path.suffix.lower() != ".png":
        raise ValueError("display_panel_requires_a_bound_PNG")
    with Image.open(path) as opened:
        if opened.format != "PNG" or opened.mode not in ("RGB", "RGBA"):
            raise ValueError("display_panel_requires_RGB_or_opaque_RGBA_PNG")
        opened.load()
        if opened.mode == "RGBA" and opened.getchannel("A").getextrema() != (255, 255):
            raise ValueError("display_panel_requires_opaque_pixels")
        pixels = opened.convert("RGB")
        pixels.info.clear()
    return pixels


def _box(value, size):
    if (not isinstance(value, (list, tuple)) or len(value) != 4
            or any(not isinstance(v, numbers.Integral) or isinstance(v, bool) for v in value)):
        raise ValueError("crop_requires_integer_left_top_right_bottom")
    left, top, right, bottom = map(int, value)
    width, height = size
    if not 0 <= left < right <= width or not 0 <= top < bottom <= height:
        raise ValueError("frozen_crop_must_be_nonempty_and_inside_the_original_frame")
    return (left, top, right, bottom)


def _center(draw, text, font, x, y, width, height):
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text((x + (width - (right - left)) / 2 - left,
               y + (height - (bottom - top)) / 2 - top),
              text, font=font, fill=(24, 24, 24))


def _critical_png_only(path):
    raw = Path(path).read_bytes()
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("display_output_is_not_PNG")
    offset, kinds = 8, []
    while offset + 12 <= len(raw):
        length, kind = struct.unpack_from(">I4s", raw, offset)
        end = offset + 12 + length
        if end > len(raw):
            raise ValueError("truncated_display_PNG")
        body = raw[offset + 8:end - 4]
        if zlib.crc32(kind + body) & 0xffffffff != struct.unpack_from(">I", raw, end - 4)[0]:
            raise ValueError("display_PNG_CRC_mismatch")
        if kind not in (b"IHDR", b"IDAT", b"IEND"):
            raise ValueError("display_PNG_contains_metadata_or_unexpected_chunks")
        kinds.append(kind.decode("ascii"))
        offset = end
        if kind == b"IEND":
            break
    if offset != len(raw) or not kinds or kinds[0] != "IHDR" or kinds[-1] != "IEND":
        raise ValueError("invalid_display_PNG_ending")
    return sorted(set(kinds))


def _memory():
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t) for name in ("PeakWorkingSetSize", "WorkingSetSize",
                "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
    try:
        get_process = ctypes.windll.kernel32.GetCurrentProcess
        get_process.restype = ctypes.c_void_p
        get_memory = ctypes.windll.psapi.GetProcessMemoryInfo
        get_memory.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
        get_memory.restype = ctypes.c_int
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not get_memory(get_process(), ctypes.byref(counters), counters.cb):
            raise OSError("GetProcessMemoryInfo_failed")
        return dict(peak_working_set_bytes=counters.PeakWorkingSetSize,
                    final_working_set_bytes=counters.WorkingSetSize, measurement_available=True)
    except (AttributeError, OSError):
        return dict(peak_working_set_bytes=None, final_working_set_bytes=None, measurement_available=False)


def _wrap(draw, text, font, width):
    result, current = [], ""
    for character in str(text):
        if character == "\n":
            result.append(current)
            current = ""
        elif current and draw.textlength(current + character, font=font) > width:
            result.append(current)
            current = character
        else:
            current += character
    if current or not result:
        result.append(current)
    return result


def _save(path, board):
    board.info.clear()
    board.save(path, format="PNG", compress_level=6)
    chunks = _critical_png_only(path)
    with Image.open(path) as saved:
        saved.load()
        if saved.mode != "RGB" or saved.size != board.size or saved.tobytes() != board.tobytes():
            raise ValueError("saved_real_RGB_and_annotations_changed")
        digest = hashlib.sha256(saved.tobytes()).hexdigest()
    return dict(image=identity(path), dimensions=list(board.size), RGB_sha256=digest,
                PNG_chunks=chunks, metadata_stripped=True, saved_pixels_exact=True)


def _markers(descriptor, roles):
    provided = descriptor.get("markers", {})
    if not set(provided) <= set(roles):
        raise ValueError("marker_view_role_not_in_frozen_roles")
    result = {}
    for role in roles:
        layers = provided.get(role, {})
        if not set(layers) <= set(KEYS):
            raise ValueError("marker_layer_not_full_main_or_thin")
        result[role] = {}
        for layer in KEYS:
            checked, seen = [], set()
            for row in layers.get(layer, []):
                site, side = row.get("site"), row.get("screen_side")
                if (site, side) not in SLOTS or (site, side) in seen:
                    raise ValueError("distinct_A_B_and_screen_L_R_marker_slots_required")
                seen.add((site, side))
                state = row.get("state", "candidate")
                visible = row.get("visible", True)
                if state not in STATE_TEXT or not isinstance(visible, bool):
                    raise ValueError("marker_state_or_visibility_invalid")
                xy = row.get("xy")
                if xy is None:
                    if visible:
                        raise ValueError("a_visible_marker_requires_parent_projected_pixels")
                elif (not isinstance(xy, (list, tuple)) or len(xy) != 2
                      or any(not isinstance(v, numbers.Real) or isinstance(v, bool) or not math.isfinite(v) for v in xy)):
                    raise ValueError("marker_xy_requires_two_finite_parent_projected_pixels")
                checked.append(dict(site=site, screen_side=side, state=state,
                                    visible=visible, xy=None if xy is None else list(map(float, xy))))
            result[role][layer] = sorted(checked, key=lambda row: SLOTS.index((row["site"], row["screen_side"])))
    return result


def _sheet(panels, roles, crops, markers, guides, scale, font_path):
    prepared = {(layer, role): panels[layer][role].crop(crops[role]) for layer in KEYS for role in roles}
    if scale != 1:
        prepared = {key: value.resize((value.width * scale, value.height * scale), Image.Resampling.LANCZOS)
                    for key, value in prepared.items()}
    row_sizes = {role: prepared["full", role].size for role in roles}
    cell_width = max(360, *(size[0] for size in row_sizes.values()))
    outer, gap, column_header, marker_footer, row_gap = 24, 24, 70, 65, 30
    width = 2 * outer + 3 * cell_width + 2 * gap
    font = ImageFont.truetype(str(font_path), size=34, index=0)
    role_font = ImageFont.truetype(str(font_path), size=26, index=0)
    text_font = ImageFont.truetype(str(font_path), size=21, index=0)
    marker_font = ImageFont.truetype(str(font_path), size=18, index=0)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    guide_lines = {role: _wrap(measure, guides.get(role, ""), text_font, width - 2 * outer)
                   if guides.get(role) else [] for role in roles}
    role_headers = {role: 44 + len(guide_lines[role]) * 28 for role in roles}
    instruction = [
        "A：中央眼下；B：外侧眼下。L/R 仅表示屏幕左/右的位置；候选不等于已确认对应。",
        "请分别判断 A、B：同一部位 / 不对应 / 看不清 / 在圈选图标记。也可说明应修哪一层，眼睑开口需保留。",
    ]
    instructions = [line for text in instruction for line in _wrap(measure, text, text_font, width - 2 * outer)]
    height = 2 * outer + column_header + sum(role_headers[r] + row_sizes[r][1] + marker_footer for r in roles) + row_gap * (len(roles) - 1) + 20 + len(instructions) * 30
    board = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(board)
    for column, label in enumerate(LABELS):
        _center(draw, label, font, outer + column * (cell_width + gap), outer, cell_width, column_header)
    y, cells = outer + column_header, []
    for role_number, role in enumerate(roles, start=1):
        _center(draw, "视角 " + str(role_number), role_font, outer, y, width - 2 * outer, 40)
        for line in guide_lines[role]:
            y += 28
            draw.text((outer, y + 12), line, font=text_font, fill=(45, 45, 45))
        image_y = y + 44
        for column, layer in enumerate(KEYS):
            image = prepared[layer, role]
            x = outer + column * (cell_width + gap) + (cell_width - image.width) // 2
            board.paste(image, (x, image_y))
            original_digest = hashlib.sha256(image.tobytes()).hexdigest()
            draw.rectangle((x - 1, image_y - 1, x + image.width, image_y + image.height), outline=(185, 185, 185), width=1)
            labels = []
            for row in markers[role][layer]:
                slot = SLOTS.index((row["site"], row["screen_side"]))
                center = x + (slot + .5) * image.width / 4
                label_top = image_y + image.height + 30
                label = row["site"] + "-" + row["screen_side"]
                if STATE_TEXT[row["state"]]:
                    label += " " + STATE_TEXT[row["state"]]
                _center(draw, label, marker_font, center - image.width / 8, label_top,
                        image.width / 4, 27)
                xy = row["xy"]
                crop = crops[role]
                inside = xy is not None and crop[0] <= xy[0] < crop[2] and crop[1] <= xy[1] < crop[3]
                drawn = bool(row["visible"] and inside)
                if drawn:
                    px, py = x + (xy[0] - crop[0]) * scale, image_y + (xy[1] - crop[1]) * scale
                    radius = 4
                    draw.line([(px, py + radius + 1), (px, image_y + image.height + 9),
                               (center, label_top - 3)], fill=(125, 125, 125), width=1)
                    draw.ellipse((px - radius - 1, py - radius - 1, px + radius + 1, py + radius + 1),
                                 outline=(255, 255, 255), width=3)
                    draw.ellipse((px - radius, py - radius, px + radius, py + radius),
                                 outline=SITE_COLOR[row["site"]], width=2)
                labels.append(dict(**row, drawn=drawn, inside_shared_crop=bool(inside),
                                   margin_label=label, margin_text_top=label_top))
            cells.append(dict(layer=layer, role=role, box=[x, image_y, x + image.width, image_y + image.height],
                              real_RGB_before_annotations_sha256=original_digest, markers=labels))
        y = image_y + row_sizes[role][1] + marker_footer + row_gap
    y += 12 - row_gap
    for line in instructions:
        draw.text((outer, y), line, font=text_font, fill=(35, 35, 35))
        y += 30
    return board, cells


def _ticks(start, stop, step):
    return list(range(math.ceil(start / step) * step, stop, step))


def _clean_main(image, crop, scale, role_number, guide, tick_step, font_path):
    clean = image.crop(crop)
    if scale != 1:
        clean = clean.resize((clean.width * scale, clean.height * scale), Image.Resampling.LANCZOS)
    left, top, right, bottom = 78, 146, 28, 132
    width = max(540, left + clean.width + right)
    image_x = left + (width - left - right - clean.width) // 2
    title_font = ImageFont.truetype(str(font_path), size=28, index=0)
    label_font = ImageFont.truetype(str(font_path), size=18, index=0)
    tick_font = ImageFont.truetype(str(font_path), size=15, index=0)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    instructions = [line for text in (
        "A、B 请分别选择：同一部位 / 不对应 / 看不清 / 圈选。",
        "可在主层图内圈出左右候选；刻度为原图像素，左上为原图 (0,0)，x 向右、y 向下。",
    ) for line in _wrap(measure, text, label_font, width - 32)]
    height = top + clean.height + bottom + max(0, len(instructions) - 3) * 25
    board = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(board)
    _center(draw, "视角 " + str(role_number) + " · 主层圈选图", title_font, 10, 14, width - 20, 42)
    subtitle = "原图范围 x=" + str(crop[0]) + "…" + str(crop[2] - 1) + "，y=" + str(crop[1]) + "…" + str(crop[3] - 1)
    _center(draw, subtitle, label_font, 10, 58, width - 20, 28)
    draw.text((image_x, 91), "屏幕左（位置）", font=label_font, fill=(55, 55, 55))
    text = "屏幕右（位置）"
    draw.text((image_x + clean.width - draw.textlength(text, font=label_font), 91), text,
              font=label_font, fill=(55, 55, 55))
    board.paste(clean, (image_x, top))
    draw.rectangle((image_x - 1, top - 1, image_x + clean.width, top + clean.height), outline=(95, 95, 95), width=1)
    x_ticks, y_ticks = _ticks(crop[0], crop[2], tick_step), _ticks(crop[1], crop[3], tick_step)
    for value in x_ticks:
        x = image_x + (value - crop[0]) * scale
        draw.line((x, top - 7, x, top - 2), fill=(90, 90, 90), width=1)
        draw.line((x, top + clean.height + 2, x, top + clean.height + 7), fill=(90, 90, 90), width=1)
        text_width = draw.textlength(str(value), font=tick_font)
        draw.text((x - text_width / 2, top - 26), str(value), font=tick_font, fill=(80, 80, 80))
        draw.text((x - text_width / 2, top + clean.height + 10), str(value), font=tick_font, fill=(80, 80, 80))
    for value in y_ticks:
        y = top + (value - crop[1]) * scale
        draw.line((image_x - 7, y, image_x - 2, y), fill=(90, 90, 90), width=1)
        text_width = draw.textlength(str(value), font=tick_font)
        draw.text((image_x - 12 - text_width, y - 9), str(value), font=tick_font, fill=(80, 80, 80))
    y = top + clean.height + 44
    for line in instructions:
        draw.text((16, y), line, font=label_font, fill=(50, 50, 50))
        y += 25
    return board, dict(source_pixel_crop=list(crop), scale=scale,
                       clean_pixel_box=[image_x, top, image_x + clean.width, top + clean.height],
                       clean_RGB_sha256=hashlib.sha256(clean.tobytes()).hexdigest(),
                       x_tick_source_pixels=x_ticks, y_tick_source_pixels=y_ticks,
                       coordinate_convention="original source raster top-left=(0,0), x right, y down; integer pixel coordinates",
                       point_or_leader_or_text_inside_clean_pixels=False)


def build_presentation(descriptor):
    """Write one two-view/three-layer sheet and two clean main-layer crops.

    Required: cycle_id, roles[2], panels{full/main/thin:[role,image identity]},
    crops{role:[LTRB]}, output_dir. Optional: markers{role:{layer:[site A/B,
    screen_side L/R, original-raster xy, candidate/hypothetical/ambiguous state,
    visible bool]}}, guides{role:text}, integer scale (default 1), tick_step
    (default 50), font identity. No data, geometry, result or mapping is inferred.
    """
    started, cpu = time.perf_counter(), time.process_time()
    if descriptor.get("cycle_id") != CYCLE or set(descriptor.get("panels", {})) != set(KEYS):
        raise ValueError("020_full_main_thin_RGB_descriptor_required")
    roles = descriptor.get("roles")
    if not isinstance(roles, (list, tuple)) or len(roles) != 2 or len(set(roles)) != 2:
        raise ValueError("exactly_two_ordered_view_roles_required")
    scale, tick_step = descriptor.get("scale", 1), descriptor.get("tick_step", 50)
    if not isinstance(scale, int) or isinstance(scale, bool) or not 1 <= scale <= 3:
        raise ValueError("one_shared_integer_scale_1_to_3_required")
    if not isinstance(tick_step, int) or isinstance(tick_step, bool) or tick_step <= 0:
        raise ValueError("positive_original_pixel_tick_step_required")
    if set(descriptor.get("crops", {})) != set(roles):
        raise ValueError("one_parent_shared_crop_per_role_required")
    guides = descriptor.get("guides", {})
    if not set(guides) <= set(roles) or any(not isinstance(text, str) or len(text) > 240 for text in guides.values()):
        raise ValueError("guides_must_be_short_parent_text_for_authorized_roles")
    output = _fresh_path(descriptor["output_dir"])
    font_path = verified(descriptor["font"]) if "font" in descriptor else DEFAULT_FONT.resolve(strict=True)
    font_ref = identity(font_path)
    references, panels = {}, {}
    for layer in KEYS:
        rows = descriptor["panels"][layer]
        references[layer] = {row["role"]: row for row in rows}
        if len(rows) != 2 or set(references[layer]) != set(roles):
            raise ValueError("all_three_layers_require_both_bound_views")
        panels[layer] = {role: _rgb_png(references[layer][role]["image"]) for role in roles}
    crops = {}
    for role in roles:
        size = panels["full"][role].size
        if any(panels[layer][role].size != size for layer in KEYS):
            raise ValueError("full_main_thin_must_share_original_frame_resolution_per_view")
        crops[role] = _box(descriptor["crops"][role], size)
    markers = _markers(descriptor, roles)
    timings = dict(bind_and_decode_s=time.perf_counter() - started)
    output.mkdir(parents=True, exist_ok=False)
    step = time.perf_counter()
    sheet, cells = _sheet(panels, roles, crops, markers, guides, scale, font_path)
    sheet_record = _save(output / "01.png", sheet)
    sheet_record.update(cells=cells, layout="two_view_rows_by_full_main_thin_columns",
                        markers_from_parent_only=True, all_marker_text_in_margins=True)
    sheet.close()
    timings["sheet_s"] = time.perf_counter() - step
    clean_records = {}
    step = time.perf_counter()
    for number, role in enumerate(roles, start=1):
        board, details = _clean_main(panels["main"][role], crops[role], scale, number,
                                     guides.get(role, ""), tick_step, font_path)
        record = _save(output / ("0" + str(number + 1) + ".png"), board)
        record.update(details)
        with Image.open(record["image"]["path"]) as saved:
            digest = hashlib.sha256(saved.crop(details["clean_pixel_box"]).tobytes()).hexdigest()
        if digest != details["clean_RGB_sha256"]:
            raise ValueError("circling_crop_is_not_exact_unannotated_main_RGB")
        record["clean_source_pixels_verified"] = True
        clean_records[role] = record
        board.close()
    timings["two_clean_crops_s"] = time.perf_counter() - step
    if {path.name for path in output.iterdir()} != {"01.png", "02.png", "03.png"}:
        raise ValueError("witness_output_must_only_contain_the_three_local_PNGs")
    for layer in KEYS:
        for role in roles:
            verified(references[layer][role]["image"])
            panels[layer][role].close()
    if identity(font_path) != font_ref:
        raise ValueError("witness_font_changed")
    return dict(cycle_id=CYCLE, status="layer_witness_sheet_written", directory=str(output),
                sheet=sheet_record, clean_main_crops=clean_records, roles=list(roles),
                layer_labels=dict(zip(KEYS, LABELS)), crops={r: list(crops[r]) for r in roles}, scale=scale,
                tick_step_original_pixels=tick_step, guides=guides, font=font_ref, Pillow_version=PILLOW_VERSION,
                marker_semantics="Only supplied A/B and screen L/R locations; hypothetical/ambiguous margin indicators do not establish correspondence or tissue identity.",
                user_choices="For A and B separately: same site / not corresponding / unclear / mark in clean crop. Screen left/right means image location only.",
                no_new_geometry_or_correspondence=True, source_images_modified=False,
                output_only_three_local_display_PNGs=True, timings=timings,
                wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu, resources=_memory())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--descriptor", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    if args.self_check:
        print(json.dumps(self_check(), ensure_ascii=False))
        return
    if args.descriptor is None or args.receipt is None:
        parser.error("--descriptor and --receipt are required for a real layer witness sheet")
    descriptor_path = args.descriptor.resolve(strict=True)
    descriptor_ref = identity(descriptor_path)
    descriptor = json.loads(descriptor_path.read_bytes())
    output = (HERE / descriptor["output_dir"]).resolve()
    receipt_path = (HERE / args.receipt).resolve()
    if not receipt_path.is_relative_to(HERE) or receipt_path.is_relative_to(output) or receipt_path.exists():
        raise ValueError("technical_receipt_requires_a_fresh_020_path_outside_display_directory")
    result = build_presentation(descriptor)
    if identity(descriptor_path) != descriptor_ref:
        raise ValueError("parent_witness_descriptor_changed")
    result["descriptor"] = descriptor_ref
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
    print(json.dumps(dict(status=result["status"], directory=result["directory"])))


def self_check():
    """Pure synthetic layer images/projections only; never opens actual evidence."""
    import ast
    import tempfile
    started, cpu = time.perf_counter(), time.process_time()
    scratch = HERE / "private/presentation_synthetic"
    scratch.mkdir(parents=True, exist_ok=True)
    checks = {}
    with tempfile.TemporaryDirectory(prefix="check_", dir=scratch) as temporary:
        root = Path(temporary).resolve()
        if not root.is_relative_to(scratch.resolve()):
            raise ValueError("synthetic_scratch_escaped_020")
        roles = ["front", "angled"]
        panels = {}
        for layer_number, layer in enumerate(KEYS):
            panels[layer] = []
            for number, role in enumerate(roles):
                image = Image.new("RGB", (640, 360), (215 - layer_number * 20, 225 - number * 15, 235))
                draw = ImageDraw.Draw(image)
                draw.rectangle((115, 170, 195, 186), fill=(30, 45, 50))
                draw.rectangle((440, 170, 520, 186), fill=(30, 45, 50))
                path = root / (layer + "_" + role + ".png")
                image.save(path, format="PNG")
                panels[layer].append(dict(role=role, image=identity(path)))
        marker_rows = [dict(site="A", screen_side="L", xy=[150, 192], state="candidate"),
                       dict(site="A", screen_side="R", xy=[480, 192], state="hypothetical"),
                       dict(site="B", screen_side="L", xy=[100, 210], state="ambiguous"),
                       dict(site="B", screen_side="R", xy=None, state="ambiguous", visible=False)]
        markers = {role: {layer: marker_rows for layer in KEYS} for role in roles}
        descriptor = dict(cycle_id=CYCLE, roles=roles, panels=panels,
                          crops=dict(front=[75, 150, 565, 278], angled=[65, 145, 555, 273]),
                          markers=markers, guides=dict(front="合成正面定位说明", angled="合成斜侧定位说明"),
                          output_dir=str(root / "first"))
        first = build_presentation(descriptor)
        descriptor["output_dir"] = str(root / "repeat")
        second = build_presentation(descriptor)
        checks["exact_three_PNG_outputs"] = {path.name for path in Path(first["directory"]).iterdir()} == {"01.png", "02.png", "03.png"}
        cells = first["sheet"]["cells"]
        checks["two_view_rows_three_layer_columns"] = len(cells) == 6 and {(row["role"], row["layer"]) for row in cells} == {(role, layer) for role in roles for layer in KEYS}
        checks["same_native_crop_size_every_layer_per_view"] = all(len({(row["box"][2] - row["box"][0], row["box"][3] - row["box"][1]) for row in cells if row["role"] == role}) == 1 for role in roles)
        checks["marker_text_all_outside_eyeregion"] = all(m["margin_text_top"] >= row["box"][3] for row in cells for m in row["markers"])
        checks["only_hypothetical_and_ambiguous_status_indicators"] = all(
            m["margin_label"] == m["site"] + "-" + m["screen_side"] + (" " + STATE_TEXT[m["state"]] if STATE_TEXT[m["state"]] else "")
            for row in cells for m in row["markers"])
        checks["invisible_or_absent_projections_not_invented"] = all(not m["drawn"] for row in cells for m in row["markers"] if not m["visible"])
        checks["three_visible_parent_points_each_cell"] = all(sum(m["drawn"] for m in row["markers"]) == 3 for row in cells)
        checks["clean_main_crops_contain_no_marker_or_text_overlay"] = all(row["clean_source_pixels_verified"] and not row["point_or_leader_or_text_inside_clean_pixels"] for row in first["clean_main_crops"].values())
        for role in roles:
            record = first["clean_main_crops"][role]
            with Image.open(record["image"]["path"]) as saved, Image.open(next(row["image"]["path"] for row in panels["main"] if row["role"] == role)) as source:
                checks[role + "_clean_exact_original_main_crop"] = saved.crop(record["clean_pixel_box"]).tobytes() == source.crop(descriptor["crops"][role]).tobytes()
        checks["source_coordinate_ticks_in_original_pixel_units"] = all(row["x_tick_source_pixels"] and row["y_tick_source_pixels"] and row["scale"] == 1 for row in first["clean_main_crops"].values())
        checks["PNG_metadata_stripped"] = all(row["PNG_chunks"] == ["IDAT", "IEND", "IHDR"] for row in [first["sheet"], *first["clean_main_crops"].values()])
        checks["same_inputs_reproduce_all_PNG_bytes"] = first["sheet"]["image"]["sha256"] == second["sheet"]["image"]["sha256"] and all(first["clean_main_crops"][role]["image"]["sha256"] == second["clean_main_crops"][role]["image"]["sha256"] for role in roles)
        checks["AST_valid"] = isinstance(ast.parse(Path(__file__).read_text(encoding="utf8")), ast.Module)
    if not all(checks.values()):
        raise AssertionError("layer_witness_synthetic_check_failed: " + ",".join(key for key, value in checks.items() if not value))
    return dict(scope="synthetic RGB layers, projections and coordinate crops only; no actual data, geometry or results",
                passed=True, total=len(checks), checks=checks,
                wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu, resources=_memory())


if __name__ == "__main__":
    main()


