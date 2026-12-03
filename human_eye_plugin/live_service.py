"""Cross-process live Blender service shared by command hooks and MCP tools."""
from __future__ import annotations

import base64
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from dataclasses import replace
import copy
from fractions import Fraction
from functools import wraps, partial
import hashlib
import io
import json
import math
import os
from pathlib import Path
import stat
import time
import uuid

import numpy as np

from .agent_hooks import _atomic_write, _path, _read_object, _state_lock, StateLockTimeoutError
from .auto_router import _validated_scene, _ValidatedObservation, _trace_span, _trace_annotate as annotate
from .host_runtime import GuardedHostRuntime, _bound_goal, _goal_fields, _capability_rejection
from .scene_rendering import RenderWorkLimitError, render_scene_canvas
from .runtime_identity import IMPLEMENTATION_REVISION, runtime_identity, validate_expected_identity, check_source_drift, check_task_source
from .telemetry import best_effort_trace, current_trace, set_image_request, record_image_artifact
from .result_contract import scoped_result
from .query_policy import validate_query
from .native_observation import (validate_native_capabilities, validate_readonly_observation)
from .prompt_pairing import resolve_prompt_pair
from .scene_capabilities import build_scene_capabilities
from .request_context import (validate_task_context, bind_task_context, trace_task_context,
                              validate_scene_delta_request)
from human_eye_hook import write_audit_event

span = partial(_trace_span, source_name='live_service')
_IMAGE_UNSPECIFIED = object()
_REQUEST_BUDGET = ContextVar('human_eye_live_request_budget', default=None)
_STATE_WRITE_BUFFER_LIMIT = 512 * 1024
_STATE_COMPARE_STREAM_CHUNKS = 2048
_REQUEST_BUDGET_SCOPE = 'cooperative_service_entry_through_mcp_prewrite_checkpoints'

# An optional visual adjunct can be unavailable without suppressing the
# original analysis. Unexpected host, renderer and deadline errors still fail.
_NATIVE_FIRST_LOOK_REFUSALS = frozenset({
    'native_first_look_scene_changed',
    'native_appearance_canvas_budget',
    'native_appearance_display_unproved',
    'native_appearance_evaluated_visibility_unsupported',
    'native_appearance_geometry_budget',
    'native_appearance_image_pipeline_unsupported',
    'native_appearance_material_output_unsupported',
    'native_appearance_material_surface_unsupported',
    'native_appearance_material_unsupported',
    'native_appearance_non_mesh_render_source_unsupported',
    'native_appearance_opacity_unproved',
    'native_appearance_orthographic_rgb_camera_required',
    'native_appearance_render_configuration_unsupported',
    'native_appearance_render_display_disagrees',
    'native_appearance_scene_changed_during_render',
    'native_appearance_single_sided_material_unsupported',
    'native_appearance_single_view_layer_required',
    'native_appearance_versioned_source_required',
    'native_appearance_volume_or_displacement_unsupported',
    'native_appearance_world_volume_unsupported',
})

_WHOLE_SHAPE_FIRST_LOOK_GRID_REFUSALS = frozenset({
    'unusually_wide_subject_outside_registered_scan_budget',
    'whole_shape_grid_budget',
    'whole_shape_grid_precision_unavailable',
})

_WHOLE_SHAPE_FIRST_LOOK_REFUSALS = _WHOLE_SHAPE_FIRST_LOOK_GRID_REFUSALS | frozenset({
    'whole_shape_first_look_scene_changed',
    'whole_shape_current_display_source_unavailable',
    'whole_shape_current_invalidation_unavailable',
    'whole_shape_visible_mesh_budget',
    'whole_shape_direct_source_unavailable',
    'whole_shape_evaluated_topology_unbound',
    'whole_shape_primary_geometry_budget',
    'whole_shape_native_source_rows_do_not_match',
    'whole_shape_nonfinite_world_points',
    'whole_shape_observation_deadline',
    'invalid_primary_scene_extent',
})


def _same_first_look_source(expected, reply, current):
    from .read_context import capture_key

    start = capture_key(expected)
    before = capture_key({'capture_state': reply['capture_state_before']})
    after = capture_key(current)
    # The stock render can advance the resident revision as Blender updates
    # its depsgraph. The raw ordered meshes, display and document stay exact.
    return (start is not None and before is not None and after is not None
        and start[:2] == before[:2] == after[:2]
        and start[3] == before[3] == after[3] and start[2] <= before[2] <= after[2]
        and expected.keys() == current.keys()
        and all(value == current[key] for key, value in expected.items() if key != 'capture_state'))


def _whole_shape_first_look_digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                         allow_nan=False).encode('utf8')
    return hashlib.sha256(encoded).hexdigest()


def _whole_shape_first_look_anchor(captured):
    from .read_context import capture_key

    digest = _whole_shape_first_look_digest
    token = capture_key(captured)
    identity, display = (captured.get(key) or {} for key in ('host_identity', 'display_snapshot'))
    if (token is None or token[3] != digest(['scene'])
            or type(identity) is not dict or type(display) is not dict
            or identity.get('capture_scope') != 'complete_scene_meshes'
            or captured.get('capture_scope', 'complete_scene_meshes') != 'complete_scene_meshes'
            or type(identity.get('document_epoch')) is not str
            or type(identity.get('object_instances')) is not dict
            or display.get('status') != 'captured'
            or display.get('sha256') != digest({key: field for key, field in display.items() if key != 'sha256'})):
        return None
    return {'capture_state': captured['capture_state'], 'document_epoch': identity['document_epoch'],
            'object_instances_sha256': digest(identity['object_instances']), 'display_sha256': display['sha256']}


def _compact_whole_shape_first_look(captured, reply, anchor, public):
    from .read_context import capture_key

    binding = reply['binding']
    generation = capture_key(binding)
    if (reply.get('_first_look_source') != anchor or generation is None
            or generation[:3] != capture_key(captured)[:3]
            or binding.get('scope') != 'whole_shape_visible_meshes'
            or binding.get('document_epoch') != anchor['document_epoch']
            or binding.get('display_sha256') != anchor['display_sha256']):
        raise ValueError('whole_shape_first_look_unbound_reply')
    candidates = reply['candidates']
    if (type(candidates) is not list or len(candidates) > 4
            or _whole_shape_first_look_digest(candidates) != reply.get('_first_look_regions_sha256')):
        raise ValueError('whole_shape_first_look_invalid_candidates')
    if reply['status'] == 'unknown' and not candidates and reply.get('reason') == 'principal_whole_subject_ambiguous':
        return {**public, 'reason': reply['reason']}
    if reply['status'] != 'observed_whole_subject':
        raise ValueError('whole_shape_first_look_invalid_reply_status')
    object_id, instance = reply['source_object_id'], reply['source_uid']
    instances = captured['host_identity']['object_instances']
    subject = next((row for row in captured['meshes'] if row['object_id'] == object_id), None)
    if (subject is None or instances.get(object_id) != instance or type(instance) is not str
            or subject['name'] != reply['source_object']):
        raise ValueError('whole_shape_first_look_source_instance_mismatch')
    scale = reply['scene_units_to_m']
    if type(scale) not in (int, float) or not math.isfinite(scale) or scale <= 0:
        raise ValueError('whole_shape_first_look_source_unit_mismatch')
    rows = []
    seen = set()
    for region in candidates:
        reference = region['evidence_ref']
        validate_query({'mode': 'whole_shape_observe', 'evidence_ref': reference})
        witness = region['witnesses'][0]
        yaw, pixel, triangle = (witness[field] for field in ('yaw', 'pixel_rc', 'triangle'))
        view = reply['registered_views'][str(yaw)]
        point = [position * scale for position in witness['xyz_world']]
        if (reference in seen or type(region['kind']) is not str
                or region['status'] not in ('suggested_review', 'insufficient_multiview_support')
                or witness['status'] != 'verified_visible_native_surface'
                or witness['source_object_id'] != object_id or witness['source_uid'] != instance
                or type(yaw) is not int or view['yaw_degrees'] != yaw
                or type(pixel) is not list or len(pixel) != 2
                or any(type(i) is not int or not 0 <= i < view[dim] for i, dim in zip(pixel, ('height', 'width')))
                or type(triangle) is not int or not 0 <= triangle < len(subject['faces'])
                or list(subject['faces'][triangle]) != witness['vertices']
                or len(point) != 3 or not all(math.isfinite(position) for position in point)):
            raise ValueError('whole_shape_first_look_invalid_witness')
        seen.add(reference)
        rows.append({'kind': region['kind'], 'status': region['status'], 'evidence_ref': reference,
                     'first_surface': {'yaw': yaw, 'pixel_rc': pixel, 'source_triangle_index': triangle,
                                       'point_world_m': point}})
    coverage = {yaw: {key: view[key] for key in ('visible_cells', 'blocked_cells', 'unknown_cells')}
                for yaw, view in reply['coverage'].items()}
    return {**public, 'status': reply['status'],
            'subject': {'object_id': object_id, 'name': subject['name'], 'instance_id': instance},
            'candidates': rows, 'coverage': coverage,
            'reported_unresolved_regions': len(reply['visibility_unknown_regions']),
            'source': {'scene_revision': captured['revision'], 'display_sha256': anchor['display_sha256'],
                       'document_epoch': anchor['document_epoch']},
            'region_followup': {'query_mode': 'whole_shape_observe',
                                'evidence_ref': 'Use a listed reference in query.evidence_ref.',
                                'include_image': 'false for complete evidence; true for current close-up.'}}

_DIAGNOSTIC_MANIFEST_LIMIT = 64
_DIAGNOSTIC_MANIFEST_BYTES = 256 * 1024


def _state_json_matches(encoded, previous, *, checkpoint=None):
    """Exact ASCII JSON equality without joining a second large document.

    Token-heavy states retain the C encoder after a bounded streaming probe.
    Even after a mismatch, finish validating the old JSON (or fall back) so a
    trailing nonfinite/unsupported/cyclic value cannot turn into a quiet write.
    Individual encoder string tokens can still be large; this is not an
    all-input constant-memory guarantee.
    """
    if len(encoded) <= _STATE_WRITE_BUFFER_LIMIT:
        return encoded == json.dumps(previous, ensure_ascii=True, allow_nan=False)
    with span('state.persist.compare_stream', kind='encoding'):
        encoder = json.JSONEncoder(ensure_ascii=True, allow_nan=False)
        offset, matches = 0, True
        for index, chunk in enumerate(encoder.iterencode(previous)):
            if checkpoint is not None and index % 16 == 0:
                checkpoint()
            if index >= _STATE_COMPARE_STREAM_CHUNKS:
                with span('state.persist.compare_fallback', kind='encoding'):
                    return encoded == json.dumps(previous, ensure_ascii=True, allow_nan=False)
            if matches:
                matches = encoded.startswith(chunk, offset)
                offset += len(chunk)
            # Do not retain the caller's reference while requesting the next
            # chunk; no prefix slice or list of old chunks is constructed.
            del chunk
        return matches and offset == len(encoded)


def _request_error_fields(error=None):
    saved = getattr(error, '_human_eye_request_fields', None)
    if saved is not None:
        return copy.deepcopy(saved)
    request = _REQUEST_BUDGET.get()
    if request is None:
        return {}
    writes = request['state_writes']
    submitted = request['submitted']
    execution = request['execution'] or {
        'executed': None if submitted else False, 'verified': False,
        'execution_verified': False,
        'execution_status': 'execution_uncertain' if submitted else 'not_executed',
        'host_mutation_started': None if submitted else False}
    return {**execution, 'allow_action': False, 'execution_authority': False,
        'retry_authorized': False,
        'connector_state_write_attempted': writes['attempts'] > 0,
        'connector_state_write_committed': (True if writes['commits'] else
            None if writes['unknowns'] else False),
        'connector_state_write_status': writes['last_status'],
        'connector_state_write_attempts': writes['attempts'],
        'connector_state_write_commits': writes['commits'],
        'connector_state_write_unknown': writes['unknowns'] > 0,
        'state_write_scope': 'connector_state_json_not_audit_or_lock_sidecars'}


class RequestBudgetError(ValueError):
    """A cooperative deadline refusal retaining completed or uncertain effects."""

    def __init__(self, kind, stage):
        if kind not in {'busy', 'expired'}:
            raise ValueError('Invalid request budget error kind')
        self.code = 'live_request_' + kind
        self.diagnostic = {
            'status': kind, 'code': self.code, 'reason_codes': [self.code],
            'budget_stage': stage,
            'budget_scope': _REQUEST_BUDGET_SCOPE,
            **_request_error_fields(),
        }
        super().__init__('[' + self.code + '] Local request budget exhausted at ' + stage)

    def to_error_fields(self):
        return {**copy.deepcopy(self.diagnostic), **_request_error_fields(self)}


class StateBindingError(ValueError):
    """A preserved binding refusal, with non-authorizing recovery guidance."""

    code = 'state_configuration_binding_mismatch'

    def __init__(self, classification, *, disk_configuration='unavailable', manifest=None):
        self.reason_codes = [self.code, classification]
        action, message = {
            'stale_configuration_snapshot': (
                'restart_and_revalidate_current_configuration',
                'This process holds an older connector configuration; the current on-disk '
                'configuration matches the persisted state. Restart with the reviewed current '
                'configuration, then revalidate state and pending-operation health.'),
            'known_uncommitted_activation_fence': (
                'operator_recovery_from_activation_records',
                'Persisted connector state matches an unfinished activation fence. Preserve '
                'the activation backups and operation journal for operator recovery; '
                'restarting does not remove this fence.'),
            'state_binding_cause_unconfirmed': (
                'review_configuration_state_and_activation_records',
                'Persisted connector state does not match this process configuration. '
                'Preserve the state, operation journal and activation backups; review the '
                'configuration binding before proceeding. A restart alone is not a general repair.'),
        }[classification]
        self.recovery = {
            'classification': classification, 'action': action,
            'preserve_state_and_journal': True, 'preserve_activation_backups': True,
            'restart_alone_is_sufficient': False, 'execution_authority': False,
            'disk_configuration': disk_configuration,
        }
        if manifest is not None:
            self.recovery['matching_activation_record'] = copy.deepcopy(manifest)
        self.diagnostic = {'code': self.code, 'reason_codes': list(self.reason_codes),
                           'recovery': copy.deepcopy(self.recovery)}
        super().__init__('[' + self.code + '] ' + message)

    def to_error_fields(self):
        return copy.deepcopy(self.diagnostic)


def _diagnostic_object(raw):
    """Reject ambiguous records rather than guessing an activation history."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate diagnostic JSON key')
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Non-finite diagnostic JSON value')
    result = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique, parse_constant=invalid)
    json.dumps(result, allow_nan=False)  # Includes exponent-overflow rejection.
    if not isinstance(result, dict):
        raise ValueError('Diagnostic JSON must be an object')
    return result


def _plain_diagnostic_path(path):
    """Diagnostic discovery never follows symlink/junction backup entries."""
    attributes = path.lstat()
    return not (stat.S_ISLNK(attributes.st_mode)
                or getattr(attributes, 'st_file_attributes', 0) & 0x400)


def _diagnostic_sha256(value):
    return (isinstance(value, str) and len(value) == 64
            and all(char in '0123456789abcdef' for char in value))


def _request(operation):
    """Reuse a transport trace; direct Python callers get one request trace."""
    def decorate(method):
        @wraps(method)
        def wrapped(self, *args, **kwargs):
            session_id = args[0] if args else kwargs.get('session_id')
            if operation == 'goal_supervision':
                session_id = args[2] if len(args) > 2 else kwargs.get('session_id')
            elif operation == 'supervised_clearance_segment':
                session_id = args[1] if len(args) > 1 else kwargs.get('session_id')
            task_context = validate_task_context(kwargs.get('task_context'))
            with self._request_budget(), self.request_trace(operation, session_id=session_id,
                    task_context=task_context,
                    include_image=None if operation == 'status' else
                        kwargs.get('include_image', operation not in {
                            'clearance_segment', 'goal_supervision', 'supervised_clearance_segment', 'mesh_structure',
                            'arm_twist_observe'})) as trace:
                if self.request_budget_s is not None:
                    annotate(request_budget_s=self.request_budget_s,
                        request_budget_scope=_REQUEST_BUDGET_SCOPE)
                with span('service.' + operation, kind='cpu'):
                    result = method(self, *args, **kwargs)
                if isinstance(result, dict):
                    self._remember_execution_result(result)
                    if operation in {"observe", "preview", "transform"} and result.get('result_kind') not in ('structure_task','surface_task','task_query','surface_nearest','surface_scan','scene_directory','active_observation','source_region','registered_frame_pick','whole_shape_observe'):
                        pair = (args[1] if len(args) > 1 else kwargs.get('action')) if operation != 'observe' else kwargs
                        result = scoped_result(result, operation=operation, goal=kwargs.get('goal'), pair=pair)
                    route = result.get('routing') or {}
                    record_image_artifact('service_result', image_present=(route.get('image') is not None
                        or bool(route.get('images'))
                        or result.get('result_kind') in ('active_observation', 'source_region') and bool(result.get('frames'))
                        or result.get('_native_first_look') is not None))
                    for key in ('observation_id', 'scene_revision', 'cache_hit',
                                'measurement_cache_hit', 'engine_invoked', 'requires_reobserve'):
                        if key in route:
                            annotate(**{key: route[key]})
                    for key in ('status', 'verified', 'execution_verified', 'goal_evaluation'):
                        if key in result:
                            annotate(**{key: result[key]})
                    if 'segment_id' in result:
                        annotate(segment_id=result['segment_id'])
                    for field, annotation in (('replayed', 'receipt_replayed'), ('historical_receipt', 'historical_receipt')):
                        if type(result.get(field)) is bool:
                            annotate(**{annotation: result[field]})
                    if trace is not None:
                        try:
                            trace.set_outcome(result.get('status', 'completed'))
                            if result.get('result_kind') in ('task_query', 'surface_nearest', 'surface_scan', 'scene_directory'):
                                result['trace_id'] = trace.trace_id
                            else:
                                result['request_trace'] = {'trace_id': trace.trace_id,
                                    'request_id': trace.request_id, 'model_usage': 'unknown',
                                    'delivery': 'service_result_constructed'}
                                associated = trace_task_context(trace)
                                if associated is not None:
                                    result['request_trace']['task_context'] = associated
                                    result['request_trace']['task_context_scope'] = 'caller_correlation_only_not_authority'
                        except Exception:
                            pass
                return result
        return wrapped
    return decorate


def _reuse_observation_capture(captured):
    """Conservative scheduling hint only; either branch fully validates raw input."""
    if not isinstance(captured, dict) or not isinstance(captured.get('meshes'), list):
        return False
    items = captured['meshes']
    if len(items) >= 8:
        return True
    vertices = 0
    for item in items:
        if not isinstance(item, dict):
            return False
        value = item.get('vertices')
        if not isinstance(value, (list, tuple, np.ndarray)):
            return False
        try:
            vertices += len(value)
        except TypeError:
            return False
        if vertices >= 128:
            return True
    return False


class LiveSpatialService:
    """One trusted config and state file per live Blender connection.

    Every mutation journals uncertainty before contacting the host. Crashes,
    socket timeouts and state-write failures therefore cannot authorize retry.
    Hooks may preview but only transform() can invoke the mandatory inner gate.
    """

    def __init__(self, config_path, host=None, *, production_mode=False,
                 supervisor_context=None, surface_references=None):
        if type(production_mode) is not bool:
            raise ValueError('production_mode must be boolean')
        if surface_references is not None:
            from .surface_reference import ReferenceRegistry
            if type(surface_references) is not ReferenceRegistry:raise ValueError('surface_references requires a trusted local registry')
        self._surface_references=surface_references
        self.production_mode = production_mode
        if supervisor_context is not None:
            from .goal_supervision import GoalSupervisorContext
            if type(supervisor_context) is not GoalSupervisorContext:
                raise ValueError('supervisor_context requires trusted Python callbacks')
        self._supervisor_context = supervisor_context
        self.config_path = Path(config_path).resolve()
        self.config = _read_object(self.config_path)
        self._identity = runtime_identity(mode='live')
        self._identity_check = validate_expected_identity(self.config.get('expected_identity'), self._identity)
        if self.config.get("schema_version") != "1.0":
            raise ValueError("Unsupported live connector configuration")
        for field in ("enabled", "observe_on_prompt"):
            if field in self.config and not isinstance(self.config[field], bool):
                raise ValueError(field + " must be a boolean")
        # Optional trusted local connector policy. None preserves the former
        # 20-second lock wait. This starts at each service method entry, includes
        # lock waiting, and is checked cooperatively only before commit. It does
        # not time startup/imports or interrupt a running kernel/host mutation.
        self.request_budget_s = self.config.get('request_budget_s')
        if self.request_budget_s is not None:
            try:
                valid_budget = (type(self.request_budget_s) in (int, float)
                    and np.isfinite(float(self.request_budget_s)) and self.request_budget_s > 0)
            except (TypeError, ValueError, OverflowError):
                valid_budget = False
            if not valid_budget:
                raise ValueError('request_budget_s must be null or a positive finite number')
            self.request_budget_s = float(self.request_budget_s)
        self.native_visual_timeout_s = self.config.get('native_visual_timeout_s', 10.)
        if (type(self.native_visual_timeout_s) not in (int, float)
                or not np.isfinite(float(self.native_visual_timeout_s))
                or not 0 < self.native_visual_timeout_s <= 30):
            raise ValueError('native_visual_timeout_s must be a positive finite number at most 30')
        self.native_visual_timeout_s = float(self.native_visual_timeout_s)
        self.root = _path(self.config_path.parent, self.config.get("project_root"), "project_root")
        self.state_path = _path(self.config_path.parent, self.config.get("state_file"), "state_file")
        self.audit_path = _path(self.config_path.parent, self.config.get("audit_file"), "audit_file")
        if len({self.config_path, self.state_path, self.audit_path,
                self.state_path.with_name(self.state_path.name + '.lock'),
                self.audit_path.with_name(self.audit_path.name + '.lock')}) != 5:
            raise ValueError("Configuration, state, audit and lock paths must be distinct")
        self.config_fingerprint = hashlib.sha256(json.dumps(self.config, sort_keys=True,
            ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        if host is None:
            from .blender_mcp_host import BlenderMCPHost
            connection = self.config.get("blender", {})
            host = BlenderMCPHost(self.root, host=connection.get("host", "127.0.0.1"),
                port=connection.get("port", 9876), timeout_s=connection.get("timeout_s", 10))
        self.host = host
        self._perception_cache = None
        from .read_context import ReadContext
        self._read_context = ReadContext()
        self._read_generation = None
        self._read_source_identity()

    def _read_source_identity(self):
        generation = (self._identity['source_sha256'], id(self.host), self.production_mode)
        if generation != self._read_generation:
            self._identity_check = validate_expected_identity(self.config.get('expected_identity'), self._identity)
            if self._read_generation is not None:
                self._read_context.reset(clear_measurements=True)
            self._read_identity_result = self._check_identity(readonly_task=True)
            self._read_generation = generation
        return self._read_identity_result

    def _bind_read_result(self, result, source_check):
        result['binding']['runtime_source_sha256'] = self._identity['source_sha256']
        if source_check is not None and source_check['status'] == 'loaded_generation':
            result['binding'].update(source_status='loaded_generation', disk_status='disk_not_checked',
                source_check_scope=source_check['source_check_scope'])

    @contextmanager
    def _request_budget(self):
        existing = _REQUEST_BUDGET.get()
        if existing is not None and existing['service'] is self:
            yield existing
            return
        value = {
            'service': self,
            'deadline': None if self.request_budget_s is None else time.monotonic() + self.request_budget_s,
            'guard_active': True, 'submitted': False, 'execution': None,
            'state_writes': {'attempts': 0, 'commits': 0, 'unknowns': 0, 'last_status': 'not_attempted'},
        }
        token = _REQUEST_BUDGET.set(value)
        try:
            yield value
        except Exception as exc:
            exc._human_eye_request_fields = _request_error_fields()
            raise
        finally:
            _REQUEST_BUDGET.reset(token)

    def _remaining_request_budget(self, *, publication=False):
        value = _REQUEST_BUDGET.get()
        if (value is None or value['service'] is not self or value['deadline'] is None
                or not publication and not value['guard_active']):
            return None
        return value['deadline'] - time.monotonic()

    def observe_readview(self,session_id,request_id,*,target_id=None,expected_source_sha256=None):
        """Opt-in SDK candidate. Not exposed through the default MCP/Hook."""
        from PIL import Image
        from .forward_deadline import counter_descriptor
        started=time.perf_counter_ns();deadline=started+30_000_000_000
        receipt={'request_id':request_id,'status':'unavailable','images_constructed':0,
            'construction_status':'not_attempted',
            'publishable_images':0,'consumer_delivery_confirmed':False,'error':None,
            'started_ns':started,'finished_ns':None,'read_only':True,'execution_authority':False}
        self._last_readview_receipt=receipt
        raw=None
        try:
            if type(session_id) is not str or not session_id or type(request_id) is not str or not request_id:
                raise ValueError('material_readview_request_invalid')
            if _read_object(self.config_path)!=self.config:raise ValueError('material_readview_config_changed')
            reject=self._identity_rejection()
            if reject is not None:raise ValueError('material_readview_runtime_identity_changed')
            policy=self.config.get('material_readview')
            if type(policy) is not dict or policy.get('enabled') is not True:
                raise ValueError('material_readview_not_enabled')
            binding=policy.get('binding')
            if type(binding) is not dict:raise ValueError('material_readview_binding_missing')
            if target_id is not None and target_id!=binding['target_id']:
                raise ValueError('material_readview_target_conflict')
            if expected_source_sha256 is not None and expected_source_sha256!=binding['source_sha256']:
                raise ValueError('material_readview_source_conflict')
            with self.host.transaction():
                header=self.host.material_readview_header(binding)
                binding_digest=hashlib.sha256(json.dumps(binding,sort_keys=True,separators=(',', ':'),
                    ensure_ascii=False,allow_nan=False).encode('utf8')).hexdigest()
                if (type(header) is not dict or header.get('protocol')!='static-material-readview-v1'
                        or header.get('binding')!=binding or header.get('binding_digest')!=binding_digest
                        or header.get('clock')!=counter_descriptor()
                        or type(header.get('appearance')) is not dict
                        or type(header['appearance'].get('fingerprint')) is not str
                        or len(header['appearance']['fingerprint'])!=64
                        or any(c not in '0123456789abcdef' for c in header['appearance']['fingerprint'])
                        or header.get('read_only') is not True or header.get('execution_authority') is not False):
                    raise ValueError('material_readview_header_invalid')
                receipt['images_constructed']=None
                receipt['construction_status']='unknown_until_host_receipt'
                raw=self.host.observe_material_readview(request_id,binding,header['appearance']['fingerprint'],deadline)
            # A transport reply alone proves neither zero nor one construction.
            # Validate the complete request-bound receipt before adopting costs,
            # including for physical failures after a PNG was constructed.
            receipt['construction_status']='unknown_invalid_host_receipt'
            audit=raw.get('audit') if type(raw) is dict else None
            checked_ns=time.perf_counter_ns()
            def bounded_int(value):
                return type(value) is int and 0<=value<(1<<63)
            def hex64(value):
                return type(value) is str and len(value)==64 and all(c in '0123456789abcdef' for c in value)
            valid=(type(raw) is dict and type(audit) is dict
                and {'protocol','request_id','binding','binding_digest','expected_appearance_fingerprint',
                    'appearance','image','audit','read_only','execution_authority'}<=set(raw)
                and {'protocol','request_id','clock','status','started_ns','finished_ns','deadline_ns',
                    'render_attempted','image_constructed','image_returned_to_transport','restored','error',
                    'attempts_spent','constructed_spent','returned_to_transport','read_only','execution_authority'}<=set(audit)
                and raw.get('protocol')=='static-material-readview-v1' and raw.get('request_id')==request_id
                and raw.get('binding')==binding and raw.get('binding_digest')==binding_digest
                and raw.get('expected_appearance_fingerprint')==header['appearance']['fingerprint']
                and raw.get('read_only') is True and raw.get('execution_authority') is False
                and audit.get('protocol')=='static-material-readview-v1' and audit.get('request_id')==request_id
                and audit.get('clock')==header['clock'] and audit.get('deadline_ns')==deadline
                and all(bounded_int(audit.get(key)) for key in ('started_ns','finished_ns','deadline_ns',
                    'attempts_spent','constructed_spent','returned_to_transport'))
                and started<=audit.get('started_ns',-1)<=audit.get('finished_ns',-1)<=checked_ns
                and audit.get('started_ns',deadline)<deadline
                and all(type(audit.get(key)) is bool for key in
                    ('render_attempted','image_constructed','image_returned_to_transport'))
                and (audit.get('restored') is None or type(audit.get('restored')) is bool)
                and audit.get('read_only') is True and audit.get('execution_authority') is False
                and 0<=audit.get('returned_to_transport',-1)<=audit.get('constructed_spent',-1)
                    <=audit.get('attempts_spent',-1)<=2)
            if valid:
                attempted=audit['render_attempted'];constructed=audit['image_constructed']
                returned=audit['image_returned_to_transport'];appearance=raw.get('appearance')
                valid=(audit['attempts_spent']>=int(attempted)
                    and audit['constructed_spent']>=int(constructed)
                    and audit['returned_to_transport']>=int(returned)
                    and (not constructed or attempted)
                    and (not returned or constructed and audit['restored'] is True)
                    and (appearance is None or type(appearance) is dict and hex64(appearance.get('fingerprint')))
                    and (not constructed or appearance==header['appearance'])
                    and (not constructed or type(audit['restored']) is bool)
                    and (not constructed or {'png_bytes','png_sha256'}<=set(audit))
                    and (not constructed or bounded_int(audit.get('png_bytes')) and audit['png_bytes']>0)
                    and (not constructed or audit.get('png_sha256') is None or hex64(audit['png_sha256']))
                    and (constructed or audit.get('png_bytes',0)==0 and audit.get('png_sha256') is None))
                if audit.get('status')=='ready':
                    valid=valid and (raw.get('status') in (None,'ready') and attempted and constructed and returned
                        and appearance==header['appearance'] and audit['restored'] is True
                        and audit.get('error') is None and hex64(audit.get('png_sha256')))
                elif audit.get('status')=='failed':
                    error=audit.get('error')
                    valid=valid and (raw.get('status')=='unavailable' and raw.get('image') is None and not returned
                        and type(error) is dict and type(error.get('type')) is str and bool(error['type'])
                        and type(error.get('message')) is str and len(error['message'])<=2000)
                else:valid=False
            if not valid:raise ValueError('material_readview_host_receipt_invalid')
            receipt['host_audit']=copy.deepcopy(audit)
            receipt['images_constructed']=int(audit['image_constructed'])
            receipt['construction_status']='validated_host_receipt'
            if audit['status']!='ready':
                raise ValueError('material_readview_not_ready:'+str(audit['error']))
            image=raw['image'];png=base64.b64decode(image['image_base64'],validate=True)
            if len(png)>8*1024*1024 or hashlib.sha256(png).hexdigest()!=raw['audit']['png_sha256']:
                raise ValueError('material_readview_png_binding')
            with Image.open(io.BytesIO(png)) as picture:
                if picture.format!='PNG' or picture.size!=(384,384):raise ValueError('material_readview_png_shape')
                picture.verify()
            if image.get('source')!='blender_cycles_material_readview':raise ValueError('material_readview_wrong_renderer')
            if time.perf_counter_ns()>=deadline:raise ValueError('material_readview_deadline_expired_before_publish')
            receipt.update(status='ready',publishable_images=1)
            return {'status':'observed','source':'candidate_static_material_readview','session_id':session_id,
                'runtime_identity':copy.deepcopy(self._identity),'header':header,'receipt':receipt,
                'image':{'type':'image','mimeType':'image/png','data':image['image_base64']},
                'view':{k:v for k,v in image.items() if k!='image_base64'},
                'scope':'one_static_local_appearance_view_not_global_visibility_or_motion_certification',
                'read_only':True,'execution_authority':False}
        except BaseException as exc:
            receipt['error']={'type':type(exc).__name__,'message':str(exc)[:2000]}
            return {'status':'unavailable','receipt':receipt,'image':None,
                'read_only':True,'execution_authority':False}
        finally:
            receipt['finished_ns']=time.perf_counter_ns()

    def _check_request_budget(self, stage, *, publication=False):
        remaining = self._remaining_request_budget(publication=publication)
        if remaining is not None and remaining <= 0:
            annotate(request_budget_status='expired', request_budget_stage=stage)
            raise RequestBudgetError('expired', stage)
        return remaining

    @staticmethod
    def request_error_fields(error=None):
        return _request_error_fields(error)

    def _remember_execution_result(self, result):
        request = _REQUEST_BUDGET.get()
        if request is None or request['service'] is not self:
            return
        if 'executed' not in result:
            return
        previous = request['execution']
        if previous and (previous.get('executed') is None
                or previous.get('executed') is True and result['executed'] is False):
            return
        request['execution'] = {key: result[key] for key in
            ('executed', 'verified', 'execution_verified', 'execution_status', 'host_mutation_started',
             'historical_receipt', 'replayed', 'current_scene_revalidated')
            if key in result}
        request['execution']['operation_status'] = result.get('status')
        request['execution']['execution_outcome_scope'] = (
            'historical_receipt' if result.get('historical_receipt') or result.get('replayed') else 'current_request')
        request['execution'].setdefault('host_mutation_started',
            False if not request['submitted'] else None if result['executed'] is None else bool(result['executed']))

    @contextmanager
    def _observation_scope(self):
        """Limit reconnect eligibility to this serialized read-only operation."""
        from .blender_mcp_host import BlenderMCPHost
        if isinstance(self.host, BlenderMCPHost):
            with self.host.observation_transaction():
                yield
        else:
            yield

    def _native_visual_policy(self, query, include_image, focal_id, reference_id):
        """Negotiate display only; a model never supplies a lease or deadline."""
        policy=query.get('native_visual', {'mode':'auto','view':'SCENE'})
        mode=policy['mode']
        delivery={'source':'analytical_projection' if include_image else 'none',
            'status':'pending' if include_image else 'not_requested', 'requested_mode':mode,
            'capability_status':'not_probed', 'reason_code':'image_not_requested' if not include_image else None,
            'image_count':0,'plan':None,'read_only':True,'execution_authority':False}
        if not include_image:
            return delivery, None
        if mode=='projection':
            delivery['reason_code']='projection_explicitly_requested'
            return delivery,None
        if query.get('label_object_ids') or query.get('visual_diagnostic'):
            delivery['reason_code']='analytical_annotations_require_projection'
            return delivery,None
        if not focal_id or not reference_id:
            if mode=='multiscale':
                raise ValueError('Native multiscale requires an established distinct observation pair')
            delivery['reason_code']='observation_pair_not_established'
            return delivery,None
        probe=getattr(self.host,'native_observation_capabilities',None)
        if not callable(probe):
            caps=None
        else:
            self._check_request_budget('before_native_capability')
            try:
                caps=probe()
            except Exception:
                raise ValueError('Native observation capability negotiation failed') from None
            self._check_request_budget('after_native_capability')
        if caps is None or type(caps) is dict and caps=={'supported':False}:
            delivery.update(capability_status='unsupported',reason_code='host_native_observation_not_supported')
            if mode=='multiscale':
                raise ValueError('The connected host does not support native read-only multiscale observation')
            return delivery,None
        caps=validate_native_capabilities(caps)
        if not callable(getattr(self.host,'observe_readonly_native',None)):
            raise ValueError('Native observation capability has no matching typed read method')
        delivery.update(source='blender_native_multiscale',capability_status='negotiated',
            reason_code='typed_readonly_native_host_negotiated')
        return delivery,caps

    def _read_native_visual(self, captured, caps, focal_id, reference_id, query):
        remaining=self._check_request_budget('before_native_observation')
        duration=min(self.native_visual_timeout_s, caps['max_duration_ns']/1e9)
        if remaining is not None:
            duration=min(duration,remaining)
        request_id=uuid.uuid4().hex
        deadline_ns=time.perf_counter_ns()+int(duration*1e9)
        view=query.get('native_visual',{}).get('view','SCENE')
        try:
            raw=self.host.observe_readonly_native(request_id,focal_id,reference_id,
                captured['revision'],deadline_ns,view)
            public=validate_readonly_observation(raw,captured=captured,capabilities=caps,
                request_id=request_id,focal_id=focal_id,reference_id=reference_id,
                deadline_ns=deadline_ns,view=view)
            if time.perf_counter_ns()>=deadline_ns:
                raise ValueError('native_readonly_delivery_deadline_expired')
        except Exception:
            # No raw response, process identity, private state or exception text
            # crosses the public boundary. A failed native attempt never swaps
            # in a projection and disguises that failed observation as success.
            raise ValueError('Native read-only observation failed; no projection fallback was performed') from None
        self._check_request_budget('after_native_observation')
        return public

    def _submitted_request(self):
        # Once the durable inflight record exists, do not turn a late result
        # into an unexecuted expiry or abandon the mandatory host readback.
        value = _REQUEST_BUDGET.get()
        if value is not None and value['service'] is self:
            value['guard_active'] = False
            value['submitted'] = True
            annotate(request_budget_enforcement='stopped_after_durable_inflight_commit')

    @contextmanager
    def request_trace(self, operation, *, session_id=None, include_image=_IMAGE_UNSPECIFIED, task_context=None):
        task_context = validate_task_context(task_context)
        trace = current_trace()
        if trace is not None:
            bind_task_context(trace, task_context)
            # A transport/hook owns the request identity. Add this service's
            # actual build even when the outer trace was opened elsewhere.
            annotate(build_id=self._identity['build_id'])
            if session_id is not None:
                annotate(session_id=session_id)
            if include_image is not _IMAGE_UNSPECIFIED:
                set_image_request(include_image, source_name='service')
            yield trace
            return
        def write(record):
            return self.record_event('request_trace', trace=record)
        with best_effort_trace(operation, writer=write,
                implementation_revision=IMPLEMENTATION_REVISION) as trace:
            bind_task_context(trace, task_context)
            # Session IDs are ancillary and may exceed the telemetry limit.
            annotate(build_id=self._identity['build_id'])
            annotate(session_id=session_id)
            if include_image is not _IMAGE_UNSPECIFIED:
                set_image_request(include_image, source_name='service')
            if trace is not None:
                trace.record_usage(source='unavailable')
            yield trace

    def _runtime(self):
        return GuardedHostRuntime(self.host, quad_size=self.config.get("quad_size", 128),
            max_sessions=self.config.get("max_sessions", 16),
            readback_atol_m=self.config.get("readback_atol_m", 1e-6),
            require_execution_capability=self.production_mode)

    def describe_runtime(self):
        """Pure startup descriptor: no host connection, locks or state reads."""
        identity = copy.deepcopy(self._identity)
        identity['source_file_count'] = len(identity.pop('source_files', []))
        identity['production_mode'] = self.production_mode
        identity['identity_check'] = copy.deepcopy(self._identity_check)
        return identity

    def _identity_rejection(self):
        return self._check_identity()[0]

    def _check_identity(self, *, readonly_task=False):
        drift = None
        if not self._identity_check['compatible']:
            return {'status': 'implementation_mismatch', 'executed': False, 'verified': False,
                    'execution_verified': False, 'allow_action': False, 'routing': None,
                    'runtime_identity': self.describe_runtime(),
                    'reason_codes': self._identity_check['reasons']}, drift
        if self.production_mode:
            with span('runtime.source_check', kind='io'):
                drift = check_task_source() if readonly_task else check_source_drift()
            if not drift['compatible']:
                return {'status': 'implementation_mismatch', 'executed': False,
                        'verified': False, 'execution_verified': False, 'allow_action': False,
                        'routing': None, 'runtime_identity': self.describe_runtime(),
                        'source_check': drift, 'reason_codes': drift['reasons']}, drift
            # Blender executes a fixed helper loaded from project_root. That
            # root may differ from this Python package's import location.
            from .blender_mcp_host import BlenderMCPHost
            if isinstance(self.host, BlenderMCPHost):
                expected = next(item['sha256'] for item in self._identity['source_files']
                                if item['path'] == 'human_eye_plugin/blender_host.py')
                expected_helper = next(item['sha256'] for item in self._identity['source_files']
                                       if item['path'] == 'human_eye_plugin/scene_residency.py')
                try:
                    with span('runtime.host_source_check', kind='io'):
                        actual = hashlib.sha256(self.host.source.read_bytes()).hexdigest()
                except OSError:
                    actual = None
                if (actual != expected
                        or getattr(self.host, '_readonly_host_source_sha256', None) != expected
                        or getattr(self.host, '_readonly_scene_residency_sha256', None) != expected_helper):
                    return {'status': 'implementation_mismatch', 'executed': False,
                            'verified': False, 'execution_verified': False,
                            'allow_action': False, 'routing': None,
                            'runtime_identity': self.describe_runtime(),
                            'reason_codes': ['host_bridge_source_mismatch']}, drift
        return None, drift

    def _matching_activation_fence(self, state_fingerprint):
        """Read bounded sibling backup metadata solely to explain a refusal.

        An unknown 64-hex fingerprint is not evidence of a transaction fence.
        Matching requires both the current complete state bytes and explicit
        config/state paths in an unfinished local activation manifest.
        """
        if not _diagnostic_sha256(state_fingerprint):
            return None
        backups = self.config_path.parent / 'setup-backups'
        if not _plain_diagnostic_path(backups) or not backups.is_dir():
            return None
        with os.scandir(backups) as entries:
            candidates = []
            for entry in entries:
                candidates.append(Path(entry.path))
                if len(candidates) > _DIAGNOSTIC_MANIFEST_LIMIT:
                    return None
        project = self.config_path.parent.parent
        state_digest = None
        unfinished = {('prepared', 'backups_prepared'), ('in_progress', 'fenced'),
                      ('in_progress', 'configuration_written'), ('rollback_incomplete', 'recovery_required')}
        for candidate in sorted(candidates):
            try:
                manifest_path = candidate / 'manifest.json'
                if (not _plain_diagnostic_path(candidate) or not candidate.is_dir()
                        or not _plain_diagnostic_path(manifest_path)
                        or not manifest_path.is_file()
                        or manifest_path.stat().st_size > _DIAGNOSTIC_MANIFEST_BYTES):
                    continue
                with manifest_path.open('rb') as handle:
                    raw = handle.read(_DIAGNOSTIC_MANIFEST_BYTES + 1)
                if len(raw) > _DIAGNOSTIC_MANIFEST_BYTES:
                    continue
                manifest = _diagnostic_object(raw)
                if (manifest.get('schema_version') != '1.0'
                        or manifest.get('recovery_required') is not True
                        or (manifest.get('status'), manifest.get('phase')) not in unfinished
                        or manifest.get('state_commit_order') != 'fence_first_final_binding_last'
                        or manifest.get('transaction_fence_fingerprint') != state_fingerprint):
                    continue
                paths = {}
                for item in manifest.get('files', []):
                    if not isinstance(item, dict) or not isinstance(item.get('path'), str):
                        raise ValueError('Invalid diagnostic file binding')
                    relative = Path(item['path'])
                    path = (project / relative).resolve()
                    if relative.is_absolute() or not path.is_relative_to(project):
                        raise ValueError('Diagnostic path escapes project')
                    if path in paths:
                        raise ValueError('Duplicate diagnostic path')
                    paths[path] = item
                state_entry = paths.get(self.state_path)
                if (self.config_path not in paths or not isinstance(state_entry, dict)
                        or state_entry.get('existed') is not True
                        or not _diagnostic_sha256(manifest.get('old_state_sha256'))
                        or not _diagnostic_sha256(manifest.get('new_state_sha256'))
                        or state_entry.get('before_sha256') != manifest['old_state_sha256']
                        or state_entry.get('after_sha256') != manifest['new_state_sha256']):
                    continue
                if state_digest is None:
                    with self.state_path.open('rb') as handle:
                        state_raw = handle.read(32 * 1024 * 1024 + 1)
                    if len(state_raw) > 32 * 1024 * 1024:
                        return None
                    state_digest = hashlib.sha256(state_raw).hexdigest()
                if manifest.get('fenced_state_sha256') == state_digest:
                    return {'manifest_path': str(manifest_path), 'status': manifest['status'],
                            'phase': manifest['phase'], 'evidence': 'matching_fingerprint_state_bytes_and_paths',
                            'execution_authority': False}
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                continue
        return None

    def _state_binding_error(self, value):
        """Diagnostic I/O cannot change the binding refusal or contact a host."""
        persisted = value.get('config_fingerprint')
        disk_fingerprint, disk_status = None, 'unavailable'
        try:
            with self.config_path.open('rb') as handle:
                raw = handle.read(32 * 1024 * 1024 + 1)
            if len(raw) > 32 * 1024 * 1024:
                raise ValueError('Connector exceeds diagnostic read limit')
            disk = _diagnostic_object(raw)
            if (disk.get('schema_version') != '1.0'
                    or any(field in disk and type(disk[field]) is not bool
                           for field in ('enabled', 'observe_on_prompt'))
                    or _path(self.config_path.parent, disk.get('state_file'), 'state_file') != self.state_path):
                raise ValueError('Current connector cannot establish the same state binding')
            disk_fingerprint = hashlib.sha256(json.dumps(disk, sort_keys=True,
                ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
            disk_status = ('matches_persisted_state' if disk_fingerprint == persisted else
                           'matches_loaded_configuration' if disk_fingerprint == self.config_fingerprint
                           else 'different_from_loaded_configuration_and_state')
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            pass
        try:
            manifest = self._matching_activation_fence(persisted)
        except Exception:
            manifest = None
        classification = ('known_uncommitted_activation_fence' if manifest is not None else
                          'stale_configuration_snapshot' if disk_fingerprint is not None
                          and disk_fingerprint == persisted else 'state_binding_cause_unconfirmed')
        return StateBindingError(classification, disk_configuration=disk_status, manifest=manifest)

    @contextmanager
    def _locked(self):
        with ExitStack() as stack:
            remaining = self._check_request_budget('before_state_lock')
            with span('queue.wait', kind='queue'):
                try:
                    stack.enter_context(_state_lock(self.state_path,
                        timeout_s=20 if remaining is None else min(20, remaining)))
                except StateLockTimeoutError as exc:
                    if remaining is None:
                        raise
                    annotate(request_budget_status='busy', request_budget_stage='state_lock_wait')
                    raise RequestBudgetError('busy', 'state_lock_wait') from exc
            self._check_request_budget('after_state_lock')
            existed = self.state_path.exists()
            with span('state.load', kind='io'):
                value = _read_object(self.state_path) if existed else {
                    "schema_version": "1.0", "config_fingerprint": self.config_fingerprint,
                    "runtime": None, "inflight": None}
            if value.get("schema_version") != "1.0":
                raise ValueError("Invalid live service state")
            if value.get("config_fingerprint") != self.config_fingerprint:
                raise self._state_binding_error(value)
            if existed and (not isinstance(value.get("runtime"), dict)
                            or "inflight" not in value
                            or value["inflight"] is not None and (
                                not isinstance(value["inflight"], dict) or
                                not {"operation_id", "session_id", "started"}.issubset(value["inflight"]))):
                raise ValueError("Corrupt persisted live runtime; do not silently reset host authority")
            inflight = value.get("inflight")
            if inflight is not None and (any(not isinstance(inflight[k], str) or not inflight[k]
                                            for k in ("operation_id", "session_id"))
                    or type(inflight["started"]) not in (int, float) or not np.isfinite(inflight["started"])):
                raise ValueError("Invalid pending host operation")
            runtime = self._runtime()
            if self._perception_cache is not None:
                runtime.router.scene_cache = self._perception_cache
            if existed:
                runtime.import_state(value["runtime"])
            # Retain only this process's verified exact-content memo values.
            # Disk contributes validated scene history, never cached measurements.
            self._perception_cache = runtime.router.scene_cache
            from .goal_execution import validate_segment_ledger
            validate_segment_ledger(value)
            if 'goal_supervision' in value:
                from .goal_journal import validate_goal_journal
                validate_goal_journal(value)
            if 'goal_authorizations' in value or any(identity.startswith('auth-goal:') for identity in
                    value.get('goal_supervision', {}).get('records', {})):
                from .task_authority import validate_authorizations
                validate_authorizations(value)
            self._check_request_budget('after_state_restore')
            yield value, runtime

    def _save(self, value, runtime, *, _observation_baseline=None):
        self._check_request_budget('before_state_write')
        with span('state.persist', kind='io'):
            self._perception_cache = runtime.router.scene_cache
            with span('state.persist.export'):
                value["runtime"] = runtime.export_state()
            with span('state.persist.size_encode', kind='encoding'):
                encoded = json.dumps(value, ensure_ascii=True, allow_nan=False)
            if len(encoded) > 32 * 1024 * 1024:
                raise ValueError("Live state exceeds 32 MiB; reduce scene/session limits")
            unchanged = False
            if (type(_observation_baseline) is dict
                    and type(_observation_baseline.get('runtime')) is dict
                    and _observation_baseline.get('inflight') is None
                    and value.get('inflight') is None):
                with span('state.persist.compare', kind='encoding'):
                    # Only a read-only observation supplies its lock-scoped,
                    # already validated loaded state. Compare the full JSON,
                    # including ledger/order and numeric spelling, not dict ==
                    # (which conflates bool/int/float and signed zero). JSON
                    # intentionally gives imported lists and exported tuples
                    # the same representation. No saved clock is refreshed.
                    unchanged = (_state_json_matches(encoded, _observation_baseline,
                        checkpoint=lambda: self._check_request_budget('during_state_comparison'))
                        and self.state_path.is_file())
            # Export, size checking and comparison can exhaust the budget.
            # Recheck immediately before entering the existing atomic writer;
            # its internal serialization/fsync/replace is not preempted.
            self._check_request_budget('before_atomic_state_write')
            if unchanged:
                with span('state.persist.skip_unchanged', kind='io'):
                    pass  # Existing durable bytes already represent this state.
                return
            # The existing ASCII encoding bounds both compact text length and
            # Unicode widening. Larger states retain the streaming writer.
            with span('state.persist.atomic_write', kind='io'):
                request = _REQUEST_BUDGET.get()
                writes = request['state_writes'] if request is not None and request['service'] is self else None
                receipt = {'status': 'unknown'}
                if writes is not None:
                    writes['attempts'] += 1
                try:
                    _atomic_write(self.state_path, value,
                        _buffered=len(encoded) <= _STATE_WRITE_BUFFER_LIMIT, _commit_receipt=receipt)
                    receipt['status'] = 'committed'
                finally:
                    if writes is not None:
                        writes['last_status'] = receipt['status']
                        writes['commits'] += receipt['status'] == 'committed'
                        writes['unknowns'] += receipt['status'] == 'unknown'

    def record_event(self, event, **fields):
        """Minimal operational evidence; no user prompts, source code or mesh data."""
        # Pin the producer, including rejected requests and reused hook traces.
        # Caller-supplied evidence must not impersonate a different runtime.
        fields['runtime_identity'] = {key: self._identity[key] for key in
            ('implementation_revision', 'build_id', 'source_kind')}
        fields['identity_check'] = copy.deepcopy(self._identity_check)
        trace = current_trace()
        if event == 'request_trace' and isinstance(fields.get('trace'), dict):
            # Trace writers run after their ContextVar has been restored. Use
            # their delivered record, without copying all in-progress spans on
            # every operational audit line.
            fields['trace_id'] = fields['trace'].get('trace_id')
            fields['request_id'] = fields['trace'].get('request_id')
        elif trace is not None:
            fields['trace_id'] = trace.trace_id
            fields['request_id'] = trace.request_id
        return write_audit_event(self.audit_path, event, lock_factory=_state_lock, **fields)

    @staticmethod
    def _pair(scene, focal_id=None, reference_id=None, config=None):
        cfg = config or {}
        meshes = scene["meshes"]
        by_id = {m["object_id"]: m for m in meshes}
        def resolve(value, field):
            if value is None:
                name = cfg.get(field + "_name")
                found = [m["object_id"] for m in meshes if m["name"] == name] if name else []
                return found[0] if len(found) == 1 else None
            if value not in by_id:
                raise ValueError("Unknown " + field + "_id")
            return value
        focal_id = resolve(focal_id, "focal")
        reference_id = resolve(reference_id, "reference")
        if focal_id is None:
            active = [m["object_id"] for m in meshes if m["is_focal_target"]]
            if len(active) == 1:
                focal_id = active[0]
        if focal_id and reference_id is None:
            remaining = [m["object_id"] for m in meshes if m["object_id"] != focal_id]
            if len(remaining) == 1:
                reference_id = remaining[0]
        return focal_id, reference_id

    @staticmethod
    def _observation_pair(scene, task_instruction, focal_id, reference_id, config, fingerprint):
        """Bind a natural-language observation only to the current captured scene.

        Explicit complete IDs retain their original contract. An unsupported or
        ambiguous prompt must not silently select a configured/active object or
        the only remaining mesh. Empty-instruction callers keep that legacy
        host-selection behavior. None of these bindings authorizes a transform.
        """
        if not task_instruction.strip() or (focal_id is not None and reference_id is not None):
            focal_id, reference_id = LiveSpatialService._pair(scene, focal_id, reference_id, config)
            return focal_id, reference_id, None
        by_id = {mesh['object_id'] for mesh in scene['meshes']}
        for role, supplied in (('focal', focal_id), ('reference', reference_id)):
            if supplied is not None and supplied not in by_id:
                raise ValueError('Unknown ' + role + '_id')
        resolution = resolve_prompt_pair(scene, task_instruction, scene_fingerprint=fingerprint)
        if resolution['status'] != 'resolved':
            return None, None, resolution
        if ((focal_id is not None and focal_id != resolution['focal_id'])
                or (reference_id is not None and reference_id != resolution['reference_id'])):
            resolution = {**resolution, 'status': 'unresolved', 'focal_id': None, 'reference_id': None,
                          'reason_codes': ['explicit_pair_conflict']}
            return None, None, resolution
        return resolution['focal_id'], resolution['reference_id'], resolution

    def _overview(self, scene, meshes, fingerprint, session_id, include_image=True):
        """A single mesh has useful perception, but no clearance pair to certify."""
        facts = {"source": "human_eye_live_blender_scene_overview", "unit": "m",
                 "coordinate_frame": "world", "scene_revision": scene["revision"],
                 "pair_required_for_clearance": True,
                 "host_execution": copy.deepcopy(scene.get("host_execution")),
                 "objects": [{"object_id": m.object_id, "name": m.name,
                              "mark_label": m.mark_label, "bbox_min": m.bbox_min.tolist(),
                              "bbox_max": m.bbox_max.tolist()} for m in meshes]}
        capabilities = build_scene_capabilities(scene, require_host_execution=self.production_mode,
            scene_fingerprint=fingerprint, object_ids=[mesh.object_id for mesh in meshes[:8]])
        facts['scene_capabilities'] = capabilities
        picture = None
        render_work_limited = False
        try:
            if not include_image:
                raise ValueError("image_not_requested_by_text_only_host")
            active = [m.object_id for m in meshes if m.is_focal_target]
            with span('overview.render'):
                image, visual_metadata = render_scene_canvas(meshes, self.config.get("quad_size", 128),
                    focal_id=active[0] if len(active) == 1 else None)
            with span('overview.png', kind='encoding'):
                stream = io.BytesIO(); image.save(stream, format="PNG")
            with span('overview.base64', kind='encoding'):
                picture = {"type": "image", "mimeType": "image/png",
                           "data": base64.b64encode(stream.getvalue()).decode("ascii")}
            facts["canvas"] = visual_metadata
        except ValueError as exc:
            render_work_limited = isinstance(exc, RenderWorkLimitError)
            facts["canvas"] = {"omitted": "text_only_host_delivery" if not include_image
                               else "rendering_resource_or_numeric_limit", "detail": str(exc)}
        return {"schema_version": "1.0", "event": "before_model", "session_id": session_id,
                "route": "engine", "reason_codes": ["scene_overview_pair_required"],
                "scene_revision": scene["revision"], "scene_fingerprint": fingerprint,
                "observation_id": None, "cache_hit": False, "engine_invoked": True,
                "allow_action": None, "measurement_valid": None, "axes_valid": None,
                "context_text": json.dumps(facts, ensure_ascii=True), "image": picture,
                'scene_capabilities': capabilities,
                "requires_reobserve": True, "execution_scope": "scene_overview_only"}, render_work_limited

    @_request('observe')
    def observe(self, session_id, task_instruction="", focal_id=None, reference_id=None, *, include_image=True,
                goal=None, query=None, task_context=None, scene_delta=None, _include_witness_triangles=False,
                paired_closeup=False, whole_shape_first_look=False):
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("session_id required")
        if not isinstance(task_instruction, str):
            raise ValueError("task_instruction must be text")
        if type(include_image) is not bool:
            raise ValueError("include_image must be boolean")
        ordinary_first_look = (include_image and not task_instruction and query is None
            and focal_id is None and reference_id is None and goal is None
            and task_context is None and scene_delta is None
            and not self.config.get('focal_name') and not self.config.get('reference_name'))
        query = validate_query(query)
        if query['mode'] == 'whole_shape_observe':
            continuation = 'continue_from' in query
            if continuation and not whole_shape_first_look:
                raise ValueError('whole_shape_continuation_disabled')
            if query.get('view_intent') == 'native_appearance' and not include_image:
                raise ValueError('whole_shape_native_refocus_requires_include_image_true')
            if ((include_image and query.get('evidence_ref') is None)
                    or focal_id is not None or reference_id is not None or goal is not None
                    or scene_delta is not None or task_context is not None
                    or ((query.get('evidence_ref') is not None or continuation) and task_instruction)
                    or len(task_instruction.encode('utf8')) > 2048):
                raise ValueError('whole_shape_observe requires a read-only whole-shape request or evidence_ref')
            if query.get('view_intent') == 'native_appearance':
                return self._observe_native_refocus(session_id, query['evidence_ref'])
            return self._observe_whole_shape(session_id, query, include_image=include_image,
                                             paired_closeup=paired_closeup)
        if query['mode'] == 'native_appearance':
            if (not include_image or task_instruction or focal_id is not None or reference_id is not None
                    or goal is not None or scene_delta is not None or task_context is not None):
                raise ValueError('native_appearance requires only the current scene camera and image output')
            observation, _ = self._observe_native_appearance(session_id)
            return observation
        if query['mode'] == 'registered_frame_pick':
            intent = query.get('view_intent')
            if (include_image != (intent is not None) or task_instruction or focal_id is not None
                    or reference_id is not None or goal is not None or scene_delta is not None or task_context is not None):
                if intent in ('alternate_oblique', 'alternate_oblique_native'):
                    raise ValueError('native_point_oblique_requires_image_and_only_frame_and_pixel')
                if intent == 'local_native_context':
                    raise ValueError('local_native_context_requires_image_and_only_frame_and_pixel')
                raise ValueError('registered_frame_pick accepts only its frame and pixel, without image output')
            return self._observe_registered_frame_pick(session_id, query)
        if query['mode'] == 'source_region':
            if (task_instruction or focal_id is not None or reference_id is not None
                    or goal is not None or scene_delta is not None):
                raise ValueError('source_region accepts region and reference selectors only in query')
            if 'view_intent' in query and not include_image:
                raise ValueError('alternate_oblique requires image output and the issued region_ref and prior_frame')
            return self._observe_source_region(session_id, query, include_image=include_image)
        if query['mode'] == 'active_observation':
            if (focal_id is not None or reference_id is not None or goal is not None or scene_delta is not None):
                raise ValueError('active_observation accepts visual observation without instruction, pair, goal or scene_delta')
            if task_instruction:
                if not task_instruction.strip() or set(query) != {'mode'} or task_context is not None:
                    raise ValueError('active_observation task_instruction requires nonempty text and query.mode only')
                from .task_focus import parse_task_focus, task_focus_resolution, task_focus_unknown
                parsed = parse_task_focus(task_instruction)
                if parsed is None:
                    result = task_focus_unknown(task_focus_resolution())
                    result['session_id'] = session_id
                    return result
                return self._observe_active_observation(session_id, include_image=include_image, instruction=parsed)
            selector = query['objects'][0] if 'objects' in query else None
            options = {'focus': query['focus']} if 'focus' in query else {}
            return self._observe_active_observation(session_id, include_image=include_image,
                selector=selector, task_query=query.get('task_query'), region_task=query.get('region_task'), **options)
        if query['mode'] == 'directory':
            if (include_image or task_instruction or focal_id is not None or reference_id is not None
                    or goal is not None or scene_delta is not None):
                raise ValueError('directory requires include_image=false and no instruction, pair, goal or scene_delta')
            return self._observe_directory(session_id)
        if query['mode'] == 'surface_scan':
            if (include_image or focal_id is not None or reference_id is not None
                    or goal is not None or scene_delta is not None):
                raise ValueError('surface_scan requires text observation without pair selectors, goal or scene_delta')
            return self._observe_surface_scan(session_id, query)
        if query['mode'] == 'surface_nearest':
            selector = query['objects'][0] if 'objects' in query else None
            if selector is not None and focal_id is not None:
                raise ValueError('surface_nearest accepts query.objects or focal_id, not both')
            if (include_image or (selector is None and (type(focal_id) is not str or not focal_id.strip()
                    or len(focal_id.encode('utf8')) > 256)) or reference_id is not None
                    or goal is not None or scene_delta is not None):
                raise ValueError('surface_nearest requires one target, include_image=false and no reference, goal or scene_delta')
            return self._observe_surface_nearest(session_id, focal_id, selector=selector)
        if query['mode'] == 'task':
            if (include_image or focal_id is not None or reference_id is not None
                    or goal is not None or scene_delta is not None):
                raise ValueError('task queries require include_image=false and selectors only in query.objects or query.target/query.candidates')
            if _include_witness_triangles:
                return self._observe_task(session_id, query, include_witness_triangles=True)
            return self._observe_task(session_id, query)
        if query['mode']=='mesh_surface':
            if goal is not None or reference_id is not None or scene_delta is not None:raise ValueError('Surface reads do not accept pair goals or scene deltas')
            from .surface_task_service import observe
            return observe(self,session_id,query,include_image=include_image,focal_id=focal_id)
        if query['mode']=='mesh_structure':
            if goal is not None or reference_id is not None or scene_delta is not None:
                raise ValueError('Structure task does not accept pair goals, reference objects or scene deltas')
            from .structure_task_service import observe
            return observe(self,session_id,query,include_image=include_image,focal_id=focal_id)
        if query.get('alignment_evidence') is False and include_image:
            raise ValueError('alignment_evidence=false requires include_image=false')
        scene_delta = validate_scene_delta_request(scene_delta)
        if not self.config.get("enabled", True):
            return {"status": "disabled", "session_id": session_id, "routing": None}
        rejected = self._identity_rejection()
        if rejected is not None:
            return rejected
        with self._locked() as (value, runtime), self._observation_scope():
            if value.get("inflight") or runtime.status["quarantined"]:
                return {"status": "host_quarantined", "session_id": session_id, "routing": None}
            # import_state detaches live sessions/history from this loaded
            # runtime. Retain that large dictionary by reference; copy every
            # other envelope field so a ledger edit cannot mask a change.
            observation_baseline = ({key: old if key == 'runtime' else copy.deepcopy(old)
                for key, old in value.items()} if type(value.get('runtime')) is dict else None)
            self._check_request_budget('before_host_capture')
            with span('host.capture', kind='host'):
                captured = self.host.capture_scene()
            self._check_request_budget('after_host_capture')
            observation_capture = None
            with span('scene.validate'):
                if _reuse_observation_capture(captured):
                    observation_capture = _ValidatedObservation(captured)
                    scene, meshes, fingerprint = (observation_capture.scene,
                        observation_capture.meshes, observation_capture.fingerprint)
                else:
                    scene, meshes, fingerprint = _validated_scene(captured)
            delta_base = None
            if scene_delta:
                delta_base = runtime.router.scene_cache.find_snapshot(
                    scene_delta['base_revision'], scene_delta['base_fingerprint'])
            with span('observation.resolve_prompt_pair'):
                focal_id, reference_id, pair_resolution = self._observation_pair(
                    scene, task_instruction, focal_id, reference_id, self.config, fingerprint)
            query = validate_query(query, object_ids=[m['object_id'] for m in scene['meshes']], focal_id=focal_id)
            goal = _bound_goal(goal, focal_id, reference_id)
            visual_delivery, native_caps = self._native_visual_policy(query,include_image,focal_id,reference_id)
            projection_requested=include_image and native_caps is None
            render_work_limited = False
            if focal_id and reference_id:
                prepared = runtime._before_model_on_captured_scene(scene=scene,
                    session_id=session_id, task_instruction=task_instruction,
                    focal_id=focal_id, reference_id=reference_id, messages=[], format="mcp",
                    include_image=projection_requested, supports_images=projection_requested,
                    final_include_image=include_image, query=query,
                    _validated_observation=observation_capture)
                routing = prepared["routing"]
                status = ("partial" if routing.get("observation_status") == "partial" else "observed") if routing["route"] == "engine" else "blocked"
                if 'support_plane_discovery' in query and 'support_plane_discovery' not in routing:
                    discovery = {'status': 'unknown', 'candidates': [],
                        'total_candidate_count': None, 'omitted_candidate_count': None,
                        'ambiguous': None, 'reason_codes': ['observation_pipeline_blocked'],
                        'scene_revision': scene['revision'], 'scene_fingerprint': fingerprint,
                        'focal_id': focal_id, 'reference_id': reference_id,
                        'scope': 'current_pair_support_plane_discovery_not_execution_authorization',
                        'execution_authority': False}
                    routing['support_plane_discovery'] = discovery
                    facts = json.loads(routing['context_text'])
                    facts['support_plane_discovery'] = copy.deepcopy(discovery)
                    routing['context_text'] = json.dumps(facts, ensure_ascii=True, allow_nan=False)
            else:
                observation_capture = None
                routing, render_work_limited = self._overview(
                    scene, meshes, fingerprint, session_id, projection_requested)
                facts = json.loads(routing['context_text'])
                facts['scene_memory'] = runtime.router.scene_cache.record_scene(scene)
                facts['attention'] = {'decision': 'hold', 'reason_codes': ['contact_pair_not_established']}
                overview_query = {'mode': query['mode'],
                    'status': 'complete' if query['mode'] == 'overview' else 'unknown',
                    'requested_object_ids': list(query.get('object_ids', [])),
                    'exact_object_ids': [], 'unresolved_object_ids': list(query.get('object_ids', [])),
                    'ranked_object_ids': None, 'max_exact_pairs': query['max_exact_pairs'],
                    'exact_pair_count': 0,
                    'reason_codes': [] if query['mode'] == 'overview' else ['query_pair_required']}
                if query['mode'] == 'top1':
                    overview_query['top1'] = {'status': 'unknown', 'nearest_object_ids': None,
                        'unique': None, 'signed_clearance_m': None,
                        'excluded_by_lower_bound_ids': [], 'comparison_guard_m': None,
                        'pruning_threshold_m': None,
                        'proof_method': 'exact_candidates_and_strict_outward_aabb_lower_bounds',
                        'tie_scope': 'equal_unrounded_engine_distances_not_physical_equivalence',
                        'execution_authority': False}
                facts['query_result'] = overview_query
                if 'support_plane_discovery' in query:
                    facts['support_plane_discovery'] = {
                        'status': 'unsupported', 'candidates': [],
                        'total_candidate_count': 0, 'omitted_candidate_count': 0,
                        'ambiguous': None, 'reason_codes': ['target_pair_not_established'],
                        'scene_revision': scene['revision'], 'scene_fingerprint': fingerprint,
                        'focal_id': focal_id, 'reference_id': reference_id,
                        'scope': 'current_pair_support_plane_discovery_not_execution_authorization',
                        'execution_authority': False}
                    routing['support_plane_discovery'] = copy.deepcopy(facts['support_plane_discovery'])
                if query.get('visual_diagnostic') == 'contact_section':
                    facts['visual_diagnostics'] = {'kind': 'contact_section', 'status': 'unavailable',
                        'reason': 'exact_target_pair_not_established', 'execution_authority': False,
                        'natural_visibility_certified': False}
                if query.get('label_object_ids'):
                    facts['label_presentation'] = {
                        'status': 'unavailable', 'reason': 'target_pair_not_established',
                        'visual_focus_requested_ids': list(query['label_object_ids']),
                        'scope': 'display_request_only_not_geometry_or_execution',
                        'execution_authority': False}
                routing['query_result'] = copy.deepcopy(overview_query)
                routing['context_text'] = json.dumps(facts, ensure_ascii=True, allow_nan=False)
                status = "overview"
                # Unpaired observation cannot retain a previous clearance token.
                state = runtime.export_state()
                state["sessions"] = [item for item in state["sessions"] if item[0] != session_id]
                runtime.import_state(state)
            if pair_resolution is not None:
                # Observation-local evidence travels through both text hooks
                # and MCP brief projection; it is not cached execution state.
                facts = json.loads(routing['context_text'])
                facts['pair_resolution'] = copy.deepcopy(pair_resolution)
                routing['context_text'] = json.dumps(facts, ensure_ascii=True, allow_nan=False)
            # Validate before state commit, but attach pixels only to a detached
            # delivery after _save. Neither cache nor authority history stores
            # native PNG bytes, a private audit or the native public plan.
            native_visual = None
            if native_caps is not None:
                if routing.get('route')=='engine':
                    native_visual=self._read_native_visual(captured,native_caps,focal_id,reference_id,query)
                else:
                    visual_delivery.update(source='none',status='unavailable',
                        reason_code='observation_pipeline_blocked')
            self._save(value, runtime, _observation_baseline=(observation_baseline
                if routing.get('cache_hit') is True else None))
            routing=copy.deepcopy(routing)
            if native_visual is not None:
                routing.pop('image',None)
                routing['images']=native_visual['images']
                visual_delivery.update(status='delivered',image_count=len(native_visual['images']),
                    plan=native_visual['plan'])
                facts=json.loads(routing['context_text'])
                facts['canvas']={'source':'blender_native_multiscale','image_count':len(native_visual['images']),
                    'framing':'native_overview_with_optional_local_window',
                    'visibility_scope':'one_central_ray_not_complete_visibility', 'execution_authority':False}
                if native_visual['plan']['schema_version']=='native-task-gap-plan-v2':
                    facts['canvas'].update(visibility_scope='three_samples_not_complete_visibility',
                        task_quality_scope='bounded_axis_box_gap_opportunity_not_pixel_metrology')
                elif native_visual['plan']['schema_version']=='native-dense-focus-plan-v3':
                    facts['canvas'].update(task_quality_scope='projected_bounds_opportunity_not_thin_section_or_complete_visibility')
                routing['context_text']=json.dumps(facts,ensure_ascii=True,allow_nan=False)
            elif include_image:
                count=int(routing.get('image') is not None)
                visual_delivery.update(status='delivered' if count else 'unavailable',image_count=count)
            result = {"status": status, "implementation_revision": IMPLEMENTATION_REVISION,
                      'runtime_identity': self.describe_runtime(),
                      "session_id": session_id, "routing": routing,
                       "query_result": copy.deepcopy(routing.get('query_result')),
                       "host_execution": copy.deepcopy(scene.get("host_execution")),
                      "objects": [{k: m[k] for k in ("object_id", "name", "mark_label")} for m in scene["meshes"]],
                      'visual_delivery':visual_delivery, **_goal_fields(scene, goal)}
            if pair_resolution is not None:
                result['pair_resolution'] = copy.deepcopy(pair_resolution)
            if 'support_plane_discovery' in routing:
                result['support_plane_discovery'] = copy.deepcopy(routing['support_plane_discovery'])
            if scene_delta is not None:
                from .scene_delta import make_scene_delta
                with span('observation.delta_transport', kind='encoding'):
                    try:
                        result['scene_transport'] = make_scene_delta(delta_base, scene)
                    except ValueError:
                        if delta_base is None:
                            raise
                        # Old history can predate a newer metadata contract.
                        # Rebuild delivery from the current validated capture;
                        # do not reset history, pending writes or quarantine.
                        result['scene_transport'] = make_scene_delta(None, scene)
                        result['scene_transport_diagnostic'] = {
                            'base_status': 'invalid_or_unusable_full_resync',
                            'execution_authority': False}
        self.record_event("observe", session_id=session_id, status=status,
            scene_revision=routing["scene_revision"], engine_invoked=routing["engine_invoked"])
        if ordinary_first_look and routing.get('image') is None and not routing.get('images'):
            work = routing.get('geometry_work_budget', {})
            reason = None
            if status == 'overview' and render_work_limited:
                reason = 'overview_render_work_limit'
            elif (status == 'blocked' and routing.get('reason_codes') == ['geometry_resource_limit']
                    and work.get('within_budget') is False and work.get('purpose') == 'mesh_validation'):
                reason = 'geometry_resource_limit'
            if reason is not None:
                native = self._try_native_first_look(session_id, captured)
                if native is not None:
                    # The verified render restore can advance the host capture revision.
                    appearance, captured = native
                    result['_native_first_look'] = {**appearance, 'reason': reason}
        if whole_shape_first_look and ordinary_first_look:
            result['whole_shape_first_look'] = self._try_whole_shape_first_look(
                session_id, captured, has_native_frame='_native_first_look' in result)
        return result

    @_request('arm_twist_observe')
    def observe_arm_twist(self, session_id, selection, *, task_context=None):
        """Read one explicit local arm selection without the action runtime."""
        if type(session_id) is not str or not session_id.strip():
            raise ValueError('session_id required')
        if type(selection) is not dict:
            raise ValueError('selection must be an object')
        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id}
        with self._read_context.lock, self._observation_scope():
            rejected, _ = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            if self.production_mode:
                from .blender_mcp_host import BlenderMCPHost
                if isinstance(self.host, BlenderMCPHost):
                    paths = {'human_eye_plugin/' + name + '.py' for name in
                        ('rig_pose', 'arm_twist_source', 'arm_twist_expert', 'arm_twist_weights')}
                    expected = {row['path']: row['sha256'] for row in self._identity['source_files']
                                if row['path'] in paths}
                    if getattr(self.host, '_readonly_arm_twist_sources_sha256', None) != expected:
                        return {'status': 'implementation_mismatch', 'executed': False,
                            'verified': False, 'execution_verified': False, 'allow_action': False,
                            'runtime_identity': self.describe_runtime(),
                            'reason_codes': ['host_bridge_source_mismatch']}
            self._check_request_budget('before_arm_twist_read')
            with span('host.arm_twist_observe', kind='host'):
                result = self.host.observe_arm_twist(selection)
            self._check_request_budget('after_arm_twist_read')
            result['source']['runtime_source_sha256'] = self._identity['source_sha256']
        self.record_event('arm_twist_observe', session_id=session_id, status=result['status'])
        self._check_request_budget('before_arm_twist_result')
        return result

    def _observe_directory(self, session_id):
        """Read a source-bound directory without establishing a full-scene baseline."""
        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        context = self._read_context
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            capture = getattr(self.host, 'capture_directory', None)
            if not callable(capture):
                raise ValueError('directory_host_not_supported')
            now = time.perf_counter_ns()
            remaining = self._check_request_budget('before_host_capture')
            timeout = getattr(self.host, 'timeout_s', getattr(self.host, 'timeout', 10.))
            deadline = now + int((timeout if remaining is None else min(timeout, remaining)) * 1e9)
            with span('host.capture', kind='host'):
                result = capture(deadline, 64 * 1024 * 1024)
            self._check_request_budget('after_host_capture')
            self._validate_directory(result)
            self._bind_read_result(result, source_check)
        self.record_event('observe', session_id=session_id, status=result['status'],
            directory_sha256=result['directory_sha256'], engine_invoked=False)
        self._check_request_budget('before_directory_result')
        return result

    def _validate_directory(self, packet):
        from .blender_host import _bounds_midpoint
        core_keys = {'schema', 'result_kind', 'status', 'unit', 'coordinate_frame',
                     'objects', 'coverage', 'binding', 'execution_authority'}
        if (type(packet) is not dict or set(packet) != core_keys | {'directory_sha256', 'capture_state', 'cache_hit'}
                or packet.get('schema') != 'human-eye-directory-v1'
                or packet.get('result_kind') != 'scene_directory' or packet.get('status') != 'complete'
                or packet.get('unit') != 'm' or packet.get('coordinate_frame') != 'world'
                or packet.get('execution_authority') is not False or type(packet.get('cache_hit')) is not bool):
            raise ValueError('directory_response_contract')
        rows = packet['objects']
        if type(rows) is not list or not 1 <= len(rows) <= 256:
            raise ValueError('directory_object_coverage')
        ids = []
        for row in rows:
            self._check_request_budget('directory_validate_object')
            if (type(row) is not dict or set(row) != {'object_id', 'name', 'bbox_min', 'bbox_max', 'center'}
                    or any(type(row.get(key)) is not str or not row[key] for key in ('object_id', 'name'))
                    or len(row['object_id'].encode('utf8')) > 256):
                raise ValueError('directory_object_contract')
            vectors = [row[key] for key in ('bbox_min', 'bbox_max', 'center')]
            if any(type(vector) is not list or len(vector) != 3
                    or any(type(value) not in (int, float) or not math.isfinite(value) for value in vector)
                    for vector in vectors):
                raise ValueError('directory_bounds_contract')
            if (any(a > b for a, b in zip(*vectors[:2]))
                    or vectors[2] != [_bounds_midpoint(a, b) for a, b in zip(*vectors[:2])]):
                raise ValueError('directory_bounds_contract')
            ids.append(row['object_id'])
        if (type(packet['coverage']) is not dict
                or any(type(packet['coverage'].get(key)) is not int for key in ('mesh_objects', 'measured_objects'))
                or len(set(ids)) != len(ids) or packet['coverage'] !=
                {'status': 'complete', 'mesh_objects': len(rows), 'measured_objects': len(rows)}):
            raise ValueError('directory_object_coverage')
        binding = packet['binding']
        expected_host_sha = next(item['sha256'] for item in self._identity['source_files']
                                 if item['path'] == 'human_eye_plugin/blender_host.py')
        if (type(binding) is not dict or set(binding) != {'host_source_sha256', 'host_identity', 'frame', 'subframe', 'scale_length'}
                or binding['host_source_sha256'] != expected_host_sha or type(binding['frame']) is not int
                or type(binding['subframe']) not in (int, float) or not math.isfinite(binding['subframe'])
                or type(binding['scale_length']) not in (int, float)
                or not math.isfinite(binding['scale_length']) or binding['scale_length'] <= 0):
            raise ValueError('directory_source_binding')
        identity = binding['host_identity']
        if (type(identity) is not dict
                or set(identity) != {'schema_version', 'document_epoch', 'object_instances', 'capture_scope'}
                or identity['schema_version'] != '1.0' or identity['capture_scope'] != 'scene_directory'
                or not _diagnostic_sha256(identity['document_epoch'])
                or type(identity['object_instances']) is not dict or set(identity['object_instances']) != set(ids)
                or any(type(value) is not str or not value for value in identity['object_instances'].values())
                or len(set(identity['object_instances'].values())) != len(rows)):
            raise ValueError('directory_source_binding')
        state = packet['capture_state']
        selection_key = hashlib.sha256(b'["directory"]').hexdigest()
        if state is not None and (type(state) is not dict
                or set(state) != {'instance_id', 'epoch', 'revision', 'selection_key'}
                or type(state['instance_id']) is not str or not state['instance_id']
                or any(type(state[key]) is not int or state[key] < 0 for key in ('epoch', 'revision'))
                or state['selection_key'] != selection_key):
            raise ValueError('directory_capture_state')
        core = {key: packet[key] for key in core_keys}
        digest = hashlib.sha256(json.dumps(core, sort_keys=True, separators=(',', ':'),
            ensure_ascii=False, allow_nan=False).encode('utf8')).hexdigest()
        if packet['directory_sha256'] != digest:
            raise ValueError('directory_digest_mismatch')

    def _prepare_observation_task_view(self, captured, query):
        """Prepare complete task sources and any missing data before observation."""
        from .read_context import capture_key
        from .task_query import bind_objects

        target = captured.get('observation_target')
        directory = target['scene_directory'] if target is not None else captured['meshes']
        identity = target['full_scene_identity'] if target is not None else captured['host_identity']
        bound, bindings, pair_reason = bind_objects({'meshes': directory}, query['objects'])
        required = {item['object_id'] for item in bound if item is not None}
        meshes = {item['object_id']: item for item in captured['meshes']}
        parent_indices = {item['object_id']: index for index, item in enumerate(captured['meshes'])}
        missing = [item['object_id'] for item in directory if item['object_id'] in required - set(meshes)]
        work = {'supplemental_capture_calls': 0, 'supplemental_objects': 0,
                'supplement_validation_calls': 0, 'ordered_geometry_hash_calls': 0,
                'geometry_alias_parse_calls': 0, 'geometry_alias_reuses': 0,
                'additional_raster_attempts': 0}
        if missing:
            self._check_request_budget('before_observation_task_supplement')
            capture_task = getattr(self.host, 'capture_task_scene', None)
            if not callable(capture_task):
                raise ValueError('active_observation_task_supplement_not_supported')
            selectors = [{'id': oid} for oid in missing]
            with span('host.capture_task_supplement', kind='host'):
                work['supplemental_capture_calls'] += 1
                supplement = capture_task(selectors)
            self._check_request_budget('after_observation_task_supplement')
            parent_state, extra_state = capture_key(captured), capture_key(supplement)
            if parent_state is None or extra_state is None:
                raise ValueError('active_observation_task_generation_unavailable')
            if parent_state[:3] != extra_state[:3]:
                raise ValueError('active_observation_task_generation_changed')
            extra_identity = supplement.get('host_identity')
            if type(extra_identity) is not dict or extra_identity.get('document_epoch') != identity['document_epoch']:
                raise ValueError('active_observation_task_document_epoch_changed')
            if (type(extra_identity.get('object_instances')) is not dict
                    or any(extra_identity['object_instances'].get(oid) != identity['object_instances'][oid]
                           for oid in missing)):
                raise ValueError('active_observation_task_instance_changed')
            if supplement.get('task_selection', {}).get('selectors') != selectors:
                raise ValueError('active_observation_task_supplement_selection_mismatch')
            _validated_scene(supplement, _task_capture=True, _annotate_scene=False)
            work['supplement_validation_calls'] += 1
            extra_meshes = {item['object_id']: item for item in supplement['meshes']}
            if set(extra_meshes) != set(missing):
                raise ValueError('active_observation_task_supplement_object_unavailable')
            names = {item['object_id']: item['name'] for item in directory}
            if any(item['name'] != names[oid] for oid, item in extra_meshes.items()):
                raise ValueError('active_observation_task_object_changed')
            meshes.update(extra_meshes)
            work['supplemental_objects'] = len(extra_meshes)
        selected, sources = [], []
        for item in directory:
            oid = item['object_id']
            if oid not in required:
                continue
            mesh = meshes[oid]
            selected.append(dict(mesh, mark_label='#M5%04d' % len(selected)))
            ordered = {'vertices': mesh['vertices'], 'faces': mesh['faces']}
            ordered_sha = hashlib.sha256(json.dumps(ordered, sort_keys=True, separators=(',', ':'),
                ensure_ascii=True, allow_nan=False).encode('utf8')).hexdigest()
            work['ordered_geometry_hash_calls'] += 1
            object_index = parent_indices.get(oid)
            count = len(mesh['faces'])
            sources.append({'object_id': oid, 'instance_id': identity['object_instances'][oid],
                'observation_object_index': object_index, 'geometry_id': None,
                'source_triangle_count': count, 'source_triangle_index_ranges': [[0, count - 1]] if count else [],
                'ordered_geometry_sha256': ordered_sha})
        view = {'unit': 'm', 'coordinate_frame': 'world', 'source': captured['source'],
            'capture_scope': 'observation_task_objects', 'capture_state': copy.deepcopy(captured.get('capture_state')),
            'meshes': selected, 'execution_authority': False,
            'host_identity': {'schema_version': '1.0', 'document_epoch': identity['document_epoch'],
                'capture_scope': 'observation_task_objects',
                'object_instances': {item['object_id']: identity['object_instances'][item['object_id']] for item in selected}},
            'task_selection': {'selectors': query['objects'], 'bindings': bindings,
                'pair_reason': pair_reason, 'candidate_count': len(directory)}}
        work['reused_observation_objects'] = len(selected) - work['supplemental_objects']
        return view, sources, work

    def _observation_task_view(self, view, sources, work, query, parent_binding, geometry_ids):
        """Finalize one derived selection with IDs from the same cached observation."""
        from .active_observation import fingerprint

        objects = parent_binding['objects']
        if len(geometry_ids) != len(objects):
            raise ValueError('active_observation_task_geometry_mapping_mismatch')
        for source in sources:
            index = source['observation_object_index']
            if index is None:
                continue
            host = objects[index]
            if host['host_id'] != source['object_id'] or host['instance_id'] != source['instance_id']:
                raise ValueError('active_observation_task_geometry_mapping_mismatch')
            source['geometry_id'] = geometry_ids[index]
            work['geometry_alias_reuses'] += 1
        selection_key = fingerprint(['observation_task', parent_binding['source_binding_sha256'], query, sources])
        if view['capture_state'] is not None:
            view['capture_state']['selection_key'] = selection_key
        view['revision'] = 'observation-task:' + selection_key
        return view

    def _matching_source_region_producer(self, value, frame):
        """Find the current producer while the read lock is held."""
        region_ref = value['region_ref']
        registry = self._read_context.current_prepared('source_regions')
        if registry is None:
            return None
        prepared = registry['regions'].get(region_ref['region_id'])
        if prepared is None or prepared.region_ref != region_ref or prepared.observation is None:
            return None
        original = prepared.observation
        if (original['region_ref'] != region_ref or original['frames'] != [frame]
                or original['facts']['visibility'] != value['facts']['visibility']):
            return None
        # The service adds runtime source status to the producer's binding.
        binding = value['binding']
        if any(binding.get(key) != original_value for key, original_value in prepared.binding.items()):
            return None
        region, original_region = value['facts']['region'], original['facts']['region']
        if any(region[key] != original_region[key] for key in ('host_id', 'instance_id', 'object_name')):
            return None
        return prepared

    def _source_region_sample_path(self, value, frame):
        """Confirm the published sample and PNG against the current producer."""
        context = self._read_context
        if not context.lock.acquire(blocking=False):
            return None
        try:
            prepared = self._matching_source_region_producer(value, frame)
            if prepared is None:
                return None
            original = prepared.observation
            visibility = original['facts']['visibility']
            view = frame['view_name']
            path = original['frames'][0]['image_path']
            if 'sampled_pixel' not in visibility:
                return path if view == 'SCENE' else None
            pixel = visibility['sampled_pixel']
            if type(pixel) is not dict or pixel.keys() != {'row', 'column', 'source_triangle_index'}:
                return None
            row, column, face = (pixel[key] for key in ('row', 'column', 'source_triangle_index'))
            binding = prepared.binding
            scope = binding['image_scope']
            if (any(type(index) is not int or index < 0 for index in (row, column, face))
                    or face not in prepared.source_triangle_indices
                    or face not in visibility['visible_source_triangle_indices']
                    or any(visibility[key] != frame[key] for key in ('view_name', 'image_ref', 'frame_identity'))
                    or view not in binding['camera_policy']['order']
                    or visibility['image_scope'] != frame['image_scope'] or frame['image_scope'] != scope
                    or scope['participation_mask'][prepared.object_index] is not True
                    or value['task_result']['binding'] != value['binding']):
                return None
            # The producer already validated these resident arrays with the
            # original PNG. Check the cell without another NPZ read or decode.
            stored = prepared.images._frames.get(view)
            if stored is None or frame != {key: item for key, item in stored.items() if key != 'buffers'}:
                return None
            buffers = stored['buffers']
            owners = buffers['owners']
            offset = prepared.images._patch_mapping['arrays']['face_patch_offsets'][prepared.object_index]
            if (row >= owners.shape[0] or column >= owners.shape[1]
                    or owners[row, column] != prepared.object_index
                    or buffers['triangle_ids'][row, column] != offset + face):
                return None
            return path
        except (AttributeError, KeyError, IndexError, TypeError, ValueError):
            return None
        finally:
            context.lock.release()

    def _source_region_blocker_rows(self, value, frame):
        """Use retained classifications and bound each address by its own mesh."""
        from .read_context import capture_key

        context = self._read_context
        if not context.lock.acquire(blocking=False):
            return []
        try:
            prepared = self._matching_source_region_producer(value, frame)
            if prepared is None or value['task_result']['binding'] != value['binding']:
                return []
            original = prepared.observation
            capture = capture_key(prepared.binding)
            generation = prepared.region_ref['capture_generation']
            if (capture is None or capture != capture_key(original['binding']) or generation is None
                    or capture[:3] != (generation['instance_id'], generation['epoch'], generation['revision'])):
                return []
            constructed = original.get('constructed_frames')
            if (type(constructed) is not list or constructed != value.get('constructed_frames')
                    or constructed.count(frame) != 1):
                return []
            attempts = original['view_attempts']
            if (attempts != value['view_attempts']
                    or [attempt['view_name'] for attempt in attempts] != prepared.binding['camera_policy']['order']):
                return []
            mask = prepared.binding['image_scope']['participation_mask']
            rows = []
            for attempt in attempts:
                blocker = attempt.get('first_blocker')
                if (attempt['status'] != 'positive_area_occlusion' or 'first_tie' in attempt
                        or not isinstance(blocker, dict)):
                    continue
                index, face = blocker.get('object_index'), blocker.get('source_triangle_index')
                area = blocker.get('overlap_area_screen_exact')
                if (type(index) is not int or not 0 <= index < len(prepared.meshes) or mask[index] is not True
                        or type(face) is not int or not 0 <= face < len(prepared.meshes[index].faces)
                        or index == prepared.object_index and face in prepared.source_triangle_indices
                        or type(area) is not str):
                    continue
                try:
                    if Fraction(area) > 0:
                        rows.append([attempt['view_name'], index, face])
                except (ValueError, ZeroDivisionError):
                    continue
            return rows
        except (KeyError, IndexError, TypeError, ValueError):
            return []
        finally:
            context.lock.release()

    def _measure_selective_source_region(self, session_id, query, *, include_image=False):
        """Exercise the isolated no-image closed-box capture and exact measurement."""
        from .query_policy import validate_source_region_query
        from .source_region import measure_selective_region

        if include_image is not False:
            raise ValueError('selective_source_region_requires_no_image')
        query = validate_source_region_query(query)
        selection = query.get('region')
        if selection is None or 'world_box_m' not in selection:
            raise ValueError('selective_source_region_requires_world_box')
        target, reference, box = selection['object'], query['reference'], selection['world_box_m']
        if target == reference:
            raise ValueError('selective_source_region_distinct_objects_required')
        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        capture_pair = getattr(self.host, 'capture_source_region_pair', None)
        if not callable(capture_pair):
            raise ValueError('selective_source_region_host_unavailable')

        started = time.perf_counter_ns()
        with self._request_budget(), self._read_context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            remaining = self._check_request_budget('before_selective_source_region_capture')
            deadline_ns = time.perf_counter_ns() + int((30 if remaining is None else remaining) * 1e9)
            def checkpoint(stage):
                self._check_request_budget(stage)
                if time.perf_counter_ns() >= deadline_ns:
                    raise RequestBudgetError('expired', stage)

            capture_started = time.perf_counter_ns()
            with span('host.capture_source_region_pair', kind='host'):
                capture = capture_pair(target, reference, box, deadline_ns, 64 * 1024 * 1024)
            capture_closed = time.perf_counter_ns()
            checkpoint('after_selective_source_region_capture')
            result = measure_selective_region(capture, target, reference, box,
                getattr(self.host, '_readonly_host_source_sha256', None), checkpoint)
            result['session_id'] = session_id
            self._bind_read_result(result, source_check)
            result['stages']['host_read'] = {'started_ns': capture_started, 'closed_ns': capture_closed,
                                            'elapsed_ns': capture_closed - capture_started}
            checkpoint('before_selective_source_region_result')
            closed = time.perf_counter_ns()
            result['stages']['service_total'] = {'started_ns': started, 'closed_ns': closed,
                                                 'elapsed_ns': closed - started}
            return result

    def _register_observation_frames(self, cards):
        from .registered_frame_pick import RegisteredFrame

        context = self._read_context
        with context.lock:
            retained = []
            for card in cards:
                if isinstance(card, RegisteredFrame) and card.closeup is None:
                    original = context.registered_observation_frame(card.token)
                    if (isinstance(original, RegisteredFrame) and original.closeup is not None
                            and replace(original, closeup=None) == card):
                        card = original
                retained.append(card)
            context.register_observation_frames(retained)

    def _native_appearance_deadline(self, stage):
        remaining = self._check_request_budget(stage)
        duration = min(30., getattr(self.host, 'timeout_s', 30.))
        return time.perf_counter_ns() + int(min(duration, remaining if remaining is not None else duration) * 1e9)

    def _try_native_first_look(self, session_id, expected_capture):
        from .blender_process import HostRemoteError
        from .read_context import capture_key

        if (capture_key(expected_capture) is None
                or not callable(getattr(self.host, 'render_native_appearance', None))
                or not callable(getattr(self.host, 'pick_native_appearance', None))):
            return None
        try:
            native, capture = self._observe_native_appearance(session_id, expected_capture=expected_capture)
        except (ValueError, HostRemoteError) as exc:
            reason = str(exc)
            if isinstance(exc, HostRemoteError):
                if exc.error['type'] != 'ValueError' or exc.error['mutation_uncertain'] is not False:
                    raise
                reason = exc.error['message']
            if reason not in _NATIVE_FIRST_LOOK_REFUSALS:
                raise
            self.record_event('native_first_look_refused', session_id=session_id, reason=reason)
            return None
        return (native, capture) if native.get('status') == 'complete' else None

    def _try_whole_shape_first_look(self, session_id, captured, *, has_native_frame):
        from .blender_process import HostRemoteError

        public = {'status': 'unknown', 'scope': 'sampled_current_visible_whole_subject',
                  'subject': None, 'candidates': [], 'read_only': True, 'execution_authority': False,
                  'artistic_defect_confirmed': False,
                  'evidence_scope': 'Suggested regions and tested first surfaces. Unprobed and occluded surfaces remain unknown.'}
        anchor = _whole_shape_first_look_anchor(captured)
        observe = getattr(self.host, 'whole_shape_observe', None)
        if anchor is None or not callable(observe):
            return {**public, 'reason': 'whole_shape_first_look_current_source_unavailable'}
        with self._read_context.lock, self._observation_scope():
            rejected, _ = self._read_source_identity()
            if rejected is not None:
                return {**public, 'reason': 'whole_shape_first_look_host_identity_unavailable'}
            deadline = self._native_appearance_deadline('before_whole_shape_first_look')
            try:
                with span('host.whole_shape_first_look', kind='host'):
                    reply = observe(deadline_ns=deadline, expected_source=anchor)
            except (ValueError, TimeoutError, HostRemoteError) as exc:
                reason = str(exc)
                if isinstance(exc, HostRemoteError):
                    if (exc.error['type'] not in ('ValueError', 'TimeoutError')
                            or exc.error['mutation_uncertain'] is not False):
                        raise
                    reason = exc.error['message']
                if reason not in _WHOLE_SHAPE_FIRST_LOOK_REFUSALS:
                    raise
                self._check_request_budget('after_whole_shape_first_look')
                if has_native_frame and reason in _WHOLE_SHAPE_FIRST_LOOK_GRID_REFUSALS:
                    with span('host.capture', kind='host'):
                        current = self.host.capture_scene()
                    self._check_request_budget('after_whole_shape_first_look_frame_validation')
                    if current != captured:
                        raise ValueError('whole_shape_first_look_scene_changed') from exc
                self.record_event('whole_shape_first_look_refused', session_id=session_id, reason=reason)
                return {**public, 'reason': reason}
            self._check_request_budget('after_whole_shape_first_look')
            try:
                return _compact_whole_shape_first_look(captured, reply, anchor, public)
            except (KeyError, IndexError, TypeError, ValueError, OverflowError):
                return {**public, 'reason': 'whole_shape_first_look_unproved_reply'}

    def _observe_whole_shape(self, session_id, query, *, include_image=False, paired_closeup=False):
        closeup_started = time.perf_counter_ns() if include_image else None
        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        observe = getattr(self.host, 'whole_shape_observe', None)
        if not callable(observe):
            raise ValueError('whole_shape_observe_unsupported_by_current_host')
        reference = query.get('evidence_ref')
        continuation = query.get('continue_from')
        with self._read_context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            deadline = self._native_appearance_deadline('before_whole_shape_observe')
            recall_started = time.perf_counter_ns()
            with span('host.whole_shape_observe', kind='host'):
                if continuation is None:
                    reply = observe(deadline_ns=deadline, evidence_ref=reference)
                else:
                    reply = observe(deadline_ns=deadline, continue_from=continuation)
            recall_closed = time.perf_counter_ns()
            self._check_request_budget('after_whole_shape_observe')
            status = reply.get('status')
            if continuation is not None:
                candidates = reply.get('candidates')
                expected_count = {'observed_additional_region': 1, 'no_remaining_supported_region': 0}
                if (status not in expected_count or reply.get('continued_from') != continuation
                        or reply.get('artistic_defect_confirmed') is not False or type(candidates) is not list
                        or len(candidates) != expected_count[status]):
                    raise ValueError('whole_shape_continuation_invalid_host_reply')
                if candidates:
                    candidate, = candidates
                    validated = validate_query({'mode': 'whole_shape_observe', 'evidence_ref': candidate['evidence_ref']})
                    if validated['evidence_ref'] == continuation:
                        raise ValueError('whole_shape_continuation_invalid_host_reply')
                return {'result_kind': 'whole_shape_observe', 'status': status,
                        'candidates': candidates, 'artistic_defect_confirmed': False,
                        'read_only': True, 'execution_authority': False}
            if reference is None:
                if status not in ('observed_whole_subject', 'unknown') or type(reply.get('candidates')) is not list or len(reply['candidates']) > 4:
                    raise ValueError('whole_shape_observe_invalid_host_reply')
            elif status != 'observed_current_evidence' or reply.get('region', {}).get('evidence_ref') != reference:
                raise ValueError('whole_shape_observe_reference_mismatch')
            if include_image:
                result = self._observe_source_region(session_id, {'mode': 'source_region'}, include_image=True,
                    _whole_shape_evidence=reply, _paired_closeup=paired_closeup)
                result['work']['whole_shape_recall_calls'] = 1
                result['work']['whole_shape_recall_scene_rays'] = reply['work']['reread_scene_rays']
                result['stages']['whole_shape_recall'] = dict(started_ns=recall_started, closed_ns=recall_closed,
                                                            elapsed_ns=recall_closed - recall_started)
                closeup_closed = time.perf_counter_ns()
                result['stages']['whole_shape_closeup_total'] = dict(
                    started_ns=closeup_started, closed_ns=closeup_closed, elapsed_ns=closeup_closed - closeup_started)
                return result
            value = {key: field for key, field in reply.items() if key not in ('_priority_order', '_surface_support_work',
                                             '_local_peak_work', '_local_peak_order')}
            value.update(result_kind='whole_shape_observe', session_id=session_id,
                         read_only=True, execution_authority=False)
            self._bind_read_result(value, source_check)
        return value

    def _observe_native_refocus(self, session_id, evidence_ref):
        from .active_observation_host import source_binding
        from .native_appearance import _project_native
        from .registered_frame_pick import prepare_native_appearance

        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        context = self._read_context
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            render = getattr(self.host, 'render_native_refocus', None)
            if not callable(render):
                return dict(result_kind='whole_shape_observe', status='unknown', read_only=True,
                    execution_authority=False, native_refocus=dict(evidence_ref=evidence_ref, status='unknown',
                    reason='native_refocus_unsupported_by_current_host'))
            self._check_request_budget('before_native_refocus_capture')
            with span('host.capture', kind='host'):
                before = self.host.capture_scene()
            deadline = self._native_appearance_deadline('before_native_refocus_render')
            self.record_event('native_appearance_render_request', session_id=session_id)
            with span('host.native_refocus', kind='host'):
                reply = render(evidence_ref, deadline)
            self._check_request_budget('after_native_refocus_render')
            with span('host.capture', kind='host'):
                capture = self.host.capture_scene()
            self._check_request_budget('after_native_refocus_restore')
            restored = reply.get('restored_binding')
            attempts = reply.get('render_attempts')
            elapsed = reply.get('render_elapsed_ns')
            if (reply.get('evidence_ref') != evidence_ref or reply.get('render_restored') is not True
                    or reply.get('capture_state_before') != before.get('capture_state')
                    or not _same_first_look_source(before, reply, capture)
                    or not isinstance(restored, dict) or restored.get('capture_state') != capture['capture_state']
                    or restored.get('host_identity') != capture['host_identity']
                    or restored.get('source_revision') != capture['revision']
                    or restored.get('display_sha256') != capture['display_snapshot']['sha256']
                    or type(attempts) is not int or attempts not in (0, 1)
                    or type(elapsed) is not int or elapsed < 0):
                raise ValueError('native_refocus_restore_binding_mismatch')
            binding = source_binding(capture)
            context.activate(capture, 'native_appearance', None)
            work = dict(capture_calls=2, native_raster_attempts=attempts, raster_attempts=attempts,
                        raster_completed=0, PNG_bytes=0, NPZ_bytes=0)
            proof = dict(evidence_ref=evidence_ref)
            if 'refocus_error' in reply:
                reason = reply['refocus_error']
                if not isinstance(reason, str) or 'native_frame_id' in reply or 'image_base64' in reply:
                    raise ValueError('native_refocus_invalid_failed_render_receipt')
                proof.update(status='unknown', reason=reason)
                return dict(result_kind='whole_shape_observe', status='unknown', reason=reason,
                            read_only=True, execution_authority=False, native_refocus=proof,
                            work=work, stages={'host_render_ns': elapsed})
            header = reply['binding']
            pose, original = header['camera'], restored['camera']
            if (attempts != 1 or header != {**restored, 'camera': pose}
                    or (pose['view_matrix'], pose['projection_matrix']) ==
                       (original['view_matrix'], original['projection_matrix'])):
                raise ValueError('native_refocus_child_camera_unproved')
            witness, match = reply['witness'], reply['same_surface']
            pixel, point = match['pixel'], match['point_world_m']
            index, triangle = match['object_index'], match['source_triangle_index']
            scale = reply['scene_units_to_m']
            if (type(index) is not int or not 0 <= index < len(capture['meshes'])
                    or type(triangle) is not int or not 0 <= triangle < len(capture['meshes'][index]['faces'])
                    or type(scale) not in (float, int) or not math.isfinite(scale) or scale <= 0
                    or witness['status'] != 'verified_visible_native_surface' or witness['triangle'] != triangle
                    or witness['source_object_id'] != capture['meshes'][index]['object_id']
                    or witness['source_uid'] != capture['host_identity']['object_instances'][witness['source_object_id']]
                    or witness['source_object_id'] not in header['visible_host_ids']
                    or point != [coordinate * scale for coordinate in witness['xyz_world']]):
                raise ValueError('native_refocus_current_witness_unproved')
            projected, depth = _project_native(pose, point)
            w, h = pose['size_px']
            if (type(pixel) is not dict or set(pixel) != {'row', 'column', 'width', 'height'}
                    or any(type(coordinate) is not int for coordinate in pixel.values())
                    or [pixel['width'], pixel['height']] != [w, h]
                    or not (0 <= pixel['row'] < h and 0 <= pixel['column'] < w)
                    or projected != match['continuous_pixel_rc']
                    or any(abs(a - b) >= .1 for a, b in zip(projected, (pixel['row'], pixel['column'])))
                    or not math.isclose(depth, match['continuous_camera_depth_m'], rel_tol=2**-20, abs_tol=2**-20)):
                raise ValueError('native_refocus_pixel_binding_unproved')
            directory = self.state_path.with_name(self.state_path.name + '.active_observation')
            card, frame = prepare_native_appearance(reply, capture, binding, directory)
            proof.update(status='complete', image_kind='original_native_appearance', pixel=pixel,
                         continuous_pixel_rc=projected, point_world_m=point, source_triangle_index=triangle,
                         witness={key: witness[key] for key in ('yaw', 'pixel_rc', 'triangle', 'polygon', 'xyz_world')},
                         new_frame=dict(card.token))
            work.update(raster_completed=1, PNG_bytes=card.png_bytes)
            value = dict(result_kind='active_observation', observation_status='native_appearance',
                status='complete', session_id=session_id, binding=binding, frames=[frame],
                _registered_pick_source=card, read_only=True, execution_authority=False, native_refocus=proof,
                facts={'native_appearance': {**copy.deepcopy(card.native_binding),
                    'capture_state_before': reply['capture_state_before'], 'render_restored': True,
                    'scope': 'original_opaque_candidate_camera_geometric_first_layer'}},
                work=work, stages={'host_render_ns': elapsed})
            self._bind_read_result(value, source_check)
            return value

    def _observe_native_appearance(self, session_id, *, expected_capture=None):
        """Return the native observation and its verified restored capture."""
        from .active_observation_host import source_binding
        from .registered_frame_pick import prepare_native_appearance

        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}, None
        render = getattr(self.host, 'render_native_appearance', None)
        if not callable(render):
            raise ValueError('native_appearance_unsupported_by_current_host')
        context = self._read_context
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected), None
            deadline = self._native_appearance_deadline('before_native_appearance_render')
            self.record_event('native_appearance_render_request', session_id=session_id)
            with span('host.native_appearance_render', kind='host'):
                reply = render(deadline)
            self._check_request_budget('after_native_appearance_render')
            with span('host.capture', kind='host'):
                capture = self.host.capture_scene()
            self._check_request_budget('after_native_appearance_capture')
            if expected_capture is not None and not _same_first_look_source(expected_capture, reply, capture):
                raise ValueError('native_first_look_scene_changed')
            binding = source_binding(capture)
            directory = self.state_path.with_name(self.state_path.name + '.active_observation')
            card, frame = prepare_native_appearance(reply, capture, binding, directory)
            context.activate(capture, 'native_appearance', None)
            value = dict(result_kind='active_observation', observation_status='native_appearance',
                status='complete', session_id=session_id, binding=binding, frames=[frame],
                _registered_pick_source=card, read_only=True, execution_authority=False,
                facts={'native_appearance': {**copy.deepcopy(card.native_binding),
                    'capture_state_before': reply['capture_state_before'], 'render_restored': True,
                    'scope': 'original_opaque_scene_camera_geometric_first_layer'}},
                work={'capture_calls': 1, 'raster_attempts': 1, 'raster_completed': 1,
                      'PNG_bytes': card.png_bytes, 'NPZ_bytes': 0},
                stages={'host_render_ns': reply['render_elapsed_ns']})
            self._bind_read_result(value, source_check)
        return value, capture

    def _observe_registered_frame_pick(self, session_id, query):
        from .active_observation_host import source_binding
        from .registered_frame_pick import (NativeAppearanceFrame, _MAX_PNG_BYTES, _verified_payload,
                                            frame_source, native_sample, sample)

        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        started = time.perf_counter_ns()
        context = self._read_context
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            card = context.registered_observation_frame(query['frame'])
            if card is None:
                raise ValueError('registered_frame_pick_frame_not_registered_or_expired')
            pixel = query['pixel']
            if card.size != (pixel['width'], pixel['height']):
                raise ValueError('registered_frame_pick_frame_size_mismatch')
            intent = query.get('view_intent')
            oblique = intent in ('alternate_oblique', 'alternate_oblique_native')
            if oblique and not isinstance(card, NativeAppearanceFrame):
                raise ValueError('native_point_oblique_requires_registered_native_frame')
            if isinstance(card, NativeAppearanceFrame):
                local_context = intent == 'local_native_context'
                deadline = self._native_appearance_deadline(
                    'before_local_native_context_render' if local_context else 'before_native_appearance_pick')
                png = _verified_payload(card.png_path, card.png_bytes, card.token['image_sha256'], _MAX_PNG_BYTES)
                if local_context:
                    value = self._observe_local_native_context(session_id, card, pixel, len(png), deadline)
                else:
                    with span('host.native_appearance_pick', kind='host'):
                        reply = self.host.pick_native_appearance(card.native_frame_id, pixel, deadline)
                    self._check_request_budget('after_native_appearance_pick')
                    value = native_sample(card, reply, pixel, len(png))
                    if oblique:
                        value = self._observe_native_point_oblique(session_id, card, value,
                            native_appearance=intent == 'alternate_oblique_native')
            else:
                self._check_request_budget('before_registered_frame_pick_capture')
                capture_started = time.perf_counter_ns()
                with span('host.capture', kind='host'):
                    capture = self.host.capture_scene()
                capture_closed = time.perf_counter_ns()
                self._check_request_budget('after_registered_frame_pick_capture')
                binding = source_binding(capture)
                if frame_source(capture, binding) != card.source:
                    context.expire_observation_frames()
                    raise ValueError('registered_frame_pick_current_source_mismatch')
                validate_closed = time.perf_counter_ns()
                value = sample(card, capture, binding, pixel, self._check_request_budget)
            self._bind_read_result(value, source_check)
        if not isinstance(card, NativeAppearanceFrame):
            value['stages'].update(host_capture_ns=capture_closed - capture_started,
                current_binding_ns=validate_closed - capture_closed)
        value['stages']['service_total_ns'] = time.perf_counter_ns() - started
        self.record_event('observe', session_id=session_id, status=value['status'],
            observation_mode='registered_frame_pick', task_work=value['work'])
        return value

    def _observe_local_native_context(self, session_id, parent, pixel, parent_png_bytes, deadline):
        from .native_appearance import native_context_window
        from .registered_frame_pick import prepare_native_appearance

        render = getattr(self.host, 'render_native_context', None)
        if not callable(render):
            raise ValueError('local_native_context_unsupported_by_current_host')
        window = native_context_window(pixel)
        self.record_event('native_appearance_render_request', session_id=session_id)
        with span('host.native_context_render', kind='host'):
            reply = render(parent.native_frame_id, pixel, deadline)
        capture, binding, source = self._restore_native_parent(parent, reply, 'local_native_context')
        self._check_request_budget('after_local_native_context_restore')
        if 'context_error' in reply:
            raise ValueError(reply['context_error'])
        child_header = reply.get('binding')
        child_pose = child_header.get('camera') if isinstance(child_header, dict) else None
        parent_pose = parent.native_binding['camera']
        if (reply.get('parent_window') != window
                or reply.get('native_frame_id') == parent.native_frame_id
                or not isinstance(child_pose, dict)
                or child_header != {**reply['parent_binding'], 'camera': child_pose}
                or {key: item for key, item in child_pose.items() if key != 'projection_matrix'} !=
                   {key: item for key, item in parent_pose.items() if key != 'projection_matrix'}):
            raise ValueError('local_native_context_child_binding_mismatch')
        directory = self.state_path.with_name(self.state_path.name + '.active_observation')
        card, frame = prepare_native_appearance(reply, capture, binding, directory, source=source)
        return dict(result_kind='active_observation', observation_status='native_appearance',
            status='complete', session_id=session_id, binding=binding, frames=[frame],
            _registered_pick_source=card, read_only=True, execution_authority=False,
            local_native_context={'parent_frame': dict(parent.token), 'parent_pixel': dict(pixel),
                'parent_window': window, 'parent_size_px': list(parent.size),
                'child_size_px': list(card.size), 'child_camera': copy.deepcopy(child_pose)},
            facts={'native_appearance': {**copy.deepcopy(card.native_binding),
                'capture_state_before': reply['capture_state_before'], 'render_restored': True,
                'scope': 'original_opaque_local_camera_geometric_first_layer'}},
            work={'capture_calls': 1, 'raster_attempts': 1, 'raster_completed': 1,
                  'PNG_bytes': card.png_bytes, 'prior_PNG_bytes_read': parent_png_bytes, 'NPZ_bytes': 0},
            stages={'host_render_ns': reply['render_elapsed_ns']})

    def _restore_native_parent(self, parent, reply, entry):
        from .active_observation_host import source_binding
        from .registered_frame_pick import frame_source

        parent_header = parent.native_binding
        old_state = parent_header['capture_state']
        if (reply.get('parent_native_frame_id') != parent.native_frame_id
                or reply.get('capture_state_before') != old_state or reply.get('render_restored') is not True):
            raise ValueError(entry + '_parent_binding_mismatch')
        with span('host.capture', kind='host'):
            capture = self.host.capture_scene()
        binding = source_binding(capture)
        source = frame_source(capture, binding)
        state = capture.get('capture_state')
        if (source is None or source.generation[:2] != parent.source.generation[:2]
                or any(state[key] != old_state[key] for key in ('instance_id', 'epoch', 'selection_key'))
                or state['revision'] < old_state['revision']
                or source.ordered_sha256 != parent.source.ordered_sha256
                or source.display_identity != parent.source.display_identity or source.mask != parent.source.mask
                or capture['revision'] != parent_header['source_revision']
                or capture['host_identity'] != parent_header['host_identity']
                or reply.get('parent_binding') != {**parent_header, 'capture_state': state}):
            raise ValueError(entry + '_parent_binding_mismatch')
        # Only the requested parent proved continuity through the temporary camera.
        context = self._read_context
        context.activate(capture, entry, parent.token)
        context.register_observation_frames([replace(parent, source=source, source_binding=binding,
                                                     native_binding=copy.deepcopy(reply['parent_binding']))])
        return capture, binding, source

    def _observe_native_point_oblique(self, session_id, card, picked, *, native_appearance=False):
        from .active_observation_host import source_binding
        from .read_context import query_key
        from .registered_frame_pick import _MAX_ARRAYS_BYTES, _verified_payload, frame_source
        from .source_region import prepare_region
        from .source_region_oblique import observe_native_point_oblique

        # The native card has already been checked against the current host
        # ray reply, and its original PNG has just been verified.
        picked['local_image_path'] = str(card.png_path)
        if picked['hit'] is None:
            proof = {'status': 'unknown', 'reason': picked['reason'], 'prior_frame': dict(card.token),
                     'prior_pixel': picked['pixel'], 'prior_local_image_path': picked['local_image_path'],
                     'correspondences': []}
            return {**picked, 'oblique_observation': proof}

        self._check_request_budget('before_native_point_oblique_capture')
        capture_started = time.perf_counter_ns()
        with span('host.capture', kind='host'):
            capture = self.host.capture_scene()
        capture_closed = time.perf_counter_ns()
        self._check_request_budget('after_native_point_oblique_capture')
        binding = source_binding(capture)
        context = self._read_context
        if frame_source(capture, binding) != card.source:
            context.expire_observation_frames()
            raise ValueError('native_point_oblique_current_source_mismatch')
        context.activate(capture, 'native_point_oblique', card.token)
        region_ref = picked['region_ref']
        key = query_key({'pixel': picked['pixel'], 'hit': picked['hit']})
        directory = self.state_path.with_name(self.state_path.name + '.source_region') / uuid.uuid4().hex
        if native_appearance:
            prepared = prepare_region(capture, {'region_ref': region_ref}, self._check_request_budget,
                                      _binding=binding, _ordered_geometry_sha256=card.source.ordered_sha256)
            value = self._observe_native_oblique_appearance(session_id, prepared, card, picked, directory)
            value['stages'].update(host_capture_ns=capture_closed - capture_started,
                                   host_ray_ns=picked['stages']['host_ray_ns'])
            return value

        def before_construction(view_name):
            self._check_request_budget('before_native_point_oblique_raster')
            self.record_event('source_region_render_attempt', session_id=session_id, view_name=view_name,
                attempt=1, region_id=region_ref['region_id'], binding_digest=binding['source_binding_sha256'])

        def compute():
            prepared = prepare_region(capture, {'region_ref': region_ref}, self._check_request_budget,
                                      _binding=binding, _ordered_geometry_sha256=card.source.ordered_sha256)
            return observe_native_point_oblique(prepared, card, picked, directory,
                construction_callback=before_construction, check_budget=self._check_request_budget)

        value, reused = context.result(key, compute, cache_partial=False)
        # Report this call's verified host ray, including on a warm reuse.
        value['oblique_observation']['prior_pick'] = picked
        if reused:
            frame, = value['frames']
            size = frame['compressed_array_file_bytes']
            _verified_payload(Path(frame['arrays_path']), size, frame['arrays_sha256'], _MAX_ARRAYS_BYTES)
            value['generation_work'], value['generation_stages'] = value['work'], value['stages']
            value['work'] = {'raster_attempts': 0, 'raster_completed': 0, 'frame_reuses': 1,
                             'prior_PNG_bytes_read': picked['work']['PNG_bytes_read'],
                             'oblique_NPZ_bytes_read': size}
            value['stages'] = {}
        value['work'].update(capture_calls=1, host_ray_calls=1, prepare_cache_hit=reused,
                             bvh_builds=picked['work']['bvh_builds'])
        value['stages'].update(host_capture_ns=capture_closed - capture_started,
                               host_ray_ns=picked['stages']['host_ray_ns'])
        if value['frames']:
            value['_registered_pick_source'] = card.source
        value['session_id'] = session_id
        self._check_request_budget('before_native_point_oblique_result')
        return value

    def _observe_native_oblique_appearance(self, session_id, prepared, parent, picked, directory):
        from .registered_frame_pick import prepare_native_appearance
        from .source_region import _source_ref
        from .source_region_oblique import observe_native_point_oblique, verify_native_oblique_witness

        proposal_result = observe_native_point_oblique(prepared, parent, picked, directory,
            construction_callback=None, check_budget=self._check_request_budget, proposal_only=True)
        proposal = proposal_result.pop('_native_oblique_proposal', None)
        work, stages = proposal_result['work'], proposal_result['stages']
        work.update(capture_calls=1, host_ray_calls=1, bvh_builds=picked['work']['bvh_builds'],
                    native_raster_attempts=0, native_raster_completed=0, analytic_raster_attempts=0)
        proof = dict(prior_frame=dict(parent.token), prior_pixel=picked['pixel'], prior_pick=picked,
                     prior_local_image_path=picked['local_image_path'], prior_image_currency='historical_issued_image',
                     correspondences=[])
        current_ref = picked['region_ref']

        def unknown(reason):
            return {**picked, 'status': 'unknown', 'reason': reason, 'region_ref': current_ref,
                    'work': work, 'stages': stages,
                    'oblique_observation': {**proof, 'status': 'unknown', 'reason': reason}}

        if proposal is None:
            return unknown(proposal_result['oblique_observation']['reason'])
        render = getattr(self.host, 'render_native_oblique', None)
        if not callable(render):
            return unknown('native_oblique_unsupported_by_current_host')
        _, row, _, point = proposal['sample']
        source_point = dict(object_index=prepared.object_index, source_triangle_index=row,
                            point_world_m=point.tolist())
        deadline = self._native_appearance_deadline('before_native_oblique_render')
        self.record_event('native_appearance_render_request', session_id=session_id)
        with span('host.native_oblique_render', kind='host'):
            reply = render(parent.native_frame_id, picked['pixel'], proposal['camera_axes'], source_point, deadline)
        capture, binding, source = self._restore_native_parent(parent, reply, 'native_oblique')
        current_ref = _source_ref(None, binding, prepared.object_index, [row], source.ordered_sha256)
        attempts = reply.get('render_attempts')
        elapsed = reply.get('render_elapsed_ns')
        completed = reply.get('native_frame_id') is not None
        if (type(attempts) is not int or attempts not in (0, 1) or completed and attempts != 1
                or type(elapsed) is not int or elapsed < 0):
            raise ValueError('native_oblique_render_receipt_invalid')
        work.update(capture_calls=2, raster_attempts=attempts, raster_completed=int(completed),
                    native_raster_attempts=attempts, native_raster_completed=int(completed))
        stages['host_render_ns'] = elapsed
        self._check_request_budget('after_native_oblique_restore')
        if 'oblique_error' in reply:
            if completed or 'image_base64' in reply or not isinstance(reply['oblique_error'], str):
                raise ValueError('native_oblique_invalid_failed_render_receipt')
            return unknown(reply['oblique_error'])
        header = reply.get('binding')
        pose = header.get('camera') if isinstance(header, dict) else None
        reproduction = reply.get('reproduction')
        if (not completed or reply['native_frame_id'] == parent.native_frame_id or not isinstance(pose, dict)
                or header != {**reply['parent_binding'], 'camera': pose}
                or not isinstance(reproduction, dict) or not reproduction):
            raise ValueError('native_oblique_child_binding_mismatch')
        witness = verify_native_oblique_witness(prepared, proposal, parent, pose, reply.get('same_surface'),
                                                 self._check_request_budget, work)
        if witness is None:
            return unknown('native_oblique_actual_camera_first_layer_unproved')
        angle, match = witness
        destination = self.state_path.with_name(self.state_path.name + '.active_observation')
        card, frame = prepare_native_appearance(reply, capture, binding, destination, source=source)
        work['PNG_bytes'] = card.png_bytes
        proof.update(status='observed_same_surface', angle_degrees=angle, correspondences=[match],
                     new_frame=dict(card.token), image_kind='original_native_appearance',
                     reproduction=copy.deepcopy(reproduction),
                     scope='same_continuous_point_and_native_pixel_first_layer')
        return dict(result_kind='active_observation', observation_status='native_appearance',
                    status='complete', session_id=session_id, binding=binding, frames=[frame],
                    region_ref=current_ref, oblique_observation=proof, _registered_pick_source=card,
                    read_only=True, execution_authority=False,
                    facts={'native_appearance': {**copy.deepcopy(card.native_binding),
                           'capture_state_before': reply['capture_state_before'], 'render_restored': True,
                           'scope': 'original_opaque_oblique_camera_geometric_first_layer'}},
                    work=work, stages=stages)

    def _observe_source_region(self, session_id, query, *, include_image, _whole_shape_evidence=None,
                               _paired_closeup=False):
        from .active_observation_host import source_binding
        from .read_context import query_key
        from .registered_frame_pick import RegisteredFrame, frame_source
        from .scene_cache import _validate_scene
        from .source_region import (prepare_region, validate_region_ref, observe_region,
                                    measure_region, ordered_geometry_identity, display_state,
                                    resolve_region_selection, evidence_region_selection, evidence_closeup_anchor)

        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        context = self._read_context
        started = time.perf_counter_ns()
        construction = {'attempts': 0}
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            prior = None
            if query.get('view_intent') == 'alternate_oblique':
                prior = context.registered_observation_frame(query['prior_frame'])
                if (not isinstance(prior, RegisteredFrame) or prior.closeup is None
                        or prior.closeup[0] != query['region_ref']):
                    raise ValueError('alternate_oblique_prior_frame_not_current_region_closeup')
            self._check_request_budget('before_source_region_capture')
            capture_started = time.perf_counter_ns()
            with span('host.capture', kind='host'):
                captured = self.host.capture_scene()
            capture_closed = time.perf_counter_ns()
            self._check_request_budget('after_source_region_capture')
            binding = source_binding(captured)
            if binding['capture_scope'] != 'complete_scene_meshes':
                raise ValueError('source_region_complete_scene_required')
            validation_started = time.perf_counter_ns()
            ordered_geometry_sha256 = ordered_geometry_identity(captured, binding)
            self._check_request_budget('after_source_region_geometry_identity')
            if 'region_ref' in query:
                validate_region_ref(captured, query['region_ref'], self._check_request_budget, _binding=binding,
                    _ordered_geometry_sha256=ordered_geometry_sha256)
            validation_closed = time.perf_counter_ns()
            display_started = time.perf_counter_ns()
            display = display_state(captured, binding)
            if prior is not None and frame_source(captured, binding, display=display,
                                                 ordered_sha=ordered_geometry_sha256) != prior.source:
                raise ValueError('alternate_oblique_prior_frame_current_source_mismatch')
            self._check_request_budget('after_source_region_display_validation')
            display_closed = time.perf_counter_ns()
            evidence_source_stage = None
            if _whole_shape_evidence is not None:
                evidence_started = time.perf_counter_ns()
                selection = evidence_region_selection(_whole_shape_evidence, captured, binding, display)
                query = {**query, 'region': selection}
                self._check_request_budget('after_whole_shape_closeup_source')
                evidence_closed = time.perf_counter_ns()
                evidence_source_stage = dict(started_ns=evidence_started, closed_ns=evidence_closed,
                                             elapsed_ns=evidence_closed - evidence_started)
            context.activate(captured, 'source_region',
                {'binding': binding, 'ordered_geometry_sha256': ordered_geometry_sha256,
                 'display_identity': display['identity'], 'display_status': display['status']})
            registry, _ = context.prepared('source_regions', lambda: {'aliases': {}, 'regions': {}})
            selection = query.get('region')
            # Closed boxes can describe the same faces in arbitrarily many ways.
            # Keep only the existing bounded aliases for explicit rows.
            alias = query_key(selection) if selection is not None and 'source_triangle_indices' in selection else None
            region_id = (registry['aliases'].get(alias) if selection is not None
                         else query['region_ref']['region_id'])
            prepared = registry['regions'].get(region_id)
            prepare_started = time.perf_counter_ns()
            prepare_query = query
            selection_stage = scene_validation_stage = None
            normalized_from = None
            if prepared is None and selection is not None:
                peer = next(iter(registry['regions'].values()), None)
                reference, selection_stage, scene_validation_stage = resolve_region_selection(
                    captured, selection, binding, ordered_geometry_sha256, self._check_request_budget,
                    normalized_from=peer)
                region_id = reference['region_id']
                prepared = registry['regions'].get(region_id)
                if prepared is not None and scene_validation_stage is None:
                    # A newly resolved index alias does not vouch for fields such as edges.
                    _validate_scene(captured)
                    self._check_request_budget('after_source_region_alias_validation')
                prepare_query = {'region_ref': reference}
            prepare_hit = prepared is not None
            if prepared is None:
                # activate() already bound this registry to the current ordered geometry and display.
                normalized_from = next(iter(registry['regions'].values()), None)
                prepared = prepare_region(captured, prepare_query, self._check_request_budget, _binding=binding,
                    _validated_region_ref='region_ref' in prepare_query,
                    _ordered_geometry_sha256=ordered_geometry_sha256,
                    _normalized_from=normalized_from, _scene_validation_stage=scene_validation_stage)
                region_id = prepared.region_ref['region_id']
                registry['regions'][region_id] = prepared
                if len(registry['regions']) > 8:
                    oldest = next(iter(registry['regions']))
                    del registry['regions'][oldest]
                    registry['aliases'] = {key: value for key, value in registry['aliases'].items() if value != oldest}
            if alias is not None:
                registry['aliases'][alias] = region_id
            prepare_closed = time.perf_counter_ns()

            def before_construction(view_name):
                self._check_request_budget('before_source_region_raster')
                construction['attempts'] += 1
                self.record_event('source_region_render_attempt', session_id=session_id,
                    view_name=view_name, attempt=construction['attempts'], region_id=region_id,
                    binding_digest=binding['source_binding_sha256'])

            try:
                directory = self.state_path.parent / (self.state_path.name + '.source_region') / uuid.uuid4().hex
                if prior is not None:
                    result = self._source_region_oblique(prepared, prior, directory, before_construction)
                else:
                    result = observe_region(prepared, directory, include_image=include_image,
                        construction_callback=before_construction, check_budget=self._check_request_budget)
                if _whole_shape_evidence is not None:
                    closeup = evidence_closeup_anchor(prepared, _whole_shape_evidence, result, self._check_request_budget)
                    result['stages']['whole_shape_closeup_source'] = evidence_source_stage
                    if closeup is None:
                        result = dict(result_kind='whole_shape_observe', status='unknown',
                            reason='whole_shape_closeup_actual_visible_sample_unavailable',
                            binding=result['binding'], frames=[], work=result['work'], stages=result['stages'],
                            evidence_ref=_whole_shape_evidence['region']['evidence_ref'],
                            read_only=True, execution_authority=False)
                    else:
                        result['evidence_closeup'] = closeup
                        if _paired_closeup:
                            result['_registered_pick_source'] = frame_source(captured, binding, display=display,
                                ordered_sha=ordered_geometry_sha256)
                            result['_paired_oblique'] = self._paired_source_region_oblique(
                                prepared, result, directory, before_construction)
                measurement_work = {}
                measurement_started = time.perf_counter_ns()
                task, task_hit = None, False
                if 'reference' in query:
                    measurement_key = query_key({'mode': 'source_region', 'region_id': region_id,
                        'reference': query['reference'], 'requested_facts': query['requested_facts']})
                    task, task_hit = context.result(measurement_key, lambda: measure_region(
                        prepared, query['reference'], context.scene_cache,
                        self._check_request_budget, measurement_work))
                measurement_closed = time.perf_counter_ns()
            except Exception as error:
                self.record_event('source_region_failed', session_id=session_id,
                    task_work=getattr(error, 'source_region_work', {'raster_attempts': construction['attempts']}),
                    error_type=type(error).__name__)
                raise
            result['session_id'] = session_id
            self._bind_read_result(result, source_check)
            if task is not None:
                result['task_result'] = task
                self._bind_read_result(task, source_check)
            if result['frames'] and '_registered_pick_source' not in result:
                result['_registered_pick_source'] = frame_source(captured, binding, display=display,
                    ordered_sha=ordered_geometry_sha256)
            if _paired_closeup and '_paired_oblique' in result:
                alternate = result['_paired_oblique']
                alternate['session_id'] = session_id
                self._bind_read_result(alternate, source_check)
            result.setdefault('work', {}).update(capture_calls=1, prepare_cache_hit=prepare_hit,
                prepare_calls=0 if prepare_hit else 1, ordered_geometry_identity_calls=1,
                display_source_validation_calls=1 + int(not prepare_hit),
                capture_source_validation_calls=1, region_ref_validation_calls=int('region_ref' in query),
                geometry_normalization_calls=int(not prepare_hit and normalized_from is None),
                geometry_normalization_shared_hit=normalized_from is not None,
                region_array_preparation_calls=int(not prepare_hit), camera_preparation_calls=int(not prepare_hit))
            if task_hit:
                measurement_work = {key: 0 for key in measurement_work}
            if task is not None:
                measurement_work['result_cache_hit'] = task_hit
                result['work']['task_query'] = measurement_work
            result.setdefault('stages', {}).update(
                host_capture={'started_ns': capture_started, 'closed_ns': capture_closed,
                              'elapsed_ns': capture_closed - capture_started},
                region_ref_validation={'started_ns': validation_started, 'closed_ns': validation_closed,
                                       'elapsed_ns': validation_closed - validation_started},
                display_validation={'started_ns': display_started, 'closed_ns': display_closed,
                                    'elapsed_ns': display_closed - display_started},
                region_prepare_lookup={'started_ns': prepare_started, 'closed_ns': prepare_closed,
                                       'elapsed_ns': prepare_closed - prepare_started},
                task_measurement={'started_ns': measurement_started, 'closed_ns': measurement_closed,
                                  'elapsed_ns': measurement_closed - measurement_started})
            if not prepare_hit:
                result['stages']['region_preparation'] = copy.deepcopy(prepared.preparation_stages)
            if selection_stage is not None:
                result['work']['world_box_selection_calls'] = 1
                result['stages']['world_box_selection'] = selection_stage
                result['stages']['world_box_scene_validation'] = scene_validation_stage
        self.record_event('observe', session_id=session_id, status=result['status'],
            observation_mode='source_region', task_work=result['work'])
        self._check_request_budget('before_source_region_result')
        closed = time.perf_counter_ns()
        result['stages']['service_total'] = {'started_ns': started, 'closed_ns': closed,
                                             'elapsed_ns': closed - started}
        return result

    def _paired_source_region_oblique(self, prepared, near, directory, before_construction):
        from .registered_frame_pick import offered_frames

        # Use the exact near frame's card. Keep both cards private until MCP
        # verifies the output blocks and registers their published tokens.
        frame, = near['frames']
        dimensions = tuple(frame['pose']['size_px'])
        cards = offered_frames(near, [dimensions], directory.parent)
        if len(cards) != 1 or cards[0][1].closeup != (prepared.region_ref, near['evidence_closeup']['anchor']):
            raise ValueError('paired_closeup_prior_frame_not_current_region_closeup')
        prior = cards[0][1]
        alternate = self._source_region_oblique(
            prepared, prior, directory.with_name(uuid.uuid4().hex), before_construction)
        if alternate['frames']:
            alternate['_registered_pick_source'] = prior.source
        return alternate

    def _source_region_oblique(self, prepared, prior, directory, before_construction):
        from .read_context import query_key
        from .registered_frame_pick import _MAX_ARRAYS_BYTES, _MAX_PNG_BYTES, _verified_payload
        from .source_region_oblique import observe_oblique

        key = query_key({'mode': 'source_region_oblique', 'region_id': prepared.region_ref['region_id'],
                         'prior_frame': prior.token})
        result, hit = self._read_context.result(key, lambda: observe_oblique(
            prepared, prior, prior.closeup[1], directory, construction_callback=before_construction,
            check_budget=self._check_request_budget), cache_partial=False)
        if not hit:
            return result
        started = time.perf_counter_ns()
        self._check_request_budget('before_alternate_oblique_reuse_artifacts')
        _verified_payload(prior.png_path, prior.png_bytes, prior.token['image_sha256'], _MAX_PNG_BYTES)
        _verified_payload(prior.arrays_path, prior.arrays_bytes, prior.arrays_sha256, _MAX_ARRAYS_BYTES)
        frame, = result['frames']
        new_array_bytes = frame['compressed_array_file_bytes']
        _verified_payload(Path(frame['arrays_path']), new_array_bytes, frame['arrays_sha256'], _MAX_ARRAYS_BYTES)
        self._check_request_budget('after_alternate_oblique_reuse_artifacts')
        closed = time.perf_counter_ns()
        result['generation_work'] = result['work']
        result['generation_stages'] = result['stages']
        result['work'] = {'raster_attempts': 0, 'raster_completed': 0, 'frame_reuses': 1,
                          'angle_candidates_tested': 0, 'prior_PNG_bytes_read': prior.png_bytes,
                          'prior_NPZ_bytes_read': prior.arrays_bytes, 'oblique_NPZ_bytes_read': new_array_bytes}
        result['stages'] = {'oblique_reuse_artifact_validation': {'started_ns': started, 'closed_ns': closed,
                                                                'elapsed_ns': closed - started}}
        return result

    def _region_task_observation_producer(self, binding, conditions):
        """Return the original retained observation while its capture is current."""
        from .read_context import query_key

        context = self._read_context
        if not context.lock.acquire(blocking=False):
            return None
        try:
            key = query_key({'mode': 'active_observation', 'include_image': True, 'region_task': conditions})
            retained = context.retained_result(binding, 'active_observation', key)
            if retained is None or not self.state_path.is_absolute():
                return None
            original = retained[0]
            if any(original['binding'][key] != binding[key] for key in
                   ('binding_sha256', 'source_binding_sha256', 'document_epoch', 'scene_revision')):
                return None
            return original, self.state_path.with_name(self.state_path.name + '.active_observation')
        finally:
            context.lock.release()

    def _observe_active_observation(self, session_id, *, include_image, selector=None, task_query=None, region_task=None,
                                    focus=None, instruction=None):
        from .active_observation_host import source_binding, observe_capture
        from .read_context import capture_key, query_key
        from .registered_frame_pick import frame_source
        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        context = self._read_context
        started = time.perf_counter_ns()
        construction = {'attempts': 0}
        target_capture = selector is not None and focus is None
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            self._check_request_budget('before_active_observation_capture')
            capture_started = time.perf_counter_ns()
            with span('host.capture', kind='host'):
                if not target_capture:
                    captured = self.host.capture_scene()
                else:
                    capture_target = getattr(self.host, 'capture_active_observation', None)
                    if not callable(capture_target):
                        raise ValueError('active_observation_target_host_not_supported')
                    remaining = self._check_request_budget('before_active_observation_target_capture')
                    timeout = getattr(self.host, 'timeout_s', getattr(self.host, 'timeout', 10.))
                    deadline = time.perf_counter_ns() + int((timeout if remaining is None else min(timeout, remaining)) * 1e9)
                    captured = capture_target(selector, deadline, 64 * 1024 * 1024)
            capture_closed = time.perf_counter_ns()
            self._check_request_budget('after_active_observation_capture')
            binding = source_binding(captured)
            if not target_capture and 'observation_target' in binding:
                raise ValueError('active_observation_complete_scene_required')
            if target_capture and binding.get('observation_target', {}).get('selector') != selector:
                raise ValueError('active_observation_target_request_binding_mismatch')
            task_view = None
            if task_query is not None:
                task_prepare_started = time.perf_counter_ns()
                task_view, task_sources, task_work = self._prepare_observation_task_view(captured, task_query)
                task_prepare_closed = time.perf_counter_ns()
            resolution = None
            pick_source = None
            if focus is None and instruction is None:
                if include_image and not target_capture and region_task is None:
                    pick_source = frame_source(captured, binding)
                selection = (binding if pick_source is None else
                             [binding, pick_source.display_identity, pick_source.ordered_sha256])
                context.activate(captured, 'active_observation', selection)
            else:
                from .observation_focus import observe_focus
                from .source_region import display_state, ordered_geometry_identity
                from .scene_cache import _validate_scene
                validation_start = time.perf_counter_ns()
                _validate_scene(captured)
                validation_end = time.perf_counter_ns()
                validation_stage = dict(started_ns=validation_start, closed_ns=validation_end,
                                        elapsed_ns=validation_end - validation_start)
                display = display_state(captured, binding)
                ordered_sha = ordered_geometry_identity(captured, binding)
                if include_image:
                    pick_source = frame_source(captured, binding, display=display, ordered_sha=ordered_sha)
                self._check_request_budget('after_focus_capture_validation')
                selection = dict(session=session_id,
                    selector=selector, focus=focus, source=binding['source_binding_sha256'],
                    geometry=ordered_sha, display=display['identity'])
                if instruction is not None:
                    selection['task_focus'] = instruction
                context.activate(captured, 'active_observation_focus', selection)
                if instruction is not None:
                    from .task_focus import resolve_task_focus, task_focus_unknown
                    resolution_started = time.perf_counter_ns()
                    (resolution, measured, resolution_work), resolution_hit = context.prepared('task_focus_roles',
                        lambda: resolve_task_focus(captured, instruction, binding, display, ordered_sha,
                                                    context.scene_cache, self._check_request_budget))
                    if resolution['status'] == 'resolved':
                        target = resolution['focal']['selected']
                        reference = resolution['reference']['selected']
                        selector = {'id': target['host_id']}
                        focus = {'task_region': {'reference': {'id': reference['host_id']},
                                                 'relation': 'nearest_surface'}}
                        nearest_measurement = (target['host_id'], reference['host_id'], ordered_sha, measured)
                    resolution_closed = time.perf_counter_ns()
            binding_digest = hashlib.sha256(json.dumps(binding, sort_keys=True,
                separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode()).hexdigest()

            def before_construction(view_name):
                self._check_request_budget('before_active_observation_raster')
                construction['attempts'] += 1
                self.record_event('active_observation_render_attempt', session_id=session_id,
                    view_name=view_name, attempt=construction['attempts'], binding_digest=binding_digest)

            def compute():
                if resolution is not None and resolution['status'] != 'resolved':
                    source = {key: binding[key] for key in ('document_epoch', 'capture_state',
                        'source_binding_sha256', 'scene_revision', 'capture_scope')}
                    source['display_identity'] = display['identity']
                    return task_focus_unknown(resolution, source), ()
                directory = self.state_path.parent / (self.state_path.name + '.active_observation') / uuid.uuid4().hex
                if focus is not None:
                    options = {} if resolution is None else {'nearest_measurement': nearest_measurement}
                    observed = observe_focus(captured, selector, focus, directory, context, binding, display,
                        ordered_sha, validation_stage, include_image=include_image,
                        construction_callback=before_construction, check_budget=self._check_request_budget, **options)
                    if resolution is not None:
                        observed['facts']['task_focus'] = resolution
                    return observed, ()
                geometry_ids = []
                region_options = {} if region_task is None else {'region_task': region_task}
                if region_task is not None and capture_key(captured) is not None:
                    region_options['_prepare_global_index'] = partial(context.prepared, 'region_task_global_index')
                observed = observe_capture(captured, directory, include_image=include_image,
                    construction_callback=before_construction, check_budget=self._check_request_budget,
                    _geometry_ids_callback=geometry_ids.append, **region_options)
                return observed, geometry_ids[0]

            lookup_started = time.perf_counter_ns()
            try:
                request_key = {'mode': 'active_observation', 'include_image': include_image}
                if selector is not None:
                    request_key['objects'] = [selector]
                if region_task is not None:
                    request_key['region_task'] = region_task
                (result, geometry_ids), hit = context.result(query_key(request_key), compute)
            except Exception as error:
                self.record_event('active_observation_failed', session_id=session_id,
                    task_work=getattr(error, 'active_observation_work',
                        {'raster_attempts': construction['attempts']}),
                    stages=getattr(error, 'active_observation_stages', {}),
                    error_type=type(error).__name__)
                raise
            lookup_closed = time.perf_counter_ns()
            generation_work = copy.deepcopy(result.get('work', {}))
            if pick_source is not None and result.get('frames'):
                result['_registered_pick_source'] = pick_source
            result['generation_work'] = generation_work
            result['generation_stages'] = copy.deepcopy(result.get('stages', {}))
            if hit:
                result['work'] = {key: 0 for key in generation_work}
                result['stages'] = {}
            work = result.setdefault('work', {})
            work.update(capture_calls=1, result_cache_hit=hit,
                        frame_reuses=len(result.get('frames', [])) if hit else work.get('frame_reuses', 0))
            if target_capture:
                result['work']['target_acquisition'] = copy.deepcopy(captured['observation_target']['work'])
            result['stages'].update(
                host_capture={'started_ns': capture_started, 'closed_ns': capture_closed,
                              'elapsed_ns': capture_closed - capture_started},
                result_lookup={'started_ns': lookup_started, 'closed_ns': lookup_closed,
                               'elapsed_ns': lookup_closed - lookup_started})
            if resolution is not None:
                work['task_focus'] = {key: 0 for key in resolution_work} if resolution_hit else resolution_work
                work['task_focus']['result_cache_hit'] = resolution_hit
                result['stages']['task_focus_resolution'] = {'started_ns': resolution_started,
                    'closed_ns': resolution_closed, 'elapsed_ns': resolution_closed - resolution_started}
            result['session_id'] = session_id
            self._bind_read_result(result, source_check)
            if region_task is not None:
                for scope in result['scopes']:
                    self._bind_read_result({'binding': scope['binding']}, source_check)
            if task_view is not None:
                from .task_query import task_result
                task_finalize_started = time.perf_counter_ns()
                if result['binding']['source_binding_sha256'] != binding['source_binding_sha256']:
                    raise ValueError('active_observation_task_source_binding_mismatch')
                task_view = self._observation_task_view(task_view, task_sources, task_work,
                    task_query, result['binding'], geometry_ids)
                task_finalize_closed = time.perf_counter_ns()
                task_started = time.perf_counter_ns()
                context.activate(task_view, 'observation_task', {
                    'parent_binding_sha256': result['binding']['binding_sha256'], 'task_query': task_query})
                task_work.update(normalization_calls=0, exact_pair_count=0,
                    surface_pair_count=0, closed_solid_pair_count=0)
                def normalize_task():
                    task_work['normalization_calls'] += 1
                    return _validated_scene(task_view, _observation_task_capture=True, _annotate_scene=False)
                scene, meshes, task_fingerprint = context.normalized(normalize_task)
                task_work.update(normalized_objects=len(meshes),
                    normalized_vertices=sum(len(mesh.vertices) for mesh in meshes),
                    normalized_triangles=sum(len(mesh.faces) for mesh in meshes),
                    normalized_array_payload_bytes=sum(mesh.vertices.nbytes + mesh.faces.nbytes + mesh.edges.nbytes for mesh in meshes))
                task, task_hit = context.result(query_key(task_query), lambda: task_result(
                    scene, meshes, task_fingerprint, task_query, context.scene_cache,
                    self._check_request_budget, diagnostics=task_work))
                task_work['result_cache_hit'] = task_hit
                task['binding']['observation_source'] = {
                    'schema': 'active-observation-task-source-v1', 'measurement_scope': 'whole_objects',
                    'capture_scope': 'observation_task_objects',
                    'parent_binding_sha256': result['binding']['binding_sha256'],
                    'parent_source_binding_sha256': result['binding']['source_binding_sha256'],
                    'parent_capture_scope': result['binding']['capture_scope'],
                    'capture_state': copy.deepcopy(task_view['capture_state']), 'objects': task_sources}
                self._bind_read_result(task, source_check)
                result['task_result'] = task
                result['work']['task_query'] = task_work
                task_closed = time.perf_counter_ns()
                result['stages'].update(
                    task_source_prepare={'started_ns': task_prepare_started, 'closed_ns': task_prepare_closed,
                        'elapsed_ns': task_prepare_closed - task_prepare_started},
                    task_source_finalize={'started_ns': task_finalize_started, 'closed_ns': task_finalize_closed,
                        'elapsed_ns': task_finalize_closed - task_finalize_started},
                    task_measurement={'started_ns': task_started, 'closed_ns': task_closed,
                        'elapsed_ns': task_closed - task_started})
        event_fields = {}
        if target_capture:
            event_fields['target_view_classifications'] = result['target_view_classifications']
        self.record_event('observe', session_id=session_id, status=result['status'],
            observation_mode='active_observation', task_work=result['work'], **event_fields)
        self._check_request_budget('before_active_observation_result')
        result['stages']['service_total'] = {'started_ns': started,
            'closed_ns': time.perf_counter_ns()}
        result['stages']['service_total']['elapsed_ns'] = result['stages']['service_total']['closed_ns'] - started
        return result

    def _observe_surface_scan(self, session_id, query):
        """Scan one source-bound scene through the existing read-only lifecycle."""
        from .read_context import query_key
        from .surface_scan import _packet, surface_scan_result
        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        context = self._read_context
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            capture = getattr(self.host, 'capture_surface_scan', None)
            if not callable(capture):
                raise ValueError('surface_scan_host_not_supported')
            now = time.perf_counter_ns()
            remaining = self._check_request_budget('before_host_capture')
            timeout = getattr(self.host, 'timeout_s', getattr(self.host, 'timeout', 10.))
            deadline = now + int((timeout if remaining is None else min(timeout, remaining)) * 1e9)
            with span('host.capture', kind='host'):
                captured = capture(query['threshold_m'], deadline, 64 * 1024 * 1024)
            self._check_request_budget('after_host_capture')
            if (type(captured) is not dict or captured.get('threshold_m') != query['threshold_m']):
                raise ValueError('surface_scan_threshold_binding_mismatch')
            with span('surface_scan.validate_packet'):
                validated = _packet(captured, self._check_request_budget, self._identity)
            dependency_reader = getattr(self.host, 'surface_scan_dependencies', None)
            dependencies = dependency_reader(captured) if callable(dependency_reader) else None
            selection = {'query': query, 'binding': captured['binding'],
                         'scope_issues': captured['scope_issues']}
            context.activate(captured.get('capture'), 'surface_scan', selection)
            work = {'kernel_calls': 0, 'pair_calls': 0, 'cache_hits': 0, 'continuation_hits': 0,
                    'normalization_requests': 0, 'normalizations': 0,
                    'acquisition_work': copy.deepcopy(captured.get('work', {})),
                    'measurement_cache_max_measurements': context.scene_cache.max_measurements,
                    'measurement_cache_before': context.scene_cache.stats()}
            def normalize_capture():
                work['normalizations'] += 1
                return _validated_scene(captured.get('capture'),
                    _surface_scan_capture=True, _annotate_scene=False)
            def normalize():
                work['normalization_requests'] += 1
                return context.normalized(normalize_capture)
            key = query_key(query)
            progress = context.surface_scan_progress(key)
            with span('observation.surface_scan'):
                result, hit = context.result(key, lambda: surface_scan_result(
                    captured, context.scene_cache, self._check_request_budget,
                    diagnostics=work, _normalize=normalize, _identity=self._identity,
                    _progress=progress, _validated_packet=validated,
                    _dependencies=dependencies), cache_partial=False)
                work['result_cache_hit'] = hit
                if hit:
                    work['dispositions'] = copy.deepcopy(progress.get('last_dispositions', []))
                    work.update(directory_objects=len(captured['coverage']),
                        bound_pairs=len(captured['pairs']),
                        candidate_pairs=sum(row['disposition'] == 'retained' for row in captured['pairs']),
                        endpoint_union=len(captured['capture']['meshes']))
                work['measurement_cache_after'] = context.scene_cache.stats()
            self._bind_read_result(result, source_check)
        self.record_event('observe', session_id=session_id, status=result['status'],
            scene_revision=result['binding']['scene_revision'],
            engine_invoked=work['kernel_calls'] > 0, task_work=work)
        self._check_request_budget('before_surface_scan_result')
        return result

    def _observe_surface_nearest(self, session_id, focal_id, *, selector=None):
        """One current candidate capture through the existing read-only boundary."""
        from .task_query import surface_nearest_result
        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        context = self._read_context
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            # Sample the destination clock first so conversion cannot extend an
            # earlier parent deadline. The connector also caps its own timeout.
            now = time.perf_counter_ns()
            remaining = self._check_request_budget('before_host_capture')
            timeout = getattr(self.host, 'timeout_s', getattr(self.host, 'timeout', 10.))
            deadline = now + int((timeout if remaining is None else min(timeout, remaining)) * 1e9)
            with span('host.capture', kind='host'):
                if selector is None:
                    captured = self.host.capture_nearest_candidates(focal_id, deadline, 64 * 1024 * 1024)
                else:
                    captured = self.host.capture_nearest_candidates(None, deadline, 64 * 1024 * 1024, selector=selector)
            self._check_request_budget('after_host_capture')
            if selector is not None:
                field = 'object_id' if 'id' in selector else 'name'
                selected = selector.get('id', selector.get('name'))
                capture = captured.get('capture')
                if type(capture) is not dict or type(capture.get('meshes')) is not list:
                    raise ValueError('surface_nearest capture selector mismatch')
                matches = [item.get('object_id') for item in capture['meshes'] if type(item) is dict and item.get(field) == selected]
                if (len(matches) != 1 or type(matches[0]) is not str or not matches[0]
                        or len(matches[0].encode('utf8')) > 256 or captured.get('focal_id') != matches[0]):
                    raise ValueError('surface_nearest capture selector mismatch')
            elif captured.get('focal_id') != focal_id:
                raise ValueError('surface_nearest capture focal_id mismatch')
            selection = {'focal_id': focal_id, 'selector': selector}
            context.activate(captured.get('capture'), 'surface_nearest', selection)
            def normalize():
                return context.normalized(lambda: _validated_scene(captured.get('capture'),
                    _surface_nearest_capture=True, _annotate_scene=False))
            with span('observation.surface_nearest'):
                work = {'kernel_calls': 0}
                result, hit = context.result('surface_nearest', lambda: surface_nearest_result(
                    captured, context.scene_cache, self._check_request_budget, diagnostics=work,
                    _normalize=normalize, _identity=self._identity))
                work['result_cache_hit'] = hit
            names = {item['object_id']: item['name'] for item in captured['capture']['meshes']}
            def named(oid):
                return {'id': oid, 'name': names[oid]}
            result['focal'] = named(result.pop('focal_id'))
            nearest = result.pop('nearest_ids')
            result['nearest_objects'] = None if nearest is None else [named(oid) for oid in nearest]
            result['best_known_objects'] = [named(oid) for oid in result.pop('best_known_ids')]
            result['best_known_evidence'] = [dict(candidate=named(row['object_id']),
                **{key: value for key, value in row.items() if key != 'object_id'})
                for row in result['best_known_evidence']]
            result['unresolved'] = [dict(named(oid), reason=reason)
                for oid, reason in sorted(result['unresolved'].items())]
            result.pop('excluded')
            self._bind_read_result(result, source_check)
        self.record_event('observe', session_id=session_id, status=result['status'],
            scene_revision=result['binding']['scene_revision'],
            engine_invoked=work['kernel_calls'] > 0, task_work=work)
        self._check_request_budget('before_surface_nearest_result')
        return result

    def _observe_task(self, session_id, query, *, include_witness_triangles=False):
        """Finite current-capture query, independent of action persistence."""
        from .task_query import task_result
        if not self.config.get('enabled', True):
            return {'status': 'disabled', 'session_id': session_id, 'routing': None}
        geometry = query.get('geometry')
        if geometry is not None:
            query = {key: value for key, value in query.items() if key != 'geometry'}
        context = self._read_context
        with context.lock, self._observation_scope():
            rejected, source_check = self._read_source_identity()
            if rejected is not None:
                return copy.deepcopy(rejected)
            self._check_request_budget('before_host_capture')
            task_capture = getattr(self.host, 'capture_task_scene', None)
            selected_capture = callable(task_capture)
            with span('host.capture', kind='host'):
                captured = task_capture(query['objects']) if selected_capture else self.host.capture_scene()
            self._check_request_budget('after_host_capture')
            context.activate(captured, 'task_selected' if selected_capture else 'task_full',
                query['objects'] if selected_capture else None)
            with span('scene.validate'):
                scene, meshes, fingerprint = context.normalized(
                    lambda: _validated_scene(captured, _task_capture=selected_capture))
            with span('observation.task_facts'):
                from .read_context import capture_key, query_key
                work = {'exact_pair_count': 0, 'surface_pair_count': 0, 'closed_solid_pair_count': 0}
                key = query_key(query)
                evidence = {}
                if include_witness_triangles and selected_capture and geometry is None:
                    token = capture_key(captured)
                    identity = scene['host_identity']
                    if (token is not None and all((token[0], token[3]))
                            and scene['revision'] == captured['revision']
                            and identity == captured['host_identity']):
                        binding = {'document_epoch': identity['document_epoch'],
                                   'capture_state': dict(zip(('instance_id', 'epoch', 'revision', 'selection_key'), token))}
                        evidence['witness_capture'] = binding
                        key = 'whole-object-witness-triangles:' + key
                result, hit = context.result(key, lambda: task_result(
                    scene, meshes, fingerprint, query, context.scene_cache,
                    self._check_request_budget, diagnostics=work, **evidence))
                work['result_cache_hit'] = hit
            if geometry is not None:
                from .task_query import project_task_geometry
                result['geometry'] = project_task_geometry(
                    result, meshes, geometry, self._check_request_budget)
            self._bind_read_result(result, source_check)
        self.record_event('observe', session_id=session_id, status=result['status'],
            scene_revision=scene['revision'],
            engine_invoked=(work['exact_pair_count'] > 0 or work.get('surface_pair_count', 0) > 0
                            or work.get('closed_solid_pair_count', 0) > 0), task_work=work)
        self._check_request_budget('before_task_result')
        return result

    @staticmethod
    def _identified(action):
        if not isinstance(action, dict) or any(not isinstance(action.get(k), str) or not action[k]
                                             for k in ("focal_id", "reference_id")):
            raise ValueError("Structured action requires focal_id and reference_id")
        return action["focal_id"], action["reference_id"]

    def _prepare(self, runtime, session_id, action, include_image=True):
        self._check_request_budget('before_prepare_host_capture')
        focal, reference = self._identified(action)
        # Every execution boundary can prepare the observation automatically.
        # The caller need not choose a separate inspect tool first.
        return runtime.before_model(session_id=session_id,
            task_instruction="Automatic observation before structured rigid transform.",
            focal_id=focal, reference_id=reference, messages=[], format="mcp",
            include_image=False, supports_images=False, final_include_image=include_image)

    @_request('preview')
    def preview_action(self, session_id, action, *, include_image=True, task_context=None):
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("session_id required")
        if type(include_image) is not bool:
            raise ValueError("include_image must be boolean")
        action = copy.deepcopy(action)
        rejected = self._identity_rejection()
        if rejected is not None:
            return rejected
        if not self.config.get("enabled", True):
            return {"status": "disabled", "allow_action": False}
        self._identified(action)
        with self._locked() as (value, runtime):
            if value.get("inflight"):
                return {"status": "host_quarantined", "allow_action": False}
            self._check_request_budget('before_preview_host_capture')
            result = runtime._prepare_and_preview(session_id=session_id, action=action, include_image=include_image)
            self._save(value, runtime)
        self.record_event("preview", session_id=session_id, allow_action=result["allow_action"])
        return result

    @_request('transform')
    def transform(self, session_id, action, *, goal=None, task_context=None):
        rejected = self._identity_rejection()
        if rejected is not None:
            return rejected
        if not self.config.get("enabled", True):
            return {"status": "disabled", "executed": False, "verified": False, "routing": None}
        action = copy.deepcopy(action)
        focal_id, reference_id = self._identified(action)
        goal = _bound_goal(goal, focal_id, reference_id)
        with self._locked() as (value, runtime):
            if 'goal_supervision' in value or 'goal_authorizations' in value:
                from .goal_supervision import write_blocker
                reason = write_blocker(value)
                if reason is not None:
                    return runtime._result('segment_interrupted', allow_action=False,
                        reason_codes=[reason])
            from .goal_execution import unfinished_segment
            if unfinished_segment(value):
                return runtime._result('segment_interrupted', allow_action=False,
                    reason_codes=['unfinished_goal_segment_requires_review'])
            return self._transform_locked(value, runtime, session_id, action, goal)

    def _transform_locked(self, value, runtime, session_id, action, goal=None, *,
                          prepared=None, segment_step=None, segment_id=None, precommit_deadline=None,
                          precommit_clock=None, parent_deadline=None, _completion=None):
        """Shared single-step core; caller already owns the durable state lock."""
        if value.get("inflight") or runtime.status["quarantined"]:
            return {"status": "host_quarantined", "executed": False, "verified": False, "routing": None}
        prepared = self._prepare(runtime, session_id, action) if prepared is None else prepared
        capability = prepared.get('host_execution')
        if isinstance(capability, dict) and capability.get('supported') is False:
            self._save(value, runtime)
            return runtime._result('blocked', routing=prepared['routing'], allow_action=False,
                **_capability_rejection({'host_execution': capability}))
        if prepared['routing'].get('observation_status') == 'partial':
            self._save(value, runtime)
            return runtime._result('blocked', routing=prepared['routing'], allow_action=False,
                reason_codes=['partial_observation_not_actionable'])
        route = prepared['routing']
        if (route.get('route') != 'engine' or route.get('requires_reobserve')
                or route.get('measurement_valid') is not True
                or route.get('rigid_frame_valid', route.get('axes_valid')) is not True):
            # Preparation already knows why this request cannot write. Do
            # not journal an impossible operation or lose its evidence by
            # calling execute_action with no registered host session.
            reasons = list(route.get('reason_codes') or [])
            if route.get('route') == 'engine':
                reasons.append('unverified_geometry_or_frame')
            if not reasons:
                reasons.append('observation_not_actionable')
            self._save(value, runtime)
            return runtime._result('blocked', routing=route, allow_action=False,
                reason_codes=list(dict.fromkeys(reasons)))
        # Recheck after waiting/capture: the host bridge loads helper source
        # on demand, so edits during this request must require a restart.
        rejected = self._identity_rejection()
        if rejected is not None:
            return rejected
        # Journal before any call that could mutate Blender. If this process
        # disappears or the final state cannot be written, keep it blocked.
        value["inflight"] = {"operation_id": uuid.uuid4().hex, "session_id": session_id,
                              "started": time.time()}
        if segment_step is not None:
            segment_step.update(state="submitting", operation_id=value["inflight"]["operation_id"])
            value["inflight"].update(segment_id=segment_id, step_id=segment_step["step_id"])
        self._save(value, runtime)
        self._submitted_request()
        execute_options = {} if precommit_deadline is None else {
            '_before_commit': lambda: (precommit_clock or time.monotonic)() < precommit_deadline}
        context = self._supervisor_context
        if parent_deadline is not None and context is not None and getattr(context,'commit_guard',None) is not None:
            execute_options['_commit_guard']=lambda:context.commit_guard(value)
        if (parent_deadline is not None and context is not None
                and context.forward_deadline is not None):
            execute_options['_host_deadline'] = context.forward_deadline(parent_deadline, precommit_deadline)
        result = runtime.execute_action(session_id=session_id, action=action, goal=goal, **execute_options)
        self._remember_execution_result(result)
        result['runtime_identity'] = self.describe_runtime()
        if goal is not None and result.get("goal_evaluation") == "not_requested":
            result["goal_evaluation"] = "not_evaluated"
        if result.get("status") in {"verified", "no_op", "blocked", "invalid_action", "invalid_goal", "observation_required"}:
            value["inflight"] = None
        if segment_step is not None:
            from .goal_execution import record_step_result
            record_step_result(segment_step, result)
        if _completion is not None:
            try:
                _completion(result)
            except BaseException:
                # A planner/accounting failure after the setter cannot erase
                # its known receipt or make a retry look unsubmitted.
                self._save(value, runtime)
                raise
        # Uncertain results keep the durable journal as well as quarantine.
        self._save(value, runtime)
        self.record_event("transform", session_id=session_id, status=result["status"],
                          executed=result.get("executed"), verified=result.get("verified"))
        return result

    @_request('mesh_structure')
    def observe_mesh_structure(self, session_id, object_id, *,
                               categories=('boundary_edges','loose_edges','isolated_vertices'),
                               include_image=False, task_context=None):
        """Private M1 raw observation; public MCP/Hook adoption has its own gate."""
        if include_image is not False:raise ValueError('Raw structure observation has no images')
        from .mesh_structure_service import observe
        return observe(self,session_id,object_id,categories)

    @_request('patch_observation')
    def observe_patch(self, session_id, object_id, patch, *, include_image=True, task_context=None):
        """Private M1-03 patch image candidate; public routing remains gated."""
        if include_image is not True:raise ValueError('Patch observation is an explicit image request')
        from .patch_observation import observe
        return observe(self,session_id,object_id,patch)

    @_request('clearance_segment')
    def run_clearance_segment(self, session_id, request_id, request, *, execute=False,
                              include_image=False, task_context=None,
                              _initial_observation=None, _plan_handoff=None):
        """Preview or execute one bounded goal; model-selected IDs are not authority."""
        from .goal_execution import run_clearance_segment
        internal = {}
        if _initial_observation is not None:
            internal['_initial_observation'] = _initial_observation
        if _plan_handoff is not None:
            internal['_plan_handoff'] = _plan_handoff
        return run_clearance_segment(self, session_id, request_id, request,
            execute=execute, include_image=include_image, **internal)

    @_request('goal_supervision')
    def goal_supervision(self, operation, goal_id, session_id=None, *,
                         request_id=None, request=None, limits=None):
        """Private host integration, not exposed as an MCP action endpoint."""
        from .goal_supervision import update
        return update(self, operation, goal_id, session_id, request_id=request_id,
                      request=request, limits=limits)

    @_request('supervised_clearance_segment')
    def run_supervised_clearance_segment(self, goal_id, session_id, request_id,
                                         request, *, include_image=False, _plan_handoff=None):
        """Trusted caller still owns task authorization and fresh review."""
        from .goal_supervision import _context
        _context(self)
        from .goal_execution import run_clearance_segment
        internal = {} if _plan_handoff is None else {'_plan_handoff': _plan_handoff}
        return run_clearance_segment(self, session_id, request_id, request,
            execute=True, include_image=include_image, _parent_goal_id=goal_id,
            **internal)

    @_request('status')
    def status(self):
        with self._locked() as (value, runtime):
            supervision = {}
            if 'goal_authorizations' in value:
                from .task_authority import blocking_authorization
                supervision['task_authorization'] = {
                    'records': len(value['goal_authorizations']['records']),
                    'blocking_authorization': blocking_authorization(value),
                    'source': 'trusted_embedding_callback_not_model_JSON',
                }
            if 'goal_supervision' in value:
                from .goal_journal import blocking_goal
                supervision['goal_supervision'] = {
                    'records': len(value['goal_supervision']['records']),
                    'blocking_goal_id': blocking_goal(value),
                    'trusted_context_available': self._supervisor_context is not None,
                    'automatic_mcp_endpoint': False,
                }
            return {"implementation_revision": IMPLEMENTATION_REVISION,
                    'runtime_identity': self.describe_runtime(),
                    "enabled": self.config.get("enabled", True), "connection": "live_blender_mcp",
                    "host_connectivity_checked": False,
                    "inflight_operation": bool(value.get("inflight")), **runtime.status,
                    "goal_segment_receipts": len(value.get('goal_segments', {}).get('records', {})),
                    "unfinished_goal_segment": any(entry['status'] == 'running' for entry in
                        value.get('goal_segments', {}).get('records', {}).values()),
                    **supervision,
                    "state_file": str(self.state_path), "execution_scope": "terminal_geometry_only"}


__all__ = ["LiveSpatialService", "RequestBudgetError", "StateBindingError"]
