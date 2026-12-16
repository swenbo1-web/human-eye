"""Production entry for a locally authorized regional modeling diagnostic."""

from copy import deepcopy
from hashlib import file_digest
from pathlib import Path
from time import perf_counter_ns

from .local_refine import TOKEN, _inside


TOOL_NAME = "human_eye_regional_modeling"
MODULES = {"face": "regional_face065", "sock": "regional_sock065", "fold": "regional_fold065",
           "face_observation": "regional_face_observation"}


class RegionalModeling:
    def __init__(self, service, config):
        required = {"workspace", "input_blend", "input_sha256", "output_root", "session_id", "cases"}
        if not service.production_mode or type(config) is not dict or config.keys() != required:
            raise ValueError("regional_modeling_requires_trusted_live_configuration")
        workspace = Path(config["workspace"]).resolve(strict=True)
        if not service.config_path.is_relative_to(workspace):
            raise ValueError("regional_modeling_config_outside_owned_workspace")
        source = _inside(config["input_blend"], workspace)
        output = _inside(config["output_root"], workspace)
        if source.suffix != ".blend" or not source.is_file() or not output.is_dir() or source.is_relative_to(output):
            raise ValueError("regional_modeling_requires_separate_input_and_output")
        with source.open("rb") as stream:
            input_digest = file_digest(stream, "sha256").hexdigest()
        if input_digest != config["input_sha256"]:
            raise ValueError("regional_modeling_armed_input_digest_mismatch")
        session = config["session_id"]
        cases = config["cases"]
        if (type(session) is not str or not TOKEN.fullmatch(session) or type(cases) is not dict
                or not 1 <= len(cases) <= 8 or not all(self._valid_case(name, case) for name, case in cases.items())):
            raise ValueError("regional_modeling_invalid_cases_or_session")
        self.service = service
        self.session_id = session
        self.cases = deepcopy(cases)
        self.source = {"armed_input": str(source), "expected_input_sha256": input_digest, "output_root": str(output)}
        self.workspace = workspace
        if any(case["kind"] == "face_observation" for case in cases.values()):
            from .regional_photo_delivery import validate_photos

            for case in self.cases.values():
                if case["kind"] == "face_observation":
                    validate_photos(case["settings"], workspace)
        service.host.enable_regional_modeling(tuple(sorted({MODULES[case["kind"]] for case in cases.values()})))

    @staticmethod
    def _valid_case(name, case):
        return (type(name) is str and TOKEN.fullmatch(name) and type(case) is dict
                and case.keys() == {"kind", "object_name", "settings"} and type(case["kind"]) is str
                and case["kind"] in MODULES and type(case["object_name"]) is str
                and 0 < len(case["object_name"]) <= 128 and type(case["settings"]) is dict)

    def tool_schema(self):
        schema = {"name": TOOL_NAME,
                "description": ("Read a configured broad modeling region in the current Blender scene. "
                                "Returns localized candidates, evidence for the source layer, and what remains "
                                "uncertain before any geometry edit. Use response_detail=full for every ranked witness."),
                "inputSchema": {"type": "object", "required": ["session_id", "case_id"], "additionalProperties": False,
                                "properties": {"session_id": {"const": self.session_id},
                                               "case_id": {"enum": list(self.cases)},
                                               "response_detail": {"enum": ["brief", "full"], "default": "brief"}}}}
        if any(case["kind"] == "face_observation" for case in self.cases.values()):
            schema["description"] = ("Read source-bound full-face evidence from the current Blender subject. "
                                     "The front view returns one original photo. After an initial review, use evidence "
                                     "for angled and neutral photos and optional native surface checks at nominated points. "
                                     "Coordinates are fractions of the front image from its upper-left corner. Read only.")
            schema["inputSchema"]["properties"]["observation"] = {
                "type": "object", "additionalProperties": False, "required": ["view"],
                "properties": {"view": {"enum": ["front", "evidence"]},
                               "points": {"type": "array", "minItems": 1, "maxItems": 2,
                                          "items": {"type": "array", "minItems": 2, "maxItems": 2,
                                                    "items": {"type": "number", "minimum": 0, "exclusiveMaximum": 1}}}}}
        return schema

    def diagnose(self, session_id, case_id, response_detail, observation=None):
        if session_id != self.session_id or type(case_id) is not str or case_id not in self.cases:
            raise ValueError("regional_modeling_case_or_session_not_authorized")
        if response_detail not in ("brief", "full"):
            raise ValueError("regional_modeling_unknown_response_detail")
        service = self.service
        case = self.cases[case_id]
        if case["kind"] == "face_observation":
            from .regional_photo_delivery import build_delivery, parse_observation

            observation = parse_observation(observation)
            # Only source identity and camera numbers cross to Blender. It never receives picture paths.
            case = {**case, "settings": {key: value for key, value in case["settings"].items() if key != "photos"}}
        elif observation is not None:
            raise ValueError("regional_modeling_observation_kind_not_supported")
        if not service.config.get("enabled", True):
            raise ValueError("regional_modeling_live_service_disabled")
        with service.host.transaction():
            remaining = service._check_request_budget("before_regional_modeling_capture")
            timeout = service.host.timeout_s
            seconds = min(timeout, remaining) if remaining is not None else timeout
            spec = {"op": "regional_modeling_diagnose", "case": case, "case_id": case_id,
                    "deadline_ns": perf_counter_ns() + int(seconds * 1e9), **self.source}
            if observation is not None:
                spec["observation"] = observation
            result = service.host.local_refine(spec)
            if observation is not None:
                result.update(build_delivery(self.cases[case_id]["settings"]["photos"], self.workspace, observation))
            service._check_request_budget("before_regional_modeling_result")
            return result if observation is not None or response_detail == "full" else self._brief(result, case["kind"])

    @staticmethod
    def _brief(value, kind):
        result = dict(value)
        if kind == "sock":
            rows = result["geometric_boundary_candidates"]
            result["geometric_boundary_candidates"] = [
                {key: column for key, column in row.items()
                 if key not in {"native_incident_triangles", "exact_position_cluster_rows"}}
                for row in rows[:6]
            ]
            result["omitted_boundary_candidates"] = len(rows[6:])
            result.pop("split_edge_samples", None)
        elif kind == "fold":
            result["both_knees"] = {
                side: {**knee, "candidates": knee["candidates"][:3], "omitted_candidates": len(knee["candidates"][3:])}
                for side, knee in result["both_knees"].items()
            }
        elif kind == "face":
            result["omitted_candidates"] = len(result["candidates"][4:])
            result["candidates"] = result["candidates"][:4]
            result.pop("angle_exclusion_examples", None)
        return result
