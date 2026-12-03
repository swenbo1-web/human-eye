"""Fixed stock scene-camera appearance and ray operations inside Blender."""
import base64
from bisect import bisect_right
import hashlib
import json
import math
import os
import struct
import tempfile
import time
import uuid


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
    require(camera is not None and camera.data.type == 'ORTHO'
            and not camera.data.dof.use_dof
            and render.image_settings.file_format == 'PNG'
            and render.image_settings.color_depth == '8'
            and render.image_settings.color_mode == 'RGB',
            'native_appearance_orthographic_rgb_camera_required')
    w = render.resolution_x * render.resolution_percentage // 100
    h = render.resolution_y * render.resolution_percentage // 100
    require(2 <= w <= 2048 and 2 <= h <= 2048 and w * h <= 1_048_576,
            'native_appearance_canvas_budget')
    graph = host._depsgraph()
    evaluated = camera.evaluated_get(graph)
    scale = host._scale()
    view = evaluated.matrix_world.normalized().inverted()
    projection = evaluated.calc_matrix_camera(graph, x=w, y=h,
        scale_x=render.pixel_aspect_x, scale_y=render.pixel_aspect_y)
    # Blender's camera transforms are in Blender units. Make the public matrices
    # use the same metres as the evaluated source.
    view, projection = [list(row) for row in view], [list(row) for row in projection]
    for index in range(3):
        view[index][3] *= scale
        projection[index][:3] = [n / scale for n in projection[index][:3]]
    pose = dict(projection='orthographic', size_px=[w,h], view_matrix=view,
        projection_matrix=projection, clip_start_m=evaluated.data.clip_start * scale,
        clip_end_m=evaluated.data.clip_end * scale, camera_name=camera.name,
        pixel_center='zero_based_top_left_row_column_pixel_center')
    require(all(math.isfinite(n) for matrix in (view, projection) for row in matrix for n in row)
            and 0 < pose['clip_start_m'] < pose['clip_end_m'], 'native_appearance_camera_invalid')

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
    checkpoint(deadline)
    return dict(capture_state=capture['capture_state'], source_revision=capture['revision'],
        host_identity=capture['host_identity'], display_sha256=display['sha256'],
        camera=pose, visible_host_ids=visible, engine=render.engine,
        appearance_domain_sha256=digest(materials), frame_number=scene.frame_current,
        opacity='opaque_only')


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


def render(host, deadline_ns):
    host._main_thread()
    with host._lock:
        before = _header(host, _capture(host), deadline_ns)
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
                require('FINISHED' in result, 'native_appearance_render_failed')
            finally:
                settings.filepath = filepath
            checkpoint(deadline_ns)
            after = _header(host, _capture(host), deadline_ns)
            require(_stable_after_render(before, after) and settings.filepath == filepath,
                    'native_appearance_scene_changed_during_render')
            with open(temporary, 'rb') as stream:
                png = stream.read(8 * 1024 * 1024 + 1)
            require(24 <= len(png) <= 8 * 1024 * 1024 and png[:8] == b'\x89PNG\r\n\x1a\n'
                    and png[12:16] == b'IHDR'
                    and list(struct.unpack('>II', png[16:24])) == after['camera']['size_px'],
                    'native_appearance_original_png_unavailable')
        finally:
            os.unlink(temporary)
        identity = uuid.uuid4().hex
        store = _store(host)
        # At most two issued host frames and one BVH per retained frame.
        store[identity] = {'binding':after, 'tree':None, 'offsets':None}
        if len(store) > 2:
            del store[next(iter(store))]
        return dict(native_frame_id=identity, binding=after, capture_state_before=before['capture_state'],
            image_base64=base64.b64encode(png).decode('ascii'),
            image_sha256=hashlib.sha256(png).hexdigest(), render_elapsed_ns=elapsed, render_restored=True)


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
        require(type(native_frame_id) is str and len(native_frame_id) == 32, 'native_appearance_frame_invalid')
        card = _store(host).get(native_frame_id)
        require(card is not None, 'native_appearance_frame_expired')
        capture = _capture(host)
        header = _header(host, capture, deadline_ns)
        require(header == card['binding'], 'native_appearance_current_source_mismatch')
        pose = header['camera']
        w,h = pose['size_px']
        require(type(pixel) is dict and set(pixel) == {'row','column','width','height'}
                and all(type(n) is int for n in pixel.values())
                and (pixel['width'], pixel['height']) == (w,h)
                and 0 <= pixel['row'] < h and 0 <= pixel['column'] < w,
                'native_appearance_pixel_invalid')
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
        return dict(native_frame_id=native_frame_id, binding=header, hit=hit,
            reason=reason if hit is None else None, bvh_builds=int(built),
            ray_elapsed_ns=time.perf_counter_ns()-before)
