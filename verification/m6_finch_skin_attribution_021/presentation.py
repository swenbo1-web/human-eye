"""Create three fixed-view real-RGB skin-weight comparison boards.

Only parent-frozen per-view crops are accepted. No pose or condition selects a
crop, changes geometry, retouches a picture, or substitutes a missing render.
The technical receipt belongs outside the display directory.
"""

import argparse
import ctypes
import hashlib
import json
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
CYCLE = "M6-FINCH-SKIN-ATTRIBUTION-021"
KEYS = ("original", "historical", "smooth")
LABELS = ("原权重", "历史全替换", "局部平滑")
DEFAULT_FONT = Path("C:/Windows/Fonts/msyhbd.ttc")
POSES = ("neutral", "arms_up", "reach_forward")
POSE_LABELS = {"neutral": "中立", "arms_up": "双臂抬平", "reach_forward": "前伸"}
VIEW_LABELS = ("正面", "斜侧")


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
        raise ValueError("display_output_must_be_a_fresh_subdirectory_of_021")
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


def _private_source(ref):
    path = Path(ref["path"]).resolve(strict=True)
    if not path.is_relative_to(HERE / "private"):
        raise ValueError("production_render_images_must_stay_in_021_private_artifacts")
    return verified(ref)


def _board(panels, roles, crops, scale, pose, font_path):
    prepared = {}
    for role in roles:
        for condition in KEYS:
            image = panels[condition][role].crop(crops[role])
            if scale != 1:
                image = image.resize((image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
            prepared[condition, role] = image
    row_sizes = {role: prepared[KEYS[0], role].size for role in roles}
    cell_width = max(248, *(size[0] for size in row_sizes.values()))
    outer, gap, pose_header, column_header, row_header, row_gap = 24, 22, 64, 76, 54, 28
    width = 2 * outer + len(KEYS) * cell_width + (len(KEYS) - 1) * gap
    height = 2 * outer + pose_header + column_header + sum(row_header + row_sizes[role][1] for role in roles) + row_gap * (len(roles) - 1)
    board = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(board)
    title_font = ImageFont.truetype(str(font_path), size=38, index=0)
    column_font = ImageFont.truetype(str(font_path), size=34, index=0)
    view_font = ImageFont.truetype(str(font_path), size=27, index=0)
    _center(draw, POSE_LABELS[pose], title_font, outer, outer, width - 2 * outer, pose_header)
    for column, label in enumerate(LABELS):
        _center(draw, label, column_font, outer + column * (cell_width + gap), outer + pose_header,
                cell_width, column_header)
    y, boxes = outer + pose_header + column_header, []
    for row, role in enumerate(roles):
        _center(draw, VIEW_LABELS[row], view_font, outer, y, width - 2 * outer, row_header)
        y += row_header
        for column, condition in enumerate(KEYS):
            image = prepared[condition, role]
            x = outer + column * (cell_width + gap) + (cell_width - image.width) // 2
            board.paste(image, (x, y))
            boxes.append(dict(panel=condition, role=role, box=[x, y, x + image.width, y + image.height],
                              source_crop=list(crops[role]), source_scale=scale))
        y += row_sizes[role][1] + row_gap
    return board, boxes, prepared


def build_presentation(descriptor):
    """Create one real two-view/three-condition board per fixed pose.

    ``panels`` maps neutral/arms_up/reach_forward to original/historical/smooth,
    each containing two {role,image identity} rows. ``roles`` fixes front/angled
    order. Optional ``crops`` maps those roles to [left,top,right,bottom] shared
    across every pose and condition; otherwise full native frames are used.
    ``scale`` defaults to 1. Every one of the 18 source PNGs must exist and match
    its identity. Output directory and all asset images stay in 021/private.
    """
    started, cpu = time.perf_counter(), time.process_time()
    if descriptor.get("cycle_id") != CYCLE or set(descriptor.get("panels", {})) != set(POSES):
        raise ValueError("021_three_fixed_pose_descriptor_required")
    roles = descriptor.get("roles")
    if not isinstance(roles, (list, tuple)) or len(roles) != 2 or len(set(roles)) != 2:
        raise ValueError("two_ordered_front_angled_roles_required")
    scale = descriptor.get("scale", 1)
    if not isinstance(scale, numbers.Integral) or isinstance(scale, bool) or not 1 <= scale <= 3:
        raise ValueError("one_shared_integer_scale_1_to_3_required")
    requested_crops = descriptor.get("crops", {})
    if requested_crops and set(requested_crops) != set(roles):
        raise ValueError("one_fixed_crop_for_each_view_required")
    destination = _fresh_path(descriptor["output_dir"])
    if not destination.is_relative_to(HERE / "private"):
        raise ValueError("presentation_boards_must_stay_in_021_private_artifacts")
    font_path = verified(descriptor["font"]) if "font" in descriptor else DEFAULT_FONT.resolve(strict=True)
    font_ref = identity(font_path)
    ImageFont.truetype(str(font_path), size=38, index=0)
    references, images, view_sizes = {}, {}, {}
    for pose in POSES:
        if set(descriptor["panels"][pose]) != set(KEYS):
            raise ValueError("each_pose_requires_original_historical_and_smooth_renders")
        references[pose], images[pose] = {}, {}
        for condition in KEYS:
            rows = descriptor["panels"][pose][condition]
            by_role = {row["role"]: row for row in rows}
            if len(rows) != 2 or set(by_role) != set(roles):
                raise ValueError("each_pose_condition_requires_both_actual_view_PNGs")
            references[pose][condition], images[pose][condition] = by_role, {}
            for role in roles:
                _private_source(by_role[role]["image"])
                image = _rgb_png(by_role[role]["image"])
                if role in view_sizes and image.size != view_sizes[role]:
                    raise ValueError("all_poses_and_conditions_must_share_native_resolution_per_view")
                view_sizes[role] = image.size
                images[pose][condition][role] = image
    crops = {role: _box(requested_crops.get(role, [0, 0, *view_sizes[role]]), view_sizes[role]) for role in roles}
    timings = dict(bind_and_decode_s=time.perf_counter() - started)
    destination.mkdir(parents=True, exist_ok=False)
    records = {}
    for pose in POSES:
        step = time.perf_counter()
        board, boxes, prepared = _board(images[pose], roles, crops, int(scale), pose, font_path)
        record = _write_board(destination / (pose + ".png"), board, boxes, prepared)
        record.update(pose=pose, pose_label=POSE_LABELS[pose],
                      condition_labels=dict(zip(KEYS, LABELS)),
                      ordered_view_labels=list(VIEW_LABELS),
                      layout="front_and_angled_rows_by_original_historical_smooth_columns",
                      original_RGB_images_only=True, image_overlays_or_retouching=False)
        records[pose] = record
        timings[pose + "_board_s"] = time.perf_counter() - step
        board.close()
        for image in prepared.values():
            image.close()
    if {path.name for path in destination.iterdir()} != {pose + ".png" for pose in POSES}:
        raise ValueError("display_directory_must_only_contain_three_pose_boards")
    for pose in POSES:
        for condition in KEYS:
            for role in roles:
                _private_source(references[pose][condition][role]["image"])
                images[pose][condition][role].close()
    if identity(font_path) != font_ref:
        raise ValueError("presentation_font_changed")
    return dict(cycle_id=CYCLE, status="three_pose_boards_written", directory=str(destination),
                boards=records, source_images=references, roles=list(roles),
                condition_labels=dict(zip(KEYS, LABELS)), pose_labels=POSE_LABELS,
                crops={role: list(crops[role]) for role in roles}, shared_scale=int(scale),
                crop_rule="same parent-frozen per-view source pixel box across all three poses and all conditions; full frame when omitted",
                resampling="native 1:1 when scale1, otherwise identical Pillow LANCZOS for every panel",
                source_image_count=18, all_actual_input_images_required=True,
                missing_cells_or_mock_substitution=False, source_images_modified=False,
                original_project_or_Blender_opened=False, private_output_only=True,
                font=font_ref, font_collection_index=0, Pillow_version=PILLOW_VERSION,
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
        parser.error("--descriptor and --receipt are required for production boards")
    descriptor_path = args.descriptor.resolve(strict=True)
    descriptor_ref = identity(descriptor_path)
    descriptor = json.loads(descriptor_path.read_bytes())
    output = (HERE / descriptor["output_dir"]).resolve()
    receipt_path = (HERE / args.receipt).resolve()
    if not receipt_path.is_relative_to(HERE) or receipt_path.is_relative_to(output) or receipt_path.exists():
        raise ValueError("technical_receipt_requires_a_fresh_021_path_outside_image_directory")
    result = build_presentation(descriptor)
    if identity(descriptor_path) != descriptor_ref:
        raise ValueError("presentation_descriptor_changed_during_execution")
    result["descriptor"] = descriptor_ref
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")
    print(json.dumps(dict(status=result["status"], directory=result["directory"])))


def self_check():
    """Synthetic PNGs only, never opens the source project or actual renders."""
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
            raise ValueError("synthetic_scratch_escaped_021")
        roles, panels = ["front", "angled"], {}
        for pose_number, pose in enumerate(POSES):
            panels[pose] = {}
            for condition_number, condition in enumerate(KEYS):
                panels[pose][condition] = []
                for view_number, role in enumerate(roles):
                    image = Image.new("RGB", (400, 260), (220 - pose_number * 15, 235 - condition_number * 15, 230 - view_number * 15))
                    draw = ImageDraw.Draw(image)
                    draw.rectangle((70 + pose_number * 3, 80, 320, 180), fill=(35 + condition_number * 20, 65, 95))
                    path = root / (pose + "_" + condition + "_" + role + ".png")
                    image.save(path, format="PNG")
                    panels[pose][condition].append(dict(role=role, image=identity(path)))
        descriptor = dict(cycle_id=CYCLE, roles=roles, panels=panels,
                          crops=dict(front=[50, 50, 350, 210], angled=[40, 45, 360, 215]),
                          output_dir=str(root / "first"))
        first = build_presentation(descriptor)
        descriptor["output_dir"] = str(root / "repeat")
        second = build_presentation(descriptor)
        checks["three_separate_named_pose_boards"] = set(first["boards"]) == set(POSES) and {path.name for path in Path(first["directory"]).iterdir()} == {pose + ".png" for pose in POSES}
        checks["all_eighteen_synthetic_source_images_required"] = first["source_image_count"] == 18 and first["all_actual_input_images_required"]
        checks["fixed_Chinese_condition_labels"] = first["condition_labels"] == dict(zip(KEYS, LABELS))
        checks["front_and_angled_view_labels"] = all(row["ordered_view_labels"] == ["正面", "斜侧"] for row in first["boards"].values())
        checks["six_true_image_panels_in_each_board"] = all(len(row["panel_pixel_boxes"]) == 6 and row["all_saved_panels_exact"] for row in first["boards"].values())
        checks["shared_per_view_crop_across_all_poses_conditions"] = all(cell["source_crop"] == descriptor["crops"][cell["role"]] for board in first["boards"].values() for cell in board["panel_pixel_boxes"])
        checks["native_scale_unchanged"] = first["shared_scale"] == 1
        checks["PNG_metadata_stripped"] = all(row["PNG_chunks"] == ["IDAT", "IEND", "IHDR"] for row in first["boards"].values())
        checks["same_inputs_reproduce_all_PNG_bytes"] = all(first["boards"][pose]["image"]["sha256"] == second["boards"][pose]["image"]["sha256"] for pose in POSES)
        checks["all_pose_board_dimensions_equal"] = len({tuple(row["dimensions"]) for row in first["boards"].values()}) == 1
        bad = copy.deepcopy(descriptor)
        bad["output_dir"] = str(root / "missing_not_created")
        bad["panels"]["arms_up"]["smooth"] = bad["panels"]["arms_up"]["smooth"][:1]
        try:
            build_presentation(bad)
            checks["missing_cell_rejected_without_mock_or_output"] = False
        except ValueError:
            checks["missing_cell_rejected_without_mock_or_output"] = not Path(bad["output_dir"]).exists()
        tampered = copy.deepcopy(descriptor)
        tampered["output_dir"] = str(root / "tampered_not_created")
        tampered["panels"]["neutral"]["original"][0]["image"]["sha256"] = "0" * 64
        try:
            build_presentation(tampered)
            checks["changed_bound_input_rejected"] = False
        except ValueError:
            checks["changed_bound_input_rejected"] = not Path(tampered["output_dir"]).exists()
        checks["source_AST_parses"] = isinstance(ast.parse(Path(__file__).read_text(encoding="utf8")), ast.Module)
    if not all(checks.values()):
        raise AssertionError("three_pose_presentation_synthetic_check_failed: " + ",".join(key for key, value in checks.items() if not value))
    return dict(scope="synthetic pose/view PNG fixtures only; no source project, actual outputs, geometry or Blender",
                passed=True, total=len(checks), checks=checks,
                wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu, resources=_memory())


if __name__ == "__main__":
    main()


