"""Registered picks use the public MCP and actual software raster artifacts."""
import base64
import copy
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image, PngImagePlugin

from human_eye_plugin.live_service import LiveSpatialService
from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
from human_eye_plugin.source_region import validate_region_ref
from verification.test_active_observation_host import panel_capture
from verification.test_directed_observation_focus import Capture, set_display


class RegisteredFramePickTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        config = Path(root.name) / 'config.json'
        config.write_text(json.dumps(dict(schema_version='1.0', enabled=True, project_root=root.name,
                                          state_file='state.json', audit_file='audit.jsonl')))
        self.host = Capture()
        self.service = LiveSpatialService(config, host=self.host)
        self.server = LiveSpatialMCPServer(self.service, default_session_id='pick-test')
        self.focus_query = dict(mode='active_observation', objects=[{'name': 'Box'}], focus='auto')

    def call(self, query, **options):
        response = self.server.handle_jsonrpc_message(
            dict(jsonrpc='2.0', id=1, method='tools/call',
                 params=dict(name='human_eye_scene_observe', arguments=dict(query=query, **options))))['result']
        return response, json.loads(response['content'][0]['text'])

    @staticmethod
    def pick(entry, row, column):
        return dict(mode='registered_frame_pick', frame=entry['frame'],
                    pixel=dict(row=row, column=column, width=entry['width'], height=entry['height']))

    def focus(self):
        response, body = self.call(self.focus_query, response_detail='full')
        self.assertFalse(response['isError'], body)
        self.assertEqual(len(body['registered_frame_pick']), 1)
        return response, body, body['registered_frame_pick'][0]

    def test_primary_exact_frame_and_current_region_read(self):
        response, body, entry = self.focus()
        block = base64.b64decode(response['content'][entry['native_content_block_index']]['data'])
        self.assertEqual(hashlib.sha256(block).hexdigest(), entry['frame']['image_sha256'])
        frame = body['frames'][0]
        with np.load(frame['arrays_path'], allow_pickle=False) as arrays:
            row, column = map(int, np.argwhere(arrays['owners'] >= 0)[10])
            depth = float(arrays['depth'][row, column])
            source = int(arrays['triangle_ids'][row, column])
        reply, picked = self.call(self.pick(entry, row, column))
        self.assertFalse(reply['isError'], picked)
        self.assertEqual([part['type'] for part in reply['content']], ['text'])
        self.assertEqual(picked['hit']['source_triangle_index'], source)
        self.assertEqual(picked['hit']['depth_m'], depth)
        self.assertEqual(picked['work']['raster_attempts'], 0)
        self.assertEqual(picked['complete_surface_visibility'], 'unknown')
        validate_region_ref(self.host.data, picked['region_ref'], lambda _: None)
        mesh = self.host.data['meshes'][0]
        a, b, c = np.array(mesh['vertices'])[mesh['faces'][source]]
        point = np.array(picked['hit']['point_world_m'])
        self.assertAlmostEqual(np.dot(point - a, np.cross(b - a, c - a)), 0.0, places=11)
        wrong = self.pick(entry, row, column)
        wrong['frame'] = {**wrong['frame'], 'image_sha256': '0'*64}
        calls = self.host.calls
        self.assertTrue(self.call(wrong)[0]['isError'])
        self.assertEqual(self.host.calls, calls)
        reply, picked_again = self.call(self.pick(entry, row, column))
        self.assertFalse(reply['isError'])
        self.assertEqual(picked_again['hit'], picked['hit'])

    def test_background_and_bad_dimensions(self):
        _, _, entry = self.focus()
        reply, background = self.call(self.pick(entry, 0, 0))
        self.assertFalse(reply['isError'], background)
        self.assertEqual(background['reason'], 'background_pixel')
        self.assertIsNone(background['region_ref'])
        invalid = self.pick(entry, 0, 0)
        invalid['pixel']['height'] += 1
        calls = self.host.calls
        self.assertTrue(self.call(invalid)[0]['isError'])
        self.assertTrue(self.call(self.pick(entry, 0, 0), include_image=True)[0]['isError'])
        self.assertEqual(self.host.calls, calls)

    def test_current_display_overrides_same_generation(self):
        _, _, entry = self.focus()
        set_display(self.host.data, False)
        reply, refused = self.call(self.pick(entry, 0, 0))
        self.assertTrue(reply['isError'], refused)
        self.assertIn('registered_frame_pick_current_source_mismatch', json.dumps(refused))
        set_display(self.host.data)
        self.assertTrue(self.call(self.pick(entry, 0, 0))[0]['isError'])
        _, _, fresh = self.focus()
        self.assertFalse(self.call(self.pick(fresh, 0, 0))[0]['isError'])

    def test_complete_scene_original_and_unmasked_hidden_control(self):
        self.host.data = panel_capture()
        set_display(self.host.data)
        response, body = self.call(dict(mode='active_observation'))
        self.assertFalse(response['isError'], body)
        entry = body['registered_frame_pick'][0]
        self.assertFalse(self.call(self.pick(entry, 0, 0))[0]['isError'])
        set_display(self.host.data, False)
        response, body = self.call(dict(mode='active_observation'))
        self.assertFalse(response['isError'], body)
        self.assertGreater(len(response['content']), 1)
        self.assertNotIn('registered_frame_pick', body)

    def test_source_region_picks_actual_first_layer_with_no_target_guess(self):
        mesh = self.host.data['meshes'][0]
        foreground = {**mesh, 'object_id': 'front', 'name': 'Front',
                      'vertices': (2 * np.array(mesh['vertices'])).tolist()}
        self.host.data['meshes'].append(foreground)
        self.host.data['host_identity']['object_instances']['front'] = '102'
        set_display(self.host.data)
        query = dict(mode='source_region', region={'object': {'name': 'Box'}, 'source_triangle_indices': [0, 1]},
                     reference={'name': 'Front'}, requested_facts=['surface_proximity'])
        response, body = self.call(query, response_detail='full')
        self.assertFalse(response['isError'], body)
        self.assertNotIn('_registered_pick_source', body)
        entry = body['registered_frame_pick'][0]
        frame = body['frames'][0]
        with np.load(frame['arrays_path'], allow_pickle=False) as arrays:
            row, column = map(int, np.argwhere(arrays['owners'] == 1)[10])
        reply, picked = self.call(self.pick(entry, row, column))
        self.assertFalse(reply['isError'], picked)
        self.assertEqual(picked['hit']['host_id'], 'front')
        self.assertEqual(picked['region_ref']['host_id'], 'front')
        self.assertEqual(picked['target_behind_first_layer'], 'unknown')

    def test_frame_swaps_across_original_cameras_reject_before_capture(self):
        _, _, first = self.focus()
        response, body = self.call(dict(self.focus_query, focus={'source_triangle_index': 2}))
        self.assertFalse(response['isError'], body)
        second = body['registered_frame_pick'][0]
        self.assertNotEqual(first['view_name'], second['view_name'])
        request = self.pick(first, 0, 0)
        request['frame'] = {**request['frame'], 'frame_identity': second['frame']['frame_identity']}
        calls = self.host.calls
        self.assertTrue(self.call(request)[0]['isError'])
        self.assertEqual(self.host.calls, calls)

    def test_loss_of_retained_array_is_not_a_surface(self):
        _, body, entry = self.focus()
        Path(body['frames'][0]['arrays_path']).unlink()
        reply, refused = self.call(self.pick(entry, 0, 0))
        self.assertTrue(reply['isError'])
        self.assertIn('registered_frame_pick_artifact_unavailable', json.dumps(refused))

    def test_native_point_oblique_rechecks_the_current_original_point(self):
        stream = BytesIO()
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text('Software', 'Blender')
        Image.new('RGB', (80, 60), 'gray').save(stream, format='PNG', pnginfo=metadata)
        png = stream.getvalue()
        camera = dict(projection='orthographic', size_px=[80, 60], clip_start_m=.1, clip_end_m=10.,
            view_matrix=[[1., 0., 0., 0.], [0., 1., 0., 0.], [0., 0., 1., -3.], [0., 0., 0., 1.]],
            projection_matrix=[[.5, 0., 0., 0.], [0., .5, 0., 0.],
                               [0., 0., -2. / 9.9, -10.1 / 9.9], [0., 0., 0., 1.]])
        capture = self.host.data
        front = {**capture['meshes'][0], 'object_id': 'front', 'name': 'Other visible foreground',
                 'vertices': [[2., -1., 4.], [4., -1., 4.], [4., 1., 4.]], 'faces': [[0, 1, 2]]}
        capture['meshes'].append(front)
        capture['host_identity']['object_instances']['front'] = '102'
        set_display(capture)
        header = dict(capture_state=copy.deepcopy(capture['capture_state']),
                      source_revision=capture['revision'], host_identity=copy.deepcopy(capture['host_identity']),
                      display_sha256=capture['display_snapshot']['sha256'],
                      visible_host_ids=[mesh['object_id'] for mesh in capture['meshes']], opacity='opaque_only',
                      camera=camera)
        self.host.render_native_appearance = lambda deadline: dict(
            binding=header, native_frame_id='c' * 32, image_base64=base64.b64encode(png).decode(),
            image_sha256=hashlib.sha256(png).hexdigest(), render_restored=True,
            capture_state_before=header['capture_state'], render_elapsed_ns=1)

        row, column = 22, 48
        point = [2 * ((column + .5) / 40 - 1), 2 * (1 - (row + .5) / 30), 1.]
        hit = dict(object_index=0, source_triangle_index=3, depth_m=2.0, point_world_m=point)
        self.host.pick_native_appearance = lambda frame_id, pixel, deadline: dict(
            native_frame_id=frame_id, binding=header, hit=hit if pixel['row'] else None,
            reason='background_pixel', bvh_builds=0, ray_elapsed_ns=1)

        native_response, native = self.call({'mode': 'native_appearance'})
        self.assertFalse(native_response['isError'], native)
        entry = native['registered_frame_pick'][0]
        request = dict(self.pick(entry, row, column), view_intent='alternate_oblique')
        self.assertTrue(self.call(request)[0]['isError'])
        self.assertTrue(self.call(self.pick(entry, row, column), include_image=True)[0]['isError'])
        reply, result = self.call(request, include_image=True, response_detail='full')
        self.assertFalse(reply['isError'], result)
        proof = result['oblique_observation']
        self.assertEqual(proof['status'], 'observed_same_surface', proof)
        self.assertEqual(proof['image_kind'], 'original_geometric_raster')
        self.assertEqual(proof['prior_pick']['hit']['point_world_m'], point)
        self.assertEqual(proof['prior_pick']['target_behind_first_layer'], 'unknown')
        self.assertEqual(Path(proof['prior_pick']['local_image_path']).read_bytes(), png)
        self.assertEqual(proof['prior_pick']['region_ref'], result['region_ref'])
        validate_region_ref(capture, result['region_ref'], lambda _: None)
        region_read, region = self.call(dict(mode='source_region', region_ref=result['region_ref']),
                                        include_image=False)
        self.assertFalse(region_read['isError'], region)
        self.assertEqual(region['facts']['region']['source_triangle_indices'], [3])
        match, = proof['correspondences']
        self.assertEqual(match['prior_pixel'], request['pixel'])
        self.assertEqual(match['source_triangle_index'], 3)
        np.testing.assert_allclose(match['point_world_m'], point, atol=1e-12)
        side_bytes = base64.b64decode(reply['content'][proof['image_block_index']]['data'])
        self.assertEqual(Path(proof['local_image_path']).read_bytes(), side_bytes)
        self.assertEqual(hashlib.sha256(side_bytes).hexdigest(), proof['new_frame']['image_sha256'])
        frame, = result['frames']
        with np.load(frame['arrays_path'], allow_pickle=False) as arrays:
            pixel = match['new_pixel']
            addr = pixel['row'], pixel['column']
            self.assertEqual(arrays['owners'][addr], 0)
            self.assertEqual(arrays['triangle_ids'][addr], 3)
            self.assertAlmostEqual(arrays['depth'][addr], match['new_pixel_camera_depth_m'])
        pose, = result['binding']['camera_specification']['views']
        vertices = np.concatenate([np.asarray(mesh['vertices']) for mesh in capture['meshes']])
        view = np.asarray(pose['view_matrix'])
        depths = -(vertices @ view[2, :3] + view[2, 3])
        self.assertGreater(depths.min(), pose['near_m'])
        self.assertLess(depths.max(), pose['far_m'])

        warm, warm_body = self.call(request, include_image=True, response_detail='full')
        self.assertFalse(warm['isError'], warm_body)
        self.assertEqual(warm_body['work']['raster_attempts'], 0)
        self.assertEqual(warm_body['oblique_observation']['new_frame'], proof['new_frame'])
        self.assertEqual(warm['content'][proof['image_block_index']], reply['content'][proof['image_block_index']])
        with_wrong_host_point = hit['point_world_m'][:]
        with_wrong_host_point[0] -= .01
        hit['point_world_m'] = with_wrong_host_point
        refused, mismatch = self.call(request, include_image=True)
        self.assertFalse(refused['isError'], mismatch)
        self.assertEqual(mismatch['oblique_observation']['status'], 'unknown')
        self.assertEqual(mismatch['oblique_observation']['reason'], 'oblique_prior_anchor_not_unique_current_front')
        self.assertEqual(len(refused['content']), 1)
        self.assertEqual(mismatch['oblique_observation']['correspondences'], [])
        hit['point_world_m'] = point
        self.assertFalse(self.call(request, include_image=True)[0]['isError'])

        background_request = dict(self.pick(entry, 0, 0), view_intent='alternate_oblique')
        reply, unknown = self.call(background_request, include_image=True)
        self.assertFalse(reply['isError'], unknown)
        self.assertEqual(len(reply['content']), 1)
        self.assertEqual(unknown['oblique_observation']['status'], 'unknown')
        self.assertEqual(unknown['oblique_observation']['prior_pixel'], background_request['pixel'])
        self.assertIsNone(unknown['hit'])
        self.assertIsNone(unknown['region_ref'])

    def test_rgba_native_receipt_preserves_original_and_refuses_nonopaque_bytes(self):
        capture = self.host.data
        header = dict(capture_state=copy.deepcopy(capture['capture_state']),
                      source_revision=capture['revision'], host_identity=copy.deepcopy(capture['host_identity']),
                      display_sha256=capture['display_snapshot']['sha256'],
                      visible_host_ids=[capture['meshes'][0]['object_id']], opacity='opaque_only',
                      color_mode='RGBA', camera=dict(projection='orthographic', size_px=[80, 60]))
        def image(alpha):
            stream = BytesIO()
            metadata = PngImagePlugin.PngInfo()
            metadata.add_text('Software', 'Blender')
            Image.new('RGBA', (80, 60), (21, 50, 79, alpha)).save(stream, format='PNG', pnginfo=metadata)
            return stream.getvalue()

        issued_png = image(255)
        def rendering(png, identity, binding=header):
            return dict(binding=binding, native_frame_id=identity, image_base64=base64.b64encode(png).decode(),
                        image_sha256=hashlib.sha256(png).hexdigest(), render_restored=True,
                        capture_state_before=binding['capture_state'], render_elapsed_ns=1)

        self.host.render_native_appearance = lambda _: rendering(issued_png, 'a' * 32)
        reply, original = self.call({'mode': 'native_appearance'})
        self.assertFalse(reply['isError'], original)
        registration, = original['registered_frame_pick']
        self.assertEqual(original['facts']['native_appearance']['color_mode'], 'RGBA')
        self.assertEqual(base64.b64decode(reply['content'][registration['native_content_block_index']]['data']), issued_png)
        original_path = Path(original['frames'][0]['image_path'])
        self.assertEqual(original_path.read_bytes(), issued_png)

        self.host.render_native_appearance = lambda _: rendering(image(254), 'b' * 32)
        failed, failure = self.call({'mode': 'native_appearance'})
        self.assertTrue(failed['isError'], failure)
        self.assertEqual([item['type'] for item in failed['content']], ['text'])
        self.assertIn('native_appearance_rgba_opaque_png_required', json.dumps(failure))

        rgb_only = {key: value for key, value in header.items() if key != 'color_mode'}
        self.host.render_native_appearance = lambda _: rendering(issued_png, 'c' * 32, rgb_only)
        failed, failure = self.call({'mode': 'native_appearance'})
        self.assertTrue(failed['isError'], failure)
        self.assertEqual([item['type'] for item in failed['content']], ['text'])
        self.assertEqual(list(original_path.parent.glob('*.png')), [original_path])

    def test_native_original_pick_and_geometry_continuation(self):
        stream = BytesIO()
        text = PngImagePlugin.PngInfo()
        text.add_text('Software', 'Blender')
        Image.new('RGB', (80, 60), 'gray').save(stream, format='PNG', pnginfo=text)
        png = stream.getvalue()
        camera = dict(projection='orthographic', size_px=[80, 60])
        capture = self.host.data
        header = dict(capture_state=copy.deepcopy(capture['capture_state']),
                      source_revision=capture['revision'], host_identity=copy.deepcopy(capture['host_identity']),
                      display_sha256=capture['display_snapshot']['sha256'],
                      visible_host_ids=[capture['meshes'][0]['object_id']], opacity='opaque_only',
                      camera=camera)
        ids = iter(['a' * 32, 'b' * 32])

        def render(deadline):
            return dict(binding=header, native_frame_id=next(ids), image_base64=base64.b64encode(png).decode(),
                        image_sha256=hashlib.sha256(png).hexdigest(), render_restored=True,
                        capture_state_before=header['capture_state'], render_elapsed_ns=1)

        triangle = capture['meshes'][0]['faces'][0]
        point = np.asarray(capture['meshes'][0]['vertices'])[triangle].mean(axis=0).tolist()
        hit = dict(object_index=0, source_triangle_index=0, depth_m=2.0, point_world_m=point)
        rays = []

        def pick(frame_id, pixel, deadline):
            rays.append((frame_id, pixel))
            return dict(native_frame_id=frame_id, binding=header, hit=hit if pixel['row'] else None,
                        reason='ambiguous_opaque_surface', bvh_builds=0, ray_elapsed_ns=1)

        self.host.render_native_appearance = render
        self.host.pick_native_appearance = pick
        query = {'mode': 'native_appearance'}
        self.assertTrue(self.call(query, include_image=False)[0]['isError'])
        self.assertTrue(self.call(dict(query, camera='different'))[0]['isError'])
        response, issued = self.call(query)
        self.assertFalse(response['isError'], issued)
        entry = issued['registered_frame_pick'][0]
        self.assertEqual(base64.b64decode(response['content'][entry['native_content_block_index']]['data']), png)
        self.assertEqual(Path(issued['frames'][0]['image_path']).read_bytes(), png)
        self.assertEqual(entry['height'], 60)
        self.assertEqual(entry['width'], 80)

        calls = self.host.calls
        response, result = self.call(self.pick(entry, 7, 9))
        self.assertFalse(response['isError'], result)
        self.assertEqual(result['hit']['point_world_m'], point)
        self.assertEqual(result['work']['raster_attempts'], 0)
        self.assertEqual(self.host.calls, calls)
        response, unknown = self.call(self.pick(entry, 0, 0))
        self.assertFalse(response['isError'], unknown)
        self.assertEqual(unknown['reason'], 'ambiguous_opaque_surface')
        self.assertIsNone(unknown['region_ref'])

        continuation = dict(mode='source_region', region_ref=result['region_ref'])
        response, region = self.call(continuation, include_image=False)
        self.assertFalse(response['isError'], region)
        self.assertEqual(region['facts']['region']['source_triangle_indices'], [0])
        self.assertNotIn('task_result', region)
        self.assertEqual(region['frames'], [])

        response, second = self.call(query)
        self.assertFalse(response['isError'], second)
        second_entry = second['registered_frame_pick'][0]
        self.assertEqual(second_entry['frame']['image_sha256'], entry['frame']['image_sha256'])
        self.assertNotEqual(second_entry['frame']['frame_identity'], entry['frame']['frame_identity'])
        mixed = self.pick(entry, 7, 9)
        mixed['frame']['frame_identity'] = second_entry['frame']['frame_identity']
        self.assertTrue(self.call(mixed)[0]['isError'])
        self.assertEqual(len(rays), 2)


    def test_native_oblique_reuses_geometry_proof_and_renders_a_current_registered_photo(self):
        capture = panel_capture()
        self.host.data = capture
        set_display(capture)
        size = [81, 61]
        parent_pose = dict(projection='orthographic', size_px=size, clip_start_m=0.1, clip_end_m=12.,
            view_matrix=[[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, -4], [0, 0, 0, 1]],
            projection_matrix=np.diag([.5, .5, 1, 1]).tolist())
        parent_id = 'a' * 32
        header = dict(capture_state=copy.deepcopy(capture['capture_state']), camera=parent_pose,
            source_revision=capture['revision'], host_identity=capture['host_identity'],
            display_sha256=capture['display_snapshot']['sha256'],
            visible_host_ids=[capture['meshes'][0]['object_id']], opacity='opaque_only')
        frames = {parent_id: header}
        photos, requests, hit_by_frame = {}, [], {}

        def image(frame_id, color):
            stream = BytesIO()
            Image.new('RGB', tuple(size), color).save(stream, format='PNG')
            raw = photos[frame_id] = stream.getvalue()
            return dict(image_base64=base64.b64encode(raw).decode(), image_sha256=hashlib.sha256(raw).hexdigest())

        def render_initial(_):
            return dict(image(parent_id, 'gray'), binding=header, native_frame_id=parent_id,
                render_restored=True, capture_state_before=header['capture_state'], render_elapsed_ns=1)

        def render_side(frame_id, pixel, axes, source, deadline):
            self.assertEqual(frame_id, parent_id)
            self.assertEqual(pixel, parent_query['pixel'])
            self.assertGreater(deadline, 0)
            self.assertEqual((source['object_index'], source['source_triangle_index']), (0, 0))
            np.testing.assert_allclose(source['point_world_m'], material_point, rtol=0, atol=1e-12)
            requests.append(source)
            capture['capture_state']['revision'] += 1
            restored = {**header, 'capture_state': copy.deepcopy(capture['capture_state'])}
            receipt = dict(parent_native_frame_id=parent_id, parent_binding=restored,
                capture_state_before=frames[parent_id]['capture_state'],
                render_restored=True, render_elapsed_ns=10, render_attempts=1)
            frames[parent_id] = restored
            if len(requests) == 4:
                return dict(receipt, oblique_error='native_oblique_unknown_test', render_attempts=0)
            child_id = str(len(requests)) * 32
            camera = np.eye(4)
            camera[:3, :3] = axes
            camera[:3, 3] = -camera[:3, :3] @ material_point - [0, 0, 4]
            pose = {**parent_pose, 'view_matrix': camera.tolist(),
                    'projection_matrix': np.diag([1.5, 1.5, 1, 1]).tolist()}
            if len(requests) == 3:
                # The point has depth four, but this plane also exposes closer
                # displayed triangles. An altered near clip invalidates proof.
                pose['clip_start_m'] = 3.99
            frames[child_id] = {**restored, 'camera': pose}
            hit_by_frame[child_id] = hit_by_frame[parent_id]
            witness = dict(pixel=dict(row=30, column=40, width=81, height=61),
                continuous_pixel_rc=[30, 40], point_world_m=material_point.tolist(),
                object_index=0, source_triangle_index=0,
                angle_degrees=float(np.degrees(np.arccos(camera[2, 2]))),
                continuous_camera_depth_m=4., pixel_camera_depth_m=4.)
            return dict(receipt, **image(child_id, 'red' if len(requests) == 1 else 'blue'),
                native_frame_id=child_id, binding=frames[child_id],
                same_surface=witness, reproduction={'orthographic_scale': 4 / 3})

        def pick(frame_id, pixel, _):
            return dict(native_frame_id=frame_id, binding=frames[frame_id],
                hit=hit_by_frame[frame_id] if pixel['row'] else None, bvh_builds=0, ray_elapsed_ns=1)

        self.host.render_native_appearance = render_initial
        self.host.render_native_oblique = render_side
        self.host.pick_native_appearance = pick
        response, initial = self.call(dict(mode='native_appearance'))
        self.assertFalse(response['isError'], initial)
        parent, = initial['registered_frame_pick']
        parent_query = self.pick(parent, 34, 47)
        material_point = np.array([2 * (2 * 47.5 / 81 - 1), 2 * (1 - 2 * 34.5 / 61), 0.])
        hit_by_frame[parent_id] = dict(object_index=0, source_triangle_index=0,
            depth_m=4., point_world_m=material_point.tolist())
        query = dict(parent_query, view_intent='alternate_oblique_native')
        self.assertTrue(self.call(query)[0]['isError'])
        bad = copy.deepcopy(query)
        bad['frame']['image_sha256'] = 'f' * 64
        self.assertTrue(self.call(bad, include_image=True)[0]['isError'])
        self.assertEqual(requests, [])

        prior_sha = parent['frame']['image_sha256']
        for number in (1, 2):
            response, issued = self.call(query, include_image=True, response_detail='brief')
            self.assertFalse(response['isError'], issued)
            proof = issued['oblique_observation']
            self.assertEqual(proof['status'], 'observed_same_surface')
            self.assertEqual(proof['prior_frame'], parent['frame'])
            self.assertEqual(proof['image_kind'], 'original_native_appearance')
            self.assertEqual(Path(proof['prior_local_image_path']).read_bytes(), photos[parent_id])
            child, = issued['registered_frame_pick']
            self.assertEqual(child['frame'], proof['new_frame'])
            self.assertNotEqual(child['frame']['image_sha256'], prior_sha)
            prior_sha = child['frame']['image_sha256']
            self.assertEqual(proof['image_block_index'], child['native_content_block_index'])
            self.assertEqual(base64.b64decode(response['content'][proof['image_block_index']]['data']),
                             photos[str(number) * 32])
            self.assertEqual(Path(proof['local_image_path']).read_bytes(), photos[str(number) * 32])
            self.assertEqual((issued['work']['native_raster_attempts'], issued['work']['analytic_raster_attempts']),
                             (1, 0))
            sample, = proof['correspondences']
            np.testing.assert_allclose(sample['point_world_m'], material_point, rtol=0, atol=1e-12)
            repaint = dict(mode='registered_frame_pick', frame=child['frame'], pixel=sample['new_pixel'])
            follow, picked = self.call(repaint)
            self.assertFalse(follow['isError'], picked)
            self.assertEqual(picked['region_ref'], issued['region_ref'])
            region = dict(mode='source_region', region_ref=issued['region_ref'])
            self.assertFalse(self.call(region, include_image=False)[0]['isError'])

        for expected in ('native_oblique_actual_camera_first_layer_unproved', 'native_oblique_unknown_test'):
            response, unknown = self.call(query, include_image=True)
            self.assertFalse(response['isError'], unknown)
            self.assertEqual(unknown['status'], 'unknown')
            self.assertEqual(unknown['reason'], expected)
            self.assertIsNotNone(unknown['hit'])
            self.assertEqual(len(response['content']), 1)
            self.assertNotIn('new_frame', unknown['oblique_observation'])
        background = dict(query, pixel=dict(query['pixel'], row=0))
        response, unknown = self.call(background, include_image=True)
        self.assertFalse(response['isError'], unknown)
        self.assertIsNone(unknown['hit'])
        self.assertEqual(len(requests), 4)
        self.assertFalse(self.call(parent_query)[0]['isError'])

    def test_local_native_context_registers_child_and_rechecks_restored_parent(self):
        from human_eye_plugin.native_appearance import native_context_window

        stream = BytesIO()
        Image.new('RGB', (80, 60), 'gray').save(stream, format='PNG')
        png = stream.getvalue()
        capture = self.host.data
        parent_id, child_id = 'a' * 32, 'b' * 32
        camera = dict(projection='orthographic', size_px=[80, 60], clip_start_m=0.1, clip_end_m=10.,
                      view_matrix=np.eye(4).tolist(), projection_matrix=np.eye(4).tolist())
        parent = dict(capture_state=copy.deepcopy(capture['capture_state']), camera=camera,
                      source_revision=capture['revision'], host_identity=copy.deepcopy(capture['host_identity']),
                      display_sha256=capture['display_snapshot']['sha256'],
                      visible_host_ids=[capture['meshes'][0]['object_id']], opacity='opaque_only')
        images = dict(image_base64=base64.b64encode(png).decode(), image_sha256=hashlib.sha256(png).hexdigest())
        frames = {parent_id: parent}
        local_requests = []

        def render(deadline):
            return dict(images, binding=parent, native_frame_id=parent_id, render_restored=True,
                        capture_state_before=parent['capture_state'], render_elapsed_ns=1)

        def render_context(frame_id, pixel, deadline):
            self.assertEqual(frame_id, parent_id)
            local_requests.append(pixel)
            before = copy.deepcopy(capture['capture_state'])
            capture['capture_state']['revision'] += 1
            after = copy.deepcopy(capture['capture_state'])
            frames[parent_id] = {**parent, 'capture_state': after}
            receipt = dict(parent_native_frame_id=parent_id, parent_binding=frames[parent_id],
                           capture_state_before=before, render_restored=True, render_elapsed_ns=1)
            if len(local_requests) > 1:
                return dict(receipt, context_error='native_appearance_deadline')
            projection = np.diag([10 / 3, 10 / 3, 1., 1.]).tolist()
            frames[child_id] = {**frames[parent_id], 'camera': {**camera, 'projection_matrix': projection}}
            return dict(receipt, **images, native_frame_id=child_id, binding=frames[child_id],
                        parent_window=native_context_window(pixel))

        rays = []

        def pick(frame_id, pixel, deadline):
            rays.append((frame_id, pixel))
            return dict(native_frame_id=frame_id, binding=frames[frame_id], hit=None,
                        bvh_builds=0, ray_elapsed_ns=1)

        self.host.render_native_appearance = render
        self.host.render_native_context = render_context
        self.host.pick_native_appearance = pick
        initial, body = self.call(dict(mode='native_appearance'))
        self.assertFalse(initial['isError'], body)
        parent_entry, = body['registered_frame_pick']
        request = self.pick(parent_entry, 4, 79)
        query = dict(request, view_intent='local_native_context')
        self.assertTrue(self.call(query)[0]['isError'])
        self.assertTrue(self.call(query, include_image=True, task_instruction='not a pixel')[0]['isError'])
        self.assertEqual(local_requests, [])
        response, issued = self.call(query, include_image=True, response_detail='brief')
        self.assertFalse(response['isError'], issued)
        child_entry, = issued['registered_frame_pick']
        child_frame, = issued['frames']
        self.assertEqual(len(response['content']), 2)
        self.assertEqual(base64.b64decode(response['content'][child_entry['native_content_block_index']]['data']), png)
        self.assertEqual(Path(child_frame['image_path']).read_bytes(), png)
        self.assertEqual(child_entry['frame']['image_sha256'], parent_entry['frame']['image_sha256'])
        self.assertNotEqual(child_entry['frame']['image_ref'], parent_entry['frame']['image_ref'])
        self.assertEqual(issued['local_native_context']['parent_frame'], parent_entry['frame'])
        self.assertEqual(issued['local_native_context']['parent_pixel'], request['pixel'])
        self.assertEqual(issued['local_native_context']['parent_window'], dict(top=0, left=56, width=24, height=18))
        self.assertEqual(issued['local_native_context']['child_camera'], frames[child_id]['camera'])
        self.assertNotIn('hit', issued)
        self.assertNotIn('region_ref', issued)
        self.assertEqual(rays, [])

        fine = self.pick(child_entry, 17, 29)
        response, result = self.call(fine)
        self.assertFalse(response['isError'], result)
        self.assertEqual(rays, [(child_id, fine['pixel'])])
        self.assertEqual(result['camera'], frames[child_id]['camera'])
        self.assertFalse(self.call(request)[0]['isError'])

        failed, reason = self.call(query, include_image=True)
        self.assertTrue(failed['isError'])
        self.assertIn('native_appearance_deadline', json.dumps(reason))
        self.assertFalse(self.call(request)[0]['isError'])
        self.assertTrue(self.call(fine)[0]['isError'])

if __name__ == '__main__':
    unittest.main()
