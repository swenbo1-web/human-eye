"""Production entry for a locally authorized regional modeling diagnostic."""

from copy import deepcopy
from hashlib import file_digest
from pathlib import Path
from time import perf_counter_ns

from .local_refine import TOKEN, _inside


TOOL_NAME = "human_eye_regional_modeling"
MODULES = {"face": "regional_face065", "sock": "regional_sock065", "fold": "regional_fold065"}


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
        service.host.enable_regional_modeling(tuple(sorted({MODULES[case["kind"]] for case in cases.values()})))

    @staticmethod
    def _valid_case(name, case):
        return (type(name) is str and TOKEN.fullmatch(name) and type(case) is dict
                and case.keys() == {"kind", "object_name", "settings"} and type(case["kind"]) is str
                and case["kind"] in MODULES and type(case["object_name"]) is str
                and 0 < len(case["object_name"]) <= 128 and type(case["settings"]) is dict)

    def tool_schema(self):
        return {"name": TOOL_NAME,
                "description": ("Read a configured broad modeling region in the current Blender scene. "
                                "Returns localized candidates, evidence for the source layer, and what remains "
                                "uncertain before any geometry edit."),
                "inputSchema": {"type": "object", "required": ["session_id", "case_id"], "additionalProperties": False,
                                "properties": {"session_id": {"const": self.session_id},
                                               "case_id": {"enum": list(self.cases)}}}}

    def diagnose(self, session_id, case_id):
        if session_id != self.session_id or type(case_id) is not str or case_id not in self.cases:
            raise ValueError("regional_modeling_case_or_session_not_authorized")
        service = self.service
        if not service.config.get("enabled", True):
            raise ValueError("regional_modeling_live_service_disabled")
        with service.host.transaction():
            remaining = service._check_request_budget("before_regional_modeling_capture")
            timeout = service.host.timeout_s
            seconds = min(timeout, remaining) if remaining is not None else timeout
            spec = {"op": "regional_modeling_diagnose", "case": self.cases[case_id], "case_id": case_id,
                    "deadline_ns": perf_counter_ns() + int(seconds * 1e9), **self.source}
            result = service.host.local_refine(spec)
            service._check_request_budget("before_regional_modeling_result")
            return result
