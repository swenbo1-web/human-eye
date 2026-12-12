"""The existing stdio entry for colour evidence and durable unmodified original PNGs."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack

from .local_refine_appearance_config import PHOTO_ROLES, PHOTO_VIEWS, SHA, request
from .local_refine_colour_surround import STATES
from .local_refine_originals import _publish, verify_decision_files


MAX_IMAGE = 4 * 1024 * 1024
MAX_TOTAL = 24 * 1024 * 1024


def _output(editor):
    return Path(editor.spec["output_root"]) / "open_local_refine_colour_images"


def _photo_bytes(path, row):
    with path.open("rb") as stream:
        data = stream.read(MAX_IMAGE + 1)
    if (len(data) > MAX_IMAGE or len(data) != row["bytes"] or sha256(data).hexdigest() != row["sha256"]
            or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            or unpack(">II", data[16:24]) != (row["width"], row["height"])):
        raise ValueError("local_refine_colour_photo_bytes_unverified")
    return data


def _surround_content(editor, value, args, rows):
    summary = value.get("surround_reference", {})
    measured = summary.get("status") == "measured"
    binding = value.get("surround_image_binding")
    selected = summary.get("selected_photo_role")
    expected = tuple((view, view + "_" + state) for view in PHOTO_VIEWS for state in STATES) if measured else tuple(
        (view, view + "_source_original") for view in PHOTO_VIEWS)
    if (value.get("status") != "appearance_assessed" or args.get("op") != "assess_skin_appearance"
            or args.get("compare_surround_reference") is not True or not isinstance(binding, str) or not SHA.fullmatch(binding)
            or tuple((row["view"], row["role"]) for row in rows) != expected or measured and selected not in PHOTO_VIEWS):
        raise ValueError("local_refine_colour_surround_photo_roles_unverified")
    output = _output(editor)
    output.mkdir(exist_ok=True)
    delivered, metadata, blocks, total, linked_bytes = [], [], [], 0, 0
    for row in rows:
        path = Path(row["path"]).resolve(strict=True)
        if measured:
            valid = path.is_relative_to(editor.visual_root.resolve(strict=True))
        else:
            pin = editor.spec["skin_appearance"]["photos"][row["view"]]["file"]
            valid = str(path) == pin["path"] and row["sha256"] == pin["sha256"]
        if not valid or path.suffix != ".png":
            raise ValueError("local_refine_colour_surround_photo_outside_scope")
        data = _photo_bytes(path, row)
        linked_bytes += len(data)
        if linked_bytes > MAX_TOTAL:
            raise ValueError("local_refine_colour_surround_originals_too_large")
        delivered.append(_publish(output, binding, row, path, use_frame_role=True, short_role=True,
                                  label=row["role"].replace("_", " ")))
        if measured and row["view"] == selected:
            total += len(data)
            metadata.append({key: row[key] for key in ("role", "state", "sha256", "width", "height", "camera")})
            blocks.append({"type": "image", "mimeType": "image/png", "data": b64encode(data).decode("ascii")})
    if total > MAX_TOTAL:
        raise ValueError("local_refine_colour_surround_inline_images_too_large")
    summary["originals_delivery"] = {"status": "complete" if measured else "registered_source_only", "files": delivered}
    summary["inline_image_bytes"] = total
    summary["linked_image_bytes"] = linked_bytes
    # Keep the decision, measured counts and original files together in clients
    # with bounded text. Preserve the full ray and texel inventories after them.
    detail = {key: value[key] for key in ("selection", "footprint") if key in value}
    decision = {key: item for key, item in value.items() if key not in detail}
    return {**decision, "images": metadata, **detail}, blocks


def image_content(editor, value, args):
    comparison = value.pop("_surround_images", [])
    if comparison:
        return _surround_content(editor, value, args, comparison)
    rows = value.pop("_appearance_images", [])
    if not rows:
        return value, []
    gallery = value["status"] == "appearance_gallery" and args["op"] == "assess_skin_appearance"
    preview = value["status"] == "preview_view" and args["op"] == "view_preview"
    if (not (gallery or preview) or preview and value["preview_ref"] != args["preview_ref"]
            or not SHA.fullmatch(value["image_binding"])
            or tuple(row["role"] for row in rows) != (PHOTO_VIEWS if gallery else PHOTO_ROLES)):
        raise ValueError("local_refine_colour_photo_roles_unverified")
    output = _output(editor)
    output.mkdir(exist_ok=True)
    delivered, metadata, blocks, total = [], [], [], 0
    for row in rows:
        path = Path(row["path"]).resolve(strict=True)
        if gallery:
            registered = editor.spec["skin_appearance"]["photos"][row["role"]]["file"]
            valid_source = str(path) == registered["path"] and row["sha256"] == registered["sha256"]
        else:
            valid_source = path.is_relative_to(editor.visual_root.resolve(strict=True))
        if not valid_source or path.suffix != ".png":
            raise ValueError("local_refine_colour_photo_outside_scope")
        data = _photo_bytes(path, row)
        total += len(data)
        if total > MAX_TOTAL:
            raise ValueError("local_refine_colour_photo_bytes_unverified")
        delivered.append(_publish(output, value["image_binding"], row, path, use_frame_role=True, short_role=True,
                                  label=row["role"].replace("_", " ")))
        metadata.append({key: row[key] for key in ("role", "state", "sha256", "width", "height", "camera")})
        blocks.append({"type": "image", "mimeType": "image/png", "data": b64encode(data).decode("ascii")})
    return {**value, "images": metadata, "originals_delivery": {"status": "complete", "files": delivered}}, blocks


def record_published(editor, args, packet):
    if args.get("op") != "view_preview":
        return
    content = packet.get("content", [])
    if len(content) != len(PHOTO_ROLES) + 1 or content[0].get("type") != "text":
        return
    value = json.loads(content[0]["text"])
    if (value.get("status") == "preview_view" and value.get("preview_ref") == args.get("preview_ref")
            and value.get("originals_delivery", {}).get("status") == "complete"
            and tuple(row.get("role") for row in value["images"]) == PHOTO_ROLES
            and all(block.get("type") == "image" for block in content[1:])):
        editor._appearance_published = ([value["preview_ref"], value["preview_render_state_sha256"]],
                                        value["originals_delivery"]["files"])


def execute(editor, args, default_session):
    args = request(args, default_session, editor.session_id)
    service = editor.service
    if service.host is None or service._read_source_identity()[0] is not None:
        raise ValueError("local_refine_appearance_source_identity_unverified")
    spec = {**args, **editor.spec, "deadline_ns": editor._deadline()}
    operation = args["op"]
    if operation == "verify_delivery":
        return _verify(editor, spec)
    with service.host.transaction():
        service._check_request_budget("before_local_refine_skin_appearance")
        prior = editor._appearance_published
        if operation in ("review", "commit") and prior and prior[0][0] == args["preview_ref"]:
            verify_decision_files(_output(editor), prior[1])
            spec["appearance_published"] = prior[0]
        result = service.host.local_refine(spec)
    if operation == "commit" and result.get("status") == "saved":
        return {**result, "verification": _verify(editor, spec)}
    return result


def _verify(editor, spec):
    from .local_refine_delivery import verify_delivery
    return verify_delivery(spec, editor.reopen["blender_path"], editor.reopen["blender_sha256"])
