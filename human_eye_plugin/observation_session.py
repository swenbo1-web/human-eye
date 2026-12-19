"""One owner-selected M4 observation, fetched by the first real consumer.

This is a private Python integration, never a tool or a file-reading RPC.
The owner supplies the registration, private workspace and an opaque lifetime.
Only detached facts or model_input().messages may leave the owner.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from threading import Lock
import time

from ._observation_line import verify_trace
from . import _reobserve
from ._strip_geometry import Unproved, require
from .agent_adapters import _user_message, _validate_format
from .assisted_focus import check_line
from .prepared_review import _Prepared, _Selection, _focus, _write
from .reference_snapshot import _stations, digest, open_snapshot
from .registered_strip import _read
from .review_input import ModelInput, _json


def _sha(raw):
    return sha256(raw).hexdigest()


def _readonly(value):
    require(value["read_only"] is True and value["geometry_edit_authorized"] is False
            and type(value["writes"]) is int and not value["writes"], "not_read_only")


def _capture(exchange, result, port, include_profile):
    """Pin just this owner's returned profile and its already checked live chain.

    The owner has already checked both transports. Never accept a supplied
    profile, raw observation, file name or native array from the client.
    """
    raw, obs, pins = exchange.confirm()
    root = exchange.root
    method = json.loads(_read(exchange.pin))
    registration = json.loads(_read(method["registration"]))
    current = registration["current"]
    for name in ("live", "seal"):
        require(Path(pins[name]["path"]) == root/"m4_actual"/(name.upper()+".json"),
                "unexpected_observation_path")
    wire = _read(pins["live"])
    live, seal = json.loads(wire), json.loads(_read(pins["seal"]))
    profile = (root/"PROFILE.json").read_bytes()
    require(digest(json.loads(profile)) == digest(result), "profile_changed")
    for value in (obs, result, live, seal):
        _readonly(value)
    require(seal["schema"] == "m4.current_surface_focus.seal.v1" and
            seal["status"] == obs["status"] == pins["status"] and
            seal["method"] == exchange.pin and
            seal["registration"] == obs["registration"] == method["registration"] and
            all(pins[k] == seal[k] for k in ("observation", "live")), "different_seal")
    require(obs["schema"] == "m4.current_surface_focus.v1" and obs["execution_authority"] is False and
            method["schema"] == "m4.current_focus_owner.v1" and
            method["source_sha256"] == current["source"]["sha256"] and
            digest(registration["region_xyxy_px"]) == digest(exchange.region) and
            obs["current"] == current and obs["request"] == {"region_xyxy_px": exchange.region}
            and live["selection"] == exchange.region and live["host_port"] == port and
            live["registered_photo"] == current["views"]["front"]["file"] and
            live["registered_photo"]["sha256"] == exchange.record["photo_sha256"] and
            live["source"] == dict(current["source"], path=str(root/"input.blend")) and
            live["selection_receipt"] == exchange.pick and live["tool_calls"] == 2 and
            live["new_render"] is False, "different_live_observation")
    check_line(exchange.menu, exchange.pick, obs)
    confirmed = result["status"] == "confirmed_current_point"
    if obs["status"] == "observed":
        binding = live["binding"]
        require(obs["purpose"] == "reinspect_current_only" and
                live["evidence_sha256"] == _sha(raw) and live["binding_sha256"] == digest(binding) and
                binding["schema"] == "m4.live_registration.v1" and binding["read_only"] is True and
                binding["execution_authority"] is False and
                binding["source_sha256"] == current["source"]["sha256"] and
                binding["source_bytes"] == current["source"]["bytes"] and
                all(current[k] == binding[k] for k in ("units_m", "object_name", "frame")) and
                binding["identity"]["document_epoch"] and binding["mesh_instance"],
                "different_live_binding")
    else:
        require(obs["status"] == "unknown" and "purpose" not in obs and "profile" not in obs and
                not confirmed and live["binding"] is None and live["binding_sha256"] is None
                and live["evidence_sha256"] is None, "unexpected_fallback")
    count = 0
    if confirmed:
        count = len(_stations(result, obs, exchange.region))
        require(result["binding_sha256"] == live["binding_sha256"] and
                count == (5 if include_profile else 1), "different_profile")
    else:
        require(result["status"] == "unknown" and result["point"] is None
                and "profile" not in result, "unexpected_measurement")
    facts = dict(schema="m4.observation.v1", focus=_focus(exchange.record, obs, confirmed),
                 verified_stations=count, scope="current_only", read_only=True,
                 geometry_edit_authorized=False, writes=0)
    record = dict(intent_sha256=exchange.identity, observation_sha256=_sha(raw),
                  live_sha256=_sha(wire), seal_sha256=pins["seal"]["sha256"],
                  profile_sha256=_sha(profile), binding_sha256=live["binding_sha256"],
                  facts=facts)
    snapshot = None
    if confirmed:
        snapshot = dict(profile=profile, profile_sha256=_sha(profile), observation=raw, live=wire,
                        live_sha256=_sha(wire), region_xyxy_px=list(exchange.region),
                        binding_sha256=live["binding_sha256"])
    return record, snapshot, current["native"]


def open_observation(prepared, *, generation, binding_pin, region_xyxy_px, intent, workspace,
                     host_port, session_id=None, include_profile=True, designated=None, paired=None):
    """Spend one prepared choice. No scene access until the owner's review.

    generation() must return the same object() for this owner lifetime only.
    Rotate it on document, scene, intent, selection, registration, protection,
    session or permission changes. Use as a context manager. Pass owner_args()
    to exactly one trusted review consumer. A lazy reader may use generation
    on the returned object to make its own pages expire at the same time.
    """
    require(type(prepared) is _Prepared, "prepared_choice_required")
    exchange = _Selection(prepared, binding_pin, region_xyxy_px, intent, designated, paired)
    root = Path(workspace)
    require(type(host_port) is int and 0 < host_port < 65536 and
            (session_id is None or type(session_id) is str and session_id) and
            type(include_profile) is bool and callable(generation), "invalid_observation_owner")
    require(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(),
            "private_workspace")
    options = dict(binding_pin=binding_pin, workspace=root, host_port=host_port,
                   region_xyxy_px=region_xyxy_px, session_id=session_id, include_profile=include_profile)
    return _Observation(exchange, generation, options)


class _Observation:
    def __init__(self, exchange, generation, options):
        self._exchange, self._version = exchange, generation
        self._options = deepcopy(options)
        self._paired = deepcopy(exchange.paired)
        self._source = generation()
        require(type(self._source) is object, "opaque_generation_required")
        self._epoch = object()
        self._lock, self._checking = Lock(), Lock()
        self._started = False
        self._facts = self._snapshot = self._native = self._line = None
        self._line_link = self._extra = None

    def __reduce__(self):
        raise TypeError("process-local observation")

    def __enter__(self):
        self.generation()
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        with self._lock:
            self._epoch = self._snapshot = self._native = self._facts = self._line = None
            self._extra = self._line_link = None

    def generation(self):
        """A failed generation check permanently revokes this observation."""
        require(os.getpid() == self._exchange.prepared._pid, "different_owner_process")
        with self._lock:
            require(self._epoch is not None, "observation_expired")
        try:
            source = self._version()
            self._exchange.check_target()
        except Unproved:
            self.close()
            raise
        except Exception as exc:
            self.close()
            raise Unproved("generation_unavailable") from exc
        with self._lock:
            if self._source is not source:
                self._epoch = self._snapshot = self._native = self._facts = self._line = None
                self._extra = self._line_link = None
            require(self._epoch is not None, "observation_expired")
            return self._epoch

    def owner_args(self):
        """Private consumer arguments. Never serialise them into a model message."""
        self.generation()
        with self._lock:
            require(not self._started, "observation_spent")
            return dict(deepcopy(self._options), owner_session=self, paired=deepcopy(self._paired))

    def review(self, *, binding_pin, workspace, host_port, region_xyxy_px,
               include_profile=False, session_id=None):
        """Ordinary owner protocol. Called once, after the consumer validates its question."""
        self.generation()
        with self._lock:
            require(not self._started, "observation_spent")
            self._started = True
        try:
            opts, exchange = self._options, self._exchange
            require(type(host_port) is int and host_port == opts["host_port"] and
                    Path(workspace) == opts["workspace"] and session_id == opts["session_id"] and
                    include_profile is opts["include_profile"] and
                    digest(binding_pin) == digest(opts["binding_pin"]) and
                    digest(region_xyxy_px) == digest(opts["region_xyxy_px"]),
                    "different_observation_request")
            exchange.check()
            for child in ("INTENT.json", "M4_OBSERVED.json", "M4_LINE.json", "M4_REOBSERVED.json", "m4_actual",
                          "PROFILE.json", "M6.json", "REGION.json"):
                file = opts["workspace"]/child
                require(not file.exists() and not file.is_symlink(), "fresh_workspace_required")
            owner = exchange.start(opts["workspace"], guard=self.generation)
            result = owner.review(**deepcopy(opts))
            self.generation()
            record, snapshot, native = _capture(exchange, result, host_port, include_profile)
            self.generation()
            link = _write(exchange.root/"M4_OBSERVED.json", record)
            with self._lock:
                require(self._epoch is not None, "observation_expired")
                self._facts, self._link = record["facts"], link
                self._snapshot, self._native = snapshot, native
            self.generation()
            return result
        except BaseException:
            self.close()
            raise

    def _verify_once(self):
        """Compute four oblique gap checks from the pinned arrays, without an RPC."""
        require(self._checking.acquire(blocking=False), "line_check_busy")
        try:
            self.generation()
            with self._lock:
                require(self._facts is not None, "observation_not_ready")
                if self._line is not None:
                    return
                snapshot, native = self._snapshot, self._native
            if snapshot is None:
                return
            try:
                start = time.perf_counter()
                surface, _ = open_snapshot(**snapshot, native=_read(native, 8_000_000))
                proof = verify_trace(surface, json.loads(snapshot["observation"]), deadline=start+3.)
                self.generation()
                record = dict(observed_sha256=self._link, proof=proof,
                              elapsed_seconds=time.perf_counter()-start)
                line_link = _write(self._exchange.root/"M4_LINE.json", record)
                with self._lock:
                    require(self._epoch is not None, "observation_expired")
                    self._line_link = line_link
                    self._line = dict(domain="front_trace_only", status=proof["status"],
                                      oblique_intervals=proof["intervals"])
                    if "unknown" in proof["intervals"]:
                        self._line["unconfirmed"] = [
                            dict(gap=i, reason=proof["reasons"][i])
                            for i,state in enumerate(proof["intervals"]) if state == "unknown"]
                    if proof["status"] != "occluded" or self._facts["verified_stations"] != 5:
                        self._snapshot = self._native = None
            except BaseException:
                self.close()
                raise
        finally:
            self._checking.release()

    def _checked_line(self, link, snapshot):
        """Recheck private evidence before and after a new host read."""
        root = self._exchange.root
        def read(name, expected):
            path = root/name
            require(path.resolve(strict=True) == path and path.stat().st_size <= 1_048_576,
                    "different_trace")
            with path.open("rb") as fp:
                raw = fp.read(1_048_577)
            require(_sha(raw) == expected, "different_trace")
            return raw

        chain = json.loads(read("M4_OBSERVED.json",self._link))
        for k,path in (("profile","PROFILE.json"), ("intent","INTENT.json"),
                       ("live","m4_actual/LIVE.json"), ("seal","m4_actual/SEAL.json"),
                       ("observation","m4_actual/OBSERVATION.json")):
            read(path, chain[k+"_sha256"])
        obs = json.loads(snapshot["observation"])
        _read(self._exchange.pin)
        _read(obs["registration"])
        for name in ("front", "oblique"):
            _read(obs["current"]["views"][name]["file"],16_777_216)
        return json.loads(read("M4_LINE.json",link))["proof"]

    def _follow(self, facts, snapshot, native, link):
        """Only a fully witnessed gap in a confirmed five-station line merits a new read."""
        root = self._exchange.root
        goal = root/"M4_REOBSERVED.json"
        require(not goal.exists() and not goal.is_symlink(), "fresh_workspace_required")
        start = time.perf_counter()
        result = dict(status="unknown", domain="front_trace_only", new_photo=False,
                      host_requests=0, read_only=True, geometry_edit_authorized=False, writes=0)
        evidence = dict(schema="m4.reobservation.v1", observed_sha256=self._link, line_sha256=link)
        line = facts["line"]
        if line is None:
            result["reason"] = "no_confirmed_profile"
        elif line["status"] == "visible":
            result.update(status="not_needed", reason="already_visible")
        elif facts["verified_stations"] != 5:
            result["reason"] = "requires_five_confirmed_stations"
        elif "unknown" in line["oblique_intervals"]:
            result["reason"] = "unconfirmed_interval"
        else:
            self._exchange.check()
            proof = self._checked_line(link, snapshot)
            surface, _ = open_snapshot(**snapshot, native=_read(native, 8_000_000))
            plan = _reobserve.plan(surface, json.loads(snapshot["observation"]), proof, deadline=start+4.)
            evidence.update(plan=plan, binding_sha256=snapshot["binding_sha256"])
            result["reason"] = plan["reason"]
            if plan["alternative"] is not None:
                self.generation()
                self._exchange.check()
                rays = [sample["ray"] for sample in plan["samples"]]
                reply = _reobserve.observe_native(root, self._options["host_port"],
                                                  snapshot["binding_sha256"], rays)
                self.generation()
                self._checked_line(link, snapshot)
                _read(native,8_000_000)
                audit = _reobserve.validate_hits(plan["samples"], snapshot["binding_sha256"], reply)
                evidence.update(response=reply, audit=audit)
                result.update(host_requests=1, reason=audit["reason"])
                if audit["confirmed"]:
                    result.update(status="alternate_visible", original_gap_indices=plan["gaps"],
                                  alternate_intervals=["visible"]*4)
        self.generation()
        _write(goal, dict(evidence, result=result, elapsed_seconds=time.perf_counter()-start))
        return result

    def reobserve(self):
        """Explicit trusted request. At most one extra Blender call for this observation.

        A new direction is a geometric supplement only. It never overwrites
        the original view, changes the selected point or grants a permission.
        """
        self.generation()
        self._verify_once()
        require(self._checking.acquire(blocking=False), "line_check_busy")
        try:
            facts = self.facts()
            with self._lock:
                require(self._epoch is not None, "observation_expired")
                cached = self._extra
                facts["line"] = deepcopy(self._line)
                inputs = self._snapshot, self._native, self._line_link
            if cached is None:
                try:
                    cached = self._follow(facts, *inputs)
                    with self._lock:
                        require(self._epoch is not None, "observation_expired")
                        self._extra = cached
                        self._snapshot = self._native = None
                except BaseException:
                    self.close()
                    raise
            self.generation()
            return deepcopy(cached)
        finally:
            self._checking.release()

    def facts(self, *, check_line=False, include_recheck=False):
        """Detached M4 evidence. No inference of health, edit scope or area coverage."""
        require(type(check_line) is bool, "invalid_line_request")
        require(type(include_recheck) is bool and (not include_recheck or check_line),
                "recheck_requires_original_trace")
        self.generation()
        if check_line:
            self._verify_once()
        with self._lock:
            require(self._facts is not None, "observation_not_ready")
            result = deepcopy(self._facts)
            if check_line:
                result["line"] = deepcopy(self._line)
            if include_recheck:
                require(self._extra is not None, "recheck_not_requested")
                result["recheck"] = deepcopy(self._extra)
        self.generation()
        return result

    def model_input(self, *, check_line=False, include_recheck=False, format=None, max_bytes=None):
        """One optional text-only note. The consumer retains its original answer."""
        fmt = self._exchange.prepared._format if format is None else format
        _validate_format(fmt)
        facts = self.facts(check_line=check_line, include_recheck=include_recheck)
        packet = ModelInput(_user_message(fmt, _json(facts), None), None, max_bytes=max_bytes)
        self.generation()
        return packet
