"""Opt-in live access to one locally registered reference pair.

The operator binds the files and request envelope in Python. An MCP client
can only request that pair's registered front photo and choose a continuous
point on the issued photo. It never controls a file or receives a write key.
"""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import secrets
from threading import RLock

from .registered_strip import (
    ReferenceIntent, Unproved, _load_side, _read, observe_registered, require,
)
from .reference_strip import _request


MODE = "reference_strip"
_INVALID = "registered_strip_invalid_request"
_STALE = "registered_strip_source_unavailable"


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode("ascii")).hexdigest()


def _pixel(xy, size):
    require(type(xy) is list and len(xy) == 2 and
            all(type(n) in (int, float) and 0 <= n < bound and math.isfinite(n)
                for n, bound in zip(xy, size)), _INVALID)
    return tuple(xy)


def _arguments(arguments, default, size):
    require(type(arguments) is dict and set(arguments) <= {"session_id", "query", "include_image"},
            _INVALID)
    sid = arguments.get("session_id", default)
    require(type(sid) is str and 1 <= len(sid) <= 256 and sid.strip(), _INVALID)
    query = arguments.get("query")
    require(type(query) is dict and query.get("mode") == MODE, _INVALID)
    if set(query) == {"mode"} and arguments.get("include_image") is True:
        return sid, None, None
    require(set(query) == {"mode", "photo_ref", "origin_xy_px"}
            and arguments.get("include_image") is False and
            type(query["photo_ref"]) is str and
            re.fullmatch(r"strip-photo:[0-9a-f]{32}", query["photo_ref"]), _INVALID)
    return sid, query["photo_ref"], _pixel(query["origin_xy_px"], size)


def enable_schema(tool):
    tool["description"] += (
        " For the operator's registered pair use query={mode:reference_strip}, include_image=true "
        "to read the registered current front photo. With include_image=false supply the same "
        "mode plus its photo_ref and origin_xy_px=[x,y] in continuous top-left image coordinates. "
        "The origin selects a strip on the same side of two registered surfaces. "
        "Unknown spans have no usable bound. This read does not authorize an edit.")
    spec = tool["inputSchema"]
    old = spec["properties"]["query"]
    mode = {"mode": {"const": MODE}}
    spec["properties"]["query"] = {"oneOf": [old, {
        "type": "object", "required": ["mode"], "additionalProperties": False,
        "properties": dict(mode, photo_ref={"type":"string","pattern":"^strip-photo:[0-9a-f]{32}$"},
                           origin_xy_px={"type":"array","items":{"type":"number","minimum":0},
                                         "minItems":2,"maxItems":2}),
    }]}
    spec.setdefault("allOf", []).append({
        "if": {"required":["query"],"properties":{"query":{"required":["mode"],"properties":mode}}},
        "then": {"required":["include_image"], "additionalProperties":False,
                 "properties":{"session_id":{}, "include_image":{}, "query":{}},
                 "oneOf":[
                     {"properties":{"include_image":{"const":True},
                                    "query":{"maxProperties":1}}},
                     {"properties":{"include_image":{"const":False},
                                    "query":{"required":["photo_ref","origin_xy_px"]}}},
                 ]},
    })


class RegisteredPhotoSession:
    """Common photo lifetime, live checks and one private receipt per server."""

    def __init__(self, registration, current_file):
        self._registration = deepcopy(registration)
        self._path_hash = sha256(os.fsencode(os.path.normcase(str(
            Path(current_file).resolve(strict=True))))).hexdigest()
        self._lock = RLock()
        self._server = self._photo = self._receipt = self._last_binding = None
        self._size = self._bound()[1]["views"]["front"]["full_resolution"]
        require(type(self._size) is list and len(self._size) == 2
                and all(type(v) is int and 2 <= v <= 4096 for v in self._size), _STALE)

    def attach(self, server):
        with self._lock:
            require(self._server is None, "registered_strip_already_in_use")
            self._server = server

    def close(self):
        with self._lock:
            self._photo = self._receipt = None
            self._last_binding = None
            self._server = False

    def _fresh(self, service, cap, src):
        from .live_service import RequestBudgetError
        try:
            deadline = service._native_appearance_deadline("before_registered_strip_recheck")
            state = service.host.capture_registered_strip_state(self._path_hash, deadline)
            service._check_request_budget("after_registered_strip_recheck")
            ident = state["identity"]
            require(ident["schema_version"] == "1.0"
                    and ident["capture_scope"] == "complete_scene_meshes"
                    and len(ident["object_instances"]) == 1
                    and all(type(v) is str and v for v in ident["object_instances"].values())
                    and re.fullmatch("[0-9a-f]{64}", ident["document_epoch"])
                    and re.fullmatch("[0-9a-f]{64}", state["display"])
                    and type(state["mesh_instance"]) is int and state["mesh_instance"] > 0, _STALE)
            require(state["schema"] == "m4.live_registration.v1" and state["read_only"] is True
                    and state["execution_authority"] is False, _STALE)
            require(state["source_sha256"] == src["source"]["sha256"]
                    and state["source_bytes"] == src["source"]["bytes"], _STALE)
            require(all(state[k] == cap[k] for k in (
                "frame","units_m","object_name","object_matrix","arrays","edges","materials",
                "resolution","scene","active_layer","cameras")), _STALE)
            require(any(cam["name"] == state["active_camera"] and
                        cam["scale"] == src["views"]["front"]["scale"] and
                        cam["world_camera"] == src["views"]["front"]["world_camera"]
                        for cam in state["cameras"]), _STALE)
            self._last_binding = deepcopy(state)
            return _digest(state)
        except RequestBudgetError:
            self._photo = self._receipt = None
            raise
        except Exception:
            self._photo = self._receipt = None
            raise Unproved(_STALE) from None

    def _context(self, service):
        require(self._server and self._server.service is service, "registered_strip_expired")
        if not service.config.get("enabled", True):
            self._photo = self._receipt = None
            raise Unproved("registered_strip_disabled")
        rejected, _ = service._read_source_identity()
        if rejected is not None:
            self._photo = self._receipt = None
            raise Unproved(_STALE)

    def _check_frame(self, sid, ref, state):
        if self._photo and self._photo[2] != state:
            self._photo = self._receipt = None
        require(self._photo == (sid,ref,state), "registered_strip_photo_expired")

    def handle(self, service, arguments, default_session):
        from .live_service import RequestBudgetError
        sid, photo, origin = self._parse(arguments, default_session, self._size)
        with self._lock, service._request_budget(), service._read_context.lock, service._observation_scope():
            self._context(service)
            try:
                cap, src, files = self._bound(verify_files=photo is None)
                before = self._fresh(service, cap, src)
                if photo is None:
                    public, raw = self._image(src, files)
                else:
                    self._check_frame(sid, photo, before)
                    public, full = self._select(origin, photo, service)
                    raw = None
                public.update(result_kind=self.mode, read_only=True, execution_authority=False,
                              geometry_edit_authorized=False, writes=0)
                text = json.dumps(public,ensure_ascii=False,allow_nan=False,separators=(",",":"))
                blocks = [{"type":"text","text":text}]
                if raw is not None:
                    blocks.append({"type":"image","mimeType":"image/png",
                                   "data":b64encode(raw).decode("ascii")})
                after = self._fresh(service,cap,src)
                require(before == after, _STALE)
                service._check_request_budget("before_registered_strip_publication",publication=True)
            except Unproved as exc:
                if str(exc) != "registered_strip_photo_expired":
                    self._photo = self._receipt = None
                raise
            except RequestBudgetError:
                self._photo = self._receipt = None
                raise
            except Exception:
                self._photo = self._receipt = None
                raise Unproved(_STALE) from None
            if photo is None:
                self._photo = (sid,public["photo_ref"],after)
                self._receipt = None
            elif "evidence_ref" in public:
                self._receipt = (public["evidence_ref"],self._photo,origin,full)
            else:
                self._receipt = None
            return {"content":blocks,"isError":False}

    def _handoff(self, evidence_ref, session_id, xy):
        with self._lock:
            require(self._receipt is not None, "registered_strip_evidence_expired")
            ref, frame, selected, data = self._receipt
            require((ref,frame[0],selected) == (evidence_ref,session_id,xy),
                    "registered_strip_evidence_expired")
            service = self._server.service
            with service._request_budget(), service._read_context.lock, service._observation_scope():
                self._context(service)
                try:
                    cap, src, _ = self._bound(verify_files=True)
                    state = self._fresh(service,cap,src)
                    self._check_frame(session_id,frame[1],state)
                except Exception:
                    self._photo = self._receipt = None
                    raise
                require(self._photo == frame, "registered_strip_evidence_expired")
                result = dict(observation=deepcopy(data), evidence_sha256=_digest(data),
                              binding=deepcopy(self._last_binding), binding_sha256=state,
                              read_only=True, geometry_edit_authorized=False, writes=0)
                service._check_request_budget("before_registered_strip_handoff", publication=True)
                return result


class RegisteredStripSession(RegisteredPhotoSession):
    """Bound to exactly one MCP server. Lifetime is private to that connection."""

    mode = MODE
    _parse = staticmethod(_arguments)
    update_schema = staticmethod(enable_schema)

    def __init__(self, registration, *, pair_sha256, intent, request, current_file):
        _request(request)
        require(type(intent) is ReferenceIntent and intent.provenance == pair_sha256 and
                intent.correspondence == "same_index_from_owned_copy", "registration_mismatch")
        self._template = deepcopy(request)
        self._pair_sha = pair_sha256
        self._intent = intent
        super().__init__(registration, current_file)

    def _bound(self, *, verify_files=False):
        reg = json.loads(_read(self._registration))
        info = json.loads(_read(reg["input"]))
        require(info["pair"]["sha256"] == self._pair_sha, _STALE)
        owner = json.loads(_read(info["pair"]))["cases"]["registered"]["sources"]
        source = info["sources"]["current"]
        cap = json.loads(_read(reg["capture"]["current"]))
        files = info["files"]["current"]
        require(reg["schema"] == "m4.reference_registration.v1"
                and set(info["sources"]) == set(reg["capture"]) == set(owner) == {"current", "historical"}
                and reg["case"] == info["case"] and source["object_name"] == self._intent.semantic_target
                and source["views"]["front"] == owner["current"]["views"]["front"]
                and source["source"] == owner["current"]["source"]
                and source["native"] == owner["current"]["native"]
                and cap["source"] == files["source"] and cap["native"] == files["native"]
                and all(cap["matches"].values()) and cap["original_changed"] is False, _STALE)
        for k in ("source","native"):
            require(files[k]["sha256"] == source[k]["sha256"], _STALE)
        if verify_files:
            # Files were selected by the registrar. Never accept an alternative
            # source, filename or digest from an MCP request.
            closed = json.loads(_read(reg["closed"]))
            require(closed["returncode"] == 0 and b"Blender quit" in _read(closed["log"], 4194304), _STALE)
            for side in ("current", "historical"):
                entry = info["sources"][side]
                require(entry["object_name"] == self._intent.semantic_target
                        and all(entry[k] == owner[side][k] for k in entry if k != "views")
                        and entry["views"] == {k: owner[side]["views"][k] for k in ("front", "oblique")}, _STALE)
                capture = cap if side == "current" else json.loads(_read(reg["capture"][side]))
                _load_side(entry, info["files"][side], capture, closed)
        return cap, source, files

    def _image(self, source, files):
        view = source["views"]["front"]
        copy = files["views"]["front"]
        raw = _read(copy, 16_777_216)
        require(len(raw) <= 4_194_304, "registered_strip_picture_budget")
        token = "strip-photo:" + secrets.token_hex(16)
        return dict(photo_ref=token, image_sha256=view["file"]["sha256"], status="observed",
                    size_px=self._size, coordinates=view["coordinates"],
                    image_source="registered_current_front", new_render=False,
                    strip={k:v for k,v in self._template.items() if k != "origin_xy_px"}), raw

    def _select(self, origin, photo, service):
        request = dict(self._template, origin_xy_px=list(origin))
        limit = service._native_appearance_deadline("before_registered_strip_measurement")
        full = observe_registered(self._registration, pair_sha256=self._pair_sha, intent=self._intent,
                                  request=request, deadline=limit/1e9)
        require(full["request"] == request and full["writes"] == 0 and
                full["geometry_edit_authorized"] is False, _STALE)
        rows = [{k:v for k,v in row.items() if k not in ("visibility","pieces","correspondence")}
                for row in full["segments"]]
        complete = sum(row["status"]=="observed" for row in rows)
        status = "complete" if complete == len(rows) else "partial" if complete else "unknown"
        summary = dict(status=status, photo_ref=photo, origin_xy_px=list(origin),
                       anchor=full["anchor"], segments=rows, observed_segments=complete,
                       depth="positive values mean the current surface is deeper than the reference",
                       visibility="each observed strip is first layer in front and oblique on both sources")
        if complete:
            summary.update(evidence_ref="strip-evidence:" + secrets.token_hex(16),
                           evidence_sha256=_digest(full))
        return summary, full

    def evidence(self, evidence_ref, *, session_id, origin_xy_px):
        """Private owner readback. Available only for the newest matching point."""
        return self.handoff(evidence_ref, session_id=session_id,
                            origin_xy_px=origin_xy_px)["observation"]

    def handoff(self, evidence_ref, *, session_id, origin_xy_px):
        """Return v1 plus the actual live binding for a second local verifier.

        The capture binds this read to one document instance. Another consumer
        must still recheck its own current scene before relying on the result.
        """
        xy = _pixel(origin_xy_px, self._size)
        return self._handoff(evidence_ref, session_id, xy)
