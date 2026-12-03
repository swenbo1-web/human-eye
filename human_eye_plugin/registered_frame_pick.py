"""Read the first visible sample of an original frame published by MCP."""
import base64
from dataclasses import dataclass
import copy
import hashlib
from io import BytesIO
from pathlib import Path
import re
import struct
import time
from typing import NamedTuple

import numpy as np

from .active_observation_images import OWNER_SCHEMA, TRIANGLE_ID_SCOPE
from .active_observation_host import fingerprint
from .native_appearance import verify_native_png
from .read_context import capture_key
from .source_region import _source_ref, display_state, ordered_geometry_identity

_MODE = 'registered_frame_pick'
_FRAME_KEYS = ('image_ref', 'frame_identity', 'image_sha256')
_DIGEST = re.compile(r'[0-9a-f]{64}')
_MAX_SIZE = 2048
_MAX_ARRAYS_BYTES = 64 * 1024 * 1024
_MAX_PNG_BYTES = 16 * 1024 * 1024


def validate_frame_token(frame):
    if (type(frame) is not dict or set(frame) != set(_FRAME_KEYS)
            or type(frame['image_ref']) is not str
            or re.fullmatch(r'(active-host-image|source-region-image|native-appearance-image):[0-9a-f]{64}', frame['image_ref']) is None
            or any(type(frame[key]) is not str or _DIGEST.fullmatch(frame[key]) is None
                   for key in _FRAME_KEYS[1:])):
        raise ValueError('registered_frame_pick requires the issued original frame token')
    return dict(frame)


def validate_query(query):
    fields = {'mode', 'frame', 'pixel'}
    intent = query.get('view_intent')
    with_intent = set(query) == fields | {'view_intent'} and intent in (
        'alternate_oblique', 'alternate_oblique_native', 'local_native_context')
    if set(query) != fields and not with_intent:
        raise ValueError('registered_frame_pick requires the issued original frame token')
    frame = validate_frame_token(query['frame'])
    if with_intent and not frame['image_ref'].startswith('native-appearance-image:'):
        reason = ('native_point_oblique_requires_registered_native_frame' if intent != 'local_native_context'
                  else 'local_native_context_requires_registered_native_frame')
        raise ValueError(reason)
    pixel = query['pixel']
    if (type(pixel) is not dict or set(pixel) != {'row', 'column', 'width', 'height'}
            or any(type(value) is not int for value in pixel.values())
            or not (2 <= pixel['width'] <= _MAX_SIZE and 2 <= pixel['height'] <= _MAX_SIZE)
            or not (0 <= pixel['row'] < pixel['height'] and 0 <= pixel['column'] < pixel['width'])):
        raise ValueError('registered_frame_pick requires in-bounds integer row and column in the original image size')
    return {'mode': _MODE, 'frame': frame, 'pixel': dict(pixel),
            **({'view_intent': intent} if with_intent else {})}


class FrameSource(NamedTuple):
    generation: tuple
    source_sha256: str
    ordered_sha256: str
    display_identity: str
    mask: tuple


def frame_source(capture, binding, *, display=None, ordered_sha=None):
    token = capture_key(capture)
    if token is None or binding.get('capture_scope') != 'complete_scene_meshes':
        return None
    if display is None:
        display = display_state(capture, binding)
    if display['status'] != 'captured':
        return None
    if ordered_sha is None:
        ordered_sha = ordered_geometry_identity(capture, binding)
    return FrameSource(token[:3], binding['source_binding_sha256'], ordered_sha, display['identity'],
                       tuple(display['participation_mask']))


@dataclass(frozen=True)
class RegisteredFrame:
    source: FrameSource
    token: dict
    size: tuple
    pose: dict
    view_name: str
    png_path: Path
    png_bytes: int
    arrays_path: Path
    arrays_bytes: int
    arrays_sha256: str
    owner_identity: str
    image_scope_identity: str | None
    closeup: tuple[dict, dict] | None = None

    def public_token(self, native_index):
        return {'frame': dict(self.token), 'width': self.size[0], 'height': self.size[1],
                'view_name': self.view_name, 'native_content_block_index': native_index}


@dataclass(frozen=True)
class NativeAppearanceFrame:
    source: FrameSource
    token: dict
    size: tuple
    png_path: Path
    png_bytes: int
    native_frame_id: str
    native_binding: dict
    source_binding: dict
    face_counts: tuple

    def public_token(self, native_index):
        return {'frame': dict(self.token), 'width': self.size[0], 'height': self.size[1],
                'view_name': 'SCENE', 'native_content_block_index': native_index}


def prepare_native_appearance(reply, capture, binding, directory, *, source=None):
    if source is None:
        source = frame_source(capture, binding)
    header = reply['binding']
    pose = header['camera']
    frame_id = reply['native_frame_id']
    if (source is None or reply['render_restored'] is not True
            or not isinstance(frame_id, str) or not re.fullmatch('[0-9a-f]{32}', frame_id)
            or header['capture_state'] != capture['capture_state']
            or header['source_revision'] != capture['revision']
            or header['host_identity'] != capture['host_identity']
            or header['display_sha256'] != source.display_identity
            or header['visible_host_ids'] != [obj['host_id'] for obj, visible in
                                             zip(binding['objects'], source.mask, strict=True) if visible]
            or header['opacity'] != 'opaque_only'
            or pose['projection'] != 'orthographic'):
        raise ValueError('native_appearance_source_binding_mismatch')
    wire = reply['image_base64']
    if not isinstance(wire, str) or len(wire) > 4 * ((_MAX_PNG_BYTES + 2) // 3):
        raise ValueError('native_appearance_png_budget')
    png = base64.b64decode(wire, validate=True)
    digest = hashlib.sha256(png).hexdigest()
    size = png_size(png)
    if (digest != reply['image_sha256'] or len(size) != 2 or list(size) != pose['size_px']
            or not all(2 <= v <= _MAX_SIZE for v in size) or not 0 < len(png) <= _MAX_PNG_BYTES):
        raise ValueError('native_appearance_png_mismatch')
    verify_native_png(png, size, header.get('color_mode', 'RGB'))
    identity = fingerprint((frame_id, header, digest))
    token = dict(image_ref='native-appearance-image:' + identity, image_sha256=digest, frame_identity=identity)
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (identity + '.png')
    with path.open('xb') as writer:
        writer.write(png)
    card = NativeAppearanceFrame(source, token, size, path, len(png), frame_id, copy.deepcopy(header),
                                copy.deepcopy(binding), tuple(len(mesh['faces']) for mesh in capture['meshes']))
    frame = dict(**token, image_path=str(path), view_name='SCENE', PNG_bytes=len(png),
        source_revision=capture['revision'], camera_identity=fingerprint(pose))
    return card, frame


def native_sample(card, reply, pixel, png_bytes):
    if reply['native_frame_id'] != card.native_frame_id or reply['binding'] != card.native_binding:
        raise ValueError('native_appearance_current_source_mismatch')
    source, binding = card.source, card.source_binding
    value = {'result_kind': _MODE, 'frame': dict(card.token), 'pixel': dict(pixel),
             'view_name': 'SCENE', 'status': 'unknown', 'hit': None, 'region_ref': None,
             'target_behind_first_layer': 'unknown', 'complete_surface_visibility': 'unknown',
             'read_only': True, 'execution_authority': False,
             'binding': {'capture_state': binding['capture_state'],
                         'document_epoch': binding['document_epoch'],
                         'source_binding_sha256': source.source_sha256,
                         'ordered_geometry_sha256': source.ordered_sha256,
                         'display_identity': source.display_identity},
             'camera': copy.deepcopy(card.native_binding['camera']),
             'work': {'capture_calls': 0, 'host_ray_calls': 1, 'raster_attempts': 0,
                      'PNG_bytes_read': png_bytes, 'NPZ_bytes_read': 0, 'bvh_builds': reply['bvh_builds']},
             'stages': {'host_ray_ns': reply['ray_elapsed_ns']}}
    hit = reply['hit']
    if hit is None:
        value['reason'] = reply.get('reason', 'background_pixel')
        return value
    index = hit['object_index']
    row_number = hit['source_triangle_index']
    point = hit['point_world_m']
    depth = hit['depth_m']
    if (type(index) is not int or not 0 <= index < len(source.mask) or not source.mask[index]
            or type(row_number) is not int or not 0 <= row_number < card.face_counts[index]
            or type(depth) not in (int, float) or not np.isfinite(depth) or not depth > 0
            or type(point) is not list or len(point) != 3
            or not all(type(n) in (int, float) and np.isfinite(n) for n in point)):
        raise ValueError('native_appearance_source_ray_mismatch')
    row = binding['objects'][index]
    value['status'] = 'observed'
    value['hit'] = {key: row[key] for key in ('host_id', 'object_name', 'instance_id')}
    value['hit'].update(source_triangle_index=row_number, depth_m=depth, point_world_m=point)
    value['region_ref'] = _source_ref(None, binding, index, [row_number], source.ordered_sha256)
    return value


def offered_frames(value, png_dimensions, image_root):
    """Produce cards from the producer's full, published primary images."""
    source = value.get('_registered_pick_source')
    if isinstance(source, NativeAppearanceFrame):
        if (len(value['frames']) != 1 or png_dimensions != [source.size]
                or not isinstance(image_root, Path) or not source.png_path.is_relative_to(image_root)
                or value['frames'][0]['image_path'] != str(source.png_path)
                or any(value['frames'][0][key] != item for key, item in source.token.items())):
            raise ValueError('native_appearance_mcp_image_binding_mismatch')
        return [(1, source)]
    if not isinstance(source, FrameSource):
        return ()
    binding = value['binding']
    if value['result_kind'] == 'source_region':
        # Its source digest also covers the ROI, display and camera policy.
        token = capture_key(binding)
        if (token is None or token[:3] != source.generation
                or binding.get('ordered_geometry_sha256') != source.ordered_sha256
                or binding.get('display_identity') != source.display_identity):
            return ()
    elif binding.get('source_binding_sha256') != source.source_sha256:
        return ()
    cards = []
    for index, (frame, dimensions) in enumerate(zip(value['frames'], png_dimensions)):
        pose = frame.get('pose')
        scope = frame.get('image_scope')
        scope_identity = frame.get('image_scope_identity')
        if (frame.get('host_binding_sha256') != binding.get('binding_sha256')
                or not isinstance(pose, dict) or pose.get('size_px') != list(dimensions)
                or len(dimensions) != 2 or not 2 <= dimensions[0] == dimensions[1] <= _MAX_SIZE
                or frame.get('all_object_count') != len(source.mask)
                or frame.get('owner_schema') != OWNER_SCHEMA
                or frame.get('triangle_id_scope') != TRIANGLE_ID_SCOPE
                or frame.get('owner_capabilities', {}).get('triangle_ids') is not True
                or not isinstance(frame.get('owner_mapping_identity'), str)
                or type(frame.get('compressed_array_file_bytes')) is not int
                or not 0 < frame['compressed_array_file_bytes'] <= _MAX_ARRAYS_BYTES):
            continue
        if scope is None:
            if not all(source.mask) or scope_identity is not None:
                continue
        elif (not isinstance(scope, dict) or frame.get('display_identity') != source.display_identity
                or tuple(scope.get('participation_mask', ())) != source.mask
                or not isinstance(scope_identity, str)):
            continue
        arrays_path, png_path = Path(frame['arrays_path']), Path(frame['image_path'])
        if (not isinstance(image_root, Path) or not image_root.is_absolute()
                or not png_path.is_absolute() or not png_path.is_relative_to(image_root)
                or arrays_path != png_path.with_suffix('.npz')):
            continue
        closeup = None
        if value['result_kind'] == 'source_region' and 'evidence_closeup' in value:
            anchor = value['evidence_closeup']['anchor']
            if any(anchor[key] != frame[key] for key in ('image_ref', 'frame_identity', 'view_name')):
                raise ValueError('source_region_closeup_frame_anchor_mismatch')
            closeup = copy.deepcopy((value['region_ref'], anchor))
        card = RegisteredFrame(source, {key: frame[key] for key in _FRAME_KEYS}, dimensions,
            copy.deepcopy(pose), frame['view_name'], png_path, frame['PNG_bytes'], arrays_path,
            frame['compressed_array_file_bytes'], frame['arrays_sha256'],
            frame['owner_mapping_identity'], scope_identity, closeup)
        cards.append((index + 1, card))
    return cards


def png_size(png):
    if len(png) < 24 or png[:8] != b'\x89PNG\r\n\x1a\n' or png[12:16] != b'IHDR':
        return ()
    return struct.unpack('>II', png[16:24])


def _verified_payload(path, size, digest, maximum):
    if not 0 < size <= maximum:
        raise ValueError('registered_frame_pick_artifact_mismatch')
    try:
        if str(path.resolve(strict=True)) != str(path):
            raise ValueError('registered_frame_pick_artifact_mismatch')
        with path.open('rb') as stream:
            data = stream.read(size + 1)
    except OSError as error:
        raise ValueError('registered_frame_pick_artifact_unavailable') from error
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('registered_frame_pick_artifact_mismatch')
    return data


def _read_sample(card, capture, pixel):
    png = _verified_payload(card.png_path, card.png_bytes, card.token['image_sha256'], _MAX_PNG_BYTES)
    if png_size(png) != card.size:
        raise ValueError('registered_frame_pick_frame_size_mismatch')
    payload = _verified_payload(card.arrays_path, card.arrays_bytes, card.arrays_sha256, _MAX_ARRAYS_BYTES)
    with np.load(BytesIO(payload), allow_pickle=False) as arrays:
        owners, triangles, depths = (arrays[key] for key in ('owners', 'triangle_ids', 'depth'))
        expected = card.size[::-1]
        if (owners.shape != expected or owners.dtype != np.int32
                or triangles.shape != expected or triangles.dtype != np.int32
                or depths.shape != expected or depths.dtype != np.float64
                or arrays['owner_schema'].item() != OWNER_SCHEMA
                or arrays['triangle_id_scope'].item() != TRIANGLE_ID_SCOPE
                or arrays['owner_mapping_identity'].item() != card.owner_identity):
            raise ValueError('registered_frame_pick_owner_contract_mismatch')
        if card.image_scope_identity is not None and (
                arrays['display_identity'].item() != card.source.display_identity
                or arrays['image_scope_identity'].item() != card.image_scope_identity
                or tuple(arrays['display_object_mask'].tolist()) != card.source.mask):
            raise ValueError('registered_frame_pick_display_mismatch')
        offsets = np.cumsum([0, *(len(mesh['faces']) for mesh in capture['meshes'])])
        if not np.array_equal(arrays['face_patch_offsets'], offsets):
            raise ValueError('registered_frame_pick_owner_offsets_mismatch')
        index = (pixel['row'], pixel['column'])
        return int(owners[index]), int(triangles[index]), float(depths[index]), offsets


def _world_point(pose, pixel, depth):
    # Exact sample address convention of the retained orthographic raster.
    x = 2 * (pixel['column'] + .5) / (pixel['width'] - 1) - 1
    y = 1 - 2 * (pixel['row'] + .5) / (pixel['height'] - 1)
    view = np.asarray(pose['view_matrix'], dtype=np.float64)
    projection = np.asarray(pose['projection_matrix'], dtype=np.float64)
    camera_z = -depth
    xy = np.linalg.solve(projection[:2, :2],
                         (x, y) - projection[:2, 3] - projection[:2, 2] * camera_z)
    point = np.linalg.solve(view[:3, :3], [*xy, camera_z] - view[:3, 3])
    if not np.isfinite(point).all():
        raise ValueError('registered_frame_pick_point_unavailable')
    return point.tolist()


def sample(card, capture, binding, pixel, check_budget):
    check_budget('before_registered_frame_pick_artifacts')
    started = time.perf_counter_ns()
    index, triangle, depth, offsets = _read_sample(card, capture, pixel)
    elapsed = time.perf_counter_ns() - started
    check_budget('after_registered_frame_pick_artifacts')
    value = {'result_kind': _MODE, 'frame': dict(card.token), 'pixel': dict(pixel),
             'view_name': card.view_name, 'status': 'unknown', 'hit': None, 'region_ref': None,
             'target_behind_first_layer': 'unknown', 'complete_surface_visibility': 'unknown',
             'read_only': True, 'execution_authority': False,
             'binding': {'capture_state': binding['capture_state'],
                         'document_epoch': binding['document_epoch'],
                         'source_binding_sha256': card.source.source_sha256,
                         'ordered_geometry_sha256': card.source.ordered_sha256,
                         'display_identity': card.source.display_identity},
             'camera': {key: card.pose[key] for key in ('view_matrix', 'projection_matrix', 'size_px')},
             'work': {'capture_calls': 1, 'raster_attempts': 0,
                      'PNG_bytes_read': card.png_bytes, 'NPZ_bytes_read': card.arrays_bytes},
             'stages': {'artifact_verification_and_sample_ns': elapsed}}
    if index == -1 and triangle == -1 and np.isposinf(depth):
        value['reason'] = 'background_pixel'
        return value
    if (not 0 <= index < len(card.source.mask) or not card.source.mask[index] or not np.isfinite(depth)
            or not depth > 0 or not offsets[index] <= triangle < offsets[index + 1]):
        raise ValueError('registered_frame_pick_sample_inconsistent')
    source_triangle = int(triangle - offsets[index])
    row = binding['objects'][index]
    value['status'] = 'observed'
    value['hit'] = {key: row[key] for key in ('host_id', 'object_name', 'instance_id')}
    value['hit'].update(source_triangle_index=source_triangle, depth_m=depth,
                        point_world_m=_world_point(card.pose, pixel, depth))
    value['region_ref'] = _source_ref(capture, binding, index, [source_triangle], card.source.ordered_sha256)
    return value
