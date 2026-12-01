"""Opt-in local shape refinement bound to a trusted, editable Blender copy."""
from __future__ import annotations

from base64 import b64encode
from copy import deepcopy
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from struct import unpack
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
    "measure": set(),
    "measure_sparse": {"scope_ref"},
}
_OPTIONAL_FIELDS = {"view_preview": {"view_set"}, "preview": {"direction"},
                    "measure_sparse": {"target_id", "preview_ref"},
                    "measure": {"region_ref", "scope_ref", "preview_ref", "operation_id", "measurement_detail"}}
_EDIT_INTENTS = ("repair_dent", "lift_dent", "repair_measured")
_VIEW_LIMIT = 3 * 1024 * 1024
_VIEW_TOTAL_LIMIT = 14 * 1024 * 1024
_VIEW_SETS = {"detail": ("front", "target_angle"), "portrait": ("portrait",),
              "complete": ("front", "target_angle", "portrait"), "impact": ("impact",)}
_ARCHIVE_OPERATIONS = {"view_preview", "review", "measure"}

TOOL_SCHEMA = {
    "name": TOOL_NAME,
    "description": (
        "Edit one approved patch in the configured editable Blender copy. Verify the visible main skin "
        "with scene_observe first. To repair a geometric dent, bind the current full region_ref, evidence, "
        "and registered protection names with goal=repair_dent. Preview edit=repair_dent with strength=light. "
        "The plugin estimates the local surface from connected surrounding skin and may keep the original if "
        "the evidence is insufficient. With an authorized corresponding reference, use goal and edit "
        "repair_measured to preview bounded corrections of known remaining dents. "
        "lift_dent with direction=surface_outward is also available for a fixed lift. "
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
            "measurement_detail": {"enum": ["summary", "points"], "default": "summary"},
            "view_set": {"enum": list(_VIEW_SETS), "description": (
                "Choose detail for front and oblique local crops, portrait for the full face, complete for both, "
                "or impact to inspect where visible geometry moved since before this draft. "
                "Omit for this session's initial view.")},
        },
    },
}


class RefineArgumentsError(ValueError):
    """A rejected local request whose recovery steps need no geometry writes."""

    def __init__(self, args, session, allowed_required, allowed_optional):
        super().__init__("local_refine_operation_arguments_invalid")
        op = args["op"]
        self.fields = {"operation": op, "required_arguments": sorted(allowed_required),
                       "optional_arguments": sorted(allowed_optional), "writes": 0}
        def token_field(key):
            value = args.get(key)
            if type(value) is str and value.strip() and len(value.encode("utf8")) <= 256:
                return value
            return None

        base = {"session_id": session}
        draft, scope = token_field("preview_ref"), token_field("scope_ref")
        follow = {}
        # Keep any received draft identity. Native reads check whether it is still current.
        if op == "view_preview" and draft and token_field("view_set") in (*_VIEW_SETS, None):
            follow["view_draft"] = {**base, "op": op, "preview_ref": draft}
            if token_field("view_set") is not None:
                follow["view_draft"]["view_set"] = args["view_set"]
        elif draft:
            follow["review_draft"] = {**base, "op": "review", "preview_ref": draft}
        elif scope:
            read = "measure_sparse" if args.get("edit") == "repair_sparse" else "measure"
            follow["measure_bound_original"] = {**base, "op": read, "scope_ref": scope}
            if read == "measure_sparse" and (goal := token_field("target_id")):
                follow["measure_bound_original"]["target_id"] = goal
        if follow:
            self.fields["next_requests"] = follow
        self.fields["guidance"] = (
            "Check the supplied draft reference before changing it. Only send the arguments for the chosen operation. "
            "A reference from a different draft must be refreshed by the caller.")

    def to_error_fields(self):
        return self.fields


def _inside(path, root):
    resolved = Path(path).resolve(strict=True)
    if not resolved.is_relative_to(root) or resolved == root:
        raise ValueError("local_refine_path_outside_owned_workspace")
    return resolved


class LocalRefinement:
    def __init__(self, service, settings):
        expected = {"session_id", "workspace", "input_blend", "input_sha256", "output_root", "registration"}
        if (not service.production_mode or type(settings) is not dict
                or not expected <= settings.keys() or settings.keys() - expected - {"visual", "reopen", "review_file", "measurement", "trial_limits", "sparse_targets"}):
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
        if "trial_limits" in settings:
            limits = settings["trial_limits"]
            if (type(limits) is not dict or set(limits) != {"strengths", "attempts"}
                    or type(limits["strengths"]) is not list or not limits["strengths"]
                    or any(s not in ("subtle", "light", "moderate") for s in limits["strengths"])
                    or len(set(limits["strengths"])) != len(limits["strengths"])
                    or type(limits["attempts"]) is not int or not 1 <= limits["attempts"] <= 3
                    or "review_file" in settings):
                raise ValueError("local_refine_trial_limits_invalid")
            self.spec["trial_limits"] = deepcopy(limits)
        from .local_refine_measure import settings as measurement_settings
        self.measurement = None
        if "measurement" in settings:
            self.measurement = measurement_settings(settings["measurement"], workspace, source, output)
            if self.measurement["read_radius_mm"] < 1000 * registration["max_radius_m"]:
                raise ValueError("local_refine_measurement_read_radius_below_brush_radius")
            self.spec["measurement"] = self.measurement
        self.visual = settings.get("visual")
        self.visual_root = output / ".local_refine_views"
        if "visual" in settings:
            if (type(self.visual) is not dict
                    or len(json.dumps(self.visual, allow_nan=False, separators=(",", ":")).encode("utf8")) > 16384):
                raise ValueError("local_refine_trusted_registered_cameras_required")
            self.spec["visual"] = deepcopy(self.visual)
        self.sparse_targets = settings.get("sparse_targets")
        if "sparse_targets" in settings:
            from .local_refine_sparse import validate_sparse_targets
            if self.visual is None or "review_file" in settings or "measurement" in settings:
                raise ValueError("local_refine_sparse_requires_separate_registered_edit_scope")
            validate_sparse_targets(self.sparse_targets)
            self.spec["sparse_targets"] = deepcopy(self.sparse_targets)
        self.review_file = settings.get("review_file")
        if "review_file" in settings:
            if (self.visual is None or type(self.review_file) is not dict
                    or set(self.review_file) != {"path", "sha256"} or type(self.review_file["path"]) is not str
                    or type(self.review_file["sha256"]) is not str
                    or re.fullmatch(r"[0-9a-f]{64}", self.review_file["sha256"]) is None):
                raise ValueError("local_refine_trusted_saved_review_required")
            before = _inside(self.review_file["path"], workspace)
            if not before.is_file() or before.suffix != ".blend" or before == source or before.is_relative_to(output):
                raise ValueError("local_refine_review_and_delivery_must_be_separate")
            with before.open("rb") as stream:
                actual = file_digest(stream, "sha256").hexdigest()
            if actual != self.review_file["sha256"]:
                raise ValueError("local_refine_saved_review_reference_mismatch")
            self.spec["review_file"] = {"path": str(before), "sha256": actual}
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
        if self.sparse_targets is None:
            schema["properties"]["op"]["enum"].remove("measure_sparse")
        else:
            for name in ("goal", "edit"):
                schema["properties"][name]["enum"].append("repair_sparse")
            guides = [{k: row[k] for k in ("target_id", "provenance")} for row in self.sparse_targets["guides"]]
            schema["properties"]["target_id"] = {"type": "string", "description":
                "Registered visual target for measure_sparse or repair_sparse. Available: " +
                json.dumps(guides, ensure_ascii=False, separators=(",", ":"))}
            tool["description"] += (
                " For an authorized image goal, bind goal=repair_sparse. Call measure_sparse with scope_ref "
                "and the registered target_id before preview. Only proceed when the evidence qualifies. Call preview "
                "with edit=repair_sparse, strength and that target_id, plus the exact preview_ref if a draft is active. "
                "Measure the same target against that preview_ref after editing. The result describes the supplied "
                "visual goal. The guide alone cannot establish healthy anatomy.")
        if self.visual is None:
            schema["properties"]["op"]["enum"].remove("view_preview")
            del schema["properties"]["view_set"]
        else:
            tool["description"] += (" View the current preview_ref with view_preview before saving. "
                "It returns fixed-camera before/current images. Select portrait for the full face "
                "or complete for the full face and both local crops. After a change of draft, use the latest preview_ref.")
        if self.reopen is None:
            schema["properties"]["op"]["enum"].remove("verify_delivery")
        else:
            tool["description"] += (" After commit, call verify_delivery with the same operation_id "
                "to obtain the independent Blender reopen status. This does not write the delivery again.")
        if self.review_file is not None:
            allowed = _ARCHIVE_OPERATIONS
            schema["properties"]["op"]["enum"] = [name for name in schema["properties"]["op"]["enum"] if name in allowed]
            allowed_fields = {"op", "session_id"} | set().union(
                *(_FIELDS[op] | _OPTIONAL_FIELDS.get(op, set()) for op in schema["properties"]["op"]["enum"]))
            schema["properties"] = {key: value for key, value in schema["properties"].items() if key in allowed_fields}
            schema["properties"]["preview_ref"] = {"const": "current"}
            schema["properties"]["session_id"]["description"] = "Session for the saved draft under review."
            tool["description"] = (
                "View the configured saved draft against its original. Start with view_preview and preview_ref=current. "
                "Omit view_set for the initial comparison. Request portrait for the full face, detail for front and "
                "oblique local crops, or complete for both. Report what is visible and whether to keep the draft, "
                "try a weaker repair, or discard it. Follow the measure and impact requests returned by view_preview "
                "to measure the same draft or see the original crop where its geometry changed. Review checks the "
                "identity of the saved draft and takes preview_ref=current without a scope_ref. This is read-only."
            )
        tool["description"] += (" Measure without writing with a fresh observed region_ref, or a bound "
            "scope_ref and its current preview_ref. Returns target depth only when an authorized corresponding "
            "reference is available. Positive signed residual means a remaining dent, negative means overshoot.")
        if self.reopen is not None and self.review_file is None:
            tool["description"] += " Measure operation_id to independently read and re-measure the saved draft."
        return tool

    def image_content(self, value, args):
        if args["op"] != "view_preview":
            return value, []
        valid_status = "impact_view" if args.get("view_set") == "impact" else "preview_view"
        if value["status"] != valid_status:
            return value, []
        rows = value["images"]
        view_set = args.get("view_set")
        if view_set is None:
            view_set = self.visual.get("first_view_set", "detail") if value["initial_view"] is True else "detail"
        coalesced = ()
        if view_set == "visible_change":
            summary = value["visible_change"]
            views, coalesced = summary["view_order"], summary["coalesced_views"]
            orders = (["front", "target_angle"], ["impact", "front", "target_angle"],
                      ["portrait", "front", "target_angle"])
            expected = [view for view in views if view != "impact" and summary["equal_pixels_and_color"][view] is True]
            if views not in orders or coalesced != expected:
                raise ValueError("local_refine_visible_change_roles_unverified")
        else:
            views = _VIEW_SETS[view_set]
        roles = [(view, state) for view in views for state in ("before", "preview")]
        if view_set == "impact" and rows == []:
            roles = []
        if (value["preview_ref"] != args["preview_ref"] or value["view_set"] != view_set
                or type(rows) is not list or [(r["view"], r["state"]) for r in rows] != roles):
            raise ValueError("local_refine_current_preview_visual_roles_unverified")
        for before, preview in zip(rows[::2], rows[1::2], strict=True):
            if (before["camera"] != preview["camera"] or before["evaluated_geometry_sha256"] != value["base_geometry_sha256"]
                    or preview["evaluated_geometry_sha256"] != value["evaluated_geometry_sha256"]
                    or any(row["role"] != row["view"] + "_" + row["state"]
                           or row["preview_ref"] != args["preview_ref"] for row in (before, preview))):
                raise ValueError("local_refine_preview_comparison_binding_mismatch")
        hints = {"review": {"op": "review", "session_id": self.session_id, "preview_ref": value["preview_ref"]},
                 "measure": {"op": "measure", "session_id": self.session_id, "scope_ref": value["scope_ref"],
                             "preview_ref": value["preview_ref"]}}
        if view_set != "impact":
            hints["view_impact"] = {"op": "view_preview", "session_id": self.session_id,
                                    "preview_ref": value["preview_ref"], "view_set": "impact"}
        if view_set == "visible_change":
            for name in ("detail", "portrait", "complete"):
                hints["view_" + name] = {**hints["view_impact"], "view_set": name}
        if rows:
            root = self.visual_root.resolve(strict=True)
            if root != self.visual_root or not root.is_dir():
                raise ValueError("local_refine_visual_root_identity_changed")
        blocks, metadata = [], []
        total_bytes = omitted_bytes = 0
        for row in rows:
            source = _inside(row["path"], root)
            if not source.is_file() or source.suffix != ".png":
                raise ValueError("local_refine_visual_artifact_invalid")
            with source.open("rb") as stream:
                data = stream.read(_VIEW_LIMIT + 1)
            if (len(data) > _VIEW_LIMIT or row["bytes"] != len(data) or row["sha256"] != sha256(data).hexdigest()
                    or len(data) < 24 or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
                    or unpack(">II", data[16:24]) != (row["width"], row["height"])):
                raise ValueError("local_refine_visual_artifact_bytes_unverified")
            source_image = row["source_image"]
            public = {k: v for k, v in row.items() if k not in {"path", "source_image"}}
            public["native_full_render"] = {key: source_image[key] for key in ("sha256", "bytes", "width", "height")}
            shared = row["view"] in coalesced
            if shared:
                binding = {key: public[key] for key in ("sha256", "bytes", "evaluated_geometry_sha256", "native_full_render")}
                if row["state"] == "preview":
                    first = metadata[-1]
                    if (row["width"], row["height"]) != (first["width"], first["height"]):
                        raise ValueError("local_refine_visible_change_shared_dimensions_unverified")
                    first["state_bindings"]["preview"] = binding
                    omitted_bytes += len(data)
                    continue
                public.update(state="shared", role=row["view"] + "_shared", states=["before", "preview"],
                              state_bindings={"before": binding})
                del public["evaluated_geometry_sha256"]
            total_bytes += len(data)
            if total_bytes > _VIEW_TOTAL_LIMIT:
                raise ValueError("local_refine_visual_comparison_payload_too_large")
            metadata.append({**public, "content_index": len(blocks) + 1})
            blocks.append({"type":"image", "mimeType":"image/png", "data":b64encode(data).decode("ascii")})
        if view_set == "visible_change":
            value = {**value, "image_transmission": {
                "delivered_png_bytes": total_bytes, "omitted_duplicate_png_bytes": omitted_bytes,
                "delivered_blocks": len(blocks), "rendered_or_reused_view_roles": ["front", "target_angle", "portrait"],
            }}
        return {**value, "images": metadata, "next_requests": hints}, blocks

    def _request(self, args, default_session):
        if type(args) is not dict or type(args.get("op")) is not str or args["op"] not in _FIELDS:
            raise ValueError("local_refine_choose_an_operation_from_the_tool_schema")
        op = args["op"]
        if self.review_file is not None and op not in _ARCHIVE_OPERATIONS:
            raise ValueError("local_refine_saved_review_is_read_only")
        if self.review_file is not None and op in {"view_preview", "review"} and args.get("preview_ref") != "current":
            raise ValueError("local_refine_saved_review_use_preview_ref_current")
        if args.get("session_id", default_session) != self.session_id:
            raise ValueError("local_refine_session_is_not_editable")
        if op == "measure_sparse" and self.sparse_targets is None:
            raise ValueError("local_refine_sparse_targets_not_configured")
        fields = set(args) - {"op", "session_id"}
        required, optional = _FIELDS[op], _OPTIONAL_FIELDS.get(op, set())
        sparse_preview = (op == "preview" and args.get("edit") == "repair_sparse"
                          and self.sparse_targets is not None)
        if sparse_preview:
            optional = {"target_id", "preview_ref"}
        if not required <= fields or fields - required - optional:
            if op in {"preview", "view_preview"}:
                raise RefineArgumentsError(args, self.session_id, required, optional)
            raise ValueError("local_refine_operation_arguments_invalid")
        for key in fields - {"region_ref", "protect"}:
            val = args[key]
            if type(val) is not str or not val.strip() or len(val.encode("utf8")) > 256:
                raise ValueError("local_refine_" + key + "_invalid")
        intents = _EDIT_INTENTS + (("repair_sparse",) if self.sparse_targets is not None else ())
        if op == "bind":
            protect = args["protect"]
            if (args["layer"] != "shape_key" or args["goal"] not in intents
                    or type(protect) is not list or not protect
                    or any(type(name) is not str or len(name) > 80 for name in protect)
                    or len(set(protect)) != len(protect)):
                raise ValueError("local_refine_bind_requires_registered_shape_key_and_protections")
            region = args["region_ref"]
            if type(region) is not dict or args["evidence_ref"] != region.get("region_id"):
                raise ValueError("local_refine_evidence_must_match_current_source_region_id")
            if set(protect) != set(self.spec["registration"]["hard_regions"]):
                raise ValueError("local_refine_protection_names_must_match_registered_hard_features")
        elif op == "measure":
            selectors = fields - {"measurement_detail"}
            if (selectors not in ({"region_ref"}, {"scope_ref"}, {"scope_ref", "preview_ref"}, {"operation_id"})
                    or args.get("measurement_detail", "summary") not in {"summary", "points"}):
                raise ValueError("local_refine_measurement_choose_current_region_scope_or_saved_operation")
            if self.review_file is not None and selectors != {"region_ref"} and (
                    selectors != {"scope_ref", "preview_ref"} or args["preview_ref"] != "current"):
                raise ValueError("local_refine_saved_review_measure_with_scope_and_preview_from_view_preview")
            if "region_ref" in selectors and type(args["region_ref"]) is not dict:
                raise ValueError("local_refine_current_region_reference_required")
            if "operation_id" in selectors and (self.reopen is None or not TOKEN.fullmatch(args["operation_id"])
                                                 or args.get("measurement_detail") == "points"):
                raise ValueError("local_refine_measurement_saved_operation_summary_unavailable")
        elif op == "preview":
            direction = args.get("direction")
            if (args["edit"] not in intents or direction not in (None, "surface_outward")
                    or (args["edit"] == "lift_dent" and direction is None)
                    or args["strength"] not in ("subtle", "light", "moderate")):
                raise ValueError("local_refine_preview_intent_direction_or_strength_unsupported")
        elif op == "commit" and (not TOKEN.fullmatch(args["operation_id"])
                                 or args["delivery"] != "save_copy_and_reopen"):
            raise ValueError("local_refine_commit_requires_operation_identity_and_delivery")
        elif op == "view_preview" and (self.visual is None or args.get("view_set", "detail") not in _VIEW_SETS):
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
        measurement_reopen = spec["op"] == "measure" and "operation_id" in spec
        if spec["op"] == "verify_delivery" or measurement_reopen:
            from .local_refine_delivery import verify_delivery
            service._check_request_budget("before_local_refine_independent_reopen")
            spec["deadline_ns"] = self._deadline()
            delivery = verify_delivery(spec, self.reopen["blender_path"], self.reopen["blender_sha256"])
            if not measurement_reopen:
                return delivery
            measure = delivery.get("verification", {}).get("readback", {}).get("measurement")
            facts = {"operation_id": spec["operation_id"], "verification_status": delivery["status"],
                     "verified": delivery["verified"], "verification_cache_hit": delivery["verification_cache_hit"],
                     "elapsed_ns": delivery["elapsed_ns"], "writes": 0}
            if not delivery["verified"] or measure is None:
                return {**facts, "status": "target_depth_unknown", "reason": "saved_measurement_unverified",
                        "target_depth_mm": None}
            return {**measure, **facts, "preview_ref": delivery["save_receipt"]["preview_ref"],
                    "saved_sha256": delivery["save_receipt"]["saved_sha256"]}
        with service.host.transaction():
            service._check_request_budget("before_local_refine_read")
            if spec["op"] == "bind" or (spec["op"] == "measure" and "region_ref" in spec):
                capture = service.host.capture_scene()
                binding = source_binding(capture)
                validate_region_ref(capture, spec["region_ref"], service._check_request_budget, _binding=binding)
                if binding["capture_state"] is None:
                    raise ValueError("local_refine_current_capture_generation_required")
                spec["capture_revision"] = capture["revision"]
            service._check_request_budget("before_local_refine_native")
            spec["deadline_ns"] = self._deadline()
            return service.host.local_refine(spec)
