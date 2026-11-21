"""Create neutral blind-review boards from bound real PNGs and saved .blends.

Only the parent's precomputed crops are accepted.  No candidate-driven crop,
overlay, image generation, geometry processing, or method mapping is performed.
The technical receipt belongs outside the display directory.
"""

import argparse
import ctypes
import hashlib
import json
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
CYCLE = "M6-LOCAL-REFERENCE-016"
KEYS = ("reference", "before", "1", "2")
LABELS = ("参考", "修前", "方案 1", "方案 2")
DEFAULT_FONT = Path("C:/Windows/Fonts/msyhbd.ttc")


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
        raise ValueError("display_output_must_be_a_fresh_subdirectory_of_016")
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


def _board(panels, roles, font_path, crops=None, scale=1):
    prepared = {}
    for role in roles:
        for key in KEYS:
            image = panels[key][role]
            if crops is not None:
                image = image.crop(crops[role])
                image = image.resize((image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
            prepared[key, role] = image
    row_sizes = {role: prepared[KEYS[0], role].size for role in roles}
    cell_width = max(248, *(value[0] for value in row_sizes.values()))
    outer, gap, header, view_header, row_gap = 24, 20, 88, 54, 28
    width = 2 * outer + 4 * cell_width + 3 * gap
    height = 2 * outer + header + sum(view_header + row_sizes[role][1] for role in roles) + row_gap * (len(roles) - 1)
    board = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(board)
    label_font = ImageFont.truetype(str(font_path), size=44, index=0)
    view_font = ImageFont.truetype(str(font_path), size=30, index=0)
    for column, label in enumerate(LABELS):
        _center(draw, label, label_font, outer + column * (cell_width + gap), outer,
                cell_width, header)
    y = outer + header
    boxes = []
    for view_number, role in enumerate(roles, start=1):
        _center(draw, "视角 " + str(view_number), view_font, outer, y, width - 2 * outer, view_header)
        y += view_header
        for column, key in enumerate(KEYS):
            image = prepared[key, role]
            x = outer + column * (cell_width + gap) + (cell_width - image.width) // 2
            board.paste(image, (x, y))
            boxes.append(dict(panel=key, role=role, box=[x, y, x + image.width, y + image.height]))
        y += row_sizes[role][1] + row_gap
    return board, boxes, prepared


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


def build_presentation(descriptor):
    """Build exactly two PNG boards and two byte-identical numbered blends.

    ``panels`` has reference/before/1/2 lists of role/image-identity rows.
    ``roles`` optionally gives the two display roles in order. ``crops`` maps
    those roles to frozen [left, top, right, bottom] boxes. ``models`` contains
    identities keyed 1/2; ``output_dir`` is a fresh path under this 016 batch.
    ``local_scale`` is one positive integer for both views and all four columns.
    """
    started, cpu = time.perf_counter(), time.process_time()
    timings = {}
    if descriptor.get("cycle_id") != CYCLE or set(descriptor.get("panels", {})) != set(KEYS):
        raise ValueError("016_neutral_reference_before_1_2_descriptor_required")
    if set(descriptor.get("models", {})) != {"1", "2"}:
        raise ValueError("exactly_two_neutral_numbered_models_required")
    scale = descriptor.get("local_scale", 3)
    if not isinstance(scale, numbers.Integral) or isinstance(scale, bool) or not 1 <= scale <= 8:
        raise ValueError("one_integer_local_scale_between_1_and_8_required")
    destination = _fresh_path(descriptor["output_dir"])
    font_path = verified(descriptor["font"]) if "font" in descriptor else DEFAULT_FONT.resolve(strict=True)
    font_identity = identity(font_path)
    # Loading the font before any outputs also catches a wrong TTC/font binding.
    ImageFont.truetype(str(font_path), size=44, index=0)
    references = {}
    for key in KEYS:
        rows = descriptor["panels"][key]
        by_role = {row["role"]: row for row in rows}
        if len(rows) != 2 or len(by_role) != 2:
            raise ValueError("each_neutral_panel_requires_both_distinct_views")
        references[key] = by_role
    roles = descriptor.get("roles", [row["role"] for row in descriptor["panels"]["before"]])
    if len(roles) != 2 or len(set(roles)) != 2 or any(set(rows) != set(roles) for rows in references.values()):
        raise ValueError("all_four_columns_must_have_the_same_two_view_roles")
    if set(descriptor.get("crops", {})) != set(roles):
        raise ValueError("one_parent_frozen_crop_box_for_each_view_required")
    panels = {key: {role: _rgb_png(references[key][role]["image"]) for role in roles} for key in KEYS}
    crops = {}
    for role in roles:
        size = panels[KEYS[0]][role].size
        if any(panels[key][role].size != size for key in KEYS):
            raise ValueError("reference_before_and_both_options_must_share_native_view_resolution")
        crops[role] = _box(descriptor["crops"][role], size)
    model_paths = {key: verified(descriptor["models"][key]) for key in ("1", "2")}
    if any(path.suffix.lower() != ".blend" for path in model_paths.values()):
        raise ValueError("numbered_models_must_be_actual_bound_blend_files")
    timings["verify_and_decode_s"] = time.perf_counter() - started
    destination.mkdir(parents=True, exist_ok=False)
    step = time.perf_counter()
    board, boxes, prepared = _board(panels, roles, font_path)
    full = _write_board(destination / "01.png", board, boxes, prepared)
    del board, prepared
    timings["full_frame_board_s"] = time.perf_counter() - step
    step = time.perf_counter()
    board, boxes, prepared = _board(panels, roles, font_path, crops, int(scale))
    local = _write_board(destination / "02.png", board, boxes, prepared)
    del board, prepared
    timings["local_board_s"] = time.perf_counter() - step
    step = time.perf_counter()
    models = {}
    for key, source in model_paths.items():
        output = destination / (key + ".blend")
        shutil.copyfile(source, output)
        copied = identity(output)
        if any(copied[field] != descriptor["models"][key][field] for field in ("bytes", "sha256")):
            raise ValueError("numbered_native_blend_copy_changed_bytes")
        verified(descriptor["models"][key])
        models[key] = copied
    timings["native_blend_copies_s"] = time.perf_counter() - step
    expected_names = {"01.png", "02.png", "1.blend", "2.blend"}
    if {path.name for path in destination.iterdir()} != expected_names:
        raise ValueError("display_directory_must_only_contain_neutral_PNGs_and_numbered_blends")
    for key in KEYS:
        for role in roles:
            verified(references[key][role]["image"])
    if identity(font_path) != font_identity:
        raise ValueError("presentation_font_changed")
    for column in panels.values():
        for image in column.values():
            image.close()
    return dict(cycle_id=CYCLE, status="neutral_display_package_written", directory=str(destination),
                boards=dict(full_frame=full, local_magnified=local), models=models,
                roles=roles, labels=list(LABELS), crops={role: list(crops[role]) for role in roles},
                full_frame_scale=1, local_scale=int(scale), resampling="Pillow LANCZOS, identically applied",
                crop_selection="parent-supplied frozen boxes; no candidate-dependent inference",
                font=font_identity, font_collection_index=0, label_font_px=44, Pillow_version=PILLOW_VERSION,
                mapping_read_or_disclosed=False, source_images_modified=False,
                output_directory_only_display_files=True, native_blends_byte_identical=True,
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
        parser.error("--descriptor and --receipt are required for actual display packaging")
    descriptor_path = args.descriptor.resolve(strict=True)
    descriptor_identity = identity(descriptor_path)
    descriptor = json.loads(descriptor_path.read_bytes())
    receipt_path = (HERE / args.receipt).resolve()
    destination = (HERE / descriptor["output_dir"]).resolve()
    if (not receipt_path.is_relative_to(HERE) or receipt_path.is_relative_to(destination)
            or receipt_path.exists() or receipt_path.is_symlink()):
        raise ValueError("technical_receipt_requires_a_fresh_path_outside_the_display_directory_inside_016")
    result = build_presentation(descriptor)
    if identity(descriptor_path) != descriptor_identity:
        raise ValueError("presentation_descriptor_changed_during_execution")
    result["descriptor"] = descriptor_identity
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
    print(json.dumps(dict(status=result["status"], output_directory=result["directory"])))


def self_check():
    """Exercise synthetic pixels only, with fake model bytes explicitly scoped."""
    import ast
    import tempfile
    started, cpu = time.perf_counter(), time.process_time()
    scratch = HERE / "private/presentation_synthetic"
    scratch.mkdir(parents=True, exist_ok=True)
    checks = {}
    with tempfile.TemporaryDirectory(prefix="check_", dir=scratch) as temporary:
        root = Path(temporary).resolve()
        if not root.is_relative_to(scratch.resolve()):
            raise ValueError("synthetic_scratch_escaped_its_registered_directory")
        roles = ["first", "second"]
        panels = {}
        for column, key in enumerate(KEYS):
            panels[key] = []
            for view, role in enumerate(roles):
                image = Image.new("RGB", (320, 240), (235 - 10 * column, 235, 235 - 10 * view))
                draw = ImageDraw.Draw(image)
                draw.rectangle((90, 60, 180, 140), fill=(40 + column * 15, 65 + view * 35, 95))
                path = root / (key + "_" + role + ".png")
                image.save(path, format="PNG")
                panels[key].append(dict(role=role, image=identity(path)))
        models = {}
        for key in ("1", "2"):
            path = root / ("synthetic_" + key + ".blend")
            path.write_bytes(b"SYNTHETIC COPY TEST ONLY; NOT A REAL BLENDER MODEL " + key.encode("ascii"))
            models[key] = identity(path)
        descriptor = dict(cycle_id=CYCLE, panels=panels, models=models, roles=roles,
                          crops=dict(first=[80, 50, 200, 160], second=[70, 40, 220, 180]),
                          local_scale=3, output_dir=str(root / "first_package"))
        first = build_presentation(descriptor)
        descriptor["output_dir"] = str(root / "second_package")
        second = build_presentation(descriptor)
        checks["two_views_and_four_neutral_columns"] = first["roles"] == roles and first["labels"] == list(LABELS)
        checks["full_frames_one_to_one"] = first["full_frame_scale"] == 1
        checks["common_frozen_local_scale"] = first["local_scale"] == 3
        checks["two_native_copies_byte_identical"] = first["native_blends_byte_identical"]
        checks["directory_only_two_display_PNGs_and_two_numbered_models"] = first["output_directory_only_display_files"]
        checks["font_is_bold_Chinese_available"] = first["font"]["path"].lower().endswith("msyhbd.ttc")
        checks["PNG_critical_chunks_only"] = all(row["PNG_chunks"] == ["IDAT", "IEND", "IHDR"] for row in first["boards"].values())
        checks["all_panels_match_real_crop_and_resize_pixels"] = all(row["all_saved_panels_exact"] for row in first["boards"].values())
        checks["repeat_build_PNG_bytes_identical"] = all(first["boards"][key]["image"]["sha256"] == second["boards"][key]["image"]["sha256"] for key in first["boards"])
        checks["source_images_unchanged"] = all(verified(row["image"]) for rows in panels.values() for row in rows)
        for key in first["boards"]:
            boxes = first["boards"][key]["panel_pixel_boxes"]
            checks[key + "_identical_view_pixel_sizes"] = all(
                len({(row["box"][2] - row["box"][0], row["box"][3] - row["box"][1]) for row in boxes if row["role"] == role}) == 1 for role in roles)
        try:
            _box([-1, 0, 10, 10], (320, 240))
            checks["out_of_frame_crop_rejected_without_clamping"] = False
        except ValueError:
            checks["out_of_frame_crop_rejected_without_clamping"] = True
        checks["source_AST_parses"] = isinstance(ast.parse(Path(__file__).read_text(encoding="utf8")), ast.Module)
    if not all(checks.values()):
        raise AssertionError("presentation_synthetic_check_failed: " + ",".join(k for k, value in checks.items() if not value))
    return dict(scope="synthetic PNGs and fake byte-copy fixtures only; no actual evidence or mapping read",
                passed=True, total=len(checks), checks=checks, wall_s=time.perf_counter() - started,
                CPU_s=time.process_time() - cpu, resources=_memory())


if __name__ == "__main__":
    main()
