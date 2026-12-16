"""Model-facing half of an assisted review. No SDK, credentials, calls or scene access.

The host's transport binds a response to the same question instance. Only
messages (or MCP content) and optionally the output schema go to the model.
The scene owner independently replays the photo ticket and the chosen line.
"""
import base64
from hashlib import sha256
import json
from threading import Lock

from .agent_adapters import _user_message, _validate_format, _validated_image
from .assisted_focus import DECLINE, GRID_POLICY, indices, labels, menu_for, menu_policy
from ._strip_geometry import require


class PhotoQuestion:
    """One trusted callback argument. A bare model result is not a transport receipt."""

    def __init__(self, message, allowed, structured):
        self.messages = [message]
        self.content = message["parts"] if "parts" in message else message["content"]
        self.output_schema = (dict(type="object", additionalProperties=False, required=["choice"],
                                   properties=dict(choice=dict(type="string", enum=list(allowed))))
                              if structured else None)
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


def _question(menu, png, intent, format, structured):
    require(type(png) is bytes and 0 < len(png) <= 4_194_304
            and sha256(png).hexdigest() == menu["image_sha256"], "wrong_registered_image")
    image = _validated_image(dict(type="image", mimeType="image/png",
                                  data=base64.b64encode(png).decode("ascii")))
    width = int.from_bytes(png[16:20], "big")
    height = int.from_bytes(png[20:24], "big")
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
    # Relative percentages are hints for viewing a resized full frame. They
    # are never converted back to pixels or used as geometric input.
    text = dict(task=intent,
                rule="Choose one horizontal five-point measurement by its middle. "
                     "Use skip if there is no clear choice. This cannot edit or diagnose.",
                reply="one object with choice only" if structured else "one exact label only",
                decline=DECLINE,
                from_left_percent=[round(100*x/width, 3) for x in menu["columns_x_px"]],
                from_top_percent=[round(100*y/height, 3) for y in menu["rows_y_px"]],
                span_percent=round(100*menu["span_px"]/width, 3))
    if policy == GRID_POLICY:
        text["labels"] = "One row letter A-E top to bottom then column 1-5 left to right, no spaces."
    else:
        text["rows_top_to_bottom"] = rows
    prompt = json.dumps(text, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return PhotoQuestion(_user_message(format, prompt, image), (*keys, DECLINE), structured)


def photo_choice(ask, *, intent, format="openai_responses", supports_images=True, structured=True):
    """Return a selector for owner_session.assisted, usable exactly once.

    ask(question) must correlate the actual transport request and return
    question.answer(value). Use a new selector for every new observation.
    A text-only host can still read M6 numbers or use explicit centre mode.
    No missing-image or malformed-answer path chooses a measurement.
    """
    _validate_format(format)
    require(supports_images is True, "photo_channel_required")
    require(callable(ask) and type(intent) is str and intent.strip() and type(structured) is bool,
            "invalid_photo_selector")
    guard = Lock()
    spent = False

    def choose(menu, png):
        nonlocal spent
        with guard:
            require(not spent, "selector_spent")
            spent = True
        menu_id = menu["menu_id"]
        question = _question(menu, png, intent, format, structured)
        try:
            label = question._consume(ask(question))
        finally:
            question._close()
        return dict(menu_id=menu_id, choice=label)

    return choose
