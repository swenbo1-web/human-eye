"""Opt-in local shape refinement bound to a trusted, editable Blender copy."""
from __future__ import annotations

from base64 import b64encode
from copy import deepcopy
from hashlib import file_digest, sha256
import json
from math import isfinite
from pathlib import Path
import re
from secrets import token_hex
from struct import unpack
import time

from .active_observation_host import source_binding
from .source_region import validate_region_ref

TOOL_NAME = "human_eye_local_refine"
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_STRENGTHS = ("subtle", "light", "moderate")
_LIFT_STRENGTH_NAMES = {"subtle": "轻微档", "light": "轻档"}
_LIFT_STRENGTH_ALIASES = {name: code for code, name in _LIFT_STRENGTH_NAMES.items()}

_FIELDS = {
    "bind": {"region_ref", "evidence_ref", "layer", "goal", "protect"},
    "preview": {"scope_ref", "edit", "strength"},
    "plan_visible_lift": {"scope_ref", "strength"},
    "assess_eye_damage": {"scope_ref", "strength"},
    "assess_eye_transition": {"scope_ref", "strength"},
    "review": {"preview_ref"},
    "revert": {"preview_ref"},
    "commit": {"preview_ref", "review_ref", "operation_id", "delivery"},
    "view_preview": {"preview_ref"},
    "verify_delivery": {"operation_id"},
    "measure": set(),
    "measure_sparse": {"scope_ref"},
    "measure_periphery": {"scope_ref", "preview_ref"},
    "preview_periphery": {"scope_ref", "preview_ref", "permission_id"},
    "measure_transition": {"scope_ref", "preview_ref"},
    "preview_transition": {"scope_ref", "preview_ref", "permission_id"},
}
_TRANSITION_OPS = ("measure_transition", "preview_transition")
_TRANSITION_COMPLETIONS = ("center_and_transition", "every_inner_half")
_OPTIONAL_FIELDS = {"view_preview": {"view_set"}, "preview": {"direction"},
                    "measure_sparse": {"target_id", "preview_ref", "strength", "measurement_detail"},
                    "measure_periphery": {"permission_id", "completion"},
                    "preview_periphery": {"completion"},
                    "measure_transition": {"completion", "target_fraction", "permission_id"},
                    "preview_transition": {"completion", "target_fraction"},
                    "measure": {"region_ref", "scope_ref", "preview_ref", "operation_id", "measurement_detail"}}
_EDIT_INTENTS = ("repair_dent", "lift_dent", "repair_measured")
_ORDINARY_INTENTS = ("repair_dent", "lift_dent")
_EYE_SURFACE_INTENT = "reconstruct_eye"
_VIEW_LIMIT = 3 * 1024 * 1024
_VIEW_TOTAL_LIMIT = 14 * 1024 * 1024
_VIEW_SETS = {"detail": ("front", "target_angle"), "portrait": ("portrait",),
              "complete": ("front", "target_angle", "portrait"), "impact": ("impact",),
              "closeup": ("closeup",)}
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


def _lift_strength(code):
    return {"code": code, "label_zh": _LIFT_STRENGTH_NAMES.get(code)}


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


class GuidedBindError(RefineArgumentsError):
    """Keep a rejected bind intact while exposing its operation-specific diagnostics."""

    def __init__(self, reason, fields):
        ValueError.__init__(self, reason)
        self.fields = fields


def _inside(path, root):
    resolved = Path(path).resolve(strict=True)
    if not resolved.is_relative_to(root) or resolved == root:
        raise ValueError("local_refine_path_outside_owned_workspace")
    return resolved


class LocalRefinement:
    def __init__(self, service, settings):
        expected = {"session_id", "workspace", "input_blend", "input_sha256", "output_root", "registration"}
        if (not service.production_mode or type(settings) is not dict
                or not expected <= settings.keys() or settings.keys() - expected - {"visual", "reopen", "review_file", "measurement", "trial_limits",
                                                                "sparse_targets", "guided_actions", "partial_light",
                                                                "regional_permission", "center_permission", "regional_visual",
                                                                "require_regional_visual_review", "historical_transition", "local_profile",
                                                                "transition_guide", "opposite_eye", "center_nose_balance",
                                                                "review_originals_root", "eye_surface", "eye_surface_visible_only",
                                                                "eye_damage_discrimination", "eye_transition_guide", "eye_shading", "coarse_eye", "expression_repair",
                                                                "surface_target", "same_side_review", "guided_reference",
                                                                "point_reinspection", "skin_appearance", "posed_garment_contact",
                                                                "current_reference"}):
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
        self.guided_reference_catalogue = None
        self.point_reinspection = None
        self._reference_continuations = False
        if "current_reference" in settings:
            from .local_refine_current_point import CurrentPoint

            if settings.keys() != expected | {"current_reference"} or registration:
                raise ValueError("current_point_requires_dedicated_read_only_session")
            self.current_point = CurrentPoint(settings["current_reference"], workspace, output)
            service.host.enable_local_refine(current_reference=True)
            return
        if "posed_garment_contact" in settings:
            from .posed_garment_contact_config import config

            if settings.keys() != expected | {"posed_garment_contact"} or registration:
                raise ValueError("posed_contact_requires_dedicated_read_only_session")
            self.spec["posed_garment_contact"] = config(settings["posed_garment_contact"], workspace, output)
            self.posed_garment_contact = True
            service.host.enable_local_refine(coarse_eye=True, posed_garment_contact=True,
                posed_garment_repair="repair" in self.spec["posed_garment_contact"])
            return
        if "skin_appearance" in settings:
            from .local_refine_appearance_config import SHA, configuration

            if settings.keys() != expected | {"skin_appearance", "visual", "reopen"} or registration:
                raise ValueError("local_refine_colour_requires_dedicated_owned_session")
            appearance = configuration(settings["skin_appearance"], workspace, output)
            self.visual = settings["visual"]
            self.visual_root = output / ".local_refine_views"
            self.reopen = settings["reopen"]
            if (type(self.visual) is not dict or not self.visual.get("coarse_current_scene")
                    or self.visual.get("neutral_studio") is True
                    or len(json.dumps(self.visual, allow_nan=False).encode("utf8")) > 16384
                    or type(self.reopen) is not dict or set(self.reopen) != {"blender_path", "blender_sha256"}
                    or type(self.reopen["blender_path"]) is not str or not Path(self.reopen["blender_path"]).is_absolute()
                    or type(self.reopen["blender_sha256"]) is not str or not SHA.fullmatch(self.reopen["blender_sha256"])):
                raise ValueError("local_refine_colour_registered_visuals_and_readback_required")
            self.spec.update(skin_appearance=appearance, visual=deepcopy(self.visual),
                             registration={key: appearance[key] for key in ("object_name", "frame", "units_m")})
            self.skin_appearance = True
            self._appearance_published = None
            service.host.enable_local_refine(coarse_eye=True, skin_appearance=True)
            return
        if "guided_reference" in settings:
            from .local_refine_guided_reference import configuration

            if ("expression_repair" in settings) == ("same_side_review" in settings):
                raise ValueError("guided_reference_requires_one_registered_refine_route")
            self.guided_reference_catalogue, self.spec["guided_reference"] = configuration(
                settings["guided_reference"],digest,workspace)
            self._reference_continuations = settings["guided_reference"].get("continuation_actions", False)
            self._reference_observations = {}
            self._reviewed_decisions = {}
            self._guidance_images_issued = set()
            self._selected_reference = None
            self._selected_reference_request = None
            self._located_reference = None
        if "point_reinspection" in settings:
            if self.guided_reference_catalogue is None or not self.spec["guided_reference"]["allow_selection"]:
                raise ValueError("point_reinspection_requires_registered_current_gallery")
            from .local_refine_point_reinspection import configuration as observer_configuration

            self.point_reinspection = observer_configuration(settings["point_reinspection"])
        if "same_side_review" in settings:
            from .local_refine_same_side_config import validate

            if settings.keys() - expected - {"same_side_review","guided_reference"} or registration:
                raise ValueError("same_side_review_requires_dedicated_read_only_session")
            self.spec["same_side_review"] = validate(settings["same_side_review"])
            self.same_side_review = True
            service.host.enable_local_refine(coarse_eye=True, same_side_review=True,
                                             guided_reference=self.guided_reference_catalogue is not None)
            return
        if "surface_target" in settings:
            from .local_refine_surface_target_config import validate

            if settings.keys() - expected - {"surface_target"} or registration:
                raise ValueError("surface_target_requires_dedicated_read_only_session")
            self.spec["surface_target"] = validate(settings["surface_target"])
            self.surface_target = True
            service.host.enable_local_refine(coarse_eye=True, surface_target=True)
            return
        if "coarse_eye" in settings:
            from .local_refine_coarse_eye_config import validate

            if settings.keys() - expected - {"coarse_eye"}:
                raise ValueError("coarse_eye_requires_dedicated_read_only_session")
            self.spec["coarse_eye"] = validate(settings["coarse_eye"])
            self.coarse_eye = True
            self.visible_seam = self.spec["coarse_eye"].get("visible_seam",False)
            service.host.enable_local_refine(coarse_eye=True,visible_seam=self.visible_seam)
            return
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
        self.regional_permission = settings.get("regional_permission")
        self.center_permission = settings.get("center_permission")
        historical = settings.get("historical_transition")
        if "historical_transition" in settings:
            if (type(historical) is not dict
                    or historical.keys() != {"selected_preview_ref", "preview_ref", "evaluated_geometry_sha256"}
                    or any(type(historical[k]) is not str or not historical[k].startswith("local-refine-preview:")
                           or len(historical[k]) > 256 for k in ("selected_preview_ref", "preview_ref"))
                    or historical["selected_preview_ref"] == historical["preview_ref"]
                    or type(historical["evaluated_geometry_sha256"]) is not str
                    or re.fullmatch(r"[0-9a-f]{64}", historical["evaluated_geometry_sha256"]) is None
                    or self.center_permission is None or "review_file" not in settings
                    or "reopen" in settings or "require_regional_visual_review" in settings):
                raise ValueError("local_refine_historical_transition_requires_read_only_bound_review")
            self.spec["historical_transition"] = deepcopy(historical)
        if {"regional_permission", "center_permission"} <= settings.keys():
            raise ValueError("local_refine_center_and_periphery_need_separate_permission")
        self.selected_permission = self.regional_permission or self.center_permission
        self.regional_visual = settings.get("regional_visual", self.visual)
        self._regional_viewed = None
        self._regional_delivery = None
        self.require_regional_visual_review = settings.get("require_regional_visual_review", False)
        if "regional_permission" in settings or "center_permission" in settings:
            key = "center_permission" if "center_permission" in settings else "regional_permission"
            permit = settings[key]
            digests = ("selected_geometry_sha256", "selected_shape_key_coordinate_sha256")
            vertex_fields = {"vertices", "inspection_vertices"} if key == "center_permission" else {"vertices"}
            if (type(permit) is not dict or set(permit) != {"permission_id", "extra_total_mm", *vertex_fields, *digests}
                    or type(permit["permission_id"]) is not str or not TOKEN.fullmatch(permit["permission_id"])
                    or any(type(permit[field]) is not list or not permit[field]
                           or any(type(index) is not int or index < 0 for index in permit[field])
                           or len(set(permit[field])) != len(permit[field]) for field in vertex_fields)
                    or type(permit["extra_total_mm"]) not in (int, float)
                    or not isfinite(permit["extra_total_mm"]) or permit["extra_total_mm"] < 0
                    or any(type(permit[name]) is not str or re.fullmatch(r"[0-9a-f]{64}", permit[name]) is None
                           for name in digests)
                    or ("review_file" in settings and historical is None)):
                raise ValueError("local_refine_" + key + "_invalid")
            if key == "center_permission" and (not set(permit["vertices"]) <= set(permit["inspection_vertices"])
                                               or self.visual is None):
                raise ValueError("local_refine_center_writes_require_registered_inspection")
            self.spec[key] = deepcopy(permit)
        if "regional_visual" in settings:
            if (self.selected_permission is None or self.visual is None or type(self.regional_visual) is not dict
                    or len(json.dumps(self.regional_visual, allow_nan=False, separators=(",", ":")).encode("utf8")) > 16384):
                raise ValueError("local_refine_regional_visual_registration_invalid")
            self.spec["regional_visual"] = deepcopy(self.regional_visual)
        self.sparse_targets = settings.get("sparse_targets")
        if "sparse_targets" in settings:
            from .local_refine_sparse import validate_sparse_targets
            if self.visual is None or "review_file" in settings or "measurement" in settings:
                raise ValueError("local_refine_sparse_requires_separate_registered_edit_scope")
            validate_sparse_targets(self.sparse_targets)
            self.spec["sparse_targets"] = deepcopy(self.sparse_targets)
        if "transition_guide" in settings:
            from .local_refine_transition_guide import validate_guide
            if self.sparse_targets is None or self.selected_permission is not None:
                raise ValueError("local_refine_transition_guide_requires_registered_sparse_scope")
            validate_guide(settings["transition_guide"])
            self.spec["transition_guide"] = deepcopy(settings["transition_guide"])
        self.guided_actions = settings.get("guided_actions", False)
        if type(self.guided_actions) is not bool or self.guided_actions and self.sparse_targets is None:
            raise ValueError("local_refine_guided_actions_requires_sparse_edit_session")
        if self.guided_actions:
            self.spec["guided_sparse_actions"] = True
            self._observed_bind_region = None
            self._guided_preview = None
        self.partial_light = settings.get("partial_light", False)
        if type(self.partial_light) is not bool or self.partial_light and not self.guided_actions:
            raise ValueError("local_refine_partial_light_requires_guided_sparse_session")
        if self.partial_light:
            self.spec["partial_light"] = True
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
        self.review_originals_root = None
        if "review_originals_root" in settings:
            directory = settings["review_originals_root"]
            if self.review_file is None or type(directory) is not str or not Path(directory).is_absolute():
                raise ValueError("local_refine_originals_require_owned_saved_review_directory")
            root = _inside(directory, workspace)
            if (not root.is_dir() or root.is_relative_to(self.visual_root)
                    or source.is_relative_to(root) or before.is_relative_to(root)):
                raise ValueError("local_refine_originals_require_separate_delivery_directory")
            self.review_originals_root = root
        self.opposite_eye_ref = None
        self.opposite_eye_live = False
        self.opposite_eye_change = False
        if "opposite_eye" in settings:
            from . import local_refine_opposite_eye_registration as eye_registration

            self.opposite_eye_live = self.review_file is None
            register = eye_registration.live_settings if self.opposite_eye_live else eye_registration.settings
            reference = register(
                settings["opposite_eye"], workspace, source, output, registration, digest)
            self.spec["opposite_eye"] = reference
            identity = [settings["opposite_eye"]["dossier_sha256"], self.session_id, str(source), digest]
            if reference["schema"] == eye_registration.PAIRED_SAVED_SCHEMA and "local_profile" in settings:
                before_pin = self.spec["review_file"]
                eye_registration.paired_stage(reference, before_pin["sha256"])
                identity += [before_pin["path"], before_pin["sha256"]]
                self.opposite_eye_change = True
            self.opposite_eye_ref = "opposite-eye:" + sha256(json.dumps(identity).encode("utf8")).hexdigest()
            self.spec["opposite_eye_ref"] = self.opposite_eye_ref
        self._ordinary_guidance = (self.review_file is None and self.sparse_targets is None
                                   and self.selected_permission is None and "eye_shading" not in settings)
        self.center_nose_balance = settings.get("center_nose_balance", False)
        if (type(self.center_nose_balance) is not bool or self.center_nose_balance
                and not (self._ordinary_guidance and self.opposite_eye_live and self.visual is not None)):
            raise ValueError("local_refine_center_nose_balance_requires_registered_live_lift")
        if self.center_nose_balance:
            self.spec["center_nose_balance"] = True
        self._ordinary_observation = None
        self._ordinary_scope = None
        self._ordinary_draft = None
        self.profile_enabled = "local_profile" in settings
        if self.profile_enabled:
            profile = settings["local_profile"]
            if (type(profile) is not dict or self.visual is None or
                    (set(profile) != {"before", "current"} if self.review_file is not None else bool(profile))):
                raise ValueError("local_refine_trusted_local_profile_context_required")
            pins = {}
            for name, row in profile.items():
                fields = {"receipt_path", "receipt_sha256", "array_path", "array_sha256"}
                if (type(row) is not dict or set(row) != fields
                        or any(type(value) is not str for value in row.values())
                        or any(re.fullmatch(r"[0-9a-f]{64}", row[field]) is None
                               for field in ("receipt_sha256", "array_sha256"))):
                    raise ValueError("local_refine_trusted_profile_endpoint_pins_required")
                pins[name] = dict(row)
                for role, extension in (("receipt", ".json"), ("array", ".npz")):
                    path = _inside(row[role + "_path"], workspace)
                    if path.suffix != extension or not path.is_file() or path.is_relative_to(output):
                        raise ValueError("local_refine_profile_endpoint_outside_input_scope")
                    pins[name][role + "_path"] = str(path)
            self.spec["local_profile"] = pins
        self.reopen = settings.get("reopen")
        if "reopen" in settings:
            if (type(self.reopen) is not dict or set(self.reopen) != {"blender_path", "blender_sha256"}
                    or type(self.reopen["blender_path"]) is not str or not Path(self.reopen["blender_path"]).is_absolute()
                    or type(self.reopen["blender_sha256"]) is not str
                    or re.fullmatch(r"[0-9a-f]{64}", self.reopen["blender_sha256"]) is None):
                raise ValueError("local_refine_trusted_independent_blender_required")
        if (type(self.require_regional_visual_review) is not bool or self.require_regional_visual_review
                and (self.selected_permission is None or self.regional_visual is None or self.reopen is None)):
            raise ValueError("local_refine_required_regional_visual_review_needs_owned_delivery")
        if self.require_regional_visual_review:
            self.spec["require_regional_visual_review"] = True
        self.expression_repair = "expression_repair" in settings
        self.continuous_surface = False
        self.eye_surface_enabled = "eye_surface" in settings or self.expression_repair
        self.eye_shading = "eye_shading" in settings
        if self.eye_shading:
            from .local_refine_shading_config import validate

            registered_shading = validate(settings["eye_shading"])
            automatic = "automatic" in registered_shading
            if (self.visual is None or (not automatic and "closeup" not in self.visual) or self.reopen is None
                    or self.review_file is not None or self.eye_surface_enabled
                    or self.regional_permission is not None or self.center_permission is not None
                    or self.guided_actions or self.opposite_eye_ref is not None):
                raise ValueError("local_refine_require_dedicated_owned_shading_session")
            self.spec["eye_shading"] = registered_shading
            self._shading_published = None
            service.host.enable_local_refine(eye_shading=True,coarse_eye=automatic,visible_seam=automatic,
                                             eye_corner_localize=automatic)
            return
        visible_only = settings.get("eye_surface_visible_only", False)
        if type(visible_only) is not bool or (visible_only and not self.eye_surface_enabled):
            raise ValueError("local_refine_eye_surface_visible_only_requires_owned_reconstruction")
        self.eye_damage_discrimination = settings.get("eye_damage_discrimination", self.expression_repair)
        if (type(self.eye_damage_discrimination) is not bool or
                self.eye_damage_discrimination and not self.eye_surface_enabled):
            raise ValueError("local_refine_eye_damage_requires_owned_reconstruction")
        self.eye_transition_enabled = "eye_transition_guide" in settings
        if self.eye_transition_enabled and (not self.eye_surface_enabled or self.eye_damage_discrimination):
            raise ValueError("local_refine_eye_transition_requires_separate_owned_reconstruction")
        if self.eye_surface_enabled:
            from .local_refine_eye_surface import validate_eye_surface

            if (not self.ordinary_guidance or self.visual is None or self.reopen is None
                    or self.opposite_eye_ref is not None or self.measurement is not None
                    or not {"portrait", "front", "target_angle"} <= self.visual.get("views", {}).keys()):
                raise ValueError("local_refine_eye_surface_requires_separate_editable_comparison")
            if self.expression_repair:
                from .local_refine_expression_config import validate as validate_expression

                if registration or "eye_surface" in settings or self.eye_transition_enabled:
                    raise ValueError("local_refine_expression_discovers_current_scope_from_coarse_observation")
                self.spec["expression_repair"] = validate_expression(settings["expression_repair"],workspace,output)
                self.continuous_surface = self.spec["expression_repair"]["method"] in (
                    "continuous_total", "continuous_peak", "same_side_continuous")
                self.spec["eye_surface"] = {}
            else:
                validate_eye_surface(settings["eye_surface"])
                self.spec["eye_surface"] = deepcopy(settings["eye_surface"])
            if self.eye_damage_discrimination:
                self.spec["eye_damage_discrimination"] = True
            if visible_only:
                self.spec["eye_surface_visible_only"] = True
            if self.eye_transition_enabled:
                from .local_refine_eye_guide import validate_eye_guide

                guide = settings["eye_transition_guide"]
                if len(json.dumps(guide, allow_nan=False, separators=(",", ":")).encode("utf8")) > 16384:
                    raise ValueError("local_refine_eye_transition_sparse_registration_limit")
                validate_eye_guide(guide)
                self.spec["eye_transition_guide"] = deepcopy(guide)
                service.host.enable_local_refine(eye_surface=True, eye_transition=True)
            elif self.expression_repair:
                service.host.enable_local_refine(eye_surface=True,coarse_eye=True,visible_seam=True,expression_repair=True,
                    same_side="same_side_history" in self.spec["expression_repair"],
                    guided_reference=self.guided_reference_catalogue is not None)
            else:
                service.host.enable_local_refine(eye_surface=True)
        elif self.center_nose_balance:
            service.host.enable_local_refine(opposite_eye=True, live_opposite_eye=True, center_nose_balance=True)
        elif self.opposite_eye_change:
            service.host.enable_local_refine(opposite_eye=True, bilateral_change=True)
        elif self.opposite_eye_ref:
            service.host.enable_local_refine(opposite_eye=True, live_opposite_eye=self.opposite_eye_live)
        else:
            service.host.enable_local_refine()

    def _ordinary_intents(self):
        return (_EYE_SURFACE_INTENT,) if getattr(self, "eye_surface_enabled", False) else _ORDINARY_INTENTS

    def _selection_picture_roles(self):
        views = ["target_angle", "portrait"]
        if getattr(self, "eye_surface_enabled", False):
            views.append("front")
            if self.visual.get("closeup") is not None:
                views.append("closeup")
        return {f"{view}_{state}" for view in views for state in ("before", "preview")}

    @property
    def ordinary_guidance(self):
        return getattr(self, "_ordinary_guidance", False)

    def tool_schema(self):
        tool = self._tool_schema()
        if self.guided_reference_catalogue is not None:
            from .local_refine_guided_reference import describe

            observe_to_trial = self.spec["guided_reference"].get("observation_to_trial", False)
            tool = describe(tool, self.spec["guided_reference"]["allow_selection"], self._reference_trial_strengths(),
                            observation_to_trial=observe_to_trial)
            if getattr(self, "point_reinspection", None) is not None:
                from .local_refine_point_reinspection import describe as describe_reinspection

                tool = describe_reinspection(tool)
            if getattr(self, "_reference_continuations", False) and not observe_to_trial:
                tool["description"] = (
                    "Use compare_reference for an exact current and reference location you have chosen. "
                    "If its original images are missing, follow the returned read_missing_originals request. "
                    "For a supported point pair, choose an allowed strength only in the user's edit phase, "
                    "then use the matching prepare_with_confirmed_strength request. "
                    "Coarse-eye and seam observations select their own regions and do not accept a target. "
                ) + tool["description"]
            if observe_to_trial:
                if self._reference_trial_strengths():
                    tool["inputSchema"]["properties"]["observation_ref"] = {
                        "type": "string", "description": "On prepare_reference_trial only, select one observation "
                        "you received, with an explicit strength. Use this instead of repeating the point pair."}
                tool["description"] = (
                    "A comparison begins with observation_to_trial. For a read-only question, report the measured "
                    "evidence and what remains unknown. If the user later asks you to try a repair, explicitly "
                    "choose a verified candidate and strength and send its next_request before opening a separate "
                    "preview. You can choose a different point or stop. Coarse-eye and seam observations select "
                    "their own regions and do not accept a target. "
                ) + tool["description"]
            if self._reviewed_decision_enabled():
                op = tool["inputSchema"]["properties"]
                op["op"]["enum"].append("decide_preview")
                op["decision"] = {"enum": ["retain", "revert"], "description": "For decide_preview, your explicit choice."}
                op["decision_ref"] = {"type": "string", "description": "For decide_preview, the exact current preview receipt."}
                op["delivery"]["description"] = "For commit only. Omit delivery from decide_preview, including when retaining."
                tool["description"] = (
                    "Use view_preview with view_set=decision to look at the four original before and current images. "
                    "Display the image blocks and retain their four exact Markdown links for the user. When asked to decide, "
                    "send the returned decide_preview arguments exactly: op, session_id, preview_ref, decision_ref and decision. "
                    "The legacy delivery field is only for commit. Retain runs protection review, save and "
                    "independent Blender verification. Revert checks exact restoration. Report the actual outcome and, "
                    "if verified, include the returned editable file link. "
                ) + tool["description"]
            elif self.spec["guided_reference"].get("reviewed_draft_decision"):
                tool["description"] = (
                    "Report each measured skin curve with its own source. When cross-draft material correspondence is "
                    "unknown, report the two curves and the missing matching reference. Leave the reshaping direction unknown. "
                ) + tool["description"]
        return tool

    def _reviewed_decision_enabled(self):
        return (self.spec.get("guided_reference", {}).get("reviewed_draft_decision") is True
                and self.ordinary_guidance and getattr(self, "continuous_surface", False) and self.reopen is not None)

    def _tool_schema(self):
        tool = deepcopy(TOOL_SCHEMA)
        if hasattr(self, "current_point"):
            return self.current_point.schema(tool["name"], self.session_id)
        if getattr(self, "same_side_review", False):
            from .local_refine_same_side_config import tool_schema

            return tool_schema(tool, self.session_id)
        if getattr(self, "surface_target", False):
            from .local_refine_surface_target_config import tool_schema

            return tool_schema(tool, self.session_id)
        if getattr(self, "coarse_eye", False):
            from .local_refine_coarse_eye_config import schema

            return schema(tool, self.session_id,visible_seam=self.visible_seam)
        schema = tool["inputSchema"]
        schema["required"].append("session_id")
        schema["properties"]["session_id"]["const"] = self.session_id
        if getattr(self, "posed_garment_contact", False):
            from .posed_garment_contact_config import tool_schema

            return tool_schema(tool, repair="repair" in self.spec["posed_garment_contact"])
        if getattr(self, "skin_appearance", False):
            from .local_refine_appearance_config import tool_schema

            return tool_schema(tool)
        if getattr(self, "eye_shading", False):
            from .local_refine_shading_config import tool_schema

            return tool_schema(tool,automatic="automatic" in self.spec["eye_shading"])
        if not getattr(self, "eye_damage_discrimination", False):
            schema["properties"]["op"]["enum"].remove("assess_eye_damage")
        if not getattr(self, "eye_transition_enabled", False):
            schema["properties"]["op"]["enum"].remove("assess_eye_transition")
        if not self.ordinary_guidance:
            schema["properties"]["op"]["enum"].remove("plan_visible_lift")
        else:
            schema["properties"]["visible_lift_plan_ref"] = {"type":"string", "description":(
                "On preview only, explicitly choose the exact current visible-only lift plan and keep all listed "
                "frozen vertices. Omit for a strict whole lift. Never use this choice for a request requiring the whole lift.")}
            schema["properties"]["support_detail"] = {"const":"faces", "description":(
                "On plan_visible_lift or review, return the source faces and fixed native vertices. Read-only.")}
            tool["description"] += (" plan_visible_lift is a read-only optional assessment for a bound fixed lift. "
                                    "Use its explicit plan reference on preview only if the user permits leaving "
                                    "the listed obscured boundary fixed. Otherwise ordinary preview remains strict.")
            if self.center_nose_balance:
                schema["properties"]["center_preview_ref"] = {"type": "string", "description": (
                    "On a light plan only, use the light preview you just reverted as the center and endpoint target.")}
                schema["properties"]["nose_preview_ref"] = {"type": "string", "description": (
                    "Supply with center_preview_ref. Use the currently restored subtle preview as the nasal target. "
                    "Both references must belong to this edit scope.")}
        if self.center_permission is None:
            for op in _TRANSITION_OPS:
                schema["properties"]["op"]["enum"].remove(op)
        else:
            schema["properties"].update(
                permission_id={"const": self.center_permission["permission_id"]},
                completion={"enum": list(_TRANSITION_COMPLETIONS), "default": "center_and_transition"},
                target_fraction={"const": .5, "description": "Half the remaining depth of the selected draft."},
                detection_detail={"enum": ["summary", "points"], "default": "summary"})
            tool["description"] += (
                " With separate written permission for the center, call measure_transition with the selected "
                "moderate scope_ref and exact preview_ref. Use completion=center_and_transition when the center "
                "must reach half and the surrounding transition may improve as constraints allow. Use "
                "completion=every_inner_half when the user requires every inner site to reach half or keep the "
                "draft unchanged. Only send an offered next_actions.preview_transition if that matches the user. "
                "Every actual preview returns read-only transition_detection from its native coordinates before "
                "any photo or decision. Use review with detection_detail=points to read its native point witnesses. Review "
                "keeps the authorized area and geometry fixed. Revert restores the exact accepted medium. "
                "The user chooses whether to save. Use the offered matching views before that decision.")
        if self.regional_permission is None:
            for op in ("measure_periphery", "preview_periphery"):
                schema["properties"]["op"]["enum"].remove(op)
        else:
            schema["properties"]["permission_id"] = {
                "const": self.regional_permission["permission_id"],
                "description": "Use only when the user permits this additional regional stroke."}
            schema["properties"]["completion"] = {
                "enum": ["supported_only", "full_only"], "default": "supported_only",
                "description": "Choose full_only if the user requires the whole region to reach the reference."}
            tool["description"] += (
                " To keep the selected measured moderate draft and assess its nearby skin, call measure_periphery "
                "with its scope_ref and exact preview_ref. An approved matching reference and separate regional "
                "permission are required for an extra preview. When the user allows supported partial correction, "
                "explicitly send next_actions.preview_periphery. Compare the selected draft with the new trial using "
                "next_actions.view_complete, then review and keep or revert the new trial. Reverting the regional "
                "trial restores the selected draft. Unmeasured or protected skin stays fixed.")
            if self.require_regional_visual_review:
                tool["description"] += (
                    " Saving a regional trial requires the same-draft complete comparison and the registered "
                    "close-up when available. If commit returns awaiting_visual_review, no file was saved. "
                    "Use the offered missing views, then explicitly decide whether to commit or revert. "
                    "The editable copy records the selected draft and the optional last stroke as separate layers.")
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
            tool["description"] += (
                " To check which registered marks are visible and what one full authorized stroke can do "
                "without editing, include that strength on measure_sparse, even when the original brush "
                "cannot move every corner of a marked face.")
            schema["properties"]["strength"]["description"] = (
                "Preview strength, or the one authorized full stroke to check on measure_sparse.")
            schema["properties"]["measurement_detail"]["description"] = (
                "On measure_sparse, points reads each visible registered mark on the current evaluated shape "
                "against the original bound shape. Use its exact preview_ref for an active draft.")
            tool["description"] += (
                " To read what an existing sparse draft actually moved and what remains at each mark, send "
                "measure_sparse with measurement_detail=points and the same scope_ref, target_id and active "
                "preview_ref. Use current_mark_readback for measured displacement. Only an explicit strength "
                "on this read asks for a separate full-stroke forecast from the original bound shape.")
            tool["description"] = (
                "To check whether this session has a current sparse draft and read the actual marked changes, "
                "use op=measure_sparse, preview_ref=current, measurement_detail=points with the configured "
                "session_id. Send only those fields for this read-only check. It reports no_active_draft if the "
                "bound original is current. " + tool["description"])
        if self.guided_actions:
            schema["properties"]["allowed_strengths"] = {
                "type": "array", "minItems": 1, "uniqueItems": True, "items": {"enum": list(_STRENGTHS)},
                "description": ("Optional restriction from the caller on measure_sparse or repair_sparse preview. "
                                "For a user-authorized light-only trial, send [light] on both calls."),
            }
            schema["properties"]["target_completion"] = {
                "enum": ["full_only", "allow_half"] if self.partial_light else ["full_only"],
                "default": "full_only",
                "description": ("For sparse measurement or preview. Use full_only if the original target must be "
                                "reached in one stroke. Use allow_half only when the user's request allows partial "
                                "progress and the session offers it."),
            }
            if self.partial_light:
                schema["properties"]["stroke_mode"] = {
                    "enum": ["full", "half"], "default": "full",
                    "description": ("Sparse preview only. Half requires target_completion=allow_half and "
                                    "strength=light. It advances half of the original conservative lift at each "
                                    "mark. It does not change the registered target or complete it."),
                }
            tool["description"] += (
                " For guided repair, use human_eye_scene_observe with query mode=source_region, the exact "
                "registered triangle on the editing object, that same object as reference, and "
                "requested_facts=[surface_proximity]. On the verified region, send next_actions.bind "
                "from the reply. Use target_id on measure_sparse or preview only. The measurement lists "
                "calculable strengths and sendable preview alternatives. Choose one explicitly within the "
                "user's intent. After preview, use next_actions.view_complete for same-draft oblique, front "
                "and full-face images before deciding to keep or revert. No suggested action runs by itself.")
            if self.partial_light:
                tool["description"] += (
                    " If the user allows a light step toward the goal, request an explicit read-only half-step "
                    "assessment using target_completion=allow_half. If the full light stroke is not calculable, "
                    "that read may offer next_actions.preview_light_half. Follow it only with the user's "
                    "permission. If the user asks to reach the original target in one stroke, use full_only.")
        if self.visual is None:
            schema["properties"]["op"]["enum"].remove("view_preview")
            del schema["properties"]["view_set"]
        else:
            tool["description"] += (" View the current preview_ref with view_preview before saving. "
                "It returns fixed-camera before/current images. Select portrait for the full face "
                "or complete for the full face and both local crops. After a change of draft, use the latest preview_ref.")
            if (self.visual.get("closeup") is not None or self.regional_visual.get("closeup") is not None
                    ) and self.review_file is None:
                tool["description"] += (" An active draft can also return a freshly rendered closeup of the "
                                        "registered oblique detail. Use the original full-face view for context.")
            else:
                schema["properties"]["view_set"]["enum"].remove("closeup")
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
            if self.center_permission is not None:
                allowed_fields.add("detection_detail")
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
            if self.center_permission is not None:
                tool["description"] += (
                    " This is a historical comparison, separate from the editor's current scene. "
                    "View the complete same-pose pair first. Review then gives a read-only transition_detection "
                    "from the archived draft and approved reference, with no write or edit operations available.")
        tool["description"] += (" Measure without writing with a fresh observed region_ref, or a bound "
            "scope_ref and its current preview_ref. Returns target depth only when an authorized corresponding "
            "reference is available. Positive signed residual means a remaining dent, negative means overshoot.")
        if self.reopen is not None and self.review_file is None:
            tool["description"] += " Measure operation_id to independently read and re-measure the saved draft."
        if self.ordinary_guidance:
            strength = schema["properties"]["strength"]
            strength["enum"].extend(_LIFT_STRENGTH_ALIASES)
            strength["description"] = (
                "For a bound fixed lift, 轻微档 = subtle and 轻档 = light. "
                "Chinese names apply only to plan_visible_lift or preview with edit=lift_dent. "
                "A strength name specifies neither intent nor direction."
            )
            tool["description"] = (
                "For an explicitly authorized fixed lift, 轻微档 = subtle and 轻档 = light. "
                "Use active_lift_draft to identify the current draft. "
                "Refine only the registered skin in the configured editable Blender copy. After "
                "human_eye_scene_observe confirms the current source face, use its next_actions to send "
                "a complete non-editing binding with the exact source evidence, reversible shape_key layer "
                "and registered protections. Choose bind_repair_dent to estimate the surface from reliable "
                "surrounding skin, which can return no_repair; choose bind_lift_dent only when the user "
                "explicitly asks for an outward shaping trial. A fresh binding is required to change intent. "
                "For a diagnosis-only request, use read-only measure and do not preview or save. For an "
                "authorized trial, send the chosen preview, get its complete local and whole-face views, "
                "review its exact measurements and protection checks, then explicitly choose to revert "
                "or save the editable draft. No healthy target is inferred from pictures. With an "
                "authorized matching reference, repair_measured remains available.")
        if self.profile_enabled:
            schema["properties"]["profile_detail"] = {"const": "summary", "description": (
                "Optional on review. Compare the registered local shape against its own endpoint chord. "
                "This read does not need images or a healthy reference and never authorizes another edit.")}
            tool["description"] += " Optionally use review with profile_detail=summary for a bound local shape comparison."
        if self.opposite_eye_ref:
            details = ["summary", "opposite_eye"] if self.profile_enabled else ["opposite_eye"]
            if self.opposite_eye_change:
                details.append("opposite_eye_change")
            schema["properties"]["profile_detail"] = {
                "enum": details,
                "description": (
                    "On review, opposite_eye measures the registered bilateral section and coverage. "
                    "Each nasal_half_maximum includes the nasal endpoint and center. "
                    "A measured nasal_crest verifies an interior maximum with a drop on each side."),
            }
            schema["properties"]["reference_ref"] = {
                "const": self.opposite_eye_ref,
                "description": "Use this registered reference only with review and profile_detail=opposite_eye.",
            }
            if self.opposite_eye_live:
                tool["description"] += (
                    " For a read-only opposite-eye comparison, send review with profile_detail=opposite_eye, this "
                    "reference_ref and the scope_ref returned by bind. Use preview_ref=base only before any active "
                    "draft. Otherwise use the exact current preview_ref from preview or restored_selected_preview_ref "
                    "from revert. This reports numerical evidence without approval to edit or save."
                )
            else:
                tool["description"] += (
                    " To measure the two registered eye areas on this saved scene, use review with preview_ref=current, "
                    "profile_detail=opposite_eye and the current reference_ref from this schema. Returns the measured "
                    "line, nasal-half maxima, confirmed interior peaks, area coverage and unknowns. "
                    "The opposite eye is a read-only reference and is never editable."
                )
                if self.opposite_eye_change:
                    schema["properties"]["reference_ref"]["description"] += (
                        " Use the same registered reference with profile_detail=opposite_eye_change.")
                    schema["properties"]["measurement_detail"]["enum"].append("sections")
                    schema["properties"]["measurement_detail"]["description"] = (
                        "On measure, summarize or return points for the registered target depth. On review with "
                        "profile_detail=opposite_eye_change and the registered saved pair, send points for signed "
                        "change by position or sections for both drafts' center and nasal-half maxima. Omit this "
                        "field for the paired summary and other review operations.")
                    tool["description"] += (
                        " Optionally use review with profile_detail=opposite_eye_change to compare the two configured saved "
                        "drafts and identify where nearer-to-reference readings are stable or depend on alignment. "
                        "For a specified position, send measurement_detail=points on that review and look up the "
                        "cell by the indicated millimeter axes. For both drafts' center and nasal-half maxima, send "
                        "measurement_detail=sections on that review. Read only.")
        if self.review_originals_root is not None:
            schema["properties"]["deliver_originals"] = {"const": "current", "description": (
                "Only on view_preview for a request to give the user the current saved draft's original images. "
                "Use view_set=complete for the oblique detail and full-face originals. Use the returned Markdown links.")}
            tool["description"] = (
                "To give the user openable originals of the current saved draft, use op=view_preview, "
                "preview_ref=current, view_set=complete, deliver_originals=current and this session_id. "
                "Include the markdown_link values in originals_delivery.files in the final reply. Report any missing "
                "views. The original-image files come from the current draft. The comparison images in the normal "
                "image blocks include both the before and current drafts. " + tool["description"])
        if getattr(self, "eye_surface_enabled", False):
            schema["properties"]["goal"]["enum"] = schema["properties"]["edit"]["enum"] = [_EYE_SURFACE_INTENT]
            schema["properties"]["op"]["enum"].remove("plan_visible_lift")
            schema["properties"].pop("visible_lift_plan_ref", None)
            schema["properties"].pop("support_detail", None)
            schema["properties"]["strength"] = {"enum": list(self.spec.get("trial_limits", {}).get("strengths", _STRENGTHS))}
            tool["description"] = (
                "In this owned study copy, bind reconstruct_eye only after observing the registered under-eye skin. "
                "Binding does not edit. An authorized preview estimates a continuous surface using visible skin "
                "around the patch and the registered opposite eye. Unknown, protected and outside areas stay fixed. "
                "Compare complete matched views and read the native protection checks before selecting or reverting. "
                "Only an explicitly selected, reviewed draft can be saved and verified by independent reopening.")
            if getattr(self, "eye_damage_discrimination", False):
                tool["description"] += (" Run assess_eye_damage first with the current scope_ref and authorized strength. "
                    "It is read-only and reports continuous support, known and unknown positions and estimated error.")
            if getattr(self, "eye_transition_enabled", False):
                tool["description"] = (
                    "Inspect the registered sparse shape reference on the current skin. Bind reconstruct_eye from "
                    "the current source region, then run assess_eye_transition with its scope_ref and authorized strength. "
                    "This only measures. Explicitly preview on the reversible shape-key layer to try a continuous "
                    "transition within the registered protection. Review the exact draft and its matched images before "
                    "selecting, saving or reverting. Verify any saved copy by independently reopening it.")
            if getattr(self,"expression_repair",False):
                schema["properties"]["op"]["enum"] += ["diagnose_coarse_eye","diagnose_visible_seam"]
                schema["properties"]["pictures"] = {"enum":["none","overview"],"description":"Optional real current images on a diagnosis."}
                tool["description"] = (
                    "For an under-eye dent start with diagnose_coarse_eye using the licensed rough area. "
                    "Use its next_read to get the exact current region. Then bind reconstruct_eye and use the "
                    "read-only assess_eye_damage action. Only an eligible outcome and the user's explicit "
                    "permission allow one reversible preview. Check matched graphics and the exact review "
                    "before keeping, reverting or saving. Any unsupported area stays fixed. The optional "
                    "diagnose_visible_seam checks appearance, and does not replace geometric evidence.")
                if "same_side_history" in self.spec["expression_repair"]:
                    tool["description"] += (
                        " The registered historical surface is from the same side. Read its source and the fit "
                        "on independent current boundary points in surface_estimate.same_side_history before "
                        "trying a supported edit. If its current-pose support is unknown, keep the current shape.")
                if self.continuous_surface:
                    schema["properties"]["view_set"]["enum"].append("decision")
                    tool["description"] += (
                        " Use the current preview's next_actions.view_decision for one exact-draft review bundle. "
                        "Show the real PNG blocks for closeup_before, closeup_preview, target_angle_preview and "
                        "portrait_preview alongside its decision_evidence and original links. In Code Mode call "
                        "image on the corresponding blocks from result.content via their content_index. Text or "
                        "printed base64 does not display the picture. "
                        + ("Use portrait_before as the fourth before/current original and keep the oblique view available. "
                           if self._reviewed_decision_enabled() else
                           "Then send the returned review action and explicitly choose to retain or revert. ")
                        + "Use the current original links only for that draft.")
        return tool

    def _action(self, op, **args):
        return {"tool": TOOL_NAME, "arguments": {"op": op, "session_id": self.session_id, **args}}

    def observation_guidance(self, value, session_id):
        """Use the ordinary source-region reply to recognize the registered edit scope."""
        if ((not self.guided_actions and not self.ordinary_guidance)
                or self.guided_actions and self._guided_preview is not None
                or self.ordinary_guidance and self._ordinary_draft is not None
                or session_id != self.session_id or value.get("session_id") != session_id
                or value.get("result_kind") != "source_region" or value.get("status") not in {"complete", "partial"}):
            return None
        registration = self.spec["registration"]
        if not registration:
            return None
        binding = value["binding"]
        facts = value["facts"]["region"]
        region = value["region_ref"]
        capture = binding.get("capture_state")
        if (not isinstance(capture, dict) or region.get("capture_generation") != {
                k: capture.get(k) for k in ("instance_id", "epoch", "revision")}
                or region.get("document_epoch") != binding.get("document_epoch")
                or region.get("ordered_geometry_sha256") != binding.get("ordered_geometry_sha256")
                or facts.get("object_name") != registration["object_name"]
                or region.get("source_triangle_indices") != [registration["source_triangle"]]
                or facts.get("triangles_source_vertices") != [registration["source_vertices"]]):
            return None
        display = binding.get("image_scope", {}).get("objects", [])
        if not any(row["host_id"] == region["host_id"] and row["instance_id"] == region["instance_id"]
                   and row.get("participates") is True for row in display):
            return None
        if self.ordinary_guidance:
            if not self._ordinary_registration_matches(value):
                return None
            return {"guided_refine": {
                        "confirmed": "registered_current_source_face", "writes": 0,
                        "scope": "This binding does not edit. Blender rechecks the exact current skin and protection.",
                        "repair_dent": "Use only to test a surface estimate from reliable neighboring skin.",
                        "lift_dent": "Use only for an explicitly requested outward shaping trial.",
                        "diagnosis": "Read or report uncertainty. Do not preview or save."},
                    "next_actions": {f"bind_{intent}": self._ordinary_bind(region, intent)
                                     for intent in self._ordinary_intents()}}
        return {
            "guided_refine": {"confirmed": "registered_current_source_face",
                              "decision": "Bind this observed face if it is the requested skin. "
                                          "The bind still checks current geometry and permission."},
            "next_actions": {"bind": self._action("bind", region_ref=region, evidence_ref=region["region_id"],
                layer="shape_key", goal="repair_sparse", protect=sorted(registration["hard_regions"]))},
        }

    def ordinary_observation_source(self, session_id):
        if not self.ordinary_guidance or session_id != self.session_id:
            return None
        registration = self.spec["registration"]
        keys = ("object_name", "source_polygon", "frame", "units_m", "point_world",
                "view_direction_outward", "visibility_ray")
        if not registration.keys() >= set(keys):
            return None
        return {"armed_input": self.spec["armed_input"], "registration": {key: registration[key] for key in keys}}

    def _ordinary_registration_matches(self, value):
        if value.get("_local_refine_source_confirmed") is not True:
            return False
        registration = self.spec["registration"]
        hard = registration["hard_regions"]
        if set(hard) != {"lower_lid", "contralateral_eye"} or any(not ids for ids in hard.values()):
            return False
        if value.get("observation_status") == "evidence_insufficient":
            return False
        facts = value["facts"]["region"]
        vertices = dict(zip(facts["source_vertex_indices"], facts["vertices_world_m"], strict=True))
        # Reuse the three captured world-space vertices. This checks the existing
        # registration's anchor without another capture, evaluation or solve.
        source = registration["source_vertices"]
        weights = registration["barycentric"]
        scale = registration["units_m"]
        anchor = registration["point_world"]
        anchor_error_sq = sum((sum(weight * vertices[index][axis]
                                   for weight, index in zip(weights, source, strict=True))
                               - anchor[axis] * scale) ** 2 for axis in range(3))
        return anchor_error_sq <= (0.000002 ** 2)

    def _ordinary_bind(self, region, intent):
        return self._action("bind", region_ref=deepcopy(region), evidence_ref=region["region_id"],
                            layer="shape_key", goal=intent, protect=sorted(self.spec["registration"]["hard_regions"]))

    def remember_observation(self, guidance, value=None):
        if self.guided_actions:
            self._observed_bind_region = (deepcopy(guidance["next_actions"]["bind"]["arguments"]["region_ref"])
                                          if guidance is not None else None)
        if self.ordinary_guidance:
            self._ordinary_observation = None if guidance is None else {
                "region": deepcopy(value["region_ref"]),
                "image_refs": {frame["image_ref"] for frame in value["frames"] if "image_ref" in frame},
            }

    def _bind_error(self, args, reason, *, conflicting=()):
        required = _FIELDS["bind"]
        fields = set(args) - {"op", "session_id"}
        extras = fields - required
        registration = self.spec["registration"]
        selected = args.get("region_ref")
        conflicts = set(conflicting)
        if "region_ref" in args and (type(selected) is not dict
                or selected.get("schema") != "human-eye-source-region-ref-v1"
                or selected.get("source_triangle_indices") != [registration["source_triangle"]]):
            conflicts.add("region_ref")
        if type(selected) is dict and "evidence_ref" in args and args["evidence_ref"] != selected.get("region_id"):
            conflicts.add("evidence_ref")
        if "layer" in args and args["layer"] != "shape_key":
            conflicts.add("layer")
        intents = (self._ordinary_intents() if getattr(self, "eye_surface_enabled", False)
                   else (*_EDIT_INTENTS, "repair_sparse"))
        if "goal" in args and args["goal"] not in intents:
            conflicts.add("goal")
        protection = args.get("protect")
        expected_protection = sorted(registration["hard_regions"])
        if "protect" in args and (type(protection) is not list or sorted(protection, key=str) != expected_protection):
            conflicts.add("protect")
        details = {"operation": "bind", "required_arguments": sorted(required),
                   "missing_fields": sorted(required - fields), "unexpected_fields": sorted(extras),
                   "conflicting_fields": sorted(conflicts), "writes": 0,
                   "guidance": "Bind uses the exact current region, its evidence ID, layer, goal and "
                               "protection names. Use target_id later on measure_sparse or preview."}
        if self.ordinary_guidance:
            details["guidance"] = ("Bind needs the current skin's region_id as evidence_ref, not an image_ref. "
                                   "Select the intent explicitly and use the registered reversible shape_key layer.")
            observed = self._ordinary_observation
            if observed is not None and selected == observed["region"]:
                image_ref = args.get("evidence_ref")
                replace_image = type(image_ref) is str and image_ref in observed["image_refs"]
                recoverable = conflicts <= ({"evidence_ref"} if replace_image else set())
                if (recoverable and not extras and self._ordinary_draft is None
                        and args.get("goal") in self._ordinary_intents()):
                    details["next_actions"] = {
                        f"bind_{args['goal']}": self._ordinary_bind(observed["region"], args["goal"])}
            return GuidedBindError(reason, details)
        region = self._observed_bind_region
        if (not conflicts and region is not None and selected == region and args.get("goal") == "repair_sparse"
                and protection is not None and extras <= {"target_id"}
                and ("target_id" not in extras or any(args["target_id"] == guide["target_id"]
                                                    for guide in self.sparse_targets["guides"]))):
            details["next_actions"] = {"bind": self._action("bind", region_ref=deepcopy(region),
                evidence_ref=region["region_id"], layer="shape_key", goal=args["goal"], protect=list(protection))}
        return GuidedBindError(reason, details)

    def _required_regional_views(self):
        return ("complete", "closeup") if self.regional_visual.get("closeup") is not None else ("complete",)

    def _matching_regional_delivery(self, **identity):
        evidence = self._regional_delivery
        return (evidence if evidence is not None
                and all(evidence["identity"][key] == value for key, value in identity.items()) else None)

    def _missing_regional_views(self, **identity):
        evidence = self._matching_regional_delivery(**identity)
        return [view for view in self._required_regional_views()
                if evidence is None or view not in evidence["png_refs"]]

    def record_regional_publication(self, args, default_session, result):
        """Record one actual stdio publication after the content and wire checks pass."""
        session = args.get("session_id", default_session)
        if (args.get("op") != "view_preview" or session != self.session_id
                or result.get("isError") is not False):
            return
        content = result["content"]
        value = json.loads(content[0]["text"])
        view = value.get("view_set")
        required = self._required_regional_views()
        if (value.get("status") != "preview_view" or value.get("regional_draft") is not True
                or view not in required or value.get("preview_ref") != args["preview_ref"]
                or value.get("base_geometry_sha256") != self.selected_permission["selected_geometry_sha256"]
                or value.get("evaluated_geometry_sha256") == value["base_geometry_sha256"]):
            return
        roles = [name + "_" + state for name in _VIEW_SETS[view] for state in ("before", "preview")]
        photos = value["images"]
        if (len(content) != len(roles) + 1 or [row["role"] for row in photos] != roles
                or any(row["content_index"] != i or content[i].get("type") != "image"
                       or content[i].get("mimeType") != "image/png" or not content[i].get("data")
                       for i, row in enumerate(photos, 1))):
            return
        if view == required[-1]:
            sampling = value.get("closeup_sampling" if view == "closeup" else "regional_sampling") or {}
            if not any(mark["before"]["native_source_ray"] == mark["preview"]["native_source_ray"]
                       == "same_open_triangle" and sum(pixel ** 2 for pixel in mark["motion_px"]) >= 4
                       for mark in sampling.get("marks", ())):
                return
        identity = {key: value[key] for key in ("scope_ref", "preview_ref", "evaluated_geometry_sha256",
                                                "camera_registration_sha256", "render_appearance_sha256",
                                                "base_render_state_sha256", "preview_render_state_sha256")}
        identity.update(session_id=session, selected_geometry_sha256=value["base_geometry_sha256"])
        evidence = self._matching_regional_delivery(**identity)
        prior = {} if evidence is None else evidence["png_refs"]
        self._regional_delivery = {"identity": identity, "png_refs": {**prior,
            view: tuple(row["sha256"] for row in photos)}}

    def regional_result(self, value, args):
        op, status = args["op"], value.get("status")
        draft = value.get("preview_ref")
        if self.require_regional_visual_review:
            if status in {"bound", "previewed", "reverted"} or (
                    status == "saved" and self._matching_regional_delivery(preview_ref=draft) is not None):
                self._regional_delivery = None
        if self.require_regional_visual_review and op == "commit" and status == "awaiting_visual_review":
            missing = self._missing_regional_views(
                session_id=self.session_id, preview_ref=draft, scope_ref=value["scope_ref"],
                selected_geometry_sha256=value["selected_geometry_sha256"],
                evaluated_geometry_sha256=value["evaluated_geometry_sha256"])
            return {**value, "saved": False, "writes": 0, "automatic_retry": False,
                    "missing_view_sets": missing,
                    "guidance": ("No file was saved. Get the missing comparison views for this draft, "
                                 "then make a new, explicit decision to save or revert."),
                    "next_actions": {"view_" + view: self._action("view_preview", preview_ref=draft, view_set=view)
                                     for view in missing}}
        if op == "commit" and status == "saved" and value.get("regional_draft") and self.reopen is not None:
            self._regional_viewed = None
            return {**value, "next_actions": {
                "verify_saved": self._action("verify_delivery", operation_id=args["operation_id"])}}
        if op == "revert" and status == "reverted" and value.get("restored_selected_preview_ref"):
            self._regional_viewed = None
            return {**value, "next_actions": {
                "view_complete": self._action("view_preview", preview_ref=value["restored_selected_preview_ref"],
                                              view_set="complete")}}
        if (op == "preview" and status == "previewed" and self.selected_permission is not None
                and value.get("evaluated_geometry_sha256") == self.selected_permission["selected_geometry_sha256"]
                and value.get("shape_key_coordinate_sha256") == self.selected_permission["selected_shape_key_coordinate_sha256"]):
            if self.center_permission is not None:
                return {**value, "next_actions": {"measure_transition": self._action("measure_transition",
                    scope_ref=value["scope_ref"], preview_ref=draft,
                    permission_id=self.center_permission["permission_id"])}}
            return {**value, "next_actions": {"measure_periphery": self._action("measure_periphery",
                scope_ref=value["scope_ref"], preview_ref=draft)}}
        if op == "measure_transition" and not value.get("regional_draft"):
            if value.get("transition", {}).get("status") != "proposed":
                return value
            return {**value, "next_actions": {"preview_transition": self._action("preview_transition",
                scope_ref=value["scope_ref"], preview_ref=draft, permission_id=args["permission_id"],
                completion=args.get("completion","center_and_transition"), target_fraction=.5)}}
        if not (value.get("regional_draft") or op == "measure_periphery"
                or op == "preview_periphery" and value.get("status") == "no_repair"):
            return value
        actions = {"review": self._action("review", preview_ref=draft),
                   "revert": self._action("revert", preview_ref=draft)}
        if self.regional_visual is not None:
            actions["view_complete"] = self._action("view_preview", preview_ref=draft, view_set="complete")
        if op == "measure_periphery" and value.get("periphery", {}).get("status") == "proposed":
            actions["preview_periphery"] = self._action("preview_periphery", scope_ref=value["scope_ref"],
                preview_ref=draft, permission_id=args["permission_id"], completion="supported_only")
        elif value.get("regional_draft"):
            if self.center_permission is not None:
                actions["detection_points"] = self._action("review", preview_ref=draft, detection_detail="points")
            else:
                actions["measure_periphery"] = self._action("measure_periphery", scope_ref=value["scope_ref"], preview_ref=draft)
            required_views = {"complete"}
            if self.regional_visual is not None and self.regional_visual.get("closeup") is not None:
                required_views.add("closeup")
                actions["view_closeup"] = self._action("view_preview", preview_ref=draft, view_set="closeup")
            if op == "view_preview" and status == "preview_view" and not self.require_regional_visual_review:
                view_set = value["view_set"]
                images = value.get("images", ())
                camera_marks = (value.get("closeup_sampling") if view_set == "closeup"
                                else value.get("regional_sampling"))
                witness = any(mark["before"]["native_source_ray"] == mark["preview"]["native_source_ray"]
                              == "same_open_triangle" and any(mark["motion_px"]) for mark in
                              (camera_marks or {}).get("marks", ()))
                if ((view_set == "complete" and len(images) == 6
                     and (witness or "closeup" in required_views))
                        or view_set == "closeup" and len(images) == 2 and witness):
                    _, previous = (self._regional_viewed if self._regional_viewed is not None
                                   and self._regional_viewed[0] == draft else (draft, set()))
                    self._regional_viewed = (draft, previous | {view_set})
            checked = op == "review" and value.get("checks", {}).get("status") == "pass"
            if checked and self.require_regional_visual_review:
                viewed = not self._missing_regional_views(session_id=self.session_id, preview_ref=draft,
                    scope_ref=value["scope_ref"], selected_geometry_sha256=value["checks"]["selected_geometry_sha256"],
                    evaluated_geometry_sha256=value["evaluated_geometry_sha256"])
            else:
                viewed = (self._regional_viewed is not None and self._regional_viewed[0] == draft
                          and required_views <= self._regional_viewed[1])
            if checked and viewed and self.reopen is not None:
                identity = sha256(draft.encode("utf8")).hexdigest()[:32]
                actions["save_if_selected"] = self._action("commit", preview_ref=draft,
                    review_ref=value["review_ref"], operation_id="regional-" + identity, delivery="save_copy_and_reopen")
        return {**value, "next_actions": actions}

    def guided_result(self, value, args):
        if args["op"] == "measure_sparse" and args.get("preview_ref") == "current":
            return value
        if self.selected_permission is not None and self.review_file is None:
            regional = self.regional_result(value, args)
            if regional is not value:
                return regional
        if self.ordinary_guidance:
            active = value.pop("_native_lift_draft", None)
            result = self._ordinary_result(value, args)
            status = result.get("status")
            strengths = {}
            if status == "bound" and result.get("goal") == "lift_dent":
                actions = result["next_actions"]
                strengths["available_lift_strengths"] = [
                    _lift_strength(code) for code in _LIFT_STRENGTH_NAMES
                    if "plan_visible_lift_" + code in actions
                ]
                active = {"status": "none"}
            if status == "visible_lift_plan":
                strengths["requested_lift_strength"] = _lift_strength(result["strength"])
            if active is not None:
                code = active.pop("strength", None)
                if code is not None:
                    active["strength"] = _lift_strength(code)
                strengths["active_lift_draft"] = active
            # Put brief state facts before the native geometry and picture metadata.
            return {"status": status, **strengths, **result} if strengths else result
        if not self.guided_actions:
            return value
        op, status = args["op"], value.get("status")
        scope = value.get("scope_ref")
        draft = value.get("preview_ref")
        if op == "bind" and status == "bound":
            self._guided_preview = None
            if value.get("goal") != "repair_sparse":
                return value
            targets = [row["target_id"] for row in self.sparse_targets["guides"]]
            actions = ({f"measure_{target}": self._action("measure_sparse", scope_ref=scope, target_id=target)
                        for target in targets} if len(targets) > 1 else
                       {"measure": self._action("measure_sparse", scope_ref=scope,
                                              **({"target_id": targets[0]} if targets else {}))})
            if self.partial_light and "light" in self.spec.get("trial_limits", {}).get("strengths", _STRENGTHS):
                for guide in self.sparse_targets["guides"]:
                    if len(guide["points"]) == 2:
                        target = guide["target_id"]
                        key = "measure_light_options" if len(targets) == 1 else f"measure_light_options_{target}"
                        actions[key] = self._action("measure_sparse", scope_ref=scope, target_id=target,
                                                    allowed_strengths=["light"], target_completion="allow_half")
            decision = ("Measure the requested registered target before choosing a trial." if targets else
                        "Check the scope for missing target evidence. Keep the surface without a target.")
            strengths = self.spec.get("trial_limits", {}).get("strengths", ())
            if targets and len(strengths) == 1:
                for target in targets:
                    key = "check_full_stroke" if len(targets) == 1 else f"check_full_stroke_{target}"
                    actions[key] = self._action("measure_sparse", scope_ref=scope, target_id=target,
                                                strength=strengths[0])
                decision += " Check the one authorized full stroke without editing using the read-only check."
            if any(key.startswith("measure_light_options") for key in actions):
                decision += " Use the optional light-options read only if the user's goal accepts partial progress."
            return {**value, "guided_refine": {"confirmed": "current_shape_key_scope", "decision": decision,
                "registered_targets": targets}, "next_actions": actions}
        if op == "measure_sparse":
            identity = {"scope_ref": scope}
            if draft is not None:
                identity["preview_ref"] = draft
            if args.get("target_id") is not None:
                identity["target_id"] = args["target_id"]
            allowed = ({"allowed_strengths": args["allowed_strengths"]} if "allowed_strengths" in args else {})
            feasibility = value.get("strength_feasibility", {})
            options = () if feasibility.get("trial_attempts_remaining") == 0 else feasibility.get("options", ())
            completion = {"target_completion": args["target_completion"]} if "target_completion" in args else {}
            actions = {"preview_" + row["strength"]: self._action("preview", edit="repair_sparse",
                        strength=row["strength"], **identity, **allowed, **completion)
                       for row in options if row["status"] == "calculable"}
            half = feasibility.get("half_light", {})
            if half.get("status") == "calculable":
                actions["preview_light_half"] = self._action(
                    "preview", edit="repair_sparse", strength="light", stroke_mode="half",
                    allowed_strengths=["light"], target_completion="allow_half", **identity)
            elif "target_completion" not in args and feasibility.get("can_assess_half_light"):
                actions["assess_half"] = self._action("measure_sparse", allowed_strengths=["light"],
                                                      target_completion="allow_half", **identity)
            if draft is not None:
                actions["view_complete"] = self._action("view_preview", preview_ref=draft, view_set="complete")
                actions["revert"] = self._action("revert", preview_ref=draft)
            if "preview_light_half" in actions:
                decision = ("A light half-step can advance toward the original targets. Choose preview_light_half "
                            "explicitly only when partial progress is intended. Its after-images become available "
                            "once the draft exists. Inspect the actual draft before keeping or reverting it.")
            elif "assess_half" in actions:
                decision = ("If the user's goal accepts partial progress, assess_half can check a light half-step "
                            "without writing. Otherwise choose an authorized full stroke or keep the current surface.")
            elif any(row["status"] == "calculable" for row in options):
                decision = ("Choose an authorized calculable strength or keep the current surface. "
                            "Send preview explicitly. Check geometry and pictures of that draft before saving.")
            elif "current_mark_readback" in value:
                decision = "Use the visible marks in current_mark_readback to describe the current shape."
            else:
                decision = "Keep the current surface or request clearer authorized intent."
            return {**value, "guided_refine": {"confirmed": value["target_evidence"]["status"],
                                              "decision": decision},
                "next_actions": actions}
        if op == "preview" and status == "no_repair" and args.get("edit") == "repair_sparse":
            active = value.get("existing_preview_ref")
            actions = {}
            if active is not None and active == args.get("preview_ref"):
                actions = {"view_complete": self._action("view_preview", preview_ref=active, view_set="complete"),
                           "revert": self._action("revert", preview_ref=active)}
            return {**value, "guided_refine": {"confirmed": "trial_did_not_write",
                   "decision": "Keep the current surface or request new authorized evidence."},
                    "next_actions": actions}
        if op == "preview" and status == "previewed" and args.get("edit") == "repair_sparse":
            measurement = {"scope_ref": scope, "preview_ref": draft}
            for field in ("target_id", "allowed_strengths", "target_completion"):
                if field in args:
                    measurement[field] = deepcopy(args[field])
            self._guided_preview = (draft, measurement, False)
            actions = {"view_complete": self._action("view_preview", preview_ref=draft, view_set="complete"),
                       "measure": self._action("measure_sparse", **measurement),
                       "measure_points": self._action("measure_sparse", measurement_detail="points", **measurement),
                       "review": self._action("review", preview_ref=draft),
                       "revert": self._action("revert", preview_ref=draft)}
            if self.visual and self.visual.get("closeup") is not None:
                actions["view_closeup"] = self._action("view_preview", preview_ref=draft, view_set="closeup")
            half = value.get("stroke_mode") == "half"
            decision = ("This light draft advances only part way toward the original targets. View its original-size "
                        "oblique and overall images before deciding to keep or revert." if half else
                        "Look at this exact draft before deciding to keep or revert it.")
            return {**value, "guided_refine": {"confirmed": "current_editable_draft", "decision": decision},
                    "next_actions": actions}
        same_draft = self._guided_preview is not None and self._guided_preview[0] == draft
        if op == "view_preview" and status in ("preview_view", "impact_view") and same_draft:
            _, measurement, viewed = self._guided_preview
            roles = {img["role"] for img in value.get("images", [])}
            angle = {"target_angle_before", "target_angle_preview"} <= roles or "target_angle_shared" in roles
            overview = any({name+"_before", name+"_preview"} <= roles or name+"_shared" in roles
                           for name in ("front", "portrait"))
            self._guided_preview = (draft, measurement, viewed or angle and overview)
            actions = {"review": self._action("review", preview_ref=draft),
                       "revert": self._action("revert", preview_ref=draft),
                       "measure": self._action("measure_sparse", **measurement)}
            if self.visual and self.visual.get("closeup") is not None and value.get("view_set") != "closeup":
                actions["view_closeup"] = self._action("view_preview", preview_ref=draft, view_set="closeup")
            return {**value, "guided_refine": {"confirmed": "images_bound_to_this_draft",
                "decision": "Compare the same-draft oblique details and overall view. Then review or revert."},
                "next_actions": actions}
        if op == "review" and status == "reviewed" and same_draft:
            actions = {"view_complete": self._action("view_preview", preview_ref=draft, view_set="complete"),
                       "revert": self._action("revert", preview_ref=draft)}
            if value.get("checks", {}).get("status") == "pass" and self._guided_preview[2]:
                identity = sha256(draft.encode("utf8")).hexdigest()[:32]
                actions["save_if_selected"] = self._action("commit", preview_ref=draft,
                    review_ref=value["review_ref"], operation_id="guided-" + identity, delivery="save_copy_and_reopen")
            return {**value, "guided_refine": {"confirmed": "current_draft_review",
                "decision": "Save only if checks pass and you have viewed and selected this exact draft."},
                "next_actions": actions}
        if op == "commit" and status == "saved" and self.reopen is not None:
            self._guided_preview = None
            return {**value, "guided_refine": {"confirmed": "draft_written",
                "decision": "Verify the saved copy by independently reopening it."},
                "next_actions": {"verify_saved": self._action("verify_delivery", operation_id=args["operation_id"])}}
        if op == "revert" and status == "reverted":
            self._guided_preview = None
        return value

    def record_visible_lift_publication(self, args, default_session, result):
        known = self._ordinary_draft
        if (known is None or args.get("op") != "view_preview"
                or args.get("session_id", default_session) != self.session_id
                or result.get("isError") is not False):
            return
        parts = result["content"]
        value = json.loads(parts[0]["text"])
        if (value.get("status") != "preview_view" or value.get("preview_ref") != known["ref"]
                or value.get("evaluated_geometry_sha256") != known["geometry"]):
            return
        for image in value["images"]:
            index = image["content_index"]
            if (0 < index < len(parts) and parts[index].get("type") == "image"
                    and parts[index].get("mimeType") == "image/png"):
                known["signed_view_roles"].add(image["role"])
                role = image["role"]
                if (known.get("comparison_basis") and role in
                        {"target_angle_preview", "portrait_preview", "closeup_preview"}
                        and image["preview_ref"] == known["ref"]
                        and image["evaluated_geometry_sha256"] == known["geometry"]):
                    known["signed_comparison_images"][role] = {
                        "preview_ref": known["ref"], "evaluated_geometry_sha256": known["geometry"],
                        "sha256": image["sha256"], "bytes": image["bytes"],
                        "width": image["width"], "height": image["height"],
                        "camera_sha256": sha256(json.dumps(image["camera"], sort_keys=True).encode("utf8")).hexdigest(),
                        "appearance_sha256": value["render_appearance_sha256"]}
        if value.get("view_set") == "decision":
            known["decision_originals"] = value["originals_delivery"]["status"] == "complete"
            reviewed = value.get("reviewed_draft")
            if reviewed and known["decision_originals"] and set(reviewed["required_roles"]) <= known["signed_view_roles"]:
                self._reviewed_decisions[reviewed["decision_ref"]] = reviewed
                for ref in list(self._reviewed_decisions)[:-8]:
                    del self._reviewed_decisions[ref]

    @staticmethod
    def _comparison_pictures(comparison, known):
        binding = comparison["binding"]
        before = binding["previous"]
        now = binding["current"]
        retained = known.get("previous_comparison_images", {})
        published = known.get("signed_comparison_images", {})
        views = {}
        for role in ("target_angle_preview", "portrait_preview", "closeup_preview"):
            prior, active = retained.get(role), published.get(role)
            matched = (prior and active and
                       (prior["preview_ref"], prior["evaluated_geometry_sha256"]) ==
                       (before["preview_ref"], before["evaluated_geometry_sha256"]) and
                       (active["preview_ref"], active["evaluated_geometry_sha256"]) ==
                       (now["preview_ref"], now["evaluated_geometry_sha256"]) and
                       all(prior[key] == active[key] for key in
                           ("camera_sha256", "appearance_sha256", "width", "height")))
            views[role] = ({"status": "paired", "previous": prior, "current": active} if matched else
                           {"status": "unknown", "reason": "both_matching_draft_images_not_published"})
        return {"default_view_preview_basis": {"before": binding["original"], "preview": now},
                "already_published_previous_to_current": views}

    def _ordinary_result(self, value, args):
        op, status = args["op"], value.get("status")
        scope, draft = value.get("scope_ref"), value.get("preview_ref")
        if op == "bind" and status == "bound":
            observed = self._ordinary_observation
            self._ordinary_observation = None
            self._ordinary_scope = (scope, value["region_ref"]) if (
                observed is not None and observed["region"] == value["region_ref"]) else None
            self._ordinary_draft = None
            intent = value["goal"]
            if intent not in self._ordinary_intents():
                return value
            permitted = self.spec.get("trial_limits", {}).get("strengths", _STRENGTHS)
            strengths = (permitted if intent == _EYE_SURFACE_INTENT else
                         ("light", "subtle") if intent == "lift_dent" else ("light",))
            direction = {"direction": "surface_outward"} if intent == "lift_dent" else {}
            actions = {f"preview_{strength}": self._action("preview", scope_ref=scope, edit=intent,
                                                          strength=strength, **direction)
                       for strength in strengths if strength in permitted}
            if intent == "lift_dent":
                actions.update({f"plan_visible_lift_{strength}": self._action("plan_visible_lift",
                                scope_ref=scope, strength=strength) for strength in strengths if strength in permitted})
            if intent == _EYE_SURFACE_INTENT and getattr(self, "eye_damage_discrimination", False):
                selected = getattr(self,"_selected_reference",None)
                proof = ({"relation_ref":self._located_reference} if selected is not None
                         and selected["relation_ref"]==self._located_reference else {})
                if proof:
                    actions = {"recompare_selected_points":
                               {"tool":"human_eye_local_refine","arguments":self._selected_reference_request}}
                else:
                    actions.update({f"assess_{strength}": self._action("assess_eye_damage", scope_ref=scope,
                                    strength=strength) for strength in strengths if strength in permitted})
            if intent == _EYE_SURFACE_INTENT and getattr(self, "eye_transition_enabled", False):
                actions.update({f"assess_{strength}": self._action("assess_eye_transition", scope_ref=scope,
                                strength=strength) for strength in strengths if strength in permitted})
            return {**value, "guided_refine": {
                        "confirmed": "current_shape_key_scope",
                        "decision": "Binding moved no points. Only send an explicitly authorized trial."},
                    "next_actions": actions}
        if op == "preview" and status == "no_repair" and args.get("edit") == "repair_dent":
            actions = {}
            matched = self._ordinary_scope
            if (value.get("existing_preview_ref") is None and self._ordinary_draft is None
                    and matched is not None and matched[0] == scope):
                # Native just rechecked the unchanged bound context before
                # declining the estimate. A new bind still rechecks live geometry.
                actions["bind_lift_dent"] = self._ordinary_bind(matched[1], "lift_dent")
            return {**value, "guided_refine": {
                        "confirmed": "trial_did_not_write", "target_depth_mm": None,
                        "decision": "Keep the shape if diagnosing. If the user explicitly asked to shape outward, "
                                    "only a fresh lift_dent binding can authorize a reversible lift trial."},
                    "next_actions": actions}
        if op == "plan_visible_lift" and status == "visible_lift_plan":
            return {**value, "next_actions":{"preview_visible_only":self._action("preview", scope_ref=scope,
                edit="lift_dent", strength=value["strength"], direction="surface_outward",
                visible_lift_plan_ref=value["plan_ref"])}}
        if op == "preview" and status == "previewed":
            self._ordinary_observation = None
            old = self._ordinary_draft
            self._ordinary_draft = {"ref": draft, "scope": scope, "geometry": value["evaluated_geometry_sha256"],
                                    "view_roles": set(), "signed_view_roles": set(), "review_ref": None}
            if comparison := value.get("draft_comparison"):
                binding = comparison["binding"]
                earlier = binding["previous"]
                same_scope = (old and old["scope"] == scope and old["ref"] == earlier["preview_ref"]
                              and old["geometry"] == earlier["evaluated_geometry_sha256"])
                self._ordinary_draft.update(
                    comparison_basis=binding["original"], signed_comparison_images={},
                    previous_comparison_images=(old.get("signed_comparison_images", {}) if same_scope else {}))
        if op == "revert" and status == "reverted" and value.get("restored_selected_preview_ref"):
            self._ordinary_observation = None
            old = self._ordinary_draft
            self._ordinary_draft = {"ref":value["restored_selected_preview_ref"], "scope":value["scope_ref"],
                "geometry":value["evaluated_geometry_sha256"], "view_roles":set(),
                "signed_view_roles":set(), "review_ref":None}
            if (old and old["scope"] == value["scope_ref"] and old["ref"] == value["preview_ref"]
                    and "comparison_basis" in old):
                self._ordinary_draft.update(comparison_basis=old["comparison_basis"], signed_comparison_images={})
            return value
        if (op == "revert" and status == "reverted") or (op == "commit" and status == "saved"):
            self._ordinary_draft = None
            self._ordinary_observation = None
            self._ordinary_scope = None
            if op == "commit" and self.reopen is not None:
                return {**value, "next_actions": {
                    "verify_saved": self._action("verify_delivery", operation_id=args["operation_id"])}}
            return value
        known = self._ordinary_draft
        if (known is None or draft != known["ref"] or value.get("evaluated_geometry_sha256") != known["geometry"]
                or (op, status) not in {("preview", "previewed"), ("view_preview", "preview_view"),
                                        ("view_preview", "impact_view"), ("review", "reviewed")}):
            return value
        if op == "view_preview":
            # image_content already validated the source, pose, PNG bytes and role identities.
            known["view_roles"].update(image["role"] for image in value.get("images", ()))
            if "comparison_basis" in known:
                value = {**value, "comparison_image_basis": {"before": known["comparison_basis"],
                        "preview": {"kind": "current_active", "preview_ref": draft,
                                    "evaluated_geometry_sha256": known["geometry"]}}}
        if op == "review":
            known["review_ref"] = value["review_ref"] if value["checks"]["status"] == "pass" else None
        if comparison := value.get("draft_comparison"):
            value = {**value, "draft_comparison": {**comparison,
                      "images": self._comparison_pictures(comparison, known)}}
        profile = {"profile_detail": "summary"} if self.profile_enabled else {}
        actions = {"review": self._action("review", preview_ref=draft, **profile),
                   "revert": self._action("revert", preview_ref=draft)}
        if self.visual is not None:
            actions["view_complete"] = self._action("view_preview", preview_ref=draft, view_set="complete")
        if self.continuous_surface:
            actions["view_decision"] = self._action("view_preview", preview_ref=draft, view_set="decision")
        if not self.profile_enabled:
            actions["measure"] = self._action("measure", scope_ref=known["scope"], preview_ref=draft)
        needed = self._selection_picture_roles()
        if "closeup_preview" in needed:
            actions["view_closeup"] = self._action("view_preview", preview_ref=draft, view_set="closeup")
        shown = (needed <= known["signed_view_roles"] and known.get("decision_originals")
                 if self.continuous_surface else needed <= known["view_roles"])
        if known["review_ref"] is not None and shown and self.reopen is not None:
            identity = sha256(draft.encode("utf8")).hexdigest()[:32]
            actions["save_if_selected"] = self._action("commit", preview_ref=draft, review_ref=known["review_ref"],
                operation_id="ordinary-" + identity, delivery="save_copy_and_reopen")
        decision = ("Read the actual point moves and protection checks for this exact draft. "
                    "The registered section measures local shape change and can be unknown if occluded; "
                    "it does not identify a healthy target. Compare the oblique detail and whole face before "
                    "explicitly selecting or reverting.") if self.profile_enabled else (
                    "Read the actual point moves and protection checks and compare this exact draft's pictures "
                    "before explicitly selecting or reverting. An absent trusted target remains unknown.")
        return {**value, "guided_refine": {"confirmed": "current_editable_draft", "decision": decision},
                "next_actions": actions}

    def image_content(self, value, args):
        if hasattr(self, "current_point"):
            return value, self.current_point.images(value)
        if getattr(self, "posed_garment_contact", False):
            from .posed_garment_contact_service import image_content

            return image_content(self, value, args)
        if getattr(self, "skin_appearance", False):
            from .local_refine_appearance_response import image_content

            return image_content(self, value, args)
        if args.get("op") == "reinspect_reference_point":
            block = value.pop("_point_reinspection_image", None)
            return value, [block] if block else []
        if value.get("status") == "gallery_ready" and self.guided_reference_catalogue is not None:
            from .local_refine_guided_reference import gallery_images

            refs = args.get("image_refs",[])
            return gallery_images(value,refs,self.guided_reference_catalogue)
        if value.get("status") == "regional_reference_compared" and self.guided_reference_catalogue is not None:
            from .local_refine_guided_reference import regional_originals

            refs = value.pop("_guided_original_refs")
            response, images = regional_originals(value, refs, self.guided_reference_catalogue,
                                                  self._guidance_images_issued, args.get("include_originals"))
            if "observation_to_trial" in response:
                issued = self._guidance_images_issued | {row["image_ref"] for row in response["originals"]
                                                        if row["content_index"] is not None}
                for choice in response["observation_to_trial"]["candidates"]:
                    if "next_request" in choice:
                        missing = [choice["selection"][role]["image_ref"] for role in ("target", "reference")
                                   if choice["selection"][role]["image_ref"] not in issued]
                        choice["originals_issued"] = not missing
                        if missing:
                            choice["read_missing_originals_first"] = self._action("reference_gallery", image_refs=missing)
            return response, images
        if getattr(self, "coarse_eye", False) or "_coarse_eye_images" in value:
            from .local_refine_coarse_eye_config import response_images

            return response_images(value, Path(self.spec["output_root"]))
        if args["op"] != "view_preview":
            return value, []
        valid_status = "impact_view" if args.get("view_set") == "impact" else "preview_view"
        if value["status"] != valid_status:
            return value, []
        if getattr(self, "eye_shading", False):
            args = {**args, "view_set": args.get("view_set", "complete")}
        rows = value["images"]
        view_set = args.get("view_set")
        if view_set is None:
            config = self.regional_visual if value.get("regional_draft") else self.visual
            view_set = config.get("first_view_set", "detail") if value["initial_view"] is True else "detail"
        coalesced = ()
        decision = view_set == "decision"
        if view_set == "visible_change":
            summary = value["visible_change"]
            views, coalesced = summary["view_order"], summary["coalesced_views"]
            orders = (["front", "target_angle"], ["impact", "front", "target_angle"],
                      ["portrait", "front", "target_angle"])
            expected = [view for view in views if view != "impact" and summary["equal_pixels_and_color"][view] is True]
            if views not in orders or coalesced != expected:
                raise ValueError("local_refine_visible_change_roles_unverified")
        elif decision and getattr(self, "eye_shading", False):
            from .local_refine_shading_config import DECISION_PICTURES

            views = tuple(view for view, _ in DECISION_PICTURES)
        elif decision:
            views = ("closeup", "front", "target_angle", "portrait")
        else:
            views = _VIEW_SETS[view_set]
        shade_decision = decision and getattr(self, "eye_shading", False)
        roles = (list(DECISION_PICTURES) if shade_decision else
                 [(view, state) for view in views for state in ("before", "preview")])
        if view_set == "impact" and rows == []:
            roles = []
        if (value["preview_ref"] != args["preview_ref"] or value["view_set"] != view_set
                or type(rows) is not list or [(r["view"], r["state"]) for r in rows] != roles):
            raise ValueError("local_refine_current_preview_visual_roles_unverified")
        if shade_decision:
            if rows[0]["camera"] != rows[1]["camera"]:
                raise ValueError("local_refine_preview_comparison_binding_mismatch")
        elif any(before["camera"] != preview["camera"] for before, preview in zip(rows[::2], rows[1::2], strict=True)):
            raise ValueError("local_refine_preview_comparison_binding_mismatch")
        state_geometry = {"before": value["base_geometry_sha256"], "preview": value["evaluated_geometry_sha256"]}
        if any(row["evaluated_geometry_sha256"] != state_geometry[row["state"]]
               or row["role"] != row["view"] + "_" + row["state"]
               or row["preview_ref"] != args["preview_ref"] for row in rows):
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
        blocks, metadata, originals = [], [], []
        deliver_originals = args.get("deliver_originals") == "current"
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
            if decision or deliver_originals and row["state"] == "preview" and row["view"] in {"target_angle", "portrait"}:
                originals.append((row, source))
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
        if decision:
            from .local_refine_originals import deliver_decision
            from .local_refine_shading_config import DECISION_PICTURES

            self.service._check_request_budget("before_local_refine_decision_original_delivery")
            by_role = {(row["view"], row["state"]): (row, source) for row, source in originals}
            enhanced = self._reviewed_decision_enabled()
            roles_to_publish = (*DECISION_PICTURES, ("portrait", "before")) if enhanced else DECISION_PICTURES
            value = {**value, "originals_delivery": deliver_decision(
                Path(self.spec["output_root"]) / "open_local_refine_images", value["preview_ref"],
                value["preview_render_state_sha256"], [by_role[key] for key in roles_to_publish],
                include_before_portrait=enhanced)}
            if enhanced:
                value = self._describe_reviewed_draft(value, metadata)
        elif deliver_originals:
            from .local_refine_originals import deliver

            saved = value["saved_state"]
            if (saved["review_only"] is not True or saved["preview_sha256"] != self.spec["expected_input_sha256"]
                    or saved["before_sha256"] != self.spec["review_file"]["sha256"]):
                raise ValueError("local_refine_originals_saved_draft_identity_unverified")
            self.service._check_request_budget("before_local_refine_original_delivery")
            value = {**value, "originals_delivery": deliver(self.review_originals_root, saved, originals)}
        if getattr(self, "eye_shading", False):
            hints = {"review": hints["review"]}
            if decision:
                hints["revert"] = {"op": "revert", "session_id": self.session_id, "preview_ref": value["preview_ref"]}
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
        if op in {"measure_periphery", "preview_periphery"} and self.regional_permission is None:
            raise ValueError("local_refine_regional_permission_not_configured")
        if op in _TRANSITION_OPS and self.center_permission is None:
            raise ValueError("local_refine_center_permission_not_configured")
        if op == "measure_sparse" and self.sparse_targets is None:
            raise ValueError("local_refine_sparse_targets_not_configured")
        if op == "plan_visible_lift" and (not self.ordinary_guidance or getattr(self, "eye_surface_enabled", False)):
            raise ValueError("local_refine_visible_lift_requires_ordinary_armed_session")
        if op == "assess_eye_damage" and not getattr(self, "eye_damage_discrimination", False):
            raise ValueError("local_refine_eye_damage_requires_owned_reconstruction")
        if op == "assess_eye_transition" and not getattr(self, "eye_transition_enabled", False):
            raise ValueError("local_refine_eye_transition_requires_owned_reconstruction")
        fields = set(args) - {"op", "session_id"}
        if op == "measure_sparse" and args.get("preview_ref") == "current":
            if fields != {"preview_ref", "measurement_detail"} or args["measurement_detail"] != "points":
                raise ValueError("local_refine_current_sparse_review_requires_only_points_selector")
            return {**args, **self.spec}
        required, optional = _FIELDS[op], _OPTIONAL_FIELDS.get(op, set())
        if self.guided_reference_catalogue is not None and op in {"assess_eye_damage","preview"}:
            optional = optional | {"relation_ref"}
        if op == "review" and self.center_permission is not None:
            optional = optional | {"detection_detail"}
        if op == "review" and self.profile_enabled:
            optional = optional | {"profile_detail"}
        if op == "view_preview" and self.review_originals_root is not None:
            optional = optional | {"deliver_originals"}
        if self.ordinary_guidance and op in {"plan_visible_lift", "review"}:
            optional = optional | {"support_detail"}
        if self.center_nose_balance and op == "plan_visible_lift":
            targets = {"center_preview_ref", "nose_preview_ref"}
            optional = optional | targets
            if fields & targets and not targets <= fields:
                raise ValueError("local_refine_center_nose_balance_requires_both_drafts")
        if self.ordinary_guidance and op == "preview" and args.get("edit") == "lift_dent":
            optional = optional | {"visible_lift_plan_ref"}
        if "support_detail" in args and args["support_detail"] != "faces":
            raise ValueError("local_refine_visible_support_detail_invalid")
        if "profile_detail" in args and args["profile_detail"] != "summary":
            raise ValueError("local_refine_profile_detail_invalid")
        sparse_preview = (op == "preview" and args.get("edit") == "repair_sparse"
                          and self.sparse_targets is not None)
        if sparse_preview:
            optional = {"target_id", "preview_ref"}
        if self.guided_actions and (sparse_preview or op == "measure_sparse"):
            optional = optional | {"allowed_strengths", "target_completion"}
            if sparse_preview:
                optional = optional | {"stroke_mode"}
        if not required <= fields or fields - required - optional:
            if op == "bind" and (self.guided_actions or self.ordinary_guidance):
                raise self._bind_error(args, "local_refine_operation_arguments_invalid")
            if op in {"preview", "view_preview"}:
                raise RefineArgumentsError(args, self.session_id, required, optional)
            raise ValueError("local_refine_operation_arguments_invalid")
        for key in fields - {"region_ref", "protect", "allowed_strengths", "target_fraction"}:
            val = args[key]
            if type(val) is not str or not val.strip() or len(val.encode("utf8")) > 256:
                error = "local_refine_" + key + "_invalid"
                if op == "bind" and (self.guided_actions or self.ordinary_guidance):
                    raise self._bind_error(args, error, conflicting=(key,))
                raise ValueError(error)
        if self.ordinary_guidance and (op == "plan_visible_lift" or op == "preview" and args["edit"] == "lift_dent"):
            code = _LIFT_STRENGTH_ALIASES.get(args["strength"])
            if code is not None:
                args = {**args, "strength": code}
        if "allowed_strengths" in args:
            allowed = args["allowed_strengths"]
            if (type(allowed) is not list or not allowed
                    or any(type(name) is not str or name not in _STRENGTHS for name in allowed)
                    or len(set(allowed)) != len(allowed)):
                raise ValueError("local_refine_allowed_strengths_invalid")
            if sparse_preview and args["strength"] not in allowed:
                raise ValueError("local_refine_strength_exceeds_requested_allowance")
        if "target_completion" in args:
            completion = args["target_completion"]
            if completion not in {"full_only", "allow_half"}:
                raise ValueError("local_refine_target_completion_invalid")
            if completion == "allow_half" and not self.partial_light:
                raise ValueError("local_refine_partial_light_not_authorized")
        if op == "measure_sparse" and "strength" in args:
            if args["strength"] not in _STRENGTHS or args.get("target_completion") == "allow_half":
                raise ValueError("local_refine_prestroke_requires_one_full_strength")
        if op == "measure_sparse" and args.get("measurement_detail", "summary") not in {"summary", "points"}:
            raise ValueError("local_refine_sparse_measurement_detail_invalid")
        if "stroke_mode" in args:
            if args["stroke_mode"] not in {"full", "half"}:
                raise ValueError("local_refine_stroke_mode_invalid")
            if args["stroke_mode"] == "half" and (not self.partial_light
                    or args.get("target_completion") != "allow_half" or args.get("strength") != "light"):
                raise ValueError("local_refine_half_requires_explicit_light_and_partial_permission")
        intents = ((_EYE_SURFACE_INTENT,) if getattr(self, "eye_surface_enabled", False)
                   else _EDIT_INTENTS + (("repair_sparse",) if self.sparse_targets is not None else ()))
        if op == "bind":
            protect = args["protect"]
            if (args["layer"] != "shape_key" or args["goal"] not in intents
                    or type(protect) is not list or not protect
                    or any(type(name) is not str or len(name) > 80 for name in protect)
                    or len(set(protect)) != len(protect)):
                error = "local_refine_bind_requires_registered_shape_key_and_protections"
                if self.guided_actions or self.ordinary_guidance:
                    raise self._bind_error(args, error)
                raise ValueError(error)
            region = args["region_ref"]
            if type(region) is not dict or args["evidence_ref"] != region.get("region_id"):
                error = "local_refine_evidence_must_match_current_source_region_id"
                if self.guided_actions or self.ordinary_guidance:
                    key = "region_ref" if type(region) is not dict else "evidence_ref"
                    raise self._bind_error(args, error, conflicting=(key,))
                raise ValueError(error)
            if set(protect) != set(self.spec["registration"]["hard_regions"]):
                error = "local_refine_protection_names_must_match_registered_hard_features"
                if self.guided_actions or self.ordinary_guidance:
                    raise self._bind_error(args, error, conflicting=("protect",))
                raise ValueError(error)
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
        elif op == "plan_visible_lift" and args["strength"] not in _STRENGTHS:
            raise ValueError("local_refine_visible_lift_strength_unsupported")
        elif op == "plan_visible_lift" and "center_preview_ref" in args and args["strength"] != "light":
            raise ValueError("local_refine_center_nose_balance_requires_light_cap")
        elif op == "commit" and (not TOKEN.fullmatch(args["operation_id"])
                                 or args["delivery"] != "save_copy_and_reopen"):
            raise ValueError("local_refine_commit_requires_operation_identity_and_delivery")
        elif op in {"measure_periphery", "preview_periphery"}:
            if args.get("completion", "supported_only") not in {"supported_only", "full_only"}:
                raise ValueError("local_refine_regional_completion_invalid")
        elif op in _TRANSITION_OPS:
            fraction = args.get("target_fraction", .5)
            if (type(fraction) is not float or fraction != .5
                    or args.get("completion", "center_and_transition") not in _TRANSITION_COMPLETIONS):
                raise ValueError("local_refine_transition_requires_registered_half_target_and_intent")
        elif op == "review" and args.get("detection_detail", "summary") not in {"summary", "points"}:
            raise ValueError("local_refine_detection_detail_invalid")
        elif op == "view_preview":
            view_set = args.get("view_set", "detail")
            if "deliver_originals" in args and (args["deliver_originals"] != "current"
                    or args.get("view_set") not in {"detail", "portrait", "complete"}):
                raise ValueError("local_refine_originals_require_current_saved_photographs")
            valid_decision = (view_set == "decision" and self.continuous_surface and self.visual is not None
                              and "closeup" in self.visual)
            if (self.visual is None or (view_set not in _VIEW_SETS and not valid_decision)
                    or view_set == "closeup" and (self.review_file is not None or all(
                        config.get("closeup") is None for config in (self.visual, self.regional_visual)))):
                raise ValueError("local_refine_registered_visual_review_or_view_set_unavailable")
        elif op == "verify_delivery" and (self.reopen is None or not TOKEN.fullmatch(args["operation_id"])):
            raise ValueError("local_refine_independent_verification_or_operation_unavailable")
        spec = {**args, **self.spec}
        if "relation_ref" in args:
            spec["guided_relation"] = self._reference_for(args)
        spec.pop("deliver_originals", None)
        if self.ordinary_guidance and op in {"plan_visible_lift", "preview", "review", "view_preview", "revert"}:
            spec["_ordinary_lift_strength"] = True
        return spec

    def _deadline(self):
        remaining = self.service._remaining_request_budget()
        limit = self.service.host.timeout_s
        seconds = min(limit, remaining) if remaining is not None else limit
        return time.perf_counter_ns() + int(seconds * 1e9)

    def _review_opposite_eye(self, args, default_session):
        from .local_refine_opposite_eye_registration import unknown_result

        change = args.get("profile_detail") == "opposite_eye_change"

        def unavailable(reason):
            if change:
                return {"status": "unknown", "preview_ref": None, "read_only": True, "writes": 0,
                        "bilateral_change": {"status": "unknown", "reason": reason, "writes": 0}}
            result = unknown_result(reason)
            if self.opposite_eye_live:
                result.update(preview_ref=None, trial_attempt_consumed=False)
            return result

        fields = {"op", "session_id", "preview_ref", "profile_detail", "reference_ref"}
        if self.opposite_eye_live:
            fields.add("scope_ref")
        if change and self.opposite_eye_change and args.get("measurement_detail") in ("points", "sections"):
            fields.add("measurement_detail")
        if set(args) - fields:
            raise ValueError("local_refine_operation_arguments_invalid")
        if self.opposite_eye_ref is None:
            return unavailable("opposite_eye_reference_not_registered")
        if change and not self.opposite_eye_change:
            return unavailable("opposite_eye_saved_comparison_not_registered")
        if args.get("session_id", default_session) != self.session_id:
            return unavailable("opposite_eye_session_mismatch")
        if self.opposite_eye_live:
            scope_ref = args.get("scope_ref")
            preview_ref = args.get("preview_ref")
            if not all(type(ref) is str and 0 < len(ref) <= 256 for ref in (scope_ref, preview_ref)):
                return unavailable("opposite_eye_live_scope_and_endpoint_required")
        elif args.get("preview_ref") != "current":
            return unavailable("opposite_eye_current_scene_reference_required")
        if not args.get("reference_ref"):
            return unavailable("opposite_eye_reference_required")
        if args["reference_ref"] != self.opposite_eye_ref:
            return unavailable("opposite_eye_reference_mismatch_or_expired")
        service = self.service
        if not service.config.get("enabled", True):
            raise ValueError("local_refine_service_disabled")
        rejected, _ = service._read_source_identity()
        if rejected is not None:
            return unavailable("local_refine_source_identity_unverified")
        with service.host.transaction():
            service._check_request_budget("before_local_refine_opposite_eye")
            return service.host.local_refine({**args, **self.spec, "deadline_ns": self._deadline()})

    def execute(self, args, default_session):
        if hasattr(self, "current_point"):
            return self.current_point.execute(self, args)
        if getattr(self, "posed_garment_contact", False):
            from .posed_garment_contact_service import execute

            return execute(self, args, default_session)
        if getattr(self, "skin_appearance", False):
            from .local_refine_appearance_response import execute

            return execute(self, args, default_session)
        if type(args) is dict and args.get("op") == "decide_preview":
            return self._execute_reviewed_decision(args, default_session)
        if type(args) is dict and args.get("op") == "reinspect_reference_point":
            from .local_refine_point_reinspection import run as reinspect_point

            return reinspect_point(self, args, default_session)
        if type(args) is dict and args.get("op")=="prepare_reference_trial":
            return self._execute_reference_preparation(args,default_session)
        if (self.guided_reference_catalogue is not None and type(args) is dict
                and args.get("op") in ("reference_gallery","compare_reference")):
            return self._execute_guided_reference(args,default_session)
        if getattr(self, "same_side_review", False):
            from .local_refine_same_side_config import arguments

            requested = arguments(args, default_session, self.session_id)
            if not self.service.config.get("enabled", True) or self.service._read_source_identity()[0] is not None:
                raise ValueError("same_side_review_service_source_identity_unverified")
            with self.service.host.transaction():
                self.service._check_request_budget("before_local_refine_same_side_review")
                return self.service.host.local_refine({**requested, **self.spec, "deadline_ns": self._deadline()})
        if getattr(self, "surface_target", False):
            from .local_refine_surface_target_config import arguments

            requested = arguments(args, default_session, self.session_id)
            if not self.service.config.get("enabled", True) or self.service._read_source_identity()[0] is not None:
                raise ValueError("surface_target_service_source_identity_unverified")
            with self.service.host.transaction():
                self.service._check_request_budget("before_local_refine_surface_target")
                return self.service.host.local_refine({**requested, **self.spec, "deadline_ns": self._deadline()})
        if (getattr(self,"expression_repair",False) and type(args) is dict
                and args.get("op") in {"diagnose_coarse_eye","diagnose_visible_seam"}):
            return self._execute_expression_observation(args,default_session)
        if getattr(self, "coarse_eye", False):
            from .local_refine_coarse_eye_config import arguments

            requested = arguments(args,default_session,self.session_id,visible_seam=self.visible_seam)
            service = self.service
            if not service.config.get("enabled", True):
                raise ValueError("coarse_eye_service_disabled")
            rejected, _ = service._read_source_identity()
            if rejected is not None:
                raise ValueError("coarse_eye_source_identity_unverified")
            with service.host.transaction():
                service._check_request_budget("before_coarse_eye_read")
                return service.host.local_refine({**requested, **self.spec, "deadline_ns": self._deadline()})
        if getattr(self, "eye_shading", False):
            return self._execute_shading(args, default_session)
        if (type(args) is dict and args.get("op") == "review"
                and args.get("profile_detail") in ("opposite_eye", "opposite_eye_change")):
            return self._review_opposite_eye(args, default_session)
        spec = self._request(args, default_session)
        service = self.service
        if self.ordinary_guidance and spec["op"] == "commit":
            known = self._ordinary_draft
            needed = self._selection_picture_roles()
            if (known is not None and known["ref"] == args["preview_ref"]
                    and needed <= known["signed_view_roles"]
                    and (not self.continuous_surface or known.get("decision_originals"))):
                spec["visible_lift_visual_confirmed"] = [known["ref"], known["geometry"]]
        if self.require_regional_visual_review and spec["op"] == "commit":
            identity = {"session_id": spec["session_id"], "preview_ref": spec["preview_ref"]}
            if not self._missing_regional_views(**identity):
                evidence = self._matching_regional_delivery(**identity)["identity"]
                spec["regional_visual_confirmed"] = {key: evidence[key] for key in
                    ("preview_ref", "selected_geometry_sha256", "evaluated_geometry_sha256")}
                spec["regional_visual_confirmed"]["review_ref"] = spec["review_ref"]
        if self.guided_actions and spec["op"] in {"bind", "preview", "commit", "revert"}:
            self.remember_observation(None)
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
            if self._reviewed_decision_enabled():
                spec["retry_incomplete_verification"] = True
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
        try:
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
                value = service.host.local_refine(spec)
                if self.guided_reference_catalogue is not None and value.get("status") in {"previewed","reverted","saved"}:
                    self._selected_reference = self._located_reference = None
                    self._selected_reference_request = None
                return value
        except Exception:
            if self.ordinary_guidance:
                self._ordinary_observation = None
            raise

    def _describe_reviewed_draft(self, value, images):
        roles = ("closeup_before", "closeup_preview", "portrait_before", "portrait_preview")
        photo_by_role = {row["role"]: row for row in images}
        originals = {row["role"]: row for row in value["originals_delivery"]["files"]}
        preview = value["preview_ref"]
        compact = {"preview_ref": preview, "base_geometry_sha256": value["base_geometry_sha256"],
                   "evaluated_geometry_sha256": value["evaluated_geometry_sha256"],
                   "preview_render_state_sha256": value["preview_render_state_sha256"], "required_roles": list(roles),
                   "pictures": [{**originals[role], "content_index": photo_by_role[role]["content_index"]}
                                for role in roles if role in originals],
                   "measured_effect": value.get("decision_evidence"),
                   "appearance": "Whether this exact draft looks better is unresolved until you compare the images.",
                   "geometry_review": "Review checks the fixed protection boundary, adjacent face orientation and contact."}
        if value["originals_delivery"]["status"] == "complete" and len(compact["pictures"]) == len(roles):
            key = sha256(json.dumps([self.session_id, preview, value["preview_render_state_sha256"],
                                     [originals[role]["sha256"] for role in roles]], separators=(",", ":")).encode()).hexdigest()
            ref = "reviewed-draft:" + key
            compact.update(decision_ref=ref, operation_id="decision-" + key[:32], choices={
                "retain_and_verify": self._action("decide_preview", preview_ref=preview, decision_ref=ref, decision="retain"),
                "revert_and_verify": self._action("decide_preview", preview_ref=preview, decision_ref=ref, decision="revert")})
        return {"reviewed_draft": compact, **value}

    def _verify_reviewed_save(self, evidence, operation, deadline, stages):
        from .local_refine_delivery import verify_delivery

        began = time.perf_counter_ns()
        try:
            if time.perf_counter_ns() >= deadline:
                raise TimeoutError("delivery_verification_deadline")
            result = verify_delivery({**self.spec, "operation_id": operation, "deadline_ns": deadline,
                                      "expected_selected_preview_ref": evidence["preview_ref"],
                                      "retry_incomplete_verification": True},
                                     self.reopen["blender_path"], self.reopen["blender_sha256"])
        except (TimeoutError, ValueError) as error:
            if str(error) != "delivery_verification_deadline":
                raise
            result = {"status": "saved", "saved": True, "verified": False, "reason": str(error)}
        stages["independent_reopen"] = {"wall_ns": time.perf_counter_ns() - began,
                                        "cache_hit": result.get("verification_cache_hit", False)}
        if result["status"] == "unknown":
            result["status"] = "verification_failed"
        actions = {"verify_saved": self._action("verify_delivery", operation_id=operation)} if not result["verified"] else {}
        return {**result, "operation_id": operation, "disk_copy_published": True,
                "preview_ref": evidence["preview_ref"], "decision_stages": stages,
                "originals": evidence["pictures"], "next_actions": actions}

    def _execute_reviewed_decision(self, args, default_session):
        from .local_refine_originals import verify_decision_files

        valid = {"op", "preview_ref", "decision_ref", "decision"}
        if (not self._reviewed_decision_enabled() or args.keys() - valid - {"session_id"} or not valid <= args.keys()
                or args.get("session_id", default_session) != self.session_id
                or any(type(args[key]) is not str for key in valid)
                or args["decision"] not in ("retain", "revert")):
            self._reject_reviewed_decision_arguments(args, default_session, valid)
        evidence = self._reviewed_decisions.get(args["decision_ref"])
        if evidence is None or args["preview_ref"] != evidence["preview_ref"]:
            raise ValueError("local_refine_reviewed_decision_reference_unknown_or_expired")
        service = self.service
        if not service.config.get("enabled", True) or service._read_source_identity()[0] is not None:
            raise ValueError("local_refine_source_identity_unverified")
        service._check_request_budget("before_local_refine_reviewed_decision")
        deadline = self._deadline()
        operation = evidence["operation_id"]
        root = Path(self.spec["output_root"])
        stages = {"native_host_requests": 0}
        if args["decision"] == "retain" and (root / ("lift-" + operation + ".json")).exists():
            return self._verify_reviewed_save(evidence, operation, deadline, stages)
        known = self._ordinary_draft
        if (known is None or known["ref"] != args["preview_ref"] or known["geometry"] != evidence["evaluated_geometry_sha256"]):
            raise ValueError("local_refine_reviewed_decision_draft_no_longer_current")
        verify_decision_files(root / "open_local_refine_images", evidence["pictures"])
        began = time.perf_counter_ns()
        with service.host.transaction():
            result = service.host.local_refine({**self.spec, "op": "decide_preview", "operation_id": operation,
                "preview_ref": args["preview_ref"], "decision": args["decision"], "deadline_ns": deadline,
                "decision_visual": [evidence["evaluated_geometry_sha256"], evidence["preview_render_state_sha256"]]})
        stages.update(native_host_requests=1, host_wall_ns=time.perf_counter_ns() - began, **result["native_stages"])
        if result["status"] == "saved":
            self._ordinary_result(result["save"], {"op": "commit", "operation_id": operation})
            self._selected_reference = self._located_reference = self._selected_reference_request = None
            verified = self._verify_reviewed_save(evidence, operation, deadline, stages)
            return {**verified, "review": result["review"], "save_receipt": result["save"]}
        if result["status"] == "reverted":
            self._ordinary_result(result, {"op": "revert"})
            self._selected_reference = self._located_reference = self._selected_reference_request = None
        return {**result, "decision_stages": stages, "originals": evidence["pictures"]}

    def _reject_reviewed_decision_arguments(self, args, default_session, required):
        from .local_refine_originals import verify_decision_files

        error = "local_refine_reviewed_decision_requires_explicit_current_choice"
        extra = args.keys() - required - {"session_id"}
        recovery = {"status": "unavailable", "native_read_requests": 0}
        fields = {"operation": "decide_preview", "writes": 0, "decision_argument_recovery": recovery}

        def refuse(reason):
            recovery["reason"] = reason
            raise GuidedBindError(error, fields)

        if not self._reviewed_decision_enabled():
            refuse("reviewed_decision_not_available_in_this_scope")
        if args.get("session_id", default_session) != self.session_id:
            refuse("decision_requires_its_original_session")
        if args.get("decision") not in ("retain", "revert"):
            refuse("explicit_retain_or_revert_required")
        if args["decision"] == "revert" and "delivery" in extra:
            refuse("save_delivery_field_conflicts_with_revert")
        if extra != {"delivery"} or args.get("delivery") != "save_copy_and_reopen":
            refuse("use_only_the_arguments_of_the_selected_operation")
        if any(type(args.get(key)) is not str for key in ("decision_ref", "preview_ref")):
            refuse("exact_current_draft_and_decision_references_required")
        published = self._reviewed_decisions.get(args["decision_ref"])
        known = self._ordinary_draft
        if published is None or known is None or published["preview_ref"] != args["preview_ref"] or (
                known["ref"], known["geometry"]) != (published["preview_ref"], published["evaluated_geometry_sha256"]):
            refuse("reviewed_draft_changed_or_not_published")
        action = published["choices"]["retain_and_verify"]
        supplied = {key: value for key, value in args.items() if key != "delivery"}
        if action["arguments"] != {"session_id": self.session_id, **supplied}:
            refuse("retain_choice_does_not_match_the_original_menu")
        service = self.service
        if not service.config.get("enabled", True) or service._read_source_identity()[0] is not None:
            refuse("current_source_unverified")
        root = Path(self.spec["output_root"])
        op_path = root / ("lift-" + published["operation_id"])
        if any(path.exists() or path.is_symlink() for path in (op_path.with_suffix(".json"), op_path.with_suffix(".blend"))):
            refuse("operation_already_wrote_or_needs_reconciliation_use_existing_verification")
        try:
            verify_decision_files(root / "open_local_refine_images", published["pictures"])
        except (OSError, ValueError):
            refuse("required_review_originals_missing_or_changed")
        service._check_request_budget("before_local_refine_decision_argument_check")
        visual = [published["evaluated_geometry_sha256"], published["preview_render_state_sha256"]]
        try:
            with service.host.transaction():
                recovery["native_read_requests"] = 1
                proof = service.host.local_refine({**self.spec, "op": "check_reviewed_draft",
                    "preview_ref": published["preview_ref"], "deadline_ns": self._deadline(), "decision_visual": visual})
        except (OSError, RuntimeError, ValueError):
            refuse("live_scene_or_reviewed_appearance_unverified")
        service._check_request_budget("before_local_refine_decision_argument_recovery_publication")
        if (proof.get("status"), proof.get("preview_ref"), proof.get("writes"),
                proof.get("evaluated_geometry_sha256"), proof.get("preview_render_state_sha256")) != (
                "current_reviewed_draft", published["preview_ref"], 0, *visual):
            refuse("live_scene_or_reviewed_appearance_unverified")
        recovery.update(status="same_draft_request_available", unexpected_field="delivery", preserved_choice="retain",
                        reason="delivery_is_only_for_commit", native_read_wall_ns=proof["native_wall_ns"],
                        guidance="The retain request did not execute. Send the exact current-menu request separately to retain.",
                        next_request=action)
        raise GuidedBindError(error, fields)

    def _execute_expression_observation(self,args,default_session):
        allowed = {"op","session_id","pictures"}
        if self.guided_reference_catalogue is not None and args["op"]=="diagnose_coarse_eye":
            allowed.add("relation_ref")
        if (args.keys()-allowed or args.get("session_id",default_session)!=self.session_id
                or args.get("pictures","none") not in ("none","overview")):
            extra_fields = args.keys() - allowed
            if (getattr(self, "_reference_continuations", False)
                    and extra_fields in ({"target"}, {"target", "preserve"})
                    and args.get("session_id", default_session) == self.session_id
                    and args.get("pictures", "none") in ("none", "overview")):
                from .local_refine_guided_reference import PROTECTION

                preserve = args.get("preserve", list(PROTECTION))
                if (type(preserve) is list and all(type(item) is str for item in preserve)
                        and sorted(preserve) == sorted(PROTECTION)):
                    raise GuidedBindError("local_refine_expression_observation_arguments_invalid",
                                          self._selected_target_read_guidance(args["op"], args["target"]))
            raise ValueError("local_refine_expression_observation_arguments_invalid")
        service = self.service
        if not service.config.get("enabled",True) or service._read_source_identity()[0] is not None:
            raise ValueError("local_refine_expression_source_identity_unverified")
        observation = self.spec["expression_repair"]["observation"]
        if args["op"] == "diagnose_visible_seam":
            job = {**args,**self.spec,"coarse_eye":observation,"pictures":args.get("pictures","none")}
        else:
            job = {**args,**self.spec,"coarse_eye":observation,"op":"plan_expression_geometry",
                   "pictures":args.get("pictures","none")}
        selecting = "relation_ref" in args
        if selecting:
            job["guided_relation"] = self._reference_for(args)
        with service.host.transaction():
            service._check_request_budget("before_local_refine_expression_observation")
            measured = service.host.local_refine({**job,"deadline_ns":self._deadline()})
        registration = measured.pop("_expression_registration",None)
        if registration is not None:
            if self.spec["registration"] and self.spec["registration"] != registration and not selecting:
                raise ValueError("local_refine_expression_active_registration_changed")
            self.spec["registration"] = registration
            self._located_reference = args.get("relation_ref")
            neutral = self.visual.get("neutral_studio",False)
            self.visual = measured.pop("_expression_visual")
            if neutral:
                self.visual["neutral_studio"] = True
            self.spec["visual"] = self.visual
        return measured

    def _reference_for(self,args):
        current = self._selected_reference
        if current is None or args["relation_ref"] != current["relation_ref"]:
            raise ValueError("guided_reference_relation_expired_repeat_comparison_on_current_original")
        return current

    def _selected_target_read_guidance(self, op, target):
        from .local_refine_guided_reference import COMPARE, GALLERY, PROTECTION, catalogue, request, resolve_regions

        fields = {
            "operation": op, "writes": 0, "geometry_edit_authorized": False,
            "selection_needed": ["historical original and corresponding location", "comparison feature"],
            "guidance": "This observation does not accept target. To measure the location you selected, "
                        "use compare_reference with your current location and a separately chosen historical "
                        "location. Point pairs use exact image_refs, a feature and the registered protection.",
        }
        # Reuse the ordinary coordinate grammar to describe the rejected target.
        # The duplicate target here is validation only, not a reference selection.
        try:
            point = {"op": COMPARE, "target": target, "reference": target,
                     "feature": "cheekward_slope", "preserve": list(PROTECTION)}
            picked, _ = request(point, self.session_id, self.session_id, True)
            selected, _ = resolve_regions(picked, self.guided_reference_catalogue)
            current = selected["target"]
            ref = current["image_ref"]
            if catalogue(self.guided_reference_catalogue)[ref]["source"] == "current":
                fields["caller_selected_current"] = current
                if ref not in self._guidance_images_issued:
                    fields["next_actions"] = {"read_selected_current_original": self._action(GALLERY, image_refs=[ref])}
        except ValueError:
            return fields
        return fields

    def _require_selected_originals(self, args):
        from .local_refine_guided_reference import GALLERY, catalogue

        pair = list(dict.fromkeys(args[role]["image_ref"] for role in ("target", "reference")))
        missing = [ref for ref in pair if ref not in self._guidance_images_issued]
        if not missing:
            return
        reason = "guided_reference_read_exact_original_images_first"
        if getattr(self, "_reference_continuations", False) and set(pair) <= catalogue(self.guided_reference_catalogue).keys():
            retry = {**args, "session_id": self.session_id}
            raise GuidedBindError(reason, {
                "operation": args["op"], "writes": 0, "geometry_edit_authorized": False,
                "next_actions": {
                    "read_missing_originals": self._action(GALLERY, image_refs=missing),
                    "retry_after_originals": {"tool": "human_eye_local_refine", "arguments": retry},
                },
                "continuation": "Read the exact missing originals, then repeat your selected request unchanged. "
                                "Preparation, if chosen in the authorized edit phase, does not make a stroke.",
            })
        raise ValueError(reason)

    def _observation_continuation(self, result, points, correspondence):
        context = result.get("selection_context", {})
        strengths = self._reference_trial_strengths()
        can_offer = (strengths and not context.get("active_preview_ref")
                     and context.get("trial_attempts_remaining") != 0)
        records, pending = [], {}
        for point in points:
            visible = {key: value for key, value in point.items() if key not in {"binding", "target_world"}}
            records.append(visible)
            if can_offer and point["transfer"] == "supported":
                ref = "observation-trial:" + token_hex(16)
                visible["next_request"] = {**self._action("prepare_reference_trial", observation_ref=ref),
                                           "choose_strength": list(strengths)}
                pending[ref] = point
            elif not can_offer and point["transfer"] == "supported":
                visible["next_step"] = "Report the observation or review the existing draft. No new trial is offered."
            elif (self.point_reinspection is not None and point["target_unverified"] in (
                    "outside_registered_oblique_frame", "oblique_first_surface_differs",
                    "oblique_first_native_face_differs", "oblique_grazing_or_backfacing")):
                visible["current_surface_only_reinspection"] = self._action(
                    "reinspect_reference_point", target=point["selection"]["target"])
        has_choice = bool(pending)
        state = "point_evidence_available" if has_choice else "observe_or_retain"
        if correspondence:
            reason = correspondence
        elif has_choice:
            reason = ("These are separately verified material pairs. Choose one and an allowed strength only once "
                      "the user requests a trial. Preparation rechecks the scene and moves no points.")
        elif records:
            reason = "See each candidate's measured facts and missing evidence. Keep the current surface."
        else:
            reason = "No sampled same-material displacement supports proposing a point in this observation."
        brief = {"state": state, "reason": reason, "writes": 0, "geometry_edit_authorized": False,
                 "candidates": records}
        return {"observation_to_trial": brief, **result, "_observation_trial_choices": pending}

    def _resolve_observation_preparation(self, args, default, strengths):
        from .local_refine_guided_reference import preparation_request

        if (not self.spec["guided_reference"].get("observation_to_trial")
                or args.keys() - {"op", "session_id", "observation_ref", "strength"}):
            raise ValueError("guided_reference_observation_use_only_one_selected_reference")
        if args.get("session_id", default) != self.session_id:
            raise ValueError("guided_reference_session_mismatch")
        if args.get("strength") not in strengths:
            raise ValueError("guided_reference_preparation_requires_explicit_authorized_strength")
        ref = args["observation_ref"]
        observation = self._reference_observations.get(ref) if type(ref) is str else None
        if observation is None:
            raise ValueError("guided_reference_observation_unknown_or_expired_select_current_evidence")
        selection = preparation_request({**observation["selection"], "op": args["op"],
                                         "session_id": self.session_id, "strength": args["strength"]},
                                        self.session_id, default, strengths)
        binding = {key: observation[key] for key in ("binding", "target_triangle", "target_world")}
        return selection, binding

    def finish_observation_trial_delivery(self, pending):
        if pending:
            self.service._check_request_budget("before_observation_trial_choice_publication")
            self._reference_observations.update(pending)
            for ref in list(self._reference_observations)[:-16]:
                del self._reference_observations[ref]

    def _selected_preparation_options(self, result, args, relation):
        if not getattr(self, "_reference_continuations", False) or relation is None:
            return
        from .local_refine_guided_reference import PREPARE

        context = result.get("selection_context", {})
        if (context.get("active_preview_ref") or context.get("trial_attempts_remaining", 0) == 0
                or context.get("bound_scope_ref") and context["bound_scope_ref"] != relation["bound_scope_ref"]):
            return
        if strengths := self._reference_trial_strengths():
            chosen = {key: args[key] for key in ("target", "reference", "feature", "preserve")}
            result["next_actions"]["prepare_with_confirmed_strength"] = [
                self._action(PREPARE, strength=strength, **chosen) for strength in strengths
            ]
            result["preparation_conditions"] = (
                "These requests use your exact current/reference points and registered protection. "
                "Choose an allowed strength after the user permits a trial. Preparation moves no geometry. "
                "The separate preview and draft decision still require explicit requests."
            )

    def _execute_guided_reference(self,args,default_session):
        from .local_refine_guided_reference import COMPARE, GuidedImageChoice, is_regional, request, resolve_regions

        args, _ = request(args,self.session_id,default_session,self.spec["guided_reference"]["allow_selection"])
        compare = args["op"]==COMPARE
        regional = compare and is_regional(args)
        if regional:
            try:
                args, originals = resolve_regions(args,self.guided_reference_catalogue)
            except GuidedImageChoice as exc:
                return {"status":"unknown","reason":"choose_registered_source_view","role":exc.role,
                        "image_choices":exc.choices,"writes":0,"geometry_edit_authorized":False}
        elif compare:
            self._require_selected_originals(args)
        service = self.service
        if not service.config.get("enabled",True) or service._read_source_identity()[0] is not None:
            raise ValueError("guided_reference_service_source_identity_unverified")
        with service.host.transaction():
            service._check_request_budget("before_guided_reference_read")
            result = service.host.local_refine({**args,**self.spec,"deadline_ns":self._deadline()})
        relation = result.pop("_relation",None)
        if regional:
            result["_guided_original_refs"] = originals
            strengths = self._reference_trial_strengths()
            if strengths and not self.spec["guided_reference"].get("observation_to_trial"):
                for choice in result.get("next_actions",{}).values():
                    if point := choice.get("compare_these_points_if_selected"):
                        choice["prepare_trial_if_selected"] = {
                            **point,"arguments":{**point["arguments"],"op":"prepare_reference_trial"},
                            "choose_strength":list(strengths)}
        elif compare:
            if not self.spec["guided_reference"].get("observation_to_trial"):
                self._selected_preparation_options(result, args, relation)
            result["_guided_point_delivery"] = (relation,args)
        if "_observation_points" in result:
            points = result.pop("_observation_points")
            result = self._observation_continuation(result, points, result.pop("_observation_correspondence", None))
        return result

    def _reference_trial_strengths(self):
        expression = self.spec.get("expression_repair",{})
        if (self.spec.get("guided_reference",{}).get("allow_selection")
                and self.spec.get("eye_damage_discrimination")
                and expression.get("method")=="same_side_continuous" and expression.get("same_side_history")):
            return tuple(self.spec.get("trial_limits",{}).get("strengths",()))
        return ()

    def _execute_reference_preparation(self,args,default_session):
        from .local_refine_guided_reference import preparation_request

        if not (strengths := self._reference_trial_strengths()):
            raise ValueError("guided_reference_preparation_requires_editable_selected_history")
        binding = None
        if "observation_ref" in args:
            requested, binding = self._resolve_observation_preparation(args, default_session, strengths)
        else:
            requested = preparation_request(args,self.session_id,default_session,strengths)
        self._require_selected_originals(requested)
        service = self.service
        if not service.config.get("enabled",True) or service._read_source_identity()[0] is not None:
            raise ValueError("guided_reference_service_source_identity_unverified")
        service._check_request_budget("before_guided_reference_preparation")
        began = time.perf_counter_ns()
        result = service.host.local_refine({**requested, **self.spec, "deadline_ns": self._deadline(),
                                           **({"observation_trial_binding": binding} if binding else {})})
        if binding and result["status"] == "prepared":
            result["selected_observation_ref"] = args["observation_ref"]
        return {**result,"preparation":{**result["preparation"],"connector_host_roundtrip_ns":time.perf_counter_ns()-began}}

    def finish_reference_preparation(self,value,prepared):
        self.service._check_request_budget("before_guided_reference_preparation_publication")
        self.spec["registration"] = prepared["registration"]
        self.visual = self.spec["visual"] = prepared["visual"]
        self._selected_reference = prepared["relation"]
        self._selected_reference_request = prepared["point_request"]
        self._located_reference = None
        self._ordinary_scope = (value["scope_ref"],value["source_region"]["region_ref"])

    def finish_guided_reference_delivery(self,value,pending):
        status = value.get("status")
        if status in ("gallery_ready","regional_reference_compared"):
            self.service._check_request_budget("before_guided_reference_image_publication")
            records = value["images"] if status=="gallery_ready" else value["originals"]
            self._guidance_images_issued.update(row["image_ref"] for row in records
                                               if row.get("content_index") is not None)
        elif pending is not None:
            self.service._check_request_budget("before_guided_reference_point_publication")
            relation, args = pending
            self._selected_reference = relation
            self._selected_reference_request = {**args,"session_id":self.session_id} if relation is not None else None

    def _execute_shading(self, args, default_session):
        from .local_refine_shading_config import request

        args = request(args,default_session,self.session_id,automatic="automatic" in self.spec["eye_shading"])
        service = self.service
        if not service.config.get("enabled", True):
            raise ValueError("local_refine_service_disabled")
        rejected, _ = service._read_source_identity()
        if rejected is not None:
            raise ValueError("local_refine_source_identity_unverified")
        spec = {**args, **self.spec}
        if args["op"] == "verify_delivery":
            from .local_refine_delivery import verify_delivery

            deadline = self._deadline()
            return verify_delivery({**spec, "deadline_ns": deadline},
                                   self.reopen["blender_path"], self.reopen["blender_sha256"])
        with service.host.transaction():
            service._check_request_budget("before_local_refine_shading")
            if args["op"] == "assess_shading" and "region_ref" in args:
                capture = service.host.capture_scene()
                binding = source_binding(capture)
                validate_region_ref(capture, spec["region_ref"], service._check_request_budget, _binding=binding)
                if binding["capture_state"] is None:
                    raise ValueError("local_refine_current_capture_generation_required")
                spec["capture_revision"] = capture["revision"]
            if args["op"] in ("commit", "review"):
                spec["shading_published"] = self._shading_published
            return service.host.local_refine({**spec, "deadline_ns": self._deadline()})

    def record_shading_publication(self, args, default_session, result):
        if args.get("op") != "view_preview" or args.get("session_id", default_session) != self.session_id:
            return
        content = result.get("content")
        if not content or content[0].get("type") != "text":
            return
        public = json.loads(content[0]["text"])
        if public.get("status") != "preview_view" or public.get("preview_ref") != args.get("preview_ref"):
            return
        if public.get("view_set") not in ("detail", "complete", "closeup", "decision"):
            return
        tag = [public["preview_ref"], public["preview_render_state_sha256"]]
        if self._shading_published is None or self._shading_published["tag"] != tag:
            self._shading_published = {"tag": tag, "views": []}
        rows = public["images"]
        if len(content) == 1 + len(rows) and all(block.get("type") == "image" for block in content[1:]):
            self._shading_published["views"] = sorted(set(self._shading_published["views"]) |
                                                      {row["view"] for row in rows})
            if public["view_set"] == "decision":
                self._shading_published["decision_originals"] = public["originals_delivery"]["status"] == "complete"
