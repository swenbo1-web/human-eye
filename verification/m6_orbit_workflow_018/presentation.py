"""Create a neutral parent-provided guide and two-view before/options gallery.

Only the parent's precomputed crops are accepted.  No candidate-driven crop,
overlay, image generation, geometry processing, or method mapping is performed.
The technical receipt belongs outside the display directory.
"""

import argparse
import ctypes
import hashlib
import json
import math
import numbers
from pathlib import Path
import shutil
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
CYCLE = "M6-ORBIT-WORKFLOW-018"
KEYS = ("before", "1", "2")
LABELS = ("修前", "样本 1", "样本 2")
DEFAULT_FONT = Path("C:/Windows/Fonts/msyhbd.ttc")
STATUSES = {"delivered": "", "zero": "零改", "failed": "失败", "no_delivery": "未交付"}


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
        raise ValueError("display_output_must_be_a_fresh_subdirectory_of_018")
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


def _write_board(path, board, boxes, prepared):
    board.info.clear()
    board.save(path, format="PNG", compress_level=6)
    chunks = _critical_png_only(path)
    with Image.open(path) as actual:
        actual.load()
        if actual.mode != "RGB" or actual.size != board.size:
            raise ValueError("display_PNG_shape_changed_during_save")
        for row in boxes:
            expected = prepared[row["panel"], row["role"]]
            if actual.crop(row["box"]).tobytes() != expected.tobytes():
                raise ValueError("saved_panel_pixels_differ_from_the_bound_real_images")
        pixel_sha = hashlib.sha256(actual.tobytes()).hexdigest()
    return dict(image=identity(path), dimensions=list(board.size), RGB_sha256=pixel_sha,
                PNG_chunks=chunks, panel_pixel_boxes=boxes,
                all_saved_panels_exact=True, metadata_stripped=True)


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


def _status(value):
    if value not in STATUSES:
        raise ValueError("neutral_status_must_be_delivered_zero_failed_or_no_delivery")
    return value


def _write_guide(path, image, source):
    """Lossless RGB copy of the parent's already annotated BEFORE portrait."""
    image.info.clear()
    image.save(path, format="PNG", compress_level=6)
    chunks = _critical_png_only(path)
    with Image.open(path) as saved:
        saved.load()
        if saved.mode != "RGB" or saved.size != image.size or saved.tobytes() != image.tobytes():
            raise ValueError("parent_annotated_guide_RGB_changed")
        digest = hashlib.sha256(saved.tobytes()).hexdigest()
    return dict(image=identity(path), dimensions=list(image.size), RGB_sha256=digest,
                source=source, source_scale=1, PNG_chunks=chunks, metadata_stripped=True,
                source_RGB_exact=True, annotation_source="parent-provided actual BEFORE portrait; orange target and blue healthy reference supplied upstream",
                new_annotation_or_geometry_drawn_here=False)


def _gallery(panels, references, roles, crops, statuses, scale, font_path):
    prepared, missing = {}, {}
    status_font = ImageFont.truetype(str(font_path), size=30, index=0)
    for role in roles:
        box = crops[role]
        size = ((box[2] - box[0]) * scale, (box[3] - box[1]) * scale)
        for key in KEYS:
            if role in panels[key]:
                image = panels[key][role].crop(box)
                if scale != 1:
                    image = image.resize(size, Image.Resampling.LANCZOS)
                missing[key, role] = False
            else:
                image = Image.new("RGB", size, (255, 255, 255))
                draw = ImageDraw.Draw(image)
                row_status = references[key].get(role, {}).get("status", statuses.get(key, "no_delivery"))
                label = STATUSES[_status(row_status)] or STATUSES["no_delivery"]
                _center(draw, label, status_font, 0, 0, size[0], size[1])
                missing[key, role] = True
            prepared[key, role] = image
    row_sizes = {role: prepared["before", role].size for role in roles}
    cell_width = max(248, *(value[0] for value in row_sizes.values()))
    outer, gap, header, view_header, row_gap = 24, 20, 114, 54, 28
    width = 2 * outer + len(KEYS) * cell_width + (len(KEYS) - 1) * gap
    height = 2 * outer + header + sum(view_header + row_sizes[role][1] for role in roles) + row_gap * (len(roles) - 1)
    board = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(board)
    font = ImageFont.truetype(str(font_path), size=44, index=0)
    view_font = ImageFont.truetype(str(font_path), size=30, index=0)
    for column, (key, label) in enumerate(zip(KEYS, LABELS)):
        x = outer + column * (cell_width + gap)
        _center(draw, label, font, x, outer, cell_width, 70)
        if key != "before" and STATUSES[statuses[key]]:
            _center(draw, STATUSES[statuses[key]], status_font, x, outer + 70, cell_width, 40)
    y, boxes = outer + header, []
    for view_number, role in enumerate(roles, start=1):
        _center(draw, "视角 " + str(view_number), view_font, outer, y, width - 2 * outer, view_header)
        y += view_header
        for column, key in enumerate(KEYS):
            image = prepared[key, role]
            x = outer + column * (cell_width + gap) + (cell_width - image.width) // 2
            board.paste(image, (x, y))
            boxes.append(dict(panel=key, role=role, box=[x, y, x + image.width, y + image.height],
                              placeholder=missing[key, role],
                              status=references[key].get(role, {}).get("status", statuses.get(key, "delivered"))))
        y += row_sizes[role][1] + row_gap
    return board, boxes, prepared


def build_presentation(descriptor):
    """Write guide 01.png, two-view/three-column 02.png and available models.

    Parent inputs: ``guide.image`` is the already marked real BEFORE portrait;
    ``roles`` fixes front/angled order; ``panels`` maps before/1/2 to role/image
    rows. Candidate image rows may be absent. ``statuses`` maps neutral numbers
    to delivered/zero/failed/no_delivery. ``crops`` optionally supplies shared
    LTRB boxes, otherwise full frames; ``panel_scale`` defaults to native 1:1.
    ``models`` optionally supplies identities or null. Missing files are retained
    as visible neutral failure/no-delivery cells, with no fabricated geometry.
    """
    started, cpu = time.perf_counter(), time.process_time()
    timings = {}
    if descriptor.get("cycle_id") != CYCLE or set(descriptor.get("panels", {})) != set(KEYS):
        raise ValueError("018_neutral_before_1_2_descriptor_required")
    roles = descriptor.get("roles")
    if not isinstance(roles, (list, tuple)) or len(roles) != 2 or len(set(roles)) != 2:
        raise ValueError("two_ordered_front_and_angled_roles_required")
    scale = descriptor.get("panel_scale", 1)
    if not isinstance(scale, numbers.Integral) or isinstance(scale, bool) or not 1 <= scale <= 4:
        raise ValueError("one_integer_panel_scale_between_1_and_4_required")
    destination = _fresh_path(descriptor["output_dir"])
    font_path = verified(descriptor["font"]) if "font" in descriptor else DEFAULT_FONT.resolve(strict=True)
    font_identity = identity(font_path)
    ImageFont.truetype(str(font_path), size=44, index=0)
    guide_ref = descriptor["guide"]["image"]
    guide = _rgb_png(guide_ref)
    references, panels, missing_inputs = {}, {}, []
    for key in KEYS:
        rows = descriptor["panels"][key]
        references[key] = {row["role"]: row for row in rows}
        if len(rows) != len(references[key]) or not set(references[key]) <= set(roles):
            raise ValueError("neutral_image_rows_require_distinct_authorized_roles")
        panels[key] = {}
        for role, row in references[key].items():
            if "status" in row:
                _status(row["status"])
            ref = row.get("image")
            if ref is None or not Path(ref["path"]).exists():
                missing_inputs.append(dict(panel=key, role=role, reason="no_bound_image_available"))
                continue
            panels[key][role] = _rgb_png(ref)
    if set(panels["before"]) != set(roles):
        raise ValueError("both_actual_BEFORE_views_are_required_for_fair_comparison")
    statuses = {key: _status(descriptor.get("statuses", {}).get(key,
                    "delivered" if set(panels[key]) == set(roles) else "no_delivery")) for key in ("1", "2")}
    if not set(descriptor.get("statuses", {})) <= {"1", "2"}:
        raise ValueError("neutral_status_keys_must_only_be_1_and_2")
    crops = {}
    requested_crops = descriptor.get("crops", {})
    if requested_crops and set(requested_crops) != set(roles):
        raise ValueError("shared_crop_must_cover_both_fixed_roles")
    for role in roles:
        size = panels["before"][role].size
        if any(role in panels[key] and panels[key][role].size != size for key in ("1", "2")):
            raise ValueError("actual_candidate_and_BEFORE_views_must_share_native_resolution")
        crops[role] = _box(requested_crops.get(role, [0, 0, *size]), size)
    model_refs = descriptor.get("models", {})
    if not set(model_refs) <= {"1", "2"}:
        raise ValueError("only_neutral_1_and_2_model_keys_are_allowed")
    model_paths, models = {}, {}
    for key in ("1", "2"):
        ref = model_refs.get(key)
        if ref is None or not Path(ref["path"]).exists():
            models[key] = dict(status="not_available", copied=False)
            continue
        path = verified(ref)
        if path.suffix.lower() != ".blend":
            raise ValueError("neutral_model_copy_requires_a_bound_blend_file")
        model_paths[key] = path
    timings["verify_and_decode_s"] = time.perf_counter() - started
    destination.mkdir(parents=True, exist_ok=False)
    step = time.perf_counter()
    guide_record = _write_guide(destination / "01.png", guide, guide_ref)
    timings["parent_guide_copy_s"] = time.perf_counter() - step
    step = time.perf_counter()
    board, boxes, prepared = _gallery(panels, references, roles, crops, statuses, int(scale), font_path)
    comparison = _write_board(destination / "02.png", board, boxes, prepared)
    comparison.update(layout="two_fixed_view_rows_by_before_sample1_sample2_columns",
                      actual_image_cells=sum(not row["placeholder"] for row in boxes),
                      visible_status_placeholders=sum(row["placeholder"] for row in boxes),
                      comparison_images_have_no_overlays=True)
    del board, prepared
    timings["comparison_board_s"] = time.perf_counter() - step
    step = time.perf_counter()
    for key, source in model_paths.items():
        output = destination / (key + ".blend")
        shutil.copyfile(source, output)
        copied = identity(output)
        if any(copied[field] != model_refs[key][field] for field in ("bytes", "sha256")):
            raise ValueError("neutral_blend_copy_changed_bytes")
        verified(model_refs[key])
        models[key] = dict(status="byte_identical_copy", copied=True, model=copied)
    timings["available_native_model_copies_s"] = time.perf_counter() - step
    expected = {"01.png", "02.png"} | {key + ".blend" for key in model_paths}
    if {path.name for path in destination.iterdir()} != expected:
        raise ValueError("gallery_directory_contains_unexpected_or_non_neutral_files")
    verified(guide_ref)
    for key in KEYS:
        for role in panels[key]:
            verified(references[key][role]["image"])
            panels[key][role].close()
    guide.close()
    if identity(font_path) != font_identity:
        raise ValueError("presentation_font_changed")
    return dict(cycle_id=CYCLE, status="neutral_gallery_written", directory=str(destination),
                guide=guide_record, comparison=comparison, models=models, roles=list(roles),
                labels=list(LABELS), statuses=statuses, missing_image_inputs=missing_inputs,
                crops={role: list(crops[role]) for role in roles}, panel_scale=int(scale),
                resampling="native pixels at scale1; identical Pillow LANCZOS if parent requests larger scale",
                crop_selection="parent supplied shared crop, or full native frames; no candidate inference",
                healthy_reference="separately present in the parent-marked guide; no extra reference generated",
                font=font_identity, font_collection_index=0, label_font_px=44, Pillow_version=PILLOW_VERSION,
                mapping_read_or_disclosed=False, source_images_modified=False,
                output_directory_only_neutral_display_files=True,
                native_copy_integrity_scope="byte copies only; parent supplies independent actual save/reopen proof",
                timings=timings, wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu,
                resources=_memory())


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
        parser.error("--descriptor and --receipt are required for an actual neutral gallery")
    descriptor_path = args.descriptor.resolve(strict=True)
    descriptor_identity = identity(descriptor_path)
    descriptor = json.loads(descriptor_path.read_bytes())
    receipt_path = (HERE / args.receipt).resolve()
    destination = (HERE / descriptor["output_dir"]).resolve()
    if (not receipt_path.is_relative_to(HERE) or receipt_path.is_relative_to(destination)
            or receipt_path.exists() or receipt_path.is_symlink()):
        raise ValueError("technical_receipt_requires_a_fresh_018_path_outside_the_display_directory")
    result = build_presentation(descriptor)
    if identity(descriptor_path) != descriptor_identity:
        raise ValueError("gallery_descriptor_changed_during_execution")
    result["descriptor"] = descriptor_identity
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
    print(json.dumps(dict(status=result["status"], output_directory=result["directory"])))


def self_check():
    """Synthetic RGB/status and fake model byte-copy fixtures; no real inputs."""
    import ast
    import copy
    import tempfile
    started, cpu = time.perf_counter(), time.process_time()
    scratch = HERE / "private/presentation_synthetic"
    scratch.mkdir(parents=True, exist_ok=True)
    checks = {}
    with tempfile.TemporaryDirectory(prefix="check_", dir=scratch) as temporary:
        root = Path(temporary).resolve()
        if not root.is_relative_to(scratch.resolve()):
            raise ValueError("synthetic_scratch_escaped_018")
        roles = ["front", "angled"]
        panels = {}
        for column, key in enumerate(KEYS):
            panels[key] = []
            for view, role in enumerate(roles):
                image = Image.new("RGB", (320, 240), (230 - 10 * column, 235, 230 - 10 * view))
                ImageDraw.Draw(image).rectangle((90, 60, 180, 140), fill=(40 + column * 15, 65 + view * 35, 95))
                path = root / (key + "_" + role + ".png")
                image.save(path, format="PNG")
                panels[key].append(dict(role=role, image=identity(path)))
        guide = Image.new("RGB", (360, 360), (235, 235, 235))
        draw = ImageDraw.Draw(guide)
        draw.rectangle((60, 100, 130, 190), outline=(255, 144, 0), width=6)
        draw.rectangle((230, 100, 300, 190), outline=(0, 105, 255), width=6)
        guide_path = root / "parent_marked_guide.png"
        guide.save(guide_path, format="PNG")
        models = {}
        for key in ("1", "2"):
            path = root / ("synthetic_" + key + ".blend")
            path.write_bytes(b"SYNTHETIC COPY TEST ONLY; NOT A REAL BLENDER MODEL " + key.encode())
            models[key] = identity(path)
        descriptor = dict(cycle_id=CYCLE, panels=panels, roles=roles,
                          guide=dict(image=identity(guide_path)), models=models,
                          statuses={"1": "delivered", "2": "zero"}, output_dir=str(root / "first"))
        first = build_presentation(descriptor)
        descriptor["output_dir"] = str(root / "repeat")
        repeat = build_presentation(descriptor)
        checks["six_real_panels_two_views_three_columns"] = first["comparison"]["actual_image_cells"] == 6 and first["comparison"]["visible_status_placeholders"] == 0
        checks["neutral_labels_and_visible_zero_status"] = first["labels"] == list(LABELS) and first["statuses"]["2"] == "zero"
        checks["default_crops_full_frame_one_to_one"] = first["panel_scale"] == 1 and all(box == [0, 0, 320, 240] for box in first["crops"].values())
        checks["guide_RGB_copied_exactly"] = first["guide"]["source_RGB_exact"] and first["guide"]["RGB_sha256"] == hashlib.sha256(guide.tobytes()).hexdigest()
        checks["both_numbered_model_copies_exact"] = all(row["copied"] for row in first["models"].values())
        checks["only_two_PNGs_and_two_numbered_models"] = first["output_directory_only_neutral_display_files"] and {p.name for p in Path(first["directory"]).iterdir()} == {"01.png", "02.png", "1.blend", "2.blend"}
        checks["PNG_chunks_only_critical"] = all(row["PNG_chunks"] == ["IDAT", "IEND", "IHDR"] for row in (first["guide"], first["comparison"]))
        checks["repeat_outputs_byte_identical"] = first["guide"]["image"]["sha256"] == repeat["guide"]["image"]["sha256"] and first["comparison"]["image"]["sha256"] == repeat["comparison"]["image"]["sha256"]
        partial = copy.deepcopy(descriptor)
        partial.update(output_dir=str(root / "partial"), models={"1": None}, statuses={"1": "failed", "2": "no_delivery"})
        partial["panels"]["1"] = [partial["panels"]["1"][0]]
        partial["panels"]["2"] = []
        partial["crops"] = {role: [70, 40, 220, 180] for role in roles}
        partial["panel_scale"] = 2
        failed = build_presentation(partial)
        checks["missing_cells_preserved_as_visible_neutral_status"] = failed["comparison"]["visible_status_placeholders"] == 3 and failed["statuses"] == {"1": "failed", "2": "no_delivery"}
        checks["missing_models_are_not_fabricated"] = not any(row["copied"] for row in failed["models"].values()) and {p.name for p in Path(failed["directory"]).iterdir()} == {"01.png", "02.png"}
        checks["parent_crop_and_common_scale_retained"] = failed["crops"] == partial["crops"] and failed["panel_scale"] == 2
        boxes = failed["comparison"]["panel_pixel_boxes"]
        checks["missing_and_real_cells_same_view_size"] = all(len({(row["box"][2] - row["box"][0], row["box"][3] - row["box"][1]) for row in boxes if row["role"] == role}) == 1 for role in roles)
        checks["source_AST_parses"] = isinstance(ast.parse(Path(__file__).read_text(encoding="utf8")), ast.Module)
    if not all(checks.values()):
        raise AssertionError("gallery_synthetic_check_failed: " + ",".join(k for k, value in checks.items() if not value))
    return dict(scope="synthetic PNGs/status placeholders and explicitly fake byte-copy fixtures only; no actual images, models, mapping or Blender",
                passed=True, total=len(checks), checks=checks, wall_s=time.perf_counter() - started,
                CPU_s=time.process_time() - cpu, resources=_memory())


if __name__ == "__main__":
    main()


