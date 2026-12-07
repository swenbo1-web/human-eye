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

# Bound the full native source before issuing a frame or building its pick BVH.
_MAX_NATIVE_VERTICES = 196_608
_MAX_NATIVE_TRIANGLES = 393_216


def require(ok, code):
    if not ok:
        raise ValueError(code)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        allow_nan=False, separators=(',', ':')).encode('utf8')).hexdigest()


def checkpoint(deadline):
    require(type(deadline) is int and time.perf_counter_ns() < deadline,
            'native_appearance_deadline')


def _opaque_material(material, *, allow_sided=False):
    if material is None:
        return ('default_opaque',)
    require(allow_sided or not material.use_backface_culling,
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
    return ((material.name, shader.type, "front_only") if material.use_backface_culling
            else (material.name, shader.type))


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


def _deform_rig(obj):
    """Admit a single visible Armature deform with identical viewport/render switches."""
    mods = list(obj.modifiers)
    if not mods:
        return None
    require(len(mods) == 1 and mods[0].type == 'ARMATURE',
            'native_appearance_evaluated_visibility_unsupported')
    mod = mods[0]
    rig = mod.object
    require(mod.show_render and mod.show_viewport and rig is not None
            and rig.type == 'ARMATURE' and not rig.is_instancer
            and not obj.data.shape_keys and not len(rig.modifiers)
            and 0 < len(rig.pose.bones) <= 512, 'native_appearance_armature_state_unproved')
    return rig


def _surface_signature(host, graph, obj, *, expected=None, deadline=None):
    """Bind this graph's ordered vertices, original face addresses, opacity and pose."""
    import numpy as np
    if deadline is not None:
        checkpoint(deadline)
    evaluated = obj.evaluated_get(graph)
    rig = _deform_rig(obj)
    scale = host._scale()
    # The existing scene limit is also checked before a full viewport capture is admitted.
    require(len(evaluated.data.vertices) <= _MAX_NATIVE_VERTICES
            and len(evaluated.data.loops) <= 3 * _MAX_NATIVE_TRIANGLES,
            'native_appearance_geometry_budget')
    mesh = evaluated.to_mesh()
    require(mesh is not None, 'native_appearance_surface_binding_unproved')
    try:
        def column(rows, name, width, dtype):
            array = np.empty(len(rows) * width, dtype=dtype)
            rows.foreach_get(name, array)
            return array.reshape(len(rows), width)
        mesh.calc_loop_triangles()
        require(len(mesh.loop_triangles) <= _MAX_NATIVE_TRIANGLES, 'native_appearance_geometry_budget')
        co = column(mesh.vertices, 'co', 3, np.float32)
        matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
        faces = column(mesh.loop_triangles, 'vertices', 3, np.int32)
        polygons = column(mesh.loop_triangles, 'polygon_index', 1, np.int32)
        corners = column(mesh.loop_triangles, 'loops', 3, np.int32)
        slots = column(mesh.loop_triangles, 'material_index', 1, np.int32)
        if rig is not None:
            base = obj.data
            # For triangular source polygons the original source-face and corner addresses
            # can be checked directly without retessellating the user's source data.
            require(len(base.vertices) == len(co) and len(base.polygons) == len(faces)
                    and len(base.loops) == 3 * len(faces)
                    and (column(base.polygons, 'loop_total', 1, np.int32) == 3).all(), 'native_appearance_armature_source_rows_unproved')
            starts = column(base.polygons, 'loop_start', 1, np.int32)
            refs = column(base.loops, 'vertex_index', 1, np.int32).ravel()
            require(np.array_equal(polygons[:, 0], np.arange(len(faces)))
                    and np.array_equal(corners, starts + np.arange(3))
                    and np.array_equal(faces, refs[corners])
                    and np.array_equal(slots, column(base.polygons, 'material_index', 1, np.int32)),
                    'native_appearance_armature_source_rows_unproved')
        if expected is not None:
            require(np.array_equal(faces, expected['faces']) and len(co) == len(expected['vertices']),
                    'native_appearance_evaluated_capture_mismatch')
            # Match the resident producer's Python float sum, including its compensated
            # rounding on newer Python. Never enlarge an equality tolerance for stale data.
            rows = matrix.tolist()
            for start in range(0, len(co), 1024):
                if deadline is not None:
                    checkpoint(deadline)
                local = co[start:start+1024].tolist()
                world = [[(sum((row[0]*x, row[1]*y, row[2]*z))+row[3])*scale
                          for row in rows[:3]] for x, y, z in local]
                require(np.array_equal(world, expected['vertices'][start:start+1024]),
                        'native_appearance_evaluated_capture_mismatch')
        descriptor = [_opaque_material(s.material, allow_sided=True) for s in evaluated.material_slots]
        h = hashlib.sha256()
        for arr in (co, matrix, faces, polygons, corners, slots):
            h.update(struct.pack('!I', arr.size))
            h.update(arr.tobytes(order='C'))
        signature = [h.hexdigest(), scale, descriptor, obj.name_full]
        if rig is not None:
            e = rig.evaluated_get(graph)
            signature.extend([rig.name_full, e.data.pose_position,
                              [[b.name, [list(v) for v in b.matrix]] for b in e.pose.bones]])
        if deadline is not None:
            checkpoint(deadline)
        return digest(signature)
    finally:
        evaluated.to_mesh_clear()


@contextmanager
def _checked_render(host, deadline, header, before_render=None):
    """For admitted skinned or single-sided meshes require the actual render graph before publishing."""
    expected = header.get('evaluated_surfaces')
    proof = None
    if not expected:
        with _render_file(host, deadline, before_render) as item:
            yield (*item, proof)
        return

    scene = host.scene
    view_layer = host.view_layer.name
    frame = (int(scene.frame_current), float(scene.frame_subframe))
    objects = {host.object_id(o): o for o in scene.objects if o.type == 'MESH'}
    seen = []
    def check_render(actual_scene, graph=None):
        if graph is None or graph.mode != 'RENDER':
            return
        try:
            same_scene = getattr(actual_scene, 'original', actual_scene) == scene
            require(same_scene and graph.view_layer.name == view_layer
                    and (int(actual_scene.frame_current), float(actual_scene.frame_subframe)) == frame
                    and len(seen) < 4, 'native_appearance_render_surface_unproved')
            drawn = set()
            for instance in graph.object_instances:
                ob = instance.object
                if not instance.show_self or ob.hide_render:
                    continue
                require(not instance.is_instance and ob.type in ('ARMATURE', 'MESH', 'LIGHT', 'CAMERA', 'EMPTY'),
                        'native_appearance_render_surface_unproved')
                if ob.type == 'MESH':
                    require(ob.visible_camera and not ob.is_holdout and not ob.is_shadow_catcher,
                            'native_appearance_render_surface_unproved')
                    drawn.add(host.object_id(ob.original))
            width, height = header['camera']['size_px']
            require(drawn == set(expected) and _camera_pose(host, graph, actual_scene.camera, width, height)
                    == header['camera'], 'native_appearance_render_surface_unproved')
            receipt = {key: _surface_signature(host, graph, objects[key], deadline=deadline)
                       for key in expected}
            seen.append(receipt == expected)
        except Exception:
            # A handler exception alone does not cancel a Blender render. Carry it to the issuer.
            seen.append(False)
    handlers = host.bpy.app.handlers.frame_change_post
    handlers.append(check_render)
    try:
        with _render_file(host, deadline, before_render) as item:
            checkpoint(deadline)
            require(seen and all(seen), 'native_appearance_render_surface_unproved')
            proof = dict(mode='RENDER', callback_count=len(seen), object_count=len(expected),
                         ordered_surface_sha256=digest(expected))
            yield (*item, proof)
    finally:
        handlers.remove(check_render)


def _front_normal(vertices, face, direction):
    a, b, c = (vertices[i] for i in face)
    normal = _v_cross([b[i]-a[i] for i in range(3)], [c[i]-a[i] for i in range(3)])
    length = math.sqrt(_v_dot(normal, normal))
    return length > 0 and _v_dot(normal, direction) < -1e-7 * length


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
    in_view = [o for o in by_id.values() if o.name in active and not o.hide_render]
    deformers = {mod.object.name for obj in in_view for mod in obj.modifiers
                 if getattr(mod, 'type', None) == 'ARMATURE' and getattr(mod, 'object', None) is not None}
    for obj in scene.objects:
        if obj.name not in active or obj.hide_render:
            continue
        require((obj.type in ('MESH', 'LIGHT', 'CAMERA', 'EMPTY')
                 or (obj.type == 'ARMATURE' and obj.name in deformers))
                and not getattr(obj, 'is_instancer', False),
                'native_appearance_non_mesh_render_source_unsupported')
    require(len(by_id) <= 32 and
            sum(len(mesh['faces']) for mesh in capture['meshes']) <= _MAX_NATIVE_TRIANGLES and
            sum(len(mesh['vertices']) for mesh in capture['meshes']) <= _MAX_NATIVE_VERTICES,
            'native_appearance_geometry_budget')
    materials, visible, front_only, has_deformer = {}, [], [], False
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
                and not obj.particle_systems,
                'native_appearance_evaluated_visibility_unsupported')
        visible.append(oid)
        rig = _deform_rig(obj)
        has_deformer = has_deformer or rig is not None
        allow_sided = render.engine == 'BLENDER_EEVEE'
        if rig is not None:
            require(allow_sided, 'native_appearance_armature_state_unproved')
        materials[oid] = [_opaque_material(slot.material, allow_sided=allow_sided) for slot in obj.material_slots]
        if rig is not None or any(len(desc) == 3 for desc in materials[oid]):
            eval_slots = [_opaque_material(slot.material, allow_sided=allow_sided)
                          for slot in obj.evaluated_get(graph).material_slots]
            require(eval_slots == materials[oid], 'native_appearance_evaluated_material_unproved')
        if any(len(desc) == 3 and desc[-1] == 'front_only' for desc in materials[oid]):
            require(obj.evaluated_get(graph).matrix_world.to_3x3().determinant() > 0,
                    'native_appearance_sided_transform_unproved')
            front_only.append(oid)
    extra = {}
    if has_deformer or front_only:
        source = {m['object_id']: m for m in capture['meshes']}
        extra = dict(evaluated_surfaces={key: _surface_signature(host, graph, by_id[key],
                         expected=source[key], deadline=deadline) for key in visible},
                     potential_backface_culling=front_only, frame_subframe=float(scene.frame_subframe))
    if deadline is not None:
        checkpoint(deadline)
    return dict(capture_state=capture['capture_state'], source_revision=capture['revision'],
        host_identity=capture['host_identity'], display_sha256=display['sha256'],
        camera=pose, visible_host_ids=visible, engine=render.engine,
        appearance_domain_sha256=digest(materials), frame_number=scene.frame_current,
        opacity='opaque_only', **extra,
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
def _render_file(host, deadline_ns, before_render=None):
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
            if before_render is not None:
                before_render()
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


def _issue(host, binding, before, png, elapsed, *, parent_id=None, parent_binding=None, render_proof=None):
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
        image_sha256=hashlib.sha256(png).hexdigest(), render_elapsed_ns=elapsed, render_restored=True,
        **({'evaluated_render_proof': render_proof} if render_proof is not None else {}))


def render(host, deadline_ns):
    host._main_thread()
    with host._lock:
        before = _header(host, _capture(host), deadline_ns)
        settings = host.scene.render
        filepath = settings.filepath
        with _checked_render(host, deadline_ns, before) as (temporary, result, elapsed, proof):
            require('FINISHED' in result, 'native_appearance_render_failed')
            checkpoint(deadline_ns)
            after = _header(host, _capture(host), deadline_ns)
            require(_stable_after_render(before, after) and settings.filepath == filepath,
                    'native_appearance_scene_changed_during_render')
            png = _read_png(temporary, after['camera']['size_px'], after.get('color_mode', 'RGB'))
            checkpoint(deadline_ns)
        return _issue(host, after, before, png, elapsed, render_proof=proof)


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
                with _checked_render(host, deadline_ns, active) as (temporary, result, elapsed, proof):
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
                           parent_id=native_frame_id, parent_binding=after, render_proof=proof),
                    **receipt, parent_window=window)


def _tree(capture, visible, front_only=()):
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
    mapping = (offsets, owners)
    if front_only:
        # Multiple slots can mix culling. Conservatively apply the front proof to the whole object.
        guarded = {i: (m['vertices'], m['faces']) for i, m in enumerate(capture['meshes'])
                   if m['object_id'] in front_only}
        mapping = (*mapping, guarded)
    return BVHTree.FromPolygons(vertices, faces, all_triangles=True), mapping



def _v_dot(left, right):
    return math.fsum(a * b for a, b in zip(left, right))


def _v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _valid_three(row):
    return (type(row) is list and len(row) == 3
            and all(type(value) in (int, float) and math.isfinite(value) for value in row))


def _axes_angle(camera_axes, prior_axis):
    require(type(camera_axes) is list and len(camera_axes) == 3 and
            all(_valid_three(row) for row in camera_axes), 'native_oblique_invalid_camera_axes')
    for i, row in enumerate(camera_axes):
        for j, other in enumerate(camera_axes):
            require(abs(_v_dot(row, other) - float(i == j)) <= 2e-6, 'native_oblique_invalid_camera_axes')
    require(_v_dot(_v_cross(*camera_axes[:2]), camera_axes[2]) > 1 - 2e-6,
            'native_oblique_invalid_camera_axes')
    cosine = _v_dot(camera_axes[2], prior_axis) / math.sqrt(
        _v_dot(camera_axes[2], camera_axes[2]) * _v_dot(prior_axis, prior_axis))
    angle = math.degrees(math.acos(min(1., max(-1., cosine))))
    require(25 <= angle <= 75, 'native_oblique_angle_out_of_scope')
    return angle


def _ray_at(tree, mapping, pose, rc):
    # Real native images use pixel edges [0, width] x [0, height].
    # Orthographic rays can also be cast at a continuous projected address.
    from mathutils import Matrix, Vector
    w, h = pose['size_px']
    view = Matrix(pose['view_matrix'])
    inverse = (Matrix(pose['projection_matrix']) @ view).inverted()
    x, y = 2 * (rc[1] + .5) / w - 1, 1 - 2 * (rc[0] + .5) / h
    start = (inverse @ Vector((x, y, -1., 1.))).to_3d()
    end = (inverse @ Vector((x, y, 1., 1.))).to_3d()
    direction = end - start
    point, _, idx, _ = tree.ray_cast(start, direction.normalized(), direction.length)
    if point is None:
        return None, 'background_pixel'
    offsets, owners = mapping[:2]
    segment = bisect_right(offsets, idx) - 1
    if len(mapping) == 3 and owners[segment] in mapping[2]:
        verts, faces = mapping[2][owners[segment]]
        if not _front_normal(verts, faces[idx-offsets[segment]], direction.normalized()):
            return None, 'single_sided_first_surface_unproved'
    depth = -(view @ Vector((*point, 1.))).z
    require(0 < depth and pose['clip_start_m'] - 1e-6 <= depth <= pose['clip_end_m'] + 1e-6,
            'native_appearance_invalid_ray_depth')
    tolerance = max(1e-7, max(abs(v) for v in point) * 2**-22)
    if any(other[2] != idx for other in tree.find_nearest_range(point, tolerance)):
        return None, 'ambiguous_opaque_surface'
    return dict(object_index=owners[segment], source_triangle_index=idx-offsets[segment],
                depth_m=depth, point_world_m=list(point)), None


def _same_camera_point(hit, target, ownership):
    if hit is None or (hit['object_index'], hit['source_triangle_index']) != ownership:
        return False
    tolerance = max(1., hit['depth_m'], *(abs(v) for v in target)) * 2**-20
    return math.dist(hit['point_world_m'], target) <= tolerance


def _project_native(pose, point):
    view, projection = pose['view_matrix'], pose['projection_matrix']
    camera = [_v_dot(row, [*point, 1.]) for row in view[:3]]
    x, y = [_v_dot(row, [*camera, 1.]) for row in projection[:2]]
    w, h = pose['size_px']
    return [(1 - y) * h / 2 - .5, (1 + x) * w / 2 - .5], -camera[2]


def _visible_vertices(capture, visible_host_ids):
    visible = set(visible_host_ids)
    return [point for mesh in capture['meshes'] if mesh['object_id'] in visible for point in mesh['vertices']]


def _camera_depth_parameters(points, point, axis, clip_start, scale, ortho_scale):
    # Aim along the proved direction and fit depth to the entire displayed
    # geometry, including any foreground outside the local photo window.
    target_offset = _v_dot(axis, point)
    offsets = [_v_dot(axis, value) - target_offset for value in points]
    require(offsets and all(math.isfinite(value) for value in offsets),
            'native_oblique_complete_depth_unproved')
    margin = max(.02, clip_start, ortho_scale * scale, max(abs(value) for value in offsets) * 2**-17)
    distance = max(2 * margin, max(offsets) + clip_start + margin)
    far = distance - min(offsets) + margin
    require(0 < clip_start < far and math.isfinite(far), 'native_oblique_complete_depth_unproved')
    eye = [(value + axis[k] * distance) / scale for k, value in enumerate(point)]
    return eye, far / scale


def _complete_depth(pose, points):
    axis = pose['view_matrix'][2][:3]
    translation = pose['view_matrix'][2][3]
    depths = [-(_v_dot(axis, point) + translation) for point in points]
    near, far = pose['clip_start_m'], pose['clip_end_m']
    require(depths and all(math.isfinite(value) for value in depths)
            and min(depths) > near + max(1e-7, abs(near)*2**-20)
            and max(depths) < far - max(1e-7, abs(far)*2**-20),
            'native_oblique_complete_depth_unproved')
    return dict(nearest_world_depth_m=min(depths), farthest_world_depth_m=max(depths),
                visible_vertices_checked=len(depths))


@contextmanager
def _temporary_camera(host, original):
    # Operate on a private copy of camera data, and leave both original RNA
    # and any camera parent, driver or shared datablock untouched.
    cameras, objects = host.bpy.data.cameras, host.bpy.data.objects
    camera_data = original.data.copy()
    camera = None
    try:
        require(camera_data.animation_data is None, 'native_oblique_camera_unsupported')
        camera = objects.new('Human Eye native oblique', camera_data)
        host.scene.collection.objects.link(camera)
        host.scene.camera = camera
        yield camera
    finally:
        host.scene.camera = original
        try:
            if camera is not None:
                objects.remove(camera, do_unlink=True)
        finally:
            cameras.remove(camera_data, do_unlink=True)


def _center_native_pixel(camera, pose, point, scale):
    coord, _ = _project_native(pose, point)
    w, h = pose['size_px']
    row, col = h // 2, w // 2
    # Move the point less than one pixel from the view center to an actual
    # pixel center, retaining the whole local frame and untouched resolution.
    require(abs(coord[0] - row) < 1 and abs(coord[1] - col) < 1, 'native_oblique_aim_unproved')
    data = camera.data
    span = data.ortho_scale * scale
    p = pose['projection_matrix']
    denom_x, denom_y = p[0][0] * span, p[1][1] * span
    require(denom_x > 0 and denom_y > 0, 'native_oblique_aim_unproved')
    data.shift_x -= (2 * (col - coord[1]) / w) / denom_x
    data.shift_y -= (2 * (coord[0] - row) / h) / denom_y
    return row, col


def _native_side_proof(pose, points, tree, mapping, point, center, ownership, prior_axis):
    extent = _complete_depth(pose, points)
    coord, depth = _project_native(pose, point)
    w, h = pose['size_px']
    require(0 <= center[0] < h and 0 <= center[1] < w
            and all(abs(actual - chosen) < .1 for actual, chosen in zip(coord, center)),
            'native_oblique_aim_unproved')
    axes = [row[:3] for row in pose['view_matrix'][:3]]
    angle = _axes_angle(axes, prior_axis)
    continuous, _ = _ray_at(tree, mapping, pose, coord)
    discrete, _ = _ray_at(tree, mapping, pose, center)
    require(_same_camera_point(continuous, point, ownership) and discrete is not None
            and (discrete['object_index'], discrete['source_triangle_index']) == ownership,
            'native_oblique_same_front_surface_unproved')
    require(abs(continuous['depth_m'] - depth) <= max(1., abs(depth)) * 2**-20,
            'native_oblique_same_front_surface_unproved')
    return dict(pixel=dict(row=center[0], column=center[1], width=w, height=h),
                continuous_pixel_rc=coord, point_world_m=point, object_index=ownership[0],
                source_triangle_index=ownership[1], angle_degrees=angle,
                continuous_camera_depth_m=continuous['depth_m'],
                pixel_camera_depth_m=discrete['depth_m']), extent


def _reproduction(host, camera, size):
    scene, render = host.scene, host.scene.render
    graph = host._depsgraph()
    evaluated = camera.evaluated_get(graph)
    view = scene.view_settings
    record = {
        'camera': {'matrix_world': [list(row) for row in evaluated.matrix_world],
                   'dof_enabled': evaluated.data.dof.use_dof, **{key: getattr(evaluated.data, key) for key in
                       ('type', 'ortho_scale', 'clip_start', 'clip_end', 'shift_x', 'shift_y',
                        'sensor_fit', 'sensor_width', 'sensor_height', 'lens')}},
        'render': {**{key: getattr(render, key) for key in
                      ('engine', 'resolution_x', 'resolution_y', 'resolution_percentage',
                       'pixel_aspect_x', 'pixel_aspect_y', 'film_transparent', 'use_border', 'use_crop_to_border')},
                   **{key: getattr(render.image_settings, key) for key in ('file_format','color_mode','color_depth')}},
        'color_management': {'display_device': scene.display_settings.display_device,
                             **{key: getattr(view, key) for key in
                                ('view_transform', 'look', 'exposure', 'gamma', 'use_curve_mapping')},
                             'sequencer_color_space': getattr(scene.sequencer_colorspace_settings, 'name', None)},
        'scene': {'frame_number': scene.frame_current, 'frame_subframe': scene.frame_subframe,
                  'unit_scale_m': host._scale(), 'output_window_rc': [0, 0, size[1], size[0]]},
    }
    # Reproduction carries public RNA values only. No paths, object names or
    # material parameters are injected into the fixed renderer request.
    digest(record)
    return record


def render_oblique(host, native_frame_id, pixel, camera_axes, source, deadline_ns):
    host._main_thread()
    with host._lock:
        checkpoint(deadline_ns)
        card = _frame_card(host, native_frame_id)
        capture = _capture(host)
        before = _header(host, capture, deadline_ns)
        parent = card['binding']
        require(before == card.get('parent_binding', parent), 'native_appearance_current_source_mismatch')
        prior_pose = parent['camera']
        _checked_pixel(prior_pose, pixel)
        prior_axis = prior_pose['view_matrix'][2][:3]
        _axes_angle(camera_axes, prior_axis)
        require(type(source) is dict and set(source) == {'object_index','source_triangle_index','point_world_m'}
                and type(source['object_index']) is int and type(source['source_triangle_index']) is int
                and _valid_three(source['point_world_m']), 'native_oblique_invalid_source')
        point = source['point_world_m']
        ownership = source['object_index'], source['source_triangle_index']

        if card['tree'] is None:
            card['tree'], card['offsets'] = _tree(capture, set(before['visible_host_ids']), before.get('potential_backface_culling', ()))
        tree, mapping = card['tree'], card['offsets']
        original, _ = _ray_at(tree, mapping, prior_pose, (pixel['row'], pixel['column']))
        require(_same_camera_point(original, point, ownership), 'native_oblique_prior_front_surface_unproved')

        scene = host.scene
        original_camera = scene.camera
        filepath = scene.render.filepath
        scale = host._scale()
        root_pose = before['camera']
        root_camera = original_camera.evaluated_get(host._depsgraph())
        span = root_camera.data.ortho_scale / 3.
        require(math.isfinite(span) and span > 0., 'native_oblique_camera_unsupported')
        points = _visible_vertices(capture, before['visible_host_ids'])
        eye, far = _camera_depth_parameters(points, point, camera_axes[2],
                                             root_pose['clip_start_m'], scale, span)
        pre = _reproduction(host, original_camera, root_pose['size_px'])
        elapsed, attempts, failure = 0, 0, None

        def count_render():
            nonlocal attempts
            attempts += 1

        try:
            checkpoint(deadline_ns)
            from mathutils import Matrix
            with _temporary_camera(host, original_camera) as camera:
                matrix = [[camera_axes[j][i] for j in range(3)] + [eye[i]] for i in range(3)]
                camera.matrix_world = Matrix([*matrix, [0., 0., 0., 1.]])
                data = camera.data
                data.ortho_scale, data.shift_x, data.shift_y = span, 0., 0.
                data.clip_start, data.clip_end = root_pose['clip_start_m'] / scale, far
                host.view_layer.update()
                w, h = root_pose['size_px']
                aim = _camera_pose(host, host._depsgraph(), camera, w, h)
                center = _center_native_pixel(camera, aim, point, scale)
                host.view_layer.update()
                active = _header(host, _capture(host), deadline_ns)
                require(scene.camera == camera and camera.data == data
                        and _stable_after_render(before, {**active, 'camera': root_pose}),
                        'native_oblique_source_changed')
                actual_pose = active['camera']
                proof, complete_depth = _native_side_proof(actual_pose, points, tree, mapping,
                                                           point, center, ownership, prior_axis)
                reproduction = _reproduction(host, camera, actual_pose['size_px'])
                reproduction['complete_depth'] = complete_depth
                # No appearance cache: unchanged geometry does not establish
                # unchanged texture, lighting or shading.
                checkpoint(deadline_ns)
                with _checked_render(host, deadline_ns, active, count_render) as (temporary, result, elapsed, render_evidence):
                    require('FINISHED' in result, 'native_appearance_render_failed')
                    rendered = _header(host, _capture(host), deadline_ns)
                    require(scene.camera == camera and camera.data == data
                            and _stable_after_render(active, rendered)
                            and _reproduction(host, camera, actual_pose['size_px']) ==
                                {k: v for k, v in reproduction.items() if k != 'complete_depth'},
                            'native_oblique_source_changed')
                    png = _read_png(temporary, actual_pose['size_px'], active.get('color_mode', 'RGB'))
                checkpoint(deadline_ns)
        except Exception as exc:
            known = ('native_oblique_camera_unsupported', 'native_oblique_aim_unproved',
                     'native_oblique_complete_depth_unproved', 'native_oblique_same_front_surface_unproved',
                     'native_oblique_angle_out_of_scope', 'native_oblique_source_changed',
                     'native_appearance_deadline', 'native_appearance_render_failed',
                     'native_appearance_original_png_unavailable', 'native_appearance_rgba_opaque_png_required',
                     'native_appearance_opacity_unproved', 'native_appearance_image_pipeline_unsupported')
            failure = str(exc) if type(exc) is ValueError and str(exc) in known else 'native_oblique_render_failed'
        # Recheck the untouched original camera, clipping, output, displayed
        # source and original system rendering settings, even after timeout.
        host.view_layer.update()
        after = _header(host, _capture(host), None)
        require(scene.camera == original_camera and scene.render.filepath == filepath
                and _stable_after_render(before, after)
                and _reproduction(host, original_camera, root_pose['size_px']) == pre,
                'native_oblique_restore_mismatch')
        if time.perf_counter_ns() >= deadline_ns:
            failure = failure or 'native_appearance_deadline'
        parent_after = {**after, 'camera': parent['camera']}
        card['binding'] = parent_after
        if 'parent_binding' in card:
            card['parent_binding'] = after
        receipt = dict(parent_native_frame_id=native_frame_id, parent_binding=parent_after,
                       render_attempts=attempts)
        if failure is not None:
            return dict(receipt, oblique_error=failure, capture_state_before=before['capture_state'],
                        render_elapsed_ns=elapsed, render_restored=True)
        return dict(_issue(host, {**after, 'camera': actual_pose}, before, png, elapsed,
                           parent_id=native_frame_id, parent_binding=after, render_proof=render_evidence),
                    **receipt, reproduction=reproduction, same_surface=proof)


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
        _checked_pixel(pose, pixel)
        before = time.perf_counter_ns()
        built = card['tree'] is None
        if built:
            card['tree'], card['offsets'] = _tree(capture, set(header['visible_host_ids']), header.get('potential_backface_culling', ()))
        checkpoint(deadline_ns)
        hit, reason = _ray_at(card['tree'], card['offsets'], pose, (pixel['row'], pixel['column']))
        checkpoint(deadline_ns)
        return dict(native_frame_id=native_frame_id, binding=binding, hit=hit,
            reason=reason if hit is None else None, bvh_builds=int(built),
            ray_elapsed_ns=time.perf_counter_ns()-before)
