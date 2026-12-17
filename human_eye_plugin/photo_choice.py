"""Model-facing half of an assisted review. No SDK, credentials, calls or scene access.

The host's transport binds a response to the same question instance. Only
messages (or MCP content) and optionally the output schema go to the model.
The scene owner independently replays the photo ticket and the chosen line.
"""
import base64
from hashlib import sha256
from io import BytesIO
import json
from threading import Lock

from .agent_adapters import _image_block, _user_message, _validate_format
from .assisted_focus import DECLINE, GRID_POLICY, indices, labels, menu_for, menu_policy
from ._strip_geometry import require
from .native_observation import _public_native_png
from .review_input import ModelInput, _check_limit


def _png_dimensions(png):
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


class PhotoQuestion(ModelInput):
    """One trusted callback argument. A bare model result is not a transport receipt."""

    def __init__(self, format, prompt, picture, allowed, structured, max_bytes):
        schema = (dict(type="object", additionalProperties=False, required=["choice"],
                       properties=dict(choice=dict(type="string", enum=list(allowed))))
                  if structured else None)
        # ASCII base64 never needs JSON escaping. Bound the wire before allocating it.
        message = _user_message(format, prompt, ("image/png", ""))
        super().__init__(message, schema, max_bytes=max_bytes,
                         image_chars=4 * ((len(picture)+2)//3))
        width, height = _png_dimensions(picture)
        self.image_pixels = width * height
        self.content[1] = _image_block(format, "image/png", base64.b64encode(picture).decode("ascii"))
        self._structured = structured
        self._allowed = allowed
        self._lock = Lock()
        self._open = True
        self._receipt = self._label = None

    def answer(self, value):
        """Accept one parsed object or one literal token, according to the chosen format."""
        with self._lock:
            require(self._open, "question_closed")
            self._open = False
            if self._structured:
                require(type(value) is dict and set(value) == {"choice"}, "expected_one_choice")
                value = value["choice"]
            require(type(value) is str and value in self._allowed, "invalid_photo_label")
            self._label = value
            self._receipt = object()
            return self._receipt

    def _consume(self, receipt):
        with self._lock:
            self._open = False
            require(receipt is not None and receipt is self._receipt, "wrong_question")
            self._receipt = None
            return self._label

    def _close(self):
        with self._lock:
            self._open = False
            self._receipt = None


def _preview(png, box, mode):
    """Keep numeric colour information, never export Blender text or EXIF."""
    from PIL import Image, PngImagePlugin

    clean = _public_native_png(png)
    with Image.open(BytesIO(png)) as source:
        require(source.format == "PNG" and not getattr(source, "is_animated", False)
                and source.getexif().get(274, 1) == 1, "ambiguous_preview")
        # _public_native_png already verified every CRC. Decode once before
        # accepting a stream; Pillow verify() cannot run after reading EXIF.
        source.load()
        if mode == "full" or box == [0, 0, *source.size]:
            return clean
        # Only crop registered 8-bit stills. Retain the native pixel grid and mode.
        require(png[24] == 8 and source.mode in ("RGB", "RGBA")
                and "transparency" not in source.info, "unsupported_preview")
        tile = source.crop(tuple(box))
    tile.info.clear()
    info = PngImagePlugin.PngInfo()
    offset = 8
    while offset < len(clean):
        end = offset + 12 + int.from_bytes(clean[offset:offset+4], "big")
        name = clean[offset+4:offset+8]
        if name in (b"cHRM", b"gAMA", b"sRGB", b"sBIT", b"bKGD"):
            info.add(name, clean[offset+8:end-4])
        offset = end
    out = BytesIO()
    tile.save(out, "PNG", pnginfo=info)
    data = out.getvalue()
    require(len(data) <= 4_194_304, "preview_too_large")
    return data


def _question(menu, png, intent, format, structured, preview, max_bytes, max_pixels=None):
    require(type(png) is bytes and 0 < len(png) <= 4_194_304
            and sha256(png).hexdigest() == menu["image_sha256"], "wrong_registered_image")
    width, height = _png_dimensions(png)
    policy = menu_policy(menu)
    side = len(indices(policy))
    rows = menu["rows"]
    keys = labels(policy)
    # The owner verifies the ticket itself before issuing this question.
    # Recheck the geometry and presentation even for direct adapter users.
    layout = menu_for("", menu["image_sha256"], menu["region_xyxy_px"], policy=policy)
    require(set(menu) == set(layout) and all(menu[k] == v for k, v in layout.items()
            if k not in ("rows", "menu_id")) and (policy != GRID_POLICY or rows == layout["rows"]),
            "invalid_photo_layout")
    require(0 < width == height <= 4096 and menu["region_xyxy_px"][2] <= width
            and menu["region_xyxy_px"][3] <= height and len(rows) == side
            and all(len(row) == side for row in rows)
            and sorted(v for row in rows for v in row) == list(keys), "invalid_photo_layout")
    box = menu["region_xyxy_px"]
    # Percentages describe only the displayed frame. The original menu
    # remains authoritative for every geometric measurement.
    shown = menu
    if preview == "region":
        width, height = box[2]-box[0], box[3]-box[1]
        shown = menu_for("", menu["image_sha256"], [0, 0, width, height], policy=policy)
    # A solid-colour PNG can be tiny even at full resolution. Limit the
    # displayed area independently of wire bytes, before decoding the image.
    require(max_pixels is None or width * height <= max_pixels, "model_preview_too_many_pixels")
    picture = _preview(png, box, preview)
    require(_png_dimensions(picture) == (width, height), "wrong_preview_size")
    text = dict(task=intent,
                rule="Choose one horizontal five-point measurement by its middle. "
                     "Use skip if there is no clear choice. This cannot edit or diagnose.",
                reply="one object with choice only" if structured else "one exact label only",
                decline=DECLINE,
                from_left_percent=[round(100*x/width, 3) for x in shown["columns_x_px"]],
                from_top_percent=[round(100*y/height, 3) for y in shown["rows_y_px"]],
                span_percent=round(100*shown["span_px"]/width, 3))
    if preview == "region":
        text["frame"] = "Selected region only. Percentages refer to this image."
    if policy == GRID_POLICY:
        text["labels"] = "One row letter A-E top to bottom then column 1-5 left to right, no spaces."
    else:
        text["rows_top_to_bottom"] = rows
    prompt = json.dumps(text, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    question = PhotoQuestion(format, prompt, picture, (*keys, DECLINE), structured, max_bytes)
    return question, dict(view=preview, size_px=[width, height], png_bytes=len(picture),
                          sha256=sha256(picture).hexdigest(), input_bytes=question.input_bytes)


def photo_choice(ask, *, intent, format="openai_responses", supports_images=True, structured=True,
                 preview="full", max_bytes=None, max_pixels=None):
    """Return a selector for owner_session.assisted, usable exactly once.

    ask(question) must correlate the actual transport request and return
    question.answer(value). Use a new selector for every new observation.
    A text-only host can still read M6 numbers or use explicit centre mode.
    No missing-image or malformed-answer path chooses a measurement. The
    default keeps the full view. A trusted owner may opt into a lossless
    region-only preview. Both remove private metadata before calling ask.
    Pixel and byte limits reject an over-budget request without changing its field of view.
    """
    _validate_format(format)
    _check_limit(max_bytes)
    require(max_pixels is None or type(max_pixels) is int and max_pixels > 0, "invalid_pixel_limit")
    require(type(preview) is str and preview in ("full", "region"), "invalid_preview")
    require(supports_images is True, "photo_channel_required")
    require(callable(ask) and type(intent) is str and intent.strip() and type(structured) is bool,
            "invalid_photo_selector")
    guard = Lock()
    spent = False
    presentation = {}

    def choose(menu, png):
        nonlocal spent
        with guard:
            require(not spent, "selector_spent")
            spent = True
        menu_id = menu["menu_id"]
        question, audit = _question(menu, png, intent, format, structured, preview, max_bytes, max_pixels)
        presentation.update(audit)
        try:
            label = question._consume(ask(question))
        finally:
            question._close()
        return dict(menu_id=menu_id, choice=label)

    choose.presentation = presentation
    return choose
