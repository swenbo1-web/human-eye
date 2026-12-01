"""Opt-in local shape refinement bound to a trusted, editable Blender copy."""
from __future__ import annotations

from base64 import b64encode
from copy import deepcopy
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import time

from .active_observation_host import source_binding
from .source_region import validate_region_ref

TOOL_NAME = "human_eye_local_refine"
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")

_FIELDS = {
    "bind": {"region_ref", "evidence_ref", "layer", "goal", "protect"},
    "preview": {"scope_ref", "edit", "strength"},
    "review": {"preview_ref"},
    "revert": {"preview_ref"},
    "commit": {"preview_ref", "review_ref", "operation_id", "delivery"},
    "view_preview": {"preview_ref"},
    "verify_delivery": {"operation_id"},
}
_OPTIONAL_FIELDS = {"view_preview": {"view_set"}, "preview": {"direction"}}
_EDIT_INTENTS = ("repair_dent", "lift_dent")
_VIEW_LIMIT = 2 * 1024 * 1024

TOOL_SCHEMA = {
    "name": TOOL_NAME,
    "description": (
        "Edit one approved patch in the configured editable Blender copy. Verify the visible main skin "
        "with scene_observe first. To repair a geometric dent, bind the current full region_ref, evidence, "
        "and registered protection names with goal=repair_dent. Preview edit=repair_dent with strength=light. "
        "The plugin estimates the local surface from connected surrounding skin and may keep the original if "
        "the evidence is insufficient. lift_dent with direction=surface_outward is also available for a fixed lift. "
        "Review the exact preview. If needed try subtle on the same scope "
        "from the original geometry or revert that preview. Commit only after the exact review has passed, "
        "with a stable operation_id and delivery=save_copy_and_reopen. Keep the surface or request a clearer "
        "observation when layer, visibility or direction is unknown. Expression is a visual judgment."
    ),
    "inputSchema": {
        "type": "object", "additionalProperties": False, "required": ["op"],
        "properties": {
            "op": {"type": "string", "enum": list(_FIELDS)},
            "session_id": {"type": "string", "description": "Explicit session for the configured editable copy."},
            "region_ref": {"type": "object", "description": "Complete current source_region reference."},
            "evidence_ref": {"type": "string", "description": "Use the region_id from the same current observation."},
            "layer": {"const": "shape_key"}, "goal": {"enum": list(_EDIT_INTENTS)},
            "protect": {"type": "array", "minItems": 1, "uniqueItems": True, "items": {"type": "string"}},
            "scope_ref": {"type": "string"}, "preview_ref": {"type": "string"}, "review_ref": {"type": "string"},
            "edit": {"enum": list(_EDIT_INTENTS)}, "direction": {"const": "surface_outward",
                "description": "Required for lift_dent. The adaptive repair uses the registered visible surface."},
            "strength": {"enum": ["subtle", "light", "moderate"]},
            "operation_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,64}$"},
            "delivery": {"const": "save_copy_and_reopen"},
            "view_set": {"enum": ["detail", "portrait"], "default": "detail"},
        },
    },
}


def _inside(path, root):
    resolved = Path(path).resolve(strict=True)
    if not resolved.is_relative_to(root) or resolved == root:
        raise ValueError("local_refine_path_outside_owned_workspace")
    return resolved


class LocalRefinement:
    def __init__(self, service, settings):
        expected = {"session_id", "workspace", "input_blend", "input_sha256", "output_root", "registration"}
        if (not service.production_mode or type(settings) is not dict
                or not expected <= settings.keys() or settings.keys() - expected - {"visual", "reopen"}):
            raise ValueError("local_refine_requires_trusted_owned_live_configuration")
        self.service = service
        self.session_id = settings["session_id"]
        if type(self.session_id) is not str or not TOKEN.fullmatch(self.session_id):
            raise ValueError("local_refine_configuration_requires_one_editable_session")
        workspace = Path(settings["workspace"]).resolve(strict=True)
        if not workspace.is_dir() or not service.config_path.is_relative_to(workspace):
            raise ValueError("local_refine_requires_config_under_private_workspace")
        source = _inside(settings["input_blend"], workspace)
        output = _inside(settings["output_root"], workspace)
        if not output.is_dir() or not source.is_file() or source.suffix != ".blend" or source.is_relative_to(output):
            raise ValueError("local_refine_input_and_delivery_must_be_separate")
        with source.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        if digest != settings["input_sha256"]:
            raise ValueError("local_refine_armed_input_digest_mismatch")
        registration = settings["registration"]
        if type(registration) is not dict:
            raise ValueError("local_refine_approved_native_registration_required")
        self.spec = {"session_id": self.session_id, "registration": registration, "output_root": str(output),
                     "armed_input": str(source), "expected_input_sha256": digest}
        self.visual = settings.get("visual")
        self.visual_root = output / ".local_refine_views"
        if "visual" in settings:
            if (type(self.visual) is not dict
                    or len(json.dumps(self.visual, allow_nan=False, separators=(",", ":")).encode("utf8")) > 16384):
                raise ValueError("local_refine_trusted_registered_cameras_required")
            self.spec["visual"] = deepcopy(self.visual)
        self.reopen = settings.get("reopen")
        if "reopen" in settings:
            if (type(self.reopen) is not dict or set(self.reopen) != {"blender_path", "blender_sha256"}
                    or type(self.reopen["blender_path"]) is not str or not Path(self.reopen["blender_path"]).is_absolute()
                    or type(self.reopen["blender_sha256"]) is not str
                    or re.fullmatch(r"[0-9a-f]{64}", self.reopen["blender_sha256"]) is None):
                raise ValueError("local_refine_trusted_independent_blender_required")
        service.host.enable_local_refine()

    def tool_schema(self):
        tool = deepcopy(TOOL_SCHEMA)
        schema = tool["inputSchema"]
        schema["required"].append("session_id")
        schema["properties"]["session_id"]["const"] = self.session_id
        if self.visual is None:
            schema["properties"]["op"]["enum"].remove("view_preview")
            del schema["properties"]["view_set"]
        else:
            tool["description"] += (" View the current preview_ref with view_preview before saving. "
                "It returns fixed-camera before/current front and oblique images. Use portrait for a wider view. "
                "After a change of draft, use the latest preview_ref.")
        if self.reopen is None:
            schema["properties"]["op"]["enum"].remove("verify_delivery")
        else:
            tool["description"] += (" After commit, call verify_delivery with the same operation_id "
                "to obtain the independent Blender reopen status. This does not write the delivery again.")
        return tool

    def image_content(self, value, args):
        if args["op"] != "view_preview" or value["status"] != "preview_view":
            return value, []
        rows = value["images"]
        view_set = args.get("view_set", "detail")
        views = ("front", "target_angle") if view_set == "detail" else ("portrait",)
        roles = [(view, state) for view in views for state in ("before", "preview")]
        if (value["preview_ref"] != args["preview_ref"] or value["view_set"] != view_set
                or type(rows) is not list or [(r["view"], r["state"]) for r in rows] != roles):
            raise ValueError("local_refine_current_preview_visual_roles_unverified")
        for before, preview in zip(rows[::2], rows[1::2], strict=True):
            if (before["camera"] != preview["camera"] or before["evaluated_geometry_sha256"] != value["base_geometry_sha256"]
                    or preview["evaluated_geometry_sha256"] != value["evaluated_geometry_sha256"]
                    or any(row["role"] != row["view"] + "_" + row["state"]
                           or row["preview_ref"] != args["preview_ref"] for row in (before, preview))):
                raise ValueError("local_refine_preview_comparison_binding_mismatch")
        root = self.visual_root.resolve(strict=True)
        if root != self.visual_root or not root.is_dir():
            raise ValueError("local_refine_visual_root_identity_changed")
        blocks, metadata = [], []
        for row in rows:
            source = _inside(row["path"], root)
            if not source.is_file() or source.suffix != ".png":
                raise ValueError("local_refine_visual_artifact_invalid")
            with source.open("rb") as stream:
                data = stream.read(_VIEW_LIMIT + 1)
            if (len(data) > _VIEW_LIMIT or row["bytes"] != len(data) or row["sha256"] != sha256(data).hexdigest()
                    or not data.startswith(b"\x89PNG\r\n\x1a\n")):
                raise ValueError("local_refine_visual_artifact_bytes_unverified")
            source_image = row["source_image"]
            public = {k: v for k, v in row.items() if k not in {"path", "source_image"}}
            public["native_full_render"] = {key:source_image[key] for key in ("sha256", "bytes")}
            metadata.append({**public, "content_index": len(blocks) + 1})
            blocks.append({"type":"image", "mimeType":"image/png", "data":b64encode(data).decode("ascii")})
        return {**value, "images":metadata}, blocks

    def _request(self, args, default_session):
        if type(args) is not dict or type(args.get("op")) is not str or args["op"] not in _FIELDS:
            raise ValueError("local_refine_choose_an_operation_from_the_tool_schema")
        op = args["op"]
        fields = set(args) - {"op", "session_id"}
        if not _FIELDS[op] <= fields or fields - _FIELDS[op] - _OPTIONAL_FIELDS.get(op, set()):
            raise ValueError("local_refine_operation_arguments_invalid")
        if args.get("session_id", default_session) != self.session_id:
            raise ValueError("local_refine_session_is_not_editable")
        for key in fields - {"region_ref", "protect"}:
            val = args[key]
            if type(val) is not str or not val.strip() or len(val.encode("utf8")) > 256:
                raise ValueError("local_refine_" + key + "_invalid")
        if op == "bind":
            protect = args["protect"]
            if (args["layer"] != "shape_key" or args["goal"] not in _EDIT_INTENTS
                    or type(protect) is not list or not protect
                    or any(type(name) is not str or len(name) > 80 for name in protect)
                    or len(set(protect)) != len(protect)):
                raise ValueError("local_refine_bind_requires_registered_shape_key_and_protections")
            region = args["region_ref"]
            if type(region) is not dict or args["evidence_ref"] != region.get("region_id"):
                raise ValueError("local_refine_evidence_must_match_current_source_region_id")
            if set(protect) != set(self.spec["registration"]["hard_regions"]):
                raise ValueError("local_refine_protection_names_must_match_registered_hard_features")
        elif op == "preview":
            direction = args.get("direction")
            if (args["edit"] not in _EDIT_INTENTS or direction not in (None, "surface_outward")
                    or (args["edit"] == "lift_dent" and direction is None)
                    or args["strength"] not in ("subtle", "light", "moderate")):
                raise ValueError("local_refine_preview_intent_direction_or_strength_unsupported")
        elif op == "commit" and (not TOKEN.fullmatch(args["operation_id"])
                                 or args["delivery"] != "save_copy_and_reopen"):
            raise ValueError("local_refine_commit_requires_operation_identity_and_delivery")
        elif op == "view_preview" and (self.visual is None or args.get("view_set", "detail") not in {"detail", "portrait"}):
            raise ValueError("local_refine_registered_visual_review_or_view_set_unavailable")
        elif op == "verify_delivery" and (self.reopen is None or not TOKEN.fullmatch(args["operation_id"])):
            raise ValueError("local_refine_independent_verification_or_operation_unavailable")
        return {**args, **self.spec}

    def _deadline(self):
        remaining = self.service._remaining_request_budget()
        limit = self.service.host.timeout_s
        seconds = min(limit, remaining) if remaining is not None else limit
        return time.perf_counter_ns() + int(seconds * 1e9)

    def execute(self, args, default_session):
        spec = self._request(args, default_session)
        service = self.service
        if not service.config.get("enabled", True):
            raise ValueError("local_refine_service_disabled")
        rejected, _ = service._read_source_identity()
        if rejected is not None:
            raise ValueError("local_refine_source_identity_unverified")
        if spec["op"] == "verify_delivery":
            from .local_refine_delivery import verify_delivery
            service._check_request_budget("before_local_refine_independent_reopen")
            spec["deadline_ns"] = self._deadline()
            return verify_delivery(spec, self.reopen["blender_path"], self.reopen["blender_sha256"])
        with service.host.transaction():
            service._check_request_budget("before_local_refine_read")
            if spec["op"] == "bind":
                capture = service.host.capture_scene()
                binding = source_binding(capture)
                validate_region_ref(capture, spec["region_ref"], service._check_request_budget, _binding=binding)
                if binding["capture_state"] is None:
                    raise ValueError("local_refine_current_capture_generation_required")
                spec["capture_revision"] = capture["revision"]
            service._check_request_budget("before_local_refine_native")
            spec["deadline_ns"] = self._deadline()
            return service.host.local_refine(spec)
