"""Stock scene-camera appearance, local context, and ray operations inside Blender."""
import base64
from bisect import bisect_right
from contextlib import contextmanager
import hashlib
import json
import math
import os
import struct
import tempfile
import time
import uuid
import zlib


def require(ok, code):
    if not ok:
        raise ValueError(code)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        allow_nan=False, separators=(',', ':')).encode('utf8')).hexdigest()


def checkpoint(deadline):
    require(type(deadline) is int and time.perf_counter_ns() < deadline,
            'native_appearance_deadline')


def _opaque_material(material):
    if material is None:
        return ('default_opaque',)
    require(not material.use_backface_culling,
            'native_appearance_single_sided_material_unsupported')
    require(material.use_nodes and material.node_tree is not None, 'native_appearance_material_unsupported')
    outputs = [node for node in material.node_tree.nodes if node.type == 'OUTPUT_MATERIAL'
               and node.is_active_output]
    require(len(outputs) == 1 and outputs[0].target == 'ALL', 'native_appearance_material_output_unsupported')
    inputs = outputs[0].inputs
    require(not any(inputs[key].is_linked for key in ('Volume', 'Displacement')),
            'native_appearance_volume_or_displacement_unsupported')
    links = inputs['Surface'].links
    require(len(links) == 1 and links[0].is_valid and not links[0].is_muted,
            'native_appearance_material_surface_unsupported')
    shader = links[0].from_node
    require(not shader.mute and shader.type in ('BSDF_PRINCIPLED', 'BSDF_DIFFUSE', 'EMISSION'),
            'native_appearance_opacity_unproved')
    if shader.type == 'BSDF_PRINCIPLED':
        for key, expected in [('Alpha', 1.0), ('Transmission Weight', 0.0)]:
            socket = shader.inputs[key]
            require(not socket.is_linked and socket.default_value == expected,
                    'native_appearance_opacity_unproved')
    return (material.name, shader.type)


def _sequencer_preserves_camera(scene, render):
    try:
        enabled = render.use_sequencer
        if enabled is False:
            return True
        if enabled is not True:
            return False
        editor = scene.sequence_editor
        if editor is None:
            return True

        # Only the recursive RNA collection can establish absence of strips.
        properties = editor.bl_rna.properties
        name = 'strips_all'
        collection = properties.get(name)
        if collection is None:
            name = 'sequences_all'
            collection = properties.get(name)
        if collection is None or collection.type != 'COLLECTION':
            return False
        strips = getattr(editor, name)
        end = object()
        return len(strips) == 0 and next(iter(strips), end) is end
    except Exception:
        # Missing or unreadable RNA cannot establish that rendering is safe.
        return False


def _header(host, capture, deadline):
    if deadline is not None:
        checkpoint(deadline)
    scene, layer = host.scene, host.view_layer
    render = scene.render
    require(render.engine in ('BLENDER_EEVEE', 'CYCLES') and
            not any(getattr(render, key, False) for key in (
                'use_border', 'use_crop_to_border', 'use_multiview', 'use_motion_blur',
                'use_freestyle', 'film_transparent', 'use_stamp')),
            'native_appearance_render_configuration_unsupported')
    layers = [entry for entry in scene.view_layers if entry.use]
    require(layers == [layer] and layer.material_override is None,
            'native_appearance_single_view_layer_required')
    compositor = getattr(scene, 'compositing_node_group', None) or getattr(scene, 'node_tree', None)
    require((not render.use_compositing or compositor is None or not len(compositor.nodes))
            and _sequencer_preserves_camera(scene, render),
            'native_appearance_image_pipeline_unsupported')
    if scene.world and scene.world.use_nodes:
        require(not any(node.inputs['Volume'].is_linked for node in scene.world.node_tree.nodes
                        if node.type == 'OUTPUT_WORLD'), 'native_appearance_world_volume_unsupported')
    camera = scene.camera
    color_mode = render.image_settings.color_mode
    require(camera is not None and camera.data.type == 'ORTHO'
            and not camera.data.dof.use_dof
            and render.image_settings.file_format == 'PNG'
            and render.image_settings.color_depth == '8'
            and color_mode in ('RGB', 'RGBA'),
            'native_appearance_orthographic_rgb_camera_required')
    w = render.resolution_x * render.resolution_percentage // 100
    h = render.resolution_y * render.resolution_percentage // 100
    require(2 <= w <= 2048 and 2 <= h <= 2048 and w * h <= 1_048_576,
            'native_appearance_canvas_budget')
    graph = host._depsgraph()
    pose = _camera_pose(host, graph, camera, w, h)
    display = capture['display_snapshot']
    require(display['status'] == 'captured' and display['view_layer']['name'] == layer.name,
            'native_appearance_display_unproved')
    rows = {row['host_id']: row for row in display['objects']}
    by_id = {host.object_id(obj): obj for obj in host._objects(graph)}
    require(set(rows) == set(by_id), 'native_appearance_source_domain_mismatch')
    active, held = set(), set()

    def visit(collection, excluded=False, altered=False):
        excluded = excluded or collection.exclude or collection.collection.hide_render
        altered = altered or collection.holdout or collection.indirect_only
        if not excluded:
            for obj in collection.collection.objects:
                (held if altered else active).add(obj.name)
            for child in collection.children:
                visit(child, excluded, altered)

    visit(layer.layer_collection)
    for obj in scene.objects:
        if obj.name not in active or obj.hide_render:
            continue
        require(obj.type in ('MESH', 'LIGHT', 'CAMERA', 'EMPTY')
                and not getattr(obj, 'is_instancer', False),
                'native_appearance_non_mesh_render_source_unsupported')
    require(len(by_id) <= 32 and
            sum(len(mesh['faces']) for mesh in capture['meshes']) <= 131072 and
            sum(len(mesh['vertices']) for mesh in capture['meshes']) <= 65536,
            'native_appearance_geometry_budget')
    materials, visible = {}, []
    for mesh in capture['meshes']:
        oid = mesh['object_id']
        obj = by_id[oid]
        participates = obj.name in active and not obj.hide_render
        require(obj.name not in held and participates == rows[oid]['visible_get'],
                'native_appearance_render_display_disagrees')
        if not participates:
            continue
        require(obj.visible_camera and not obj.is_holdout and not obj.is_shadow_catcher
                and not getattr(obj, 'is_instancer', False)
                and not obj.modifiers and not obj.particle_systems,
                'native_appearance_evaluated_visibility_unsupported')
        visible.append(oid)
        materials[oid] = [_opaque_material(slot.material) for slot in obj.material_slots]
    if deadline is not None:
        checkpoint(deadline)
    return dict(capture_state=capture['capture_state'], source_revision=capture['revision'],
        host_identity=capture['host_identity'], display_sha256=display['sha256'],
        camera=pose, visible_host_ids=visible, engine=render.engine,
        appearance_domain_sha256=digest(materials), frame_number=scene.frame_current,
        opacity='opaque_only',
        # Older RGB bindings have no channel field. Preserve that exact domain;
        # RGBA must carry its own current output setting in the frame identity.
        **({'color_mode': color_mode} if color_mode == 'RGBA' else {}))


def _camera_pose(host, graph, camera, w, h):
    render = host.scene.render
    evaluated = camera.evaluated_get(graph)
    scale = host._scale()
    view = [list(row) for row in evaluated.matrix_world.normalized().inverted()]
    projection = [list(row) for row in evaluated.calc_matrix_camera(
        graph, x=w, y=h, scale_x=render.pixel_aspect_x, scale_y=render.pixel_aspect_y)]
    # Work in the same metres as the evaluated source.
    for index in range(3):
        view[index][3] *= scale
        projection[index][:3] = [n / scale for n in projection[index][:3]]
    pose = dict(projection='orthographic', size_px=[w,h], view_matrix=view,
        projection_matrix=projection, clip_start_m=evaluated.data.clip_start * scale,
        clip_end_m=evaluated.data.clip_end * scale, camera_name=camera.name,
        pixel_center='zero_based_top_left_row_column_pixel_center')
    require(all(math.isfinite(n) for matrix in (view, projection) for row in matrix for n in row)
            and 0 < pose['clip_start_m'] < pose['clip_end_m'], 'native_appearance_camera_invalid')
    return pose


def _capture(host):
    # Use the same locked producer as capture_scene; keep the resident mesh
    # references local and avoid a second complete scene packet per pixel.
    value = host._capture(_resident=True)
    residency = host._residency
    require(residency is not None and residency.enabled, 'native_appearance_versioned_source_required')
    canonical = json.dumps(['scene'], ensure_ascii=False, separators=(',', ':')).encode('utf8')
    return dict(value, capture_state=residency.token(hashlib.sha256(canonical).hexdigest()))


def _stable_after_render(before, after):
    old, current = before['capture_state'], after['capture_state']
    return ({k:v for k,v in before.items() if k != 'capture_state'} ==
            {k:v for k,v in after.items() if k != 'capture_state'} and
            {k:v for k,v in old.items() if k != 'revision'} ==
            {k:v for k,v in current.items() if k != 'revision'} and
            current['revision'] >= old['revision'])


def _store(host):
    return host.bpy.app.driver_namespace.setdefault('_human_eye_native_appearance_v1', {})


@contextmanager
def _render_file(host, deadline_ns):
    scene = host.scene
    settings = scene.render
    filepath = settings.filepath
    fd, temporary = tempfile.mkstemp(prefix='human-eye-appearance-', suffix='.png')
    os.close(fd)
    try:
        try:
            settings.filepath = temporary
            checkpoint(deadline_ns)
            started = time.perf_counter_ns()
            result = host.bpy.ops.render.render(write_still=True, scene=scene.name)
            elapsed = time.perf_counter_ns() - started
        finally:
            settings.filepath = filepath
        yield temporary, result, elapsed
    finally:
        os.unlink(temporary)


def _verify_opaque_rgba(png, size):
    reason = 'native_appearance_rgba_opaque_png_required'
    width, height = size
    require(2 <= width <= 2048 and 2 <= height <= 2048 and width * height <= 1_048_576,
            reason)
    require(png[8:16] == b'\x00\x00\x00\x0dIHDR' and png[26:29] == b'\x00\x00\x00', reason)
    source = memoryview(png)
    cursor = 8
    compressed = bytearray()
    saw_data = False
    data_closed = False
    saw_palette = False
    saw_end = False
    while cursor + 12 <= len(png):
        length, kind = struct.unpack_from('>I4s', source, cursor)
        end = cursor + 8 + length
        require(end + 4 <= len(png) and kind.isalpha() and kind[2:3].isupper(), reason)
        require(zlib.crc32(source[cursor + 4:end]) == struct.unpack_from('>I', source, end)[0], reason)
        if kind == b'IEND':
            require(length == 0 and end + 4 == len(png) and compressed, reason)
            saw_end = True
            break
        if kind == b'IDAT':
            require(not data_closed, reason)
            saw_data = True
            compressed.extend(source[cursor + 8:end])
        else:
            if kind == b'IHDR':
                require(cursor == 8, reason)
            elif kind == b'PLTE':
                require(not saw_palette and not saw_data and 0 < length <= 768 and length % 3 == 0,
                        reason)
                saw_palette = True
            else:
                require(kind[:1].islower() and kind not in (b'tRNS', b'acTL', b'fcTL', b'fdAT'), reason)
            data_closed = saw_data
        cursor = end + 4
    require(saw_end, reason)
    stride = 1 + 4 * width
    decoded_size = stride * height
    inflater = zlib.decompressobj()
    try:
        scanlines = inflater.decompress(compressed, decoded_size + 1)
    except zlib.error as error:
        raise ValueError(reason) from error
    require(len(scanlines) == decoded_size and inflater.eof
            and not inflater.unused_data and not inflater.unconsumed_tail, reason)

    # The PNG predictor for alpha depends only on other alpha samples. Given
    # the preceding samples all proved 255, each filter has exactly one
    # possible encoded alpha pattern. RGB samples are never transformed.
    first_row = ((255, 255), (255, 0), (255, 255), (255, 128), (255, 0))
    other_rows = ((255, 255), (255, 0), (0, 0), (128, 0), (0, 0))
    patterns = {value: bytes([value]) * (width - 1) for value in (0, 128, 255)}
    for offset in range(0, decoded_size, stride):
        filter_type = scanlines[offset]
        require(filter_type < len(first_row), reason)
        first_alpha, rest_alpha = (other_rows if offset else first_row)[filter_type]
        alphas = scanlines[offset + 4:offset + stride:4]
        require(alphas[0] == first_alpha and alphas[1:] == patterns[rest_alpha], reason)


def verify_native_png(png, size, color_mode='RGB'):
    reason = ('native_appearance_rgba_opaque_png_required' if color_mode == 'RGBA'
              else 'native_appearance_original_png_unavailable')
    require(color_mode in ('RGB', 'RGBA') and len(png) >= 29 and
            png[:8] == b'\x89PNG\r\n\x1a\n' and png[12:16] == b'IHDR'
            and struct.unpack_from('>II', png, 16) == tuple(size)
            and png[24:26] == (b'\x08\x06' if color_mode == 'RGBA' else b'\x08\x02'), reason)
    if color_mode == 'RGBA':
        _verify_opaque_rgba(png, size)


def _read_png(path, size, color_mode):
    with open(path, 'rb') as stream:
        png = stream.read(8 * 1024 * 1024 + 1)
    require(len(png) <= 8 * 1024 * 1024, 'native_appearance_original_png_unavailable')
    verify_native_png(png, size, color_mode)
    return png


def _issue(host, binding, before, png, elapsed, *, parent_id=None, parent_binding=None):
    identity = uuid.uuid4().hex
    store = _store(host)
    card = {'binding':binding, 'tree':None, 'offsets':None}
    if parent_id is not None:
        # Keep the proven parent alongside its latest child in the existing
        # two-frame store, with each frame retaining its own optics.
        store[parent_id] = store.pop(parent_id)
        card['parent_binding'] = parent_binding
    store[identity] = card
    if len(store) > 2:
        del store[next(iter(store))]
    return dict(native_frame_id=identity, binding=binding, capture_state_before=before['capture_state'],
        image_base64=base64.b64encode(png).decode('ascii'),
        image_sha256=hashlib.sha256(png).hexdigest(), render_elapsed_ns=elapsed, render_restored=True)


def render(host, deadline_ns):
    host._main_thread()
    with host._lock:
        before = _header(host, _capture(host), deadline_ns)
        settings = host.scene.render
        filepath = settings.filepath
        with _render_file(host, deadline_ns) as (temporary, result, elapsed):
            require('FINISHED' in result, 'native_appearance_render_failed')
            checkpoint(deadline_ns)
            after = _header(host, _capture(host), deadline_ns)
            require(_stable_after_render(before, after) and settings.filepath == filepath,
                    'native_appearance_scene_changed_during_render')
            png = _read_png(temporary, after['camera']['size_px'], after.get('color_mode', 'RGB'))
            checkpoint(deadline_ns)
        return _issue(host, after, before, png, elapsed)


def _checked_pixel(pose, pixel):
    w, h = pose['size_px']
    require(type(pixel) is dict and set(pixel) == {'row','column','width','height'}
            and all(type(n) is int for n in pixel.values())
            and (pixel['width'], pixel['height']) == (w,h)
            and 0 <= pixel['row'] < h and 0 <= pixel['column'] < w,
            'native_appearance_pixel_invalid')
    return w, h


def native_context_window(pixel):
    """Choose an integer, aspect-preserving crop around a checked pixel."""
    w, h = pixel['width'], pixel['height']
    divisor = math.gcd(w, h)
    numerator = divisor // 3
    require(numerator > 0, 'native_appearance_context_canvas_unsupported')
    width, height = (w // divisor) * numerator, (h // divisor) * numerator
    require(min(width, height) >= 2, 'native_appearance_context_canvas_unsupported')
    left = min(max(pixel['column'] - width // 2, 0), w - width)
    top = min(max(pixel['row'] - height // 2, 0), h - height)
    return dict(top=top, left=left, width=width, height=height)


def _context_projection(pose, pixel, window):
    w, h = pixel['width'], pixel['height']
    left, top, width, height = (window[key] for key in ('left', 'top', 'width', 'height'))
    projection = [list(row) for row in pose['projection_matrix']]
    center_x = (2 * left + width) / w - 1
    center_y = 1 - (2 * top + height) / h
    ratio = width / w
    for index, center in enumerate((center_x, center_y)):
        projection[index][3] -= center
        projection[index] = [value / ratio for value in projection[index]]
    return ratio, projection


def _matches_context_pose(parent, actual, projection):
    return ({k:v for k,v in parent.items() if k != 'projection_matrix'} ==
            {k:v for k,v in actual.items() if k != 'projection_matrix'} and
            all(math.isclose(actual_value, expected_value, rel_tol=2e-6, abs_tol=2e-6)
                for actual_row, expected_row in zip(actual['projection_matrix'], projection)
                for actual_value, expected_value in zip(actual_row, expected_row)))


def _frame_card(host, native_frame_id):
    require(type(native_frame_id) is str and len(native_frame_id) == 32, 'native_appearance_frame_invalid')
    card = _store(host).get(native_frame_id)
    require(card is not None, 'native_appearance_frame_expired')
    return card


def render_context(host, native_frame_id, pixel, deadline_ns):
    host._main_thread()
    with host._lock:
        checkpoint(deadline_ns)
        card = _frame_card(host, native_frame_id)
        require('parent_binding' not in card, 'native_appearance_context_requires_parent_frame')
        before = _header(host, _capture(host), deadline_ns)
        require(before == card['binding'], 'native_appearance_current_source_mismatch')
        parent_pose = before['camera']
        _checked_pixel(parent_pose, pixel)
        window = native_context_window(pixel)
        ratio, projection = _context_projection(parent_pose, pixel, window)
        scene = host.scene
        camera = scene.camera
        data = camera.data
        original = data.ortho_scale, data.shift_x, data.shift_y
        ortho_scale = original[0] * ratio
        # Blender's orthographic view plane moves by shift * ortho_scale in
        # Blender units on each axis. Camera pose and near/far remain fixed.
        scale = host._scale()
        denom_x = projection[0][0] * scale * ortho_scale
        denom_y = projection[1][1] * scale * ortho_scale
        require(denom_x > 0 and denom_y > 0, 'native_appearance_context_camera_unsupported')
        shift = -projection[0][3] / denom_x, -projection[1][3] / denom_y
        require(all(math.isfinite(value) for value in (ortho_scale, *shift))
                and data.animation_data is None, 'native_appearance_context_camera_unsupported')
        filepath = scene.render.filepath
        elapsed, failure = 0, None
        try:
            try:
                checkpoint(deadline_ns)
                data.ortho_scale, data.shift_x, data.shift_y = ortho_scale, *shift
                active = _header(host, _capture(host), deadline_ns)
                child_pose = active['camera']
                require(scene.camera == camera and camera.data == data and
                        _matches_context_pose(parent_pose, child_pose, projection),
                        'native_appearance_context_projection_mismatch')
                require(_stable_after_render(before, {**active, 'camera':parent_pose}),
                        'native_appearance_context_source_changed')
                with _render_file(host, deadline_ns) as (temporary, result, elapsed):
                    require('FINISHED' in result, 'native_appearance_render_failed')
                    rendered = _header(host, _capture(host), deadline_ns)
                    require(_stable_after_render(active, rendered),
                            'native_appearance_context_source_changed')
                    png = _read_png(temporary, child_pose['size_px'], active.get('color_mode', 'RGB'))
                checkpoint(deadline_ns)
            finally:
                data.ortho_scale, data.shift_x, data.shift_y = original
        except Exception as exc:
            known = ('native_appearance_deadline', 'native_appearance_context_projection_mismatch',
                     'native_appearance_context_source_changed', 'native_appearance_render_failed',
                     'native_appearance_original_png_unavailable', 'native_appearance_rgba_opaque_png_required')
            failure = str(exc) if type(exc) is ValueError and str(exc) in known else 'native_appearance_context_failed'
        # Cleanup and the restoration proof run under the lock even when the
        # requested render has been cancelled or has exceeded its deadline.
        after = _header(host, _capture(host), None)
        require(scene.camera == camera and camera.data == data and
                (data.ortho_scale, data.shift_x, data.shift_y) == original and
                scene.render.filepath == filepath and _stable_after_render(before, after),
                'native_appearance_context_restore_mismatch')
        if time.perf_counter_ns() >= deadline_ns:
            failure = failure or 'native_appearance_deadline'
        card['binding'] = after
        receipt = dict(parent_native_frame_id=native_frame_id, parent_binding=after)
        if failure is not None:
            return dict(receipt, context_error=failure, capture_state_before=before['capture_state'],
                        render_elapsed_ns=elapsed, render_restored=True)
        return dict(_issue(host, {**after, 'camera':child_pose}, before, png, elapsed,
                           parent_id=native_frame_id, parent_binding=after),
                    **receipt, parent_window=window)


def _tree(capture, visible):
    from mathutils.bvhtree import BVHTree
    vertices, faces, offsets, owners = [], [], [0], []
    for index, mesh in enumerate(capture['meshes']):
        if mesh['object_id'] not in visible or not mesh['faces']:
            continue
        base = len(vertices)
        vertices.extend(mesh['vertices'])
        faces.extend([base + i for i in row] for row in mesh['faces'])
        offsets.append(len(faces))
        owners.append(index)
    return BVHTree.FromPolygons(vertices, faces, all_triangles=True), (offsets, owners)


def pick(host, native_frame_id, pixel, deadline_ns):
    host._main_thread()
    with host._lock:
        checkpoint(deadline_ns)
        card = _frame_card(host, native_frame_id)
        capture = _capture(host)
        header = _header(host, capture, deadline_ns)
        binding = card['binding']
        require(header == card.get('parent_binding', binding), 'native_appearance_current_source_mismatch')
        pose = binding['camera']
        w, h = _checked_pixel(pose, pixel)
        from mathutils import Matrix, Vector
        before = time.perf_counter_ns()
        built = card['tree'] is None
        if built:
            card['tree'], card['offsets'] = _tree(capture, set(header['visible_host_ids']))
        checkpoint(deadline_ns)
        view = Matrix(pose['view_matrix'])
        inverse = (Matrix(pose['projection_matrix']) @ view).inverted()
        x,y = 2 * (pixel['column'] + .5)/w - 1, 1 - 2 * (pixel['row'] + .5)/h
        start = (inverse @ Vector((x,y,-1,1))).to_3d()
        end = (inverse @ Vector((x,y,1,1))).to_3d()
        direction = end - start
        point, _, idx, _ = card['tree'].ray_cast(start, direction.normalized(), direction.length)
        hit = None
        reason = 'background_pixel'
        if point is not None:
            offsets, owners = card['offsets']
            segment = bisect_right(offsets, idx) - 1
            depth = -(view @ Vector((*point, 1.0))).z
            require(0 < depth and pose['clip_start_m'] - 1e-6 <= depth <= pose['clip_end_m'] + 1e-6,
                    'native_appearance_invalid_ray_depth')
            # The BVH chooses one row at coincident depths. Refuse to
            # attribute a unique source when another triangle meets the same
            # point within the single-precision ray's spatial resolution.
            tolerance = max(1e-7, max(abs(v) for v in point) * 2**-22)
            sources = card['tree'].find_nearest_range(point, tolerance)
            if any(other[2] != idx for other in sources):
                reason = 'ambiguous_opaque_surface'
            else:
                hit = dict(object_index=owners[segment], source_triangle_index=idx-offsets[segment],
                           depth_m=depth, point_world_m=list(point))
        checkpoint(deadline_ns)
        return dict(native_frame_id=native_frame_id, binding=binding, hit=hit,
            reason=reason if hit is None else None, bvh_builds=int(built),
            ray_elapsed_ns=time.perf_counter_ns()-before)
