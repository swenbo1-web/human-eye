"""Registered picks use the public MCP and actual software raster artifacts."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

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


if __name__ == '__main__':
    unittest.main()
