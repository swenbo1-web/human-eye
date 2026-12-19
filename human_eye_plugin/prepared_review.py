"""Choose a v4 location before opening a scene. Operator-only, never an RPC.

The only transferable intent is one logical label (or skip). The returned
object is single-use, process-local and short lived. An observation and any
historical estimate still have to be obtained in a fresh trusted invocation.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
from threading import Lock
import time

from ._strip_geometry import require
from .assisted_focus import DECLINE, GRID_POLICY, labels, menu_for, selection
from .photo_choice import photo_choice
from .reference_brief import review_brief
from .reference_locations import compare_centres, designation_id, load_designated
from .reference_snapshot import digest
from .registered_strip import _read
from .review_input import _input


def _identity(binding_pin, region, intent, designated):
    require(type(intent) is str and bool(intent.strip()) and len(intent) <= 4096, "invalid_intent")
    require(type(region) is list, "invalid_assisted_region")
    return digest([binding_pin, region, intent, designation_id(designated)])


def _layout(menu):
    return digest({k: v for k, v in menu.items() if k != "menu_id"})


def _write(path, value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    with path.open("xb") as stream:
        stream.write(raw)
    return sha256(raw).hexdigest()


def _contextual_summary(record, obs, header):
    """Add attribution to a *copy* of the M6 facts, without exporting any pins."""
    if obs["status"] == "unknown":
        require(header["calls"] == {"m4": 2, "m6": 0} and header["status"] == "unknown"
                and header["primary"] is None and header["estimate"] is None, "unexpected_measurement")
    return dict(header, focus=_focus(record, obs, header["status"] == "measured"))


def _focus(record, obs, confirmed):
    """Project the original choice, keeping physical failure and deliberate abstention apart."""
    mode, label, lookup = record["method"], record["choice"], record["comparison"]
    automatic = mode == "largest_registered_change"
    require((automatic or mode == "ask") and label in (*labels(GRID_POLICY), DECLINE)
            and label == obs["work"]["selection"]["choice"], "different_observation_choice")
    focus = dict(selected_by="registered_comparison" if automatic else "callback", choice=label)
    if lookup is not None:
        require(lookup["reason"] in ("within_recheck_resolution", "tied_peak",
                                     "no_correspondence", "remeasure")
                and type(lookup["eligible"]) is int and 0 <= lookup["eligible"] <= 25,
                "invalid_comparison_outcome")
        focus["comparison"] = dict(reason=lookup["reason"], comparable=lookup["eligible"],
                                   centres=25, for_location_only=True)
    if automatic:
        require(lookup is not None and lookup["suggested"] == label and
                (label == DECLINE) == (lookup["reason"] != "remeasure"), "inconsistent_comparison")
    if obs["status"] == "unknown":
        if label == DECLINE:
            require(obs["reason"] == "agent_declined", "unexpected_decline")
            focus["outcome"] = lookup["reason"] if automatic else "choice_skipped"
        else:
            reason = obs["reason"]
            require(reason in ("no_eligible_front", "no_supported_profile",
                               "no_verified_two_view_profile"), "unexpected_focus_reason")
            # Only the selected profile was tested. Never publish raw exception text.
            blocked = obs["work"].get("profile_rejections") == {"profile_occlusion": 1}
            focus["outcome"] = ("profile_occlusion" if blocked and
                                reason == "no_verified_two_view_profile" else reason)
    else:
        require(obs["status"] == "observed" and label != DECLINE, "unexpected_observation")
        focus["outcome"] = "measured" if confirmed else "recheck_unconfirmed"
    return focus


def prepare_review(*, owner_session, binding_pin, region_xyxy_px, intent, ask=None,
                   strategy="ask", designated=None, format="openai_responses",
                   supports_images=True, structured=True, ttl_seconds=900,
                   preview="full", max_bytes=None, max_pixels=None):
    """Prepare before host startup. Caller owns all trust roots and timeouts.

    ask(question) uses photo_choice's normal transport contract. Only an
    explicit 'largest_registered_change' request with a separate designated
    pair may select without asking. No fallback to a centre or another pair.
    The time limit includes preparation and waiting for the live photo.
    """
    require(type(ttl_seconds) is int and 1 <= ttl_seconds <= 3600, "invalid_expiry")
    require((strategy == "ask" and callable(ask)) or
            (strategy == "largest_registered_change" and ask is None and designated is not None
             and preview == "full" and max_bytes is None and max_pixels is None),
            "explicit_strategy_required")
    start = time.monotonic()
    pid = os.getpid()
    identity = _identity(binding_pin, region_xyxy_px, intent, designated)
    current, png = owner_session.registered_preview(binding_pin, region_xyxy_px)
    photo = current["views"]["front"]["file"]["sha256"]
    require(sha256(png).hexdigest() == photo, "wrong_registered_image")
    menu = menu_for("", photo, region_xyxy_px, policy=GRID_POLICY)
    layout = _layout(menu)
    lookup = None
    question = intent
    if designated is not None:
        surfaces = load_designated(current, designated)
        lookup = compare_centres(*surfaces, region_xyxy_px)
        question += ("\nOptional location from a designated earlier surface: " + lookup["suggested"]
                     + ". It is a recheck hint only. You may override or skip.")
    ready = time.monotonic()
    if strategy == "ask":
        callback = photo_choice(ask, intent=question, format=format, preview=preview,
                                supports_images=supports_images, structured=structured,
                                max_bytes=max_bytes, max_pixels=max_pixels)
        choice = selection(menu, callback(menu, png))["choice"]
    else:
        choice = lookup["suggested"]
    end = time.monotonic()
    require(end-start < ttl_seconds, "prepared_intent_expired")
    require(_identity(binding_pin, region_xyxy_px, intent, designated) == identity, "changed_during_choice")
    # No original photo, live ticket, requested pixel, or provider response in
    # the retained control state. Audit rows stay private to the owner.
    record = dict(schema="m4.prepared_intent.v1", method=strategy, target_sha256=identity,
                  layout_sha256=layout, photo_sha256=photo, choice=choice,
                  presentation=callback.presentation if strategy == "ask" else None,
                  designation_sha256=designation_id(designated), comparison=lookup,
                  preparation_seconds=ready-start, answer_seconds=end-ready, ttl_seconds=ttl_seconds,
                  live_evidence=False, geometry_edit_authorized=False, writes=0)
    return _Prepared(owner_session, pid, start, json.dumps(record, allow_nan=False), format)


class _Prepared:
    def __init__(self, owner, pid, start, record, format):
        self._owner, self._pid, self._start = owner, pid, start
        self._format = format
        self._lock, self._record = Lock(), record
        self._summary = self._brief = None

    def __reduce__(self):
        raise TypeError("process-local prepared intent")

    def receipt(self):
        """Detached private audit only. It is not accepted as an input."""
        with self._lock:
            require(self._record is not None, "prepared_intent_spent")
            return json.loads(self._record)

    def summary(self):
        """After review, return the original brief plus the source and outcome of the choice."""
        require(os.getpid() == self._pid, "different_owner_process")
        with self._lock:
            require(self._summary is not None, "review_not_completed")
            return json.loads(self._summary)

    def model_input(self, *topics, format=None, max_bytes=None):
        """One standalone text turn from this exact snapshot. No photo or tool replay."""
        focus = self.summary()["focus"]
        return _input(self._brief, topics, focus, self._format if format is None else format, max_bytes)

    def _take(self):
        require(os.getpid() == self._pid, "different_owner_process")
        with self._lock:
            require(self._record is not None, "prepared_intent_spent")
            raw, self._record = self._record, None
        return json.loads(raw)

    def review_brief(self, *, binding_pin, region_xyxy_px, intent, workspace,
                     host_port, session_id=None, designated=None, paired=None):
        """Burn the choice on the first attempt, including any rejection."""
        exchange = _Selection(self, binding_pin, region_xyxy_px, intent, designated, paired)
        owner = exchange.start(workspace)
        brief = review_brief(owner_session=owner, binding_pin=binding_pin,
                             workspace=exchange.root, host_port=host_port, region_xyxy_px=region_xyxy_px,
                             session_id=session_id, include_profile=True, paired=paired)
        raw, obs, _ = exchange.confirm()
        summary = _contextual_summary(exchange.record, obs, brief.summary())
        _write(exchange.root/"REVIEWED.json", dict(intent_sha256=exchange.identity,
                                                  observation_sha256=sha256(raw).hexdigest(),
                                                  choice=exchange.record["choice"], calls=summary["calls"],
                                                  summary_sha256=digest(summary)))
        with self._lock:
            self._brief = brief
            self._summary = json.dumps(summary, separators=(",", ":"), allow_nan=False)
        return brief


class _Selection:
    """Common single-use selection for immediate and consumer-initiated reads."""
    def __init__(self, prepared, pin, region, intent, designated, paired):
        self.record = prepared._take()
        self.prepared = prepared
        self.pin, self.region = pin, region
        self.intent, self.designated, self.paired = intent, designated, paired
        self.root = self.pick = self.menu = None
        self.check()

    def check(self):
        require(os.getpid() == self.prepared._pid, "different_owner_process")
        require(time.monotonic()-self.prepared._start < self.record["ttl_seconds"], "prepared_intent_expired")
        self.check_target()

    def check_target(self):
        require(_identity(self.pin, self.region, self.intent, self.designated) ==
                self.record["target_sha256"], "different_prepared_target")
        if self.paired is not None:
            require(self.designated is not None and type(self.paired) is dict and
                    set(self.paired) == {"registration", "intent", "scope", "scope_sha256"}
                    and designation_id({k: self.paired[k] for k in self.designated}) ==
                    self.record["designation_sha256"], "different_estimate_target")

    def start(self, workspace, guard=None):
        require(self.root is None, "prepared_intent_spent")
        root = self.root = Path(workspace)
        require(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(),
                "private_workspace")
        if self.designated is not None:
            current, _ = self.prepared._owner.registered_preview(self.pin, self.region)
            load_designated(current, self.designated)
        self.record["age_before_live_seconds"] = time.monotonic()-self.prepared._start
        self.identity = _write(root/"INTENT.json", self.record)

        def fresh(menu, png):
            if guard is not None:
                guard()
            self.check()
            require(self.pick is None and _layout(menu) == self.record["layout_sha256"] and
                    sha256(png).hexdigest() == self.record["photo_sha256"], "different_live_grid")
            answer = dict(menu_id=menu["menu_id"], choice=self.record["choice"])
            self.menu, self.pick = json.loads(json.dumps(menu)), selection(menu, answer)
            return answer

        return self.prepared._owner.assisted(fresh)

    def confirm(self):
        m4 = self.root/"m4_actual"
        stdout = json.loads((m4/"OWNER_STDOUT.json").read_bytes())
        pin = stdout["observation"]
        require(Path(pin["path"]) == m4/"OBSERVATION.json", "unexpected_observation_path")
        raw = _read(pin)
        obs = json.loads(raw)
        actual = obs["work"]["selection"]
        require(self.pick is not None and digest(self.pick) == digest(actual), "unconfirmed_intent")
        require(sha256((self.root/"INTENT.json").read_bytes()).hexdigest() == self.identity,
                "changed_intent_record")
        return raw, obs, stdout
