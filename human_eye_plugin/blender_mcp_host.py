"""Attach the checked scene boundary to an already running BlenderMCP addon.

Only fixed capture/apply code is sent to the loopback addon. Model text and
arbitrary Python are never accepted by this API. Each request uses a fresh TCP
connection and a matching random nonce, because BlenderMCP's JSON transport has
no request identifiers or framing. No addon is installed, started, or changed.

``transaction`` serializes callers of this object only. Other Blender tools can
still edit the scene; the Blender-side revision/fingerprint comparison is the
actual mutation boundary. This connector does not intercept those other tools.
An ambiguous transport failure invalidates this instance and is never retried.
Scoped observations may reconnect on a later call only when establishing the
socket failed before any request could be sent; the failing call is not retried.
"""
from __future__ import annotations

from contextlib import contextmanager
import base64
import errno
import hashlib
import ipaddress
import json
import math
from pathlib import Path
import re
import select
import socket
import threading
import time
from typing import Any, Iterator
import uuid
import zlib

from .blender_process import (HostRemoteError, HostTransportError, NATIVE_OBSERVATION_PROTOCOL,
    _validate_native_observation_capabilities, _validate_native_observation_request, _validate_arm_twist_report)
from .blender_host import PREWRITE_REFUSAL_PROTOCOL, validate_prewrite_refusal
from .scene_residency import SceneDeltaDecoder


RPC_PREFIX = "HUMAN_EYE_BLENDER_MCP:"
PROTOCOL_VERSION = "1.0"
_MAX_REQUEST_BYTES = 32 * 1024
_MAX_RESIDENT_INIT_BYTES = 1024 * 1024
_MAX_RESPONSE_BYTES = 64 * 1024 * 1024
_OBSERVATION_UNPROBED = object()
_SELECTIVE_SOURCE_REGION = 'capture_source_region_pair'
_SELECTIVE_CAPTURE_CACHE_BYTES = 2 * 1024 * 1024
_TRACE_RECHECK = 'reobserve_registered_trace'
_OBSERVATION_COMMANDS=frozenset({'capture_registered_strip_state',_TRACE_RECHECK,'capture_directory','capture_task','capture_active_observation','capture_nearest_candidates','capture_surface_scan','native_observation_capabilities','observe_readonly_native','last_readonly_native_audit','render_native_appearance','render_native_context','render_native_oblique','pick_native_appearance',_SELECTIVE_SOURCE_REGION})
_STRUCTURE_COMMANDS=frozenset({'observe_arm_twist','mesh_structure_capabilities','observe_mesh_structure','mesh_region_summary_capabilities',
    'observe_mesh_structure_summary','patch_observation_capabilities','observe_patch',
    'nonplanar_observation_capabilities','observe_nonplanar_patch','surface_geometry_capabilities','observe_surface_geometry','capture_surface_source','reference_view_capabilities','observe_reference_patch'})
_READONLY_COMMANDS = _OBSERVATION_COMMANDS | _STRUCTURE_COMMANDS | {'capture', 'capture_evidence'}
_JSON_STRING_EVENT = re.compile(rb'["\\]')
_JSON_CONTAINER_EVENT = re.compile(rb'[{}\[\]"]')


class _JSONObjectBoundary:
    """Recognize a possible outer endpoint while the strict loader owns syntax."""

    def __init__(self):
        self.started = self.in_string = self.escape_pending = False
        self.depth = 0

    def feed(self, chunk):
        pos = 0
        if not self.started:
            while pos < len(chunk) and chunk[pos] in b' \t\r\n':
                pos += 1
            if pos == len(chunk):
                return False
            if chunk[pos] != 123:
                raise ValueError('BlenderMCP response must be a JSON object')
            self.started = True
        if self.escape_pending:
            pos += 1
            self.escape_pending = False
        while pos < len(chunk):
            event = (_JSON_STRING_EVENT if self.in_string else _JSON_CONTAINER_EVENT).search(chunk, pos)
            if event is None:
                return False
            token = chunk[event.start()]
            pos = event.end()
            if self.in_string:
                if token == 92:
                    if pos == len(chunk):
                        self.escape_pending = True
                    else:
                        pos += 1
                else:
                    self.in_string = False
            elif token == 34:
                self.in_string = True
            elif token in (123, 91):
                self.depth += 1
            else:
                self.depth -= 1
                if self.depth == 0:
                    return True
        return False


class _ReadonlyPreconnectUnavailable(HostTransportError):
    """The connector failed before obtaining a socket or sending any request."""


def _reject_constant(value: str) -> None:
    raise ValueError("Nonfinite JSON constant: " + value)


def _finite_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Nonfinite JSON number")
    return result


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def _loads(data):
    return json.loads(data, parse_constant=_reject_constant,
                      parse_float=_finite_float, object_pairs_hook=_unique_object)


class BlenderMCPHost:
    """Use the existing loopback BlenderMCP service, without owning Blender.

    ``project_root`` must identify trusted engine source on the same machine as
    Blender. Closing this connection never closes Blender or saves its file.
    All mutation requests need a revision and are rechecked inside Blender.
    """

    prewrite_refusal_protocol = PREWRITE_REFUSAL_PROTOCOL

    def __init__(self, project_root, host="127.0.0.1", port=9876,
                 timeout_s=15):
        if host == "localhost":
            host = "127.0.0.1"
        try:
            address = ipaddress.ip_address(host)
        except (TypeError, ValueError) as exc:
            raise ValueError("BlenderMCP host must be a numeric loopback address") from exc
        if not address.is_loopback:
            raise ValueError("BlenderMCP host must be a loopback address")
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("port must be an integer in 1..65535")
        if (isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float))
                or not math.isfinite(timeout_s) or timeout_s <= 0):
            raise ValueError("timeout_s must be finite and greater than zero")
        root = Path(project_root).expanduser().resolve()
        source = (root / "human_eye_plugin" / "blender_host.py").resolve()
        if not source.is_relative_to(root) or not source.is_file():
            raise ValueError("project_root must contain trusted human_eye_plugin/blender_host.py")
        self.project_root, self.source = root, source
        with source.open('rb') as stream:source_bytes=stream.read(512*1024+1)
        if len(source_bytes)>512*1024:
            raise ValueError('Readonly host source exceeds its fixed connector bound')
        self._readonly_host_source_sha256 = hashlib.sha256(source_bytes).hexdigest()
        helper_source = source.with_name('scene_residency.py')
        helper_bytes = helper_source.read_bytes()
        if len(helper_bytes) > 128 * 1024:
            raise ValueError('Scene residency helper exceeds its connector bound')
        self._readonly_scene_residency_sha256 = hashlib.sha256(helper_bytes).hexdigest()
        self._resident_sources = ((str(helper_source), base64.b64encode(zlib.compress(helper_bytes)).decode('ascii')),
                                  (str(source), base64.b64encode(zlib.compress(source_bytes)).decode('ascii')))
        self._resident_expert_sources = {}
        self._readonly_arm_twist_sources_sha256 = {}
        expert_bytes = []
        for name in ('rig_pose.py', 'arm_twist_weights.py', 'arm_twist_expert.py', 'arm_twist_source.py'):
            path = source.with_name(name)
            if not path.is_file():
                continue  # Minimal SDK roots can still use ordinary capture.
            if not path.resolve().is_relative_to(root):
                raise ValueError('Arm twist dependency is outside the trusted root')
            blob = path.read_bytes()
            if len(blob) > 512 * 1024:
                raise ValueError('Arm twist dependency exceeds its source bound')
            expert_bytes.append(blob)
            self._readonly_arm_twist_sources_sha256['human_eye_plugin/' + name] = hashlib.sha256(blob).hexdigest()
            self._resident_expert_sources[name] = base64.b64encode(zlib.compress(blob)).decode('ascii')
        self._resident_tag = hashlib.sha256(source_bytes + helper_bytes + b''.join(expert_bytes)).hexdigest()
        self._resident_slot = '_human_eye_mcp_resident_' + hashlib.sha256(str(root).encode('utf8')).hexdigest()[:20]
        self._resident_ready = False
        self._scene_decoder = SceneDeltaDecoder()
        self._selective_capture = None
        self.host, self.port, self.timeout_s = str(address), port, float(timeout_s)
        self._lock = threading.RLock()
        self._closed = False
        self._poisoned = False
        self._native_observation_caps = _OBSERVATION_UNPROBED
        self._observation_depth = 0
        self._observation_document_epoch = _OBSERVATION_UNPROBED
        self._local_refine_bundle = None
        self._current_point_only = False
        self._local_refine_ready = False
        self._regional_modeling_sources = ()

    def enable_regional_modeling(self, modules):
        self._regional_modeling_sources = ("regional_modeling_native", *modules)
        self.enable_local_refine()

    def enable_local_refine(self, *, opposite_eye=False, live_opposite_eye=False, center_nose_balance=False,
                            bilateral_change=False, eye_surface=False, eye_transition=False, eye_shading=False,
                            coarse_eye=False, visible_seam=False, eye_corner_localize=False, expression_repair=False,
                            surface_target=False, same_side=False, same_side_review=False, guided_reference=False,
                            skin_appearance=False, posed_garment_contact=False, posed_garment_repair=False,
                            current_reference=False):
        sources, chunks = [], []
        hashes = []
        names = ('_surface_geometry_032', 'local_refine_contact', 'local_refine_impact', 'local_refine_visual',
                     'local_refine_dent', 'local_refine_measure', 'local_refine_sparse', 'local_refine_sparse_profile',
                     'local_refine_prestroke',
                     'local_refine_center', 'local_refine_reach', 'local_refine_detection',
                     'local_refine_profile', 'local_refine_profile_context', 'local_refine_occlusion', 'local_refine_visible_trial',
                     'local_refine_transition_guide', 'local_refine_deformation_proof')
        if opposite_eye:
            names += ('local_refine_opposite_eye_registration', 'local_refine_opposite_eye')
        if live_opposite_eye:
            names += ('local_refine_live_opposite_eye',)
        if center_nose_balance:
            names += ('local_refine_center_nose_balance', 'local_refine_balance_route')
        if bilateral_change:
            names += ('local_refine_bilateral_change', 'local_refine_bilateral_saved')
        if eye_surface:
            names += ('local_refine_eye_prior', 'local_refine_eye_damage', 'local_refine_eye_surface', 'local_refine_eye_dose')
        if eye_transition:
            names += ('local_refine_eye_guide',)
        tail = ('local_refine_native',)
        if current_reference:
            tail += ('local_refine_current_point_native',)
        if eye_shading:
            tail += ('local_refine_shading_config', 'local_refine_shading_native', 'local_refine_shading')
        if coarse_eye:
            tail += ('local_refine_coarse_eye_rank', 'local_refine_coarse_eye_native')
        if posed_garment_contact:
            tail += ('telemetry', '_surface_proximity_032', 'posed_garment_contact_relation', 'posed_garment_contact_native')
        if posed_garment_repair:
            tail += ('posed_garment_repair_solve', 'posed_garment_repair_time', 'posed_garment_repair_skin',
                     'posed_garment_repair_conditioned', 'posed_garment_repair_minimum',
                     'posed_garment_repair_transition', 'posed_garment_repair_boundary_native', 'posed_garment_repair_native')
        if skin_appearance:
            tail += ('local_refine_shading_native', 'local_refine_appearance_surface', 'local_refine_appearance_edit',
                     'local_refine_colour_footprint', 'local_refine_colour_render', 'local_refine_colour_selection',
                     'local_refine_colour_surround', 'local_refine_photo_patch', 'local_refine_photo_estimate',
                     'local_refine_photo_direction',
                     'local_refine_appearance')
        if visible_seam:
            tail += ('local_refine_visible_seam_rank', 'local_refine_visible_seam_native')
        if eye_corner_localize:
            tail += ('local_refine_corner_localize',)
        if expression_repair:
            tail += ('local_refine_expression_fit', 'local_refine_continuous', 'local_refine_expression_native')
        if surface_target or same_side_review:
            tail += ('local_refine_surface_target', 'local_refine_surface_target_native')
        if same_side or same_side_review:
            tail += ('local_refine_same_side',)
        if same_side:
            tail += ('local_refine_same_side_native', 'local_refine_transition_dose')
        if same_side_review:
            tail += ('local_refine_same_side_review_native', 'local_refine_same_side_pose_native')
        if guided_reference:
            tail += ('local_refine_cheekward', 'local_refine_guided_reference', 'local_refine_guided_reference_native',
                     'local_refine_material_correspondence', 'local_refine_material_native',
                     'local_refine_vertex_visibility_native',
                     'local_refine_guided_region_native', 'local_refine_reference_trial_native',
                     'local_refine_point_reinspection_native', 'local_refine_reviewed_decision_native')
        for name in (*names, *self._regional_modeling_sources, *tail):
            path = self.source.with_name(name + '.py').resolve(strict=True)
            if path.parent != self.source.parent:
                raise ValueError('local_refine_trusted_blender_source_required')
            with path.open('rb') as stream:
                data = stream.read(128 * 1024 + 1)
            if len(data) > 128 * 1024:
                raise ValueError('local_refine_blender_source_limit')
            hashes.append(hashlib.sha256(data).hexdigest())
            sources.append((name, str(path), len(data)))
            chunks.append(data)
        packed = base64.b64encode(zlib.compress(b''.join(chunks), level=9)).decode('ascii')
        tag = hashlib.sha256(''.join(hashes).encode('ascii')).hexdigest()
        self._local_refine_bundle = (self._resident_slot + '_refine_' + tag[:20], sources, packed)
        if current_reference:
            self._current_point_only = True
        self._local_refine_ready = False

    def local_refine(self, spec):
        if self._local_refine_bundle is None or type(spec) is not dict:
            raise ValueError('local_refine_not_enabled_on_fixed_host')
        if self._current_point_only and (spec.get("op") != "measure_current_reference_point"
                                         or "current_reference" not in spec):
            raise ValueError("current_point_read_only_session")
        deadline = spec.get('deadline_ns')
        if type(deadline) is not int or time.perf_counter_ns() >= deadline:
            raise ValueError('local_refine_native_deadline')
        return self._request('local_refine', {'spec': spec})

    @property
    def is_alive(self) -> bool:
        """Local connection validity; this property does not probe Blender."""
        return not self._closed and not self._poisoned

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._selective_capture = None

    def _ensure_live(self):
        if not self.is_alive:
            raise HostTransportError("BlenderMCP connection is closed or invalidated; observe with a new host")

    @contextmanager
    def transaction(self) -> Iterator["BlenderMCPHost"]:
        with self._lock:
            self._ensure_live()
            yield self

    @contextmanager
    def observation_transaction(self) -> Iterator["BlenderMCPHost"]:
        """Serialize a read-only call without reviving invalidated connections.

        Only a failure to establish the socket is recoverable on a later call.
        The caller still receives that failure, and no request is retried.
        """
        with self._lock:
            self._observation_depth += 1
            try:
                yield self
            finally:
                self._observation_depth -= 1

    def _record_observation_document(self, result):
        identity = result.get('host_identity') if isinstance(result, dict) else None
        epoch = identity.get('document_epoch') if isinstance(identity, dict) else None
        if (not isinstance(epoch, str) or len(epoch) != 64
                or any(char not in '0123456789abcdef' for char in epoch)):
            # Older capture contracts permit identities that cannot identify a
            # native runtime. Leave capture validation to its original owner,
            # and never reuse positive or negative capabilities across them.
            self._native_observation_caps = _OBSERVATION_UNPROBED
            self._observation_document_epoch = _OBSERVATION_UNPROBED
            return
        if epoch != self._observation_document_epoch:
            self._native_observation_caps = _OBSERVATION_UNPROBED
            self._observation_document_epoch = epoch

    def capture_scene(self, *, local_refine_source=None) -> dict[str, Any]:
        params = {} if local_refine_source is None else {"local_refine_source": local_refine_source}
        return self._request("capture", params)

    def capture_task_scene(self, selectors) -> dict[str, Any]:
        return self._request('capture_task', {'selectors': selectors})

    def capture_source_region_pair(self, target, reference, world_box_m, deadline_ns, max_response_bytes):
        """Request fresh host confirmation before using one bounded private capture."""
        now = time.perf_counter_ns()
        if type(deadline_ns) is not int or deadline_ns <= now:
            raise ValueError('selective_source_region_deadline')
        if type(max_response_bytes) is not int or not 1 <= max_response_bytes <= _MAX_RESPONSE_BYTES:
            raise ValueError('selective_source_region_response_budget')
        deadline_ns = min(deadline_ns, now + int(self.timeout_s * 1e9))
        params = {'target': target, 'reference': reference, 'world_box_m': world_box_m,
                  'deadline_ns': deadline_ns, 'max_response_bytes': max_response_bytes}
        # JSON distinguishes the signed-zero endpoints which ordinary equality merges.
        key = json.dumps([target, reference, world_box_m], sort_keys=True, ensure_ascii=False,
                         allow_nan=False, separators=(',', ':'))
        with self._lock:
            previous = self._selective_capture
            self._selective_capture = None
            known = (previous if previous is not None and previous[0] == key
                     and len(previous[2]) <= max_response_bytes else None)
            if known is not None:
                params['known'] = dict(known[1])
            reply = self._request(_SELECTIVE_SOURCE_REGION, params)
            try:
                return self._materialize_selective_capture(reply, key, known, params)
            except (ValueError, TypeError, KeyError, UnicodeError, RecursionError) as error:
                self._fail('Invalid private source-region residency response: ' + str(error))

    def _materialize_selective_capture(self, reply, key, known, params):
        from .source_region import _validate_selective_capture

        def check_deadline(_stage):
            if time.perf_counter_ns() >= params['deadline_ns']:
                raise ValueError('selective_source_region_deadline')

        started = time.perf_counter_ns()
        if (set(reply) != {'schema','host_source_sha256','lease','capture','work','stages'}
                or reply['schema'] != 'human-eye-private-source-region-residency-v1'
                or reply['host_source_sha256'] != self._readonly_host_source_sha256
                or type(reply['work']) is not dict or type(reply['stages']) is not dict
                or any(name in reply['work'] for name in
                       ('connector_reused_payload','connector_retained_bytes','connector_cache_limit_bytes'))
                or 'connector_materialization' in reply['stages']):
            raise ValueError('selective_source_region_residency_envelope')
        lease, capture, work, stages = (reply[name] for name in ('lease','capture','work','stages'))
        if lease is not None and (type(lease) is not dict or set(lease) != {
                'document_epoch','instance_id','epoch','revision','selection_sha256','payload_sha256'}
                or any(type(lease[field]) is not str or re.fullmatch('[0-9a-f]{64}',lease[field]) is None
                       for field in ('document_epoch','selection_sha256','payload_sha256'))
                or type(lease['instance_id']) is not str or re.fullmatch('[0-9a-f]{32}',lease['instance_id']) is None
                or any(type(lease[field]) is not int or lease[field] < 0 for field in ('epoch','revision'))):
            raise ValueError('selective_source_region_lease_shape')
        reused = capture is None
        if reused:
            if known is None or lease != known[1] or work.get('mode') != 'lease_hit':
                raise ValueError('selective_source_region_ack_without_exact_capture')
            materialization = known[2]
            capture = _loads(materialization)
            capture.update(work=work,stages=stages)
        else:
            if (type(capture) is not dict or capture.get('work') != work or capture.get('stages') != stages
                    or work.get('mode') not in ('resident_capture','uncached_capture')
                    or work['mode'] == 'uncached_capture' and lease is not None):
                raise ValueError('selective_source_region_full_envelope_mismatch')
            materialization = None

        # Validate current accounting even when the geometry came from the private lease.
        capture['work'] = dict(work,connector_reused_payload=reused)
        _validate_selective_capture(capture, params['target'], params['reference'], params['world_box_m'],
                                    self._readonly_host_source_sha256, check_deadline)
        if lease is not None:
            if (lease['document_epoch'] != capture['binding']['document_epoch']
                    or lease['payload_sha256'] != capture['payload_sha256']):
                raise ValueError('selective_source_region_lease_payload_binding')
            if materialization is None:
                geometry = {field: value for field,value in capture.items() if field not in ('work','stages')}
                materialization = json.dumps(geometry, ensure_ascii=False, allow_nan=False,
                                             separators=(',', ':')).encode('utf8')
            if len(materialization) <= min(_SELECTIVE_CAPTURE_CACHE_BYTES,params['max_response_bytes']):
                check_deadline('before_selective_capture_cache')
                self._selective_capture = key,dict(lease),materialization
        retained = len(self._selective_capture[2]) if self._selective_capture is not None else 0
        capture['work'].update(connector_retained_bytes=retained,
                               connector_cache_limit_bytes=_SELECTIVE_CAPTURE_CACHE_BYTES)
        closed = time.perf_counter_ns()
        check_deadline('before_selective_capture_return')
        capture['stages'] = dict(stages, connector_materialization={
            'started_ns':started, 'closed_ns':closed, 'elapsed_ns':closed-started})
        return capture

    def capture_active_observation(self, selector, deadline_ns, max_response_bytes):
        now = time.perf_counter_ns()
        if type(deadline_ns) is not int or now >= deadline_ns:
            raise ValueError('active_observation_target_deadline_exceeded')
        if type(max_response_bytes) is not int or not 1 <= max_response_bytes <= _MAX_RESPONSE_BYTES:
            raise ValueError('active_observation_target_document_budget')
        deadline_ns = min(deadline_ns, now + int(self.timeout_s * 1e9))
        result = self._request('capture_active_observation', dict(selector=selector,
            deadline_ns=deadline_ns, max_response_bytes=max_response_bytes))
        if time.perf_counter_ns() >= deadline_ns:
            raise ValueError('active_observation_target_deadline_exceeded')
        return result

    def capture_directory(self, deadline_ns, max_response_bytes):
        now = time.perf_counter_ns()
        if type(deadline_ns) is not int or now >= deadline_ns:
            raise ValueError('directory_deadline_exceeded')
        if type(max_response_bytes) is not int or not 1 <= max_response_bytes <= _MAX_RESPONSE_BYTES:
            raise ValueError('directory_document_budget')
        deadline_ns = min(deadline_ns, now + int(self.timeout_s * 1e9))
        result = self._request('capture_directory', dict(deadline_ns=deadline_ns,
            max_response_bytes=max_response_bytes))
        if time.perf_counter_ns() >= deadline_ns:
            raise ValueError('directory_deadline_exceeded')
        return result

    def capture_nearest_candidates(self, focal_id, deadline_ns, max_response_bytes, *, selector=None):
        if selector is None:
            if type(focal_id) is not str or not focal_id or len(focal_id.encode('utf8')) > 256:
                raise ValueError('acquisition_focal_id')
        else:
            if focal_id is not None:
                raise ValueError('acquisition_focal_selector_conflict')
            if (type(selector) is not dict or set(selector) not in ({'id'}, {'name'})
                    or any(type(value) is not str or not value.strip() or len(value.encode('utf8')) > 256
                           for value in selector.values())):
                raise ValueError('acquisition_selector')
            selector = dict(selector)
        now_ns = time.perf_counter_ns()
        if type(deadline_ns) is not int or now_ns >= deadline_ns:
            raise ValueError('acquisition_deadline_exceeded')
        # The host cannot outlive this connector's shorter transport allowance.
        # Min preserves an earlier parent deadline and starts before encoding.
        deadline_ns = min(deadline_ns, now_ns + int(self.timeout_s * 1_000_000_000))
        if deadline_ns <= now_ns:
            raise ValueError('acquisition_deadline_exceeded')
        if type(max_response_bytes) is not int or not 1 <= max_response_bytes <= _MAX_RESPONSE_BYTES:
            raise ValueError('acquisition_document_budget')
        params = {'focal_id': focal_id, 'deadline_ns': deadline_ns, 'max_response_bytes': max_response_bytes}
        if selector is not None:
            params['selector'] = selector
        result = self._request('capture_nearest_candidates', params)
        if time.perf_counter_ns() >= deadline_ns:
            raise ValueError('acquisition_deadline_exceeded')
        binding = result.get('binding')
        if (type(binding) is not dict or result.get('protocol') != 'single-read-surface-candidates-v1'
                or result.get('execution_authority') is not False
                or binding.get('host_source_sha256') != self._readonly_host_source_sha256):
            raise ValueError('acquisition_response_binding')
        if selector is None:
            if result.get('focal_id') != focal_id:
                raise ValueError('acquisition_response_binding')
        else:
            capture = result.get('capture')
            meshes = capture.get('meshes') if type(capture) is dict else None
            if type(meshes) is not list or any(type(mesh) is not dict for mesh in meshes):
                raise ValueError('acquisition_response_binding')
            key, value = next(iter(selector.items()))
            field = 'object_id' if key == 'id' else 'name'
            matches = [mesh.get('object_id') for mesh in meshes if mesh.get(field) == value]
            if (len(matches) != 1 or type(matches[0]) is not str or not matches[0]
                    or len(matches[0].encode('utf8')) > 256
                    or result.get('focal_id') != matches[0]):
                raise ValueError('acquisition_response_binding')
        self._record_observation_document(binding)
        return result

    def capture_surface_scan(self, threshold_m, deadline_ns, max_response_bytes):
        if type(threshold_m) not in (int, float):
            raise ValueError('surface_scan_threshold')
        try:
            threshold_m = float(threshold_m)
        except OverflowError as exc:
            raise ValueError('surface_scan_threshold') from exc
        if not math.isfinite(threshold_m) or threshold_m < 0:
            raise ValueError('surface_scan_threshold')
        now_ns = time.perf_counter_ns()
        if type(deadline_ns) is not int or now_ns >= deadline_ns:
            raise ValueError('acquisition_deadline_exceeded')
        deadline_ns = min(deadline_ns, now_ns + int(self.timeout_s * 1_000_000_000))
        if type(max_response_bytes) is not int or not 1 <= max_response_bytes <= _MAX_RESPONSE_BYTES:
            raise ValueError('acquisition_document_budget')
        result = self._request('capture_surface_scan', dict(threshold_m=float(threshold_m),
            deadline_ns=deadline_ns, max_response_bytes=max_response_bytes))
        if time.perf_counter_ns() >= deadline_ns:
            raise ValueError('acquisition_deadline_exceeded')
        binding = result.get('binding')
        if (type(binding) is not dict or result.get('protocol') != 'single-read-surface-scan-v1'
                or result.get('threshold_m') != threshold_m or result.get('execution_authority') is not False
                or binding.get('host_source_sha256') != self._readonly_host_source_sha256):
            raise ValueError('acquisition_response_binding')
        self._record_observation_document(binding)
        return result

    def surface_scan_dependencies(self, capture):
        """Return a decoded scan's private dependencies without adding wire fields."""
        return self._scene_decoder.surface_scan_dependencies(capture)

    def capture_evidence(self) -> dict[str, Any]:
        return self._request('capture_evidence', {})

    def observe_arm_twist(self, selection):
        if type(selection) is not dict:
            raise ValueError('Arm twist selection requires an object')
        return _validate_arm_twist_report(self._request('observe_arm_twist', {'selection': selection}), selection)

    def capture_registered_strip_state(self, document_path_sha256, deadline_ns):
        return self._request('capture_registered_strip_state',
                             {'document_path_sha256': document_path_sha256, 'deadline_ns': deadline_ns})

    def reobserve_registered_trace(self, document_path_sha256, binding_sha256, rays, deadline_ns):
        """Owner only. A previously loaded reader must still be resident."""
        return self._request(_TRACE_RECHECK, dict(document_path_sha256=document_path_sha256,
                            binding_sha256=binding_sha256, rays=rays, deadline_ns=deadline_ns))

    def render_native_appearance(self, deadline_ns):
        return self._request('render_native_appearance', {'deadline_ns': deadline_ns})

    def render_native_context(self, native_frame_id, pixel, deadline_ns):
        return self._request('render_native_context', {'native_frame_id': native_frame_id,
            'pixel': pixel, 'deadline_ns': deadline_ns})

    def render_native_oblique(self, native_frame_id, pixel, camera_axes, source, deadline_ns):
        return self._request('render_native_oblique', {'native_frame_id': native_frame_id, 'pixel': pixel,
            'camera_axes': camera_axes, 'source': source, 'deadline_ns': deadline_ns})

    def pick_native_appearance(self, native_frame_id, pixel, deadline_ns):
        return self._request('pick_native_appearance', {'native_frame_id': native_frame_id,
            'pixel': pixel, 'deadline_ns': deadline_ns})

    def native_observation_capabilities(self):
        with self._lock:
            self._ensure_live()
            if self._native_observation_caps is _OBSERVATION_UNPROBED:
                value=self._request('native_observation_capabilities',{})
                self._native_observation_caps=(None if value=={'supported':False} else
                    _validate_native_observation_capabilities(value,source=self.source))
            value=self._native_observation_caps
            return None if value is None else _validate_native_observation_capabilities(value,source=self.source)

    def observe_readonly_native(self, request_id, focal_id, reference_id,
                                expected_capture_revision, deadline_ns, view='SCENE'):
        if self.native_observation_capabilities() is None:
            raise ValueError('Typed readonly native observation is unavailable')
        _validate_native_observation_request(request_id,focal_id,reference_id,
            expected_capture_revision,deadline_ns,view)
        return self._request('observe_readonly_native',{'request_id':request_id,'focal_id':focal_id,
            'reference_id':reference_id,'expected_capture_revision':expected_capture_revision,
            'deadline_ns':deadline_ns,'view':view})

    def last_readonly_native_audit(self, request_id):
        if self.native_observation_capabilities() is None:
            raise ValueError('Typed readonly native observation is unavailable')
        _validate_native_observation_request(request_id,diagnostic=True)
        return self._request('last_readonly_native_audit',{'request_id':request_id})

    def reference_view_capabilities(self):
        value=self._request('reference_view_capabilities',{})
        _validate_native_observation_capabilities(value['native'],source=self.source)
        return value

    def observe_reference_patch(self,request_id,object_id,patch,deadline_ns):
        return self._request('observe_reference_patch',dict(request_id=request_id,object_id=object_id,patch=patch,deadline_ns=deadline_ns))

    def surface_geometry_capabilities(self):
        return self._request('surface_geometry_capabilities',{})

    def capture_surface_source(self,request_id,object_id,deadline_ns):
        return self._request('capture_surface_source',dict(request_id=request_id,object_id=object_id,deadline_ns=deadline_ns))

    def observe_surface_geometry(self,request_id,object_id,deadline_ns,near_m):
        return self._request('observe_surface_geometry',dict(request_id=request_id,object_id=object_id,deadline_ns=deadline_ns,near_m=near_m))

    def mesh_structure_capabilities(self):
        return self._request('mesh_structure_capabilities',{})

    def mesh_region_summary_capabilities(self):
        return self._request('mesh_region_summary_capabilities',{})

    def observe_mesh_structure_summary(self,request_id,object_id,categories,deadline_ns):
        return self._request('observe_mesh_structure_summary',dict(request_id=request_id,object_id=object_id,
            categories=categories,deadline_ns=deadline_ns))

    def observe_mesh_structure(self,request_id,object_id,categories,deadline_ns):
        return self._request('observe_mesh_structure',dict(request_id=request_id,object_id=object_id,
            categories=categories,deadline_ns=deadline_ns))

    def patch_observation_capabilities(self):
        value=self._request('patch_observation_capabilities',{})
        _validate_native_observation_capabilities(value['native'],source=self.source)
        return value

    def observe_patch(self,request_id,object_id,patch,deadline_ns):
        return self._request('observe_patch',dict(request_id=request_id,object_id=object_id,
            patch=patch,deadline_ns=deadline_ns))

    def nonplanar_observation_capabilities(self):
        value=self._request('nonplanar_observation_capabilities',{})
        _validate_native_observation_capabilities(value['native'],source=self.source)
        return value

    def observe_nonplanar_patch(self,request_id,object_id,patch,deadline_ns,mode):
        return self._request('observe_nonplanar_patch',dict(request_id=request_id,object_id=object_id,
            patch=patch,deadline_ns=deadline_ns,mode=mode))

    def begin_motion_goal(self, goal_id, focal_id, reference_id, limits=None):
        return self._request('motion_begin', {'goal_id':goal_id, 'focal_id':focal_id,
                                             'reference_id':reference_id, 'limits':limits})

    def motion_goal_status(self, goal_id, after_event_count=0):
        return self._request('motion_status', {'goal_id':goal_id, 'after_event_count':after_event_count})

    def end_motion_goal(self, goal_id):
        return self._request('motion_end', {'goal_id':goal_id})

    def apply_transform(self, action, expected_revision, expected_fingerprint=None, request_nonce=None):
        if self._current_point_only:
            raise ValueError("current_point_read_only_session")
        allowed = {"focal_id", "reference_id", "translation", "rotation_euler_deg"}
        if (not isinstance(action, dict) or set(action) - allowed
                or not {"translation", "rotation_euler_deg"}.intersection(action)
                or not isinstance(action.get("focal_id"), str) or not action["focal_id"]
                or ("reference_id" in action and (
                    not isinstance(action["reference_id"], str) or not action["reference_id"]))):
            raise ValueError("action must identify an object and an explicit delta SE(3)")
        for field in ("translation", "rotation_euler_deg"):
            if field in action:
                value = action[field]
                if (not isinstance(value, (list, tuple)) or len(value) != 3
                        or any(isinstance(x, bool) or not isinstance(x, (int, float))
                               or not math.isfinite(x) for x in value)):
                    raise ValueError(field + " must contain three finite numbers")
        if not isinstance(expected_revision, str) or not expected_revision:
            raise ValueError("expected_revision must be a nonempty string")
        if expected_fingerprint is not None and (
                not isinstance(expected_fingerprint, str) or not expected_fingerprint):
            raise ValueError("expected_fingerprint must be a nonempty string or None")
        params = {"action": action, "expected_revision": expected_revision,
                  "expected_fingerprint": expected_fingerprint}
        if request_nonce is not None:
            params["request_nonce"] = request_nonce
        return self._request("apply", params)

    def _code(self, command, params, request_id):
        if command in _STRUCTURE_COMMANDS:
            return self._structure_code(command, params, request_id)
        if command in _OBSERVATION_COMMANDS:
            return self._observation_code(command, params, request_id)
        if command in {'capture_evidence', 'motion_begin', 'motion_status', 'motion_end'}:
            return self._supervision_code(command, params, request_id)
        if command == 'local_refine' and self._local_refine_bundle is not None:
            return self._resident_code(command, params, request_id, 128 * 1024)
        if command not in {'capture', 'apply'}:
            raise ValueError('Unsupported fixed host command')
        return self._resident_code(command, params, request_id, 4096)

    def _resident_setup(self, *, existing_only=False):
        # Source is frozen in this connector once. Only the first dispatch
        # carries those bytes; warm RPCs only look up the live host.
        lines = ["    import sys as _sys", "    _module = _sys.modules.get(" + repr(self._resident_slot) + ")"]
        if not self._resident_ready and not existing_only:
            helper, source = self._resident_sources
            lines += [
                "    if _module is None or getattr(_module, '_resident_tag', None) != " + repr(self._resident_tag) + ":",
                "        import importlib.util as _iu, base64 as _b64, zlib as _zl",
                "        if _module is not None:",
                "            _old = getattr(_module, '_mcp_resident_host', None)",
                "            if _old is not None: _old.close_residency()",
                "        _helper_spec = _iu.spec_from_file_location('_human_eye_scene_residency', " + repr(helper[0]) + ")",
                "        _helper = _iu.module_from_spec(_helper_spec)",
                "        _sys.modules['_human_eye_scene_residency'] = _helper",
                "        exec(compile(_zl.decompress(_b64.b64decode(" + repr(helper[1]) + ")), " + repr(helper[0]) + ", 'exec', dont_inherit=True), _helper.__dict__)",
                "        _spec = _iu.spec_from_file_location(" + repr(self._resident_slot) + ", " + repr(source[0]) + ")",
                "        _module = _iu.module_from_spec(_spec)",
                "        _sys.modules[" + repr(self._resident_slot) + "] = _module",
                "        exec(compile(_zl.decompress(_b64.b64decode(" + repr(source[1]) + ")), " + repr(source[0]) + ", 'exec', dont_inherit=True), _module.__dict__)",
                "        _module._READONLY_LOADED_HOST_SHA256 = " + repr(self._readonly_host_source_sha256),
                "        _module._mcp_resident_host = _module.BlenderSceneHost(bpy_module=bpy, execution_metadata=True, identity_metadata=True)",
                "        _module._mcp_resident_host._residency_module = _helper",
                "        _module._mcp_resident_host._residency = _helper.SceneResidency(bpy)",
                "        _module._mcp_resident_host._arm_twist_dependency_sources = {n: _zl.decompress(_b64.b64decode(v)) for n, v in " + repr(self._resident_expert_sources) + ".items()}",
                "        _module._resident_tag = " + repr(self._resident_tag),
            ]
        lines += [
            "    if _module is None or getattr(_module, '_resident_tag', None) != " + repr(self._resident_tag) + ": raise RuntimeError('Resident Blender host unavailable; reconnect with a new connector')",
            "    _host = _module._mcp_resident_host",
        ]
        return lines

    def _resident_code(self, command, params, request_id, limit):
        request = json.dumps({'id': request_id, 'command': command, 'params': params},
                             ensure_ascii=True, allow_nan=False, separators=(',', ':'))
        if len(request.encode('utf8')) > limit:
            raise ValueError('Fixed host request exceeds ' + str(limit) + ' bytes')
        methods = {'capture_task': 'capture_task_scene',
                   'motion_begin': 'begin_motion_goal', 'motion_status': 'motion_goal_status',
                   'motion_end': 'end_motion_goal', 'apply': 'apply_transform'}
        method = methods.get(command, command)
        lines = ['import json as _json, contextlib as _cl, io as _io',
                 '_request = _json.loads(' + repr(request) + ')', 'try:']
        lines += self._resident_setup(existing_only=command == _TRACE_RECHECK)
        baseline = None
        if command in {'capture', 'capture_task', 'capture_active_observation', 'capture_nearest_candidates', 'capture_surface_scan'}:
            baseline = json.dumps(self._scene_decoder.baseline(), allow_nan=False, separators=(',', ':'))
        if command == 'local_refine':
            package, sources, packed = self._local_refine_bundle
            lines.append('    _package_name = ' + repr(package))
            bootstrap = [
                '    import types as _types, base64 as _b64, zlib as _zl',
                '    if _package_name not in _sys.modules:',
                '        _bundle = {}',
                '        _package = _types.ModuleType(_package_name)',
                '        _package.__path__ = []',
                '        _sys.modules[_package_name] = _package',
                '        try:',
                '            _sources = _zl.decompress(_b64.b64decode(' + repr(packed) + '))',
                '            _cursor = 0',
                '            for _n, _filename, _length in ' + repr(sources) + ':',
                '                _blob = _sources[_cursor:_cursor + _length]',
                '                _cursor += _length',
                '                _m = _types.ModuleType(_package_name + "." + _n)',
                '                _m.__package__, _m.__file__ = _package_name, _filename',
                '                _bundle[_m.__name__] = _m',
                '                _sys.modules[_m.__name__] = _m',
                '                setattr(_package, _n, _m)',
                '                exec(compile(_blob, _filename, "exec", dont_inherit=True), _m.__dict__)',
                '        except Exception:',
                '            for _name in _bundle: _sys.modules.pop(_name, None)',
                '            _sys.modules.pop(_package_name, None)',
                '            raise',
            ]
            if self._local_refine_ready:
                lines += [
                    '    if _package_name not in _sys.modules:',
                    '        raise ValueError("local_refine_resident_package_unavailable")',
                ]
            else:
                lines += bootstrap
            lines += [
                '    _module = ".local_refine_coarse_eye_native" if "coarse_eye" in _request["params"]["spec"] else ".local_refine_native"',
                '    if "skin_appearance" in _request["params"]["spec"]: _module = ".local_refine_appearance"',
                '    if "posed_garment_contact" in _request["params"]["spec"]: _module = ".posed_garment_contact_native"',
                '    if "current_reference" in _request["params"]["spec"]: _module = ".local_refine_current_point_native"',
                '    if "surface_target" in _request["params"]["spec"]: _module = ".local_refine_surface_target_native"',
                '    _same_side = _request["params"]["spec"].get("same_side_review")',
                '    if _same_side is not None:',
                '        _module = ".local_refine_same_side_pose_native" if _same_side.get("mode") == "same_topology" else ".local_refine_same_side_review_native"',
                '    if _request["params"]["spec"]["op"] in {"reference_gallery", "compare_reference", "prepare_reference_trial"}:',
                '        _module = ".local_refine_guided_reference_native"',
                '    if _request["params"]["spec"]["op"] == "reinspect_reference_native":',
                '        _module = ".local_refine_point_reinspection_native"',
                '    if _request["params"]["spec"]["op"] in {"decide_preview", "check_reviewed_draft"}:',
                '        _module = ".local_refine_reviewed_decision_native"',
                '    _worker = _sys.modules[_package_name + _module]',
                '    with _cl.redirect_stdout(_io.StringIO()):',
                '        _result = _worker.dispatch(_request["params"]["spec"], _host)',
            ]
        elif command == 'native_observation_capabilities':
            lines.append("    _result = _host.native_observation_capabilities() if getattr(_host, 'native_observation_protocol', None) == " + repr(NATIVE_OBSERVATION_PROTOCOL) + " else {'supported': False}")
        elif command == 'capture':
            lines += ['    with _cl.redirect_stdout(_io.StringIO()):',
                      '        _result = _host._capture_scene_delta(_json.loads(' + repr(baseline)
                      + "), **_request['params'])"]
        else:
            lines += ['    with _cl.redirect_stdout(_io.StringIO()):',
                      '        _result = getattr(_host, ' + repr(method) + ")(**_request['params'])"]
        if baseline is not None and command != 'capture':
            lines.append('    _result = _host.capture_delta(_result, _json.loads(' + repr(baseline) + '))')
        # Keep the signed ordinary command templates independent of the optional editor.
        refine_error = ""
        if command == 'local_refine':
            refine_error = (" or (_request['params']['spec']['op'] in "
                            "('preview', 'revert', 'commit', 'decide_preview') and not isinstance(_exc, ValueError))")
        lines += [
            "    _envelope = {'protocol_version': '1.0', 'id': _request['id'], 'result': _result}",
            'except Exception as _exc:',
            "    _envelope = {'protocol_version': '1.0', 'id': _request['id'], 'error': {'type': type(_exc).__name__, 'message': str(_exc)[:2000], 'mutation_uncertain': _request['command'] == 'apply'" + refine_error + "}}",
            'print(' + repr(RPC_PREFIX) + " + _json.dumps(_envelope, ensure_ascii=True, allow_nan=False, separators=(',', ':')))",
        ]
        return '\n'.join(lines)

    def _supervision_code(self, command, params, request_id):
        required = {'capture_evidence': set(), 'motion_begin': {'goal_id', 'focal_id', 'reference_id', 'limits'},
                    'motion_status': {'goal_id', 'after_event_count'}, 'motion_end': {'goal_id'}}
        if command not in required or type(params) is not dict or set(params) != required[command]:
            raise ValueError('Invalid fixed supervision command')
        return self._resident_code(command, params, request_id, 4096)

    def _observation_code(self, command, params, request_id):
        required = {'capture': set(), 'capture_evidence': set(), 'capture_task': {'selectors'},
            _SELECTIVE_SOURCE_REGION: {'target', 'reference', 'world_box_m', 'deadline_ns', 'max_response_bytes'},
            'capture_registered_strip_state': {'document_path_sha256', 'deadline_ns'},
            _TRACE_RECHECK: {'document_path_sha256', 'binding_sha256', 'rays', 'deadline_ns'},
            'capture_directory': {'deadline_ns', 'max_response_bytes'},
            'capture_active_observation': {'selector', 'deadline_ns', 'max_response_bytes'},
            'capture_nearest_candidates': {'focal_id', 'deadline_ns', 'max_response_bytes'},
            'capture_surface_scan': {'threshold_m', 'deadline_ns', 'max_response_bytes'},
            'native_observation_capabilities': set(),
            'observe_readonly_native': {'request_id', 'focal_id', 'reference_id', 'expected_capture_revision', 'deadline_ns', 'view'},
            'last_readonly_native_audit': {'request_id'},
            'render_native_appearance': {'deadline_ns'},
            'render_native_context': {'native_frame_id', 'pixel', 'deadline_ns'},
            'render_native_oblique': {'native_frame_id', 'pixel', 'camera_axes', 'source', 'deadline_ns'},
            'pick_native_appearance': {'native_frame_id', 'pixel', 'deadline_ns'}}
        if command == 'capture' and type(params) is dict and 'local_refine_source' in params:
            required[command] = {'local_refine_source'}
        if command == 'capture_nearest_candidates' and type(params) is dict and 'selector' in params:
            required[command] = required[command] | {'selector'}
        if command == _SELECTIVE_SOURCE_REGION and type(params) is dict and 'known' in params:
            required[command] = required[command] | {'known'}
        if command not in required or type(params) is not dict or set(params) != required[command]:
            raise ValueError('Invalid fixed native observation command')
        return self._resident_code(command, params, request_id, 8192 if command == 'capture_task' else 4096)

    def _structure_code(self, command, params, request_id):
        required = {'reference_view_capabilities': set(), 'observe_reference_patch': {'request_id', 'object_id', 'patch', 'deadline_ns'},
            'capture_surface_source': {'request_id', 'object_id', 'deadline_ns'}, 'surface_geometry_capabilities': set(),
            'observe_surface_geometry': {'request_id', 'object_id', 'deadline_ns', 'near_m'},
            'mesh_structure_capabilities': set(), 'mesh_region_summary_capabilities': set(),
            'observe_mesh_structure_summary': {'request_id', 'object_id', 'categories', 'deadline_ns'},
            'patch_observation_capabilities': set(), 'observe_patch': {'request_id', 'object_id', 'patch', 'deadline_ns'},
            'nonplanar_observation_capabilities': set(),
            'observe_nonplanar_patch': {'request_id', 'object_id', 'patch', 'deadline_ns', 'mode'},
            'observe_mesh_structure': {'request_id', 'object_id', 'categories', 'deadline_ns'},
            'observe_arm_twist': {'selection'}}
        if command not in required or type(params) is not dict or set(params) != required[command]:
            raise ValueError('Invalid fixed structure observation command')
        return self._resident_code(command, params, request_id,
            _MAX_RESIDENT_INIT_BYTES if command == 'observe_arm_twist' else 16384)

    def _fail(self, message):
        self._poisoned = True
        self._selective_capture = None
        raise HostTransportError(message)

    def _request(self, command, params):
        with self._lock:
            if self._observation_depth and command not in _READONLY_COMMANDS:
                raise ValueError('Only fixed read-only commands are allowed during observation')
            self._ensure_live()
            request_id = uuid.uuid4().hex
            code = (self._observation_code(command, params, request_id)
                    if self._observation_depth and command in {'capture','capture_evidence'}
                    else self._code(command, params, request_id))
            payload = json.dumps({"type": "execute_code", "params": {"code": code}},
                                 allow_nan=False, separators=(",", ":")).encode("utf-8")
            request_limit = (_MAX_RESIDENT_INIT_BYTES if not self._resident_ready or command == 'observe_arm_twist' else
                             256 * 1024 if command == 'local_refine' else
                             64 * 1024 if command in {'capture', 'capture_task', 'capture_nearest_candidates', 'capture_surface_scan'} else _MAX_REQUEST_BYTES)
            if len(payload) > request_limit:
                raise ValueError("BlenderMCP request exceeds the transport size limit")
            try:
                if command == _SELECTIVE_SOURCE_REGION:
                    outer = self._exchange(payload, deadline_ns=params['deadline_ns'],
                                           max_response_bytes=params['max_response_bytes'])
                elif command == _TRACE_RECHECK:
                    outer = self._exchange(payload, deadline_ns=params['deadline_ns'],
                                           max_response_bytes=16384)
                elif command == 'local_refine':
                    outer = self._exchange(payload, deadline_ns=params['spec']['deadline_ns'])
                else:
                    outer = self._exchange(payload)
                if (not isinstance(outer, dict) or outer.get("status") != "success"
                        or set(outer) != {"status", "result"}):
                    raise ValueError("BlenderMCP returned an unsuccessful or unexpected response")
                executed = outer["result"]
                if (not isinstance(executed, dict) or set(executed) != {"executed", "result"}
                        or executed["executed"] is not True or not isinstance(executed["result"], str)):
                    raise ValueError("BlenderMCP execute_code response is invalid")
                output = executed["result"]
                if (not output.startswith(RPC_PREFIX) or not output.endswith("\n")
                        or "\n" in output[:-1] or "\r" in output):
                    raise ValueError("BlenderMCP output must contain exactly one fixed host envelope")
                response = _loads(output[len(RPC_PREFIX):-1])
                if (not isinstance(response, dict) or response.get("id") != request_id
                        or response.get("protocol_version") != PROTOCOL_VERSION
                        or set(response) not in ({"protocol_version", "id", "result"},
                                                 {"protocol_version", "id", "error"})):
                    raise ValueError("BlenderMCP host response identity or protocol does not match")
                if "error" in response:
                    error = response["error"]
                    if (not isinstance(error, dict) or set(error) != {"type", "message", "mutation_uncertain"}
                            or not isinstance(error["type"], str) or not isinstance(error["message"], str)
                            or type(error["mutation_uncertain"]) is not bool):
                        raise ValueError("BlenderMCP host error envelope is invalid")
                    if command == "apply" or error["mutation_uncertain"]:
                        self._fail("Blender mutation could not be verified: " + error["message"])
                    raise HostRemoteError(error)
                result = response["result"]
                if not isinstance(result, dict):
                    raise ValueError("BlenderMCP host result must be an object")
                self._resident_ready = True
                if command == 'local_refine':
                    self._local_refine_ready = True
                if command == _TRACE_RECHECK and time.perf_counter_ns() >= params['deadline_ns']:
                    raise ValueError('registered_trace_deadline')
                if command == _SELECTIVE_SOURCE_REGION and time.perf_counter_ns() >= params['deadline_ns']:
                    raise ValueError('selective_source_region_deadline')
                if command in {'capture', 'capture_task', 'capture_active_observation', 'capture_nearest_candidates', 'capture_surface_scan'}:
                    result = self._scene_decoder.apply(result)
                if command == 'capture_directory':
                    self._record_observation_document(result.get('binding', {}))
                if self._observation_depth and command in {'capture', 'capture_evidence', 'capture_task', 'capture_active_observation'}:
                    capture = result.get('capture') if command == 'capture_evidence' else result
                    self._record_observation_document(capture)
                if command == "apply" and (result.get("status") == "rejected_before_mutation" or "rejection" in result):
                    validate_prewrite_refusal(result, action=params["action"],
                        expected_revision=params["expected_revision"],
                        expected_fingerprint=params["expected_fingerprint"],
                        request_nonce=params.get("request_nonce"))
                return result
            except HostRemoteError:
                raise
            except _ReadonlyPreconnectUnavailable:
                self._selective_capture = None
                if self._observation_depth and command in _READONLY_COMMANDS:
                    self._native_observation_caps = _OBSERVATION_UNPROBED
                else:
                    self._poisoned = True
                raise
            except HostTransportError:
                self._poisoned = True
                self._selective_capture = None
                raise
            except (OSError, ValueError, TypeError, KeyError, IndexError, UnicodeError, RecursionError) as exc:
                self._fail("BlenderMCP response unavailable or invalid; execution outcome unknown: " + str(exc))

    def _connect(self, deadline):
        """Open one numeric loopback socket within the request's deadline.

        Explicit nonblocking completion avoids the timed connect path's extra
        wait on this Windows runtime. Writable readiness alone is insufficient:
        the socket's completion error must also be checked. No retry is made.
        """
        if deadline - time.monotonic() <= 0:
            raise TimeoutError("BlenderMCP connection timed out")
        address = ipaddress.ip_address(self.host)
        family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
        target = (self.host, self.port)
        if address.version == 6:
            numeric, separator, scope = self.host.partition('%')
            scope_id = (int(scope) if scope.isdecimal() else socket.if_nametoindex(scope)) if separator else 0
            if not 0 <= scope_id <= 0xffffffff:
                raise ValueError("BlenderMCP IPv6 scope is outside the socket range")
            target = (numeric, self.port, 0, scope_id)
        connection = socket.socket(family, socket.SOCK_STREAM)
        try:
            connection.setblocking(False)
            result = connection.connect_ex(target)
            if result != 0:
                pending = {errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY,
                           10035, 10036, 10037}
                if result not in pending:
                    raise OSError(result, "BlenderMCP connection failed")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("BlenderMCP connection timed out")
                _, writable, exceptional = select.select([], [connection], [connection], remaining)
                if not writable and not exceptional:
                    raise TimeoutError("BlenderMCP connection timed out")
                error = connection.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if error:
                    raise OSError(error, "BlenderMCP connection completion failed")
                if exceptional:
                    raise OSError("BlenderMCP connection reported exceptional readiness")
                if connection not in writable:
                    raise OSError("BlenderMCP connection did not become writable")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("BlenderMCP connection timed out")
            connection.settimeout(remaining)
            return connection
        except BaseException:
            connection.close()
            raise

    def _exchange(self, payload, *, deadline_ns=None, max_response_bytes=None):
        # The addon keeps sockets open. Scan new bytes to find the outer endpoint.
        if max_response_bytes is None:
            max_response_bytes = _MAX_RESPONSE_BYTES
        timeout_s = self.timeout_s if deadline_ns is None else min(
            self.timeout_s, (deadline_ns - time.perf_counter_ns()) / 1e9)
        deadline = time.monotonic() + timeout_s
        try:
            connection = self._connect(deadline)
        except (OSError, TimeoutError) as exc:
            if self._observation_depth:
                raise _ReadonlyPreconnectUnavailable(
                    'BlenderMCP unavailable before read-only request was sent; no retry was made') from exc
            raise
        with connection:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("BlenderMCP connection timed out")
            connection.settimeout(remaining)
            connection.sendall(payload)
            buffer = bytearray()
            boundary = _JSONObjectBoundary()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("BlenderMCP request timed out")
                connection.settimeout(remaining)
                chunk = connection.recv(min(65536, max_response_bytes + 1 - len(buffer)))
                if not chunk:
                    raise ValueError("BlenderMCP disconnected before a complete response")
                buffer.extend(chunk)
                if len(buffer) > max_response_bytes:
                    raise ValueError("BlenderMCP response exceeds the size limit")
                if boundary.feed(chunk):
                    return _loads(buffer.decode("utf-8"))


__all__ = ["BlenderMCPHost", "HostTransportError", "HostRemoteError"]
