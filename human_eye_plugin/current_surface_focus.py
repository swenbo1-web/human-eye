"""Region-guided reinspection of a registered *current* surface.

The owner supplies a previously pinned, current-only manifest and the active
document. MCP clients get one photo token and may submit a box. Neither
historical registration nor a model-supplied file, target point or permission
participates in selection.
"""
from copy import deepcopy
import json
import math
import re
import secrets

from . import assisted_focus as assisted
from ._focus_geometry import focus_in_region
from ._strip_geometry import require
from .registered_strip import _load_side, _read
from .registered_strip_live import RegisteredPhotoSession, _digest

MODE = "current_surface_focus"
_INVALID = "current_focus_invalid_request"
_SOURCE = "current_focus_registration_mismatch"
KEYS = frozenset(("source", "native", "object_name", "frame", "units_m",
                  "geometry_sha256", "appearance_sha256", "rendered_meshes",
                  "skin_material_slots", "views"))


def _box(value, size):
    require(type(value) is list and len(value) == 4 and
            all(type(x) in (int, float) and 0 <= x <= size[k % 2] and math.isfinite(x)
                for k, x in enumerate(value)), _INVALID)
    require(all(value[k+2]-value[k] >= 1 for k in (0, 1)), _INVALID)
    return tuple(value)


class CurrentSurfaceFocus(RegisteredPhotoSession):
    """Current-only counterpart of the registered paired-strip channel."""
    mode = MODE

    def __init__(self, registration, *, source_sha256, current_file):
        require(type(source_sha256) is str and re.fullmatch("[0-9a-f]{64}", source_sha256),
                _SOURCE)
        self._source_sha = source_sha256
        self._assisted_box = None
        self._assisted_policy = None
        self._spent = False
        super().__init__(registration, current_file)

    def _origin(self, box, menu_id, choice):
        region = _box(box, self._size)
        if self._assisted_box is None:
            require(menu_id is None and choice is None, _INVALID)
            return region
        require(all(type(v) is int for v in region) and region == self._assisted_box
                and type(menu_id) is str and re.fullmatch("[0-9a-f]{64}", menu_id)
                and type(choice) is str and choice in (*assisted.labels(self._assisted_policy), assisted.DECLINE),
                _INVALID)
        return region, menu_id, choice

    def _parse(self, arguments, default, size):
        require(type(arguments) is dict and set(arguments) <= {"session_id", "query", "include_image"},
                _INVALID)
        sid = arguments.get("session_id", default)
        require(type(sid) is str and 1 <= len(sid) <= 256 and sid.strip(), _INVALID)
        q = arguments.get("query")
        require(type(q) is dict and q.get("mode") == MODE, _INVALID)
        if set(q) == {"mode"} and arguments.get("include_image") is True:
            return sid, None, None
        keys = {"mode", "photo_ref", "region_xyxy_px"}
        if self._assisted_box is not None:
            keys.update(("menu_id", "choice"))
        require(set(q) == keys and
                arguments.get("include_image") is False and type(q["photo_ref"]) is str and
                re.fullmatch("focus-photo:[0-9a-f]{32}", q["photo_ref"]), _INVALID)
        return sid, q["photo_ref"], self._origin(q["region_xyxy_px"], q.get("menu_id"), q.get("choice"))

    def observation_tool(self, strip=None):
        """Build a dedicated catalog without capabilities of the generic scene server."""
        spec = {"type": "object", "additionalProperties": False,
                "required": ["query", "include_image"],
                "properties": {
                    "session_id": {"type": "string", "minLength": 1, "maxLength": 256},
                    "include_image": {"type": "boolean"}}}
        tool = {"name": "human_eye_scene_observe", "inputSchema": spec}
        tool["description"] = (
            "Read registered observations only."
            " For one point worth rechecking in a registered current image, request "
            "query={mode:current_surface_focus} with include_image=true. Then use "
            "include_image=false, the same mode, photo_ref and region_xyxy_px=[left,top,right,bottom] "
            "in continuous image pixels (right and bottom excluded). A visible profile is "
            "a location to inspect. It gives no defect diagnosis or edit permission.")
        mode = {"mode": {"const": MODE}}
        query = {"type": "object", "required": ["mode"], "additionalProperties": False,
                 "properties": dict(mode, photo_ref={"type": "string", "pattern": "^focus-photo:[0-9a-f]{32}$"},
                                    region_xyxy_px={"type": "array", "minItems": 4, "maxItems": 4,
                                                    "items": {"type": "number", "minimum": 0}})}
        spec["properties"]["query"] = query
        spec.setdefault("allOf", []).append({
            "if": {"required": ["query"], "properties": {"query": {"required": ["mode"], "properties": mode}}},
            "then": {"required": ["include_image"], "additionalProperties": False,
                     "properties": {"session_id": {}, "include_image": {}, "query": {}},
                     "oneOf": [
                         {"properties": {"include_image": {"const": True}, "query": {"maxProperties": 1}}},
                         {"properties": {"include_image": {"const": False},
                                         "query": {"required": ["photo_ref", "region_xyxy_px"]}}},
                     ]},
        })

        if self._assisted_box is not None:
            term = ("one row-column label (A1 to E5)"
                    if self._assisted_policy == assisted.GRID_POLICY else "one letter")
            tool["description"] = (
                "Read the current registered image with query={mode:current_surface_focus} and "
                "include_image=true. Menu rows run top to bottom, columns left to right, in original "
                f"image pixels. Choose {term} for a horizontal line through that location, or skip. "
                "Use include_image=false and echo mode, photo_ref, region_xyxy_px and menu_id with choice. "
                "The owner sets the box. A measurement gives no diagnosis or permission to edit.")
            query["properties"].update(menu_id={"type": "string", "pattern": "^[0-9a-f]{64}$"},
                                       choice={"enum": [*assisted.labels(self._assisted_policy), assisted.DECLINE]},
                                       region_xyxy_px={"type": "array", "const": list(self._assisted_box)})
            spec["allOf"][0]["then"]["oneOf"][1]["properties"]["query"]["required"].extend(
                ("menu_id", "choice"))
        if strip is not None:
            strip.update_schema(tool)
        return tool

    def _load(self, verify_files):
        reg = json.loads(_read(self._registration))
        require(type(reg) is dict, _SOURCE)
        fields = {"schema", "current", "files", "capture", "closed"}
        # The owner pins this policy as part of the registration. It is
        # never accepted via a tools/call argument or an unbound image.
        require(type(reg.get("schema")) is str, _SOURCE)
        if reg["schema"] in assisted.REGISTRATIONS:
            require(set(reg) == fields | {"focus_policy", "region_xyxy_px"} and
                    reg["focus_policy"] == assisted.REGISTRATIONS[reg["schema"]] and
                    type(reg["region_xyxy_px"]) is list and
                    all(type(v) is int for v in reg["region_xyxy_px"]), _SOURCE)
            self._assisted_box = _box(reg["region_xyxy_px"], reg["current"]["views"]["front"]["full_resolution"])
            self._assisted_policy = reg["focus_policy"]
        elif reg.get("schema") == "m4.current_registration.v2":
            require(set(reg) == fields | {"focus_policy"} and
                    reg["focus_policy"] == "horizontal_center", _SOURCE)
        else:
            require(set(reg) == fields and reg["schema"] == "m4.current_registration.v1", _SOURCE)
        src, files = reg["current"], reg["files"]
        cap = json.loads(_read(reg["capture"]))
        require(set(src) == KEYS and set(src["views"]) == {"front", "oblique"} and
                set(files) == {"source", "native", "views"} and
                set(files["views"]) == {"front", "oblique"} and
                src["source"]["sha256"] == self._source_sha and
                cap["source"] == files["source"] and cap["native"] == files["native"] and
                all(re.fullmatch("[0-9a-f]{64}", src[k]) for k in ("geometry_sha256", "appearance_sha256")),
                _SOURCE)
        data = None
        if verify_files:
            closed = json.loads(_read(reg["closed"]))
            require(closed["returncode"] == 0 and b"Blender quit" in _read(closed["log"], 4194304), _SOURCE)
            data = _load_side(src, files, cap, closed)
        return cap, src, files, data, reg.get("focus_policy", "chord")

    def _bound(self, *, verify_files=False):
        return self._load(verify_files)[:3]

    def _image(self, source, files):
        view = source["views"]["front"]
        raw = _read(files["views"]["front"], 4_194_304)
        require(not self._spent, "assisted_session_spent")
        public = dict(photo_ref="focus-photo:" + secrets.token_hex(16),
                    image_sha256=view["file"]["sha256"], status="observed", size_px=self._size,
                    coordinates=view["coordinates"], image_source="registered_current_front",
                    new_render=False)
        if self._assisted_box is not None:
            public["menu"] = assisted.menu_for(public["photo_ref"], public["image_sha256"], self._assisted_box,
                                               policy=self._assisted_policy)
        return public, raw

    def _select(self, region, photo, service):
        deadline = service._native_appearance_deadline("before_current_focus_measurement")
        _, src, _, (mesh, cameras), policy = self._load(True)
        pick = anchor = None
        if policy in assisted.MENUS:
            require(not self._spent, "assisted_session_spent")
            region, menu_id, choice = region
            menu = assisted.menu_for(photo, src["views"]["front"]["file"]["sha256"], region, policy=policy)
            pick = assisted.selection(menu, dict(menu_id=menu_id, choice=choice))
            self._spent = True
            if pick["grid_xy"] is not None:
                anchor = tuple(pick["grid_xy"])
        if pick and anchor is None:
            data = dict(status="unknown", reason="agent_declined", point=None, profile=None,
                        work=dict(policy=policy, front_probes=0, eligible_front=0, checked_profiles=0,
                                  ranked_profiles=0, sample_rejections={}, profile_rejections={}, geometry={}))
        else:
            data = focus_in_region(mesh, src, cameras, region, deadline=deadline/1e9, policy=policy, anchor=anchor)
        if pick:
            data["work"]["selection"] = pick
            assisted.check_line(menu, pick, data)
        full = dict(data, schema="m4.current_surface_focus.v1", request=dict(region_xyxy_px=list(region)),
                    current=src, registration=deepcopy(self._registration), purpose="reinspect_current_only",
                    read_only=True, writes=0, geometry_edit_authorized=False, execution_authority=False)
        public = dict(photo_ref=photo, status=data["status"], region_xyxy_px=list(region),
                      point=data["point"], purpose=full["purpose"], new_render=False)
        if pick:
            public.update(focus_policy=policy, selection=pick)
            if data["point"] is None:
                public["work"] = data["work"]
        elif policy == "horizontal_center":
            public["focus_policy"] = policy
            public["selection_basis"] = "fixed_box_center_not_a_diagnosis"
        if data["point"] is None:
            public["reason"] = data["reason"]
        else:
            public.update(evidence_ref="focus-evidence:" + secrets.token_hex(16), evidence_sha256=_digest(full))
        return public, full

    def handoff(self, evidence_ref, *, session_id, region_xyxy_px, menu_id=None, choice=None):
        """Recheck and return only this connection's latest observed box."""
        return self._handoff(evidence_ref, session_id, self._origin(region_xyxy_px, menu_id, choice))
