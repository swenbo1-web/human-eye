"""Same-call native originals keep the existing analytical observation contract."""
import base64
import copy
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from human_eye_plugin.blender_process import HostRemoteError, HostTransportError
from human_eye_plugin.live_service import LiveSpatialService, RequestBudgetError
from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
from verification.test_directed_observation_focus import Capture, set_display


class DenseSceneFirstLookTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        config = Path(folder.name) / 'config.json'
        config.write_text(json.dumps(dict(schema_version='1.0', enabled=True, project_root=folder.name,
                                          state_file='state.json', audit_file='audit.jsonl')))
        self.host = Capture()
        self.host.data['meshes'][0]['mark_label'] = '#B0001'
        self.host.apply_transform = lambda *_args, **_kwargs: self.fail('read-only observation tried to mutate')
        self.host.render_native_appearance = self.render
        self.host.pick_native_appearance = self.pick
        self.service = LiveSpatialService(config, host=self.host)
        self.server = LiveSpatialMCPServer(self.service, default_session_id='first-look')
        self.rendered = 0
        self.picked = 0
        self.header = None
        stream = BytesIO()
        ancillary = PngImagePlugin.PngInfo()
        ancillary.add_text('Software', 'Blender')
        Image.new('RGB', (80, 60), 'gray').save(stream, format='PNG', pnginfo=ancillary)
        self.png = stream.getvalue()

    def render(self, deadline):
        self.rendered += 1
        data = self.host.data
        before = copy.deepcopy(data['capture_state'])
        # Like the actual renderer, advance the resident serial without
        # mutating the source scene or changing the active display domain.
        data['capture_state']['revision'] += 1
        self.header = dict(capture_state=copy.deepcopy(data['capture_state']),
                           source_revision=data['revision'], host_identity=copy.deepcopy(data['host_identity']),
                           display_sha256=data['display_snapshot']['sha256'],
                           visible_host_ids=[mesh['object_id'] for mesh in data['meshes']], opacity='opaque_only',
                           camera=dict(projection='orthographic', size_px=[80, 60],
                                       pixel_center='zero_based_top_left_row_column_pixel_center'))
        return dict(binding=self.header, native_frame_id=f'{self.rendered:032x}',
                    image_base64=base64.b64encode(self.png).decode(), image_sha256=hashlib.sha256(self.png).hexdigest(),
                    render_restored=True, capture_state_before=before, render_elapsed_ns=10)

    def pick(self, frame_id, pixel, deadline):
        self.picked += 1
        hit = dict(object_index=0, source_triangle_index=0, depth_m=2.0,
                   point_world_m=self.host.data['meshes'][0]['vertices'][0]) if pixel['row'] else None
        return dict(native_frame_id=frame_id, binding=self.header, hit=hit,
                    reason='background_pixel', bvh_builds=0, ray_elapsed_ns=1)

    def request(self, **args):
        reply = self.server.handle_jsonrpc_message(dict(jsonrpc='2.0', id=1, method='tools/call',
                params=dict(name='human_eye_scene_observe', arguments=args)))['result']
        return reply, json.loads(reply['content'][0]['text'])

    def pair(self):
        data = self.host.data
        first = data['meshes'][0]
        first['is_focal_target'] = True
        second = {**first, 'object_id': 'other', 'name': 'Reference', 'mark_label': '#B0002', 'is_focal_target': False,
                  'vertices': [[x, y, z+5] for x, y, z in first['vertices']]}
        data['meshes'].append(second)
        data['host_identity']['object_instances']['other'] = '102'
        set_display(data)

    def assert_original(self, reply, body, reason):
        self.assertFalse(reply['isError'], body)
        visual = body['native_first_look']
        self.assertEqual(visual['reason'], reason)
        self.assertEqual(visual['status'], 'complete')
        self.assertFalse(visual['execution_authority'])
        self.assertTrue(visual['read_only'])
        self.assertEqual(visual['work']['raster_attempts'], 1)
        self.assertEqual(visual['work']['NPZ_bytes'], 0)
        self.assertEqual(len(reply['content']), 2)
        self.assertEqual(base64.b64decode(reply['content'][1]['data']), self.png)
        self.assertEqual(Path(visual['frames'][0]['image_path']).read_bytes(), self.png)
        card, = body['registered_frame_pick']
        self.assertEqual(card['native_content_block_index'], 1)
        self.assertEqual((card['width'], card['height']), (80, 60))
        return card

    def test_overview_work_limit_publishes_one_native_original_and_registered_pick(self):
        with patch('human_eye_plugin.scene_rendering.MAX_MESH_SCAN_ROWS', 1):
            reply, body = self.request()
        self.assertEqual(body['status'], 'overview')
        self.assertEqual(body['query_result']['status'], 'complete')
        self.assertEqual(body['reason_codes'], ['scene_overview_pair_required'])
        self.assertEqual(body['visual_delivery']['status'], 'unavailable')
        self.assertEqual(body['action_eligibility']['status'], 'not_evaluated')
        card = self.assert_original(reply, body, 'overview_render_work_limit')
        count = self.host.calls
        for row, status in ((4, 'observed'), (0, 'unknown')):
            pick, point = self.request(query=dict(mode='registered_frame_pick', frame=card['frame'],
                pixel=dict(row=row, column=8, width=80, height=60)))
            self.assertFalse(pick['isError'], point)
            self.assertEqual(point['status'], status)
            self.assertEqual(point['work']['raster_attempts'], 0)
            self.assertEqual(point['region_ref'] is not None, status == 'observed')
        self.assertEqual((self.rendered, self.picked, self.host.calls), (1, 2, count))

    def test_whole_shape_scan_uses_the_verified_post_render_capture(self):
        self.host.data['capture_state']['selection_key'] = hashlib.sha256(b'["scene"]').hexdigest()
        scans = []

        def scan(*, deadline_ns, expected_source):
            scans.append(expected_source)
            current = self.host.data
            if expected_source['capture_state'] != current['capture_state']:
                raise ValueError('whole_shape_first_look_scene_changed')
            return dict(
                status='unknown', reason='principal_whole_subject_ambiguous', candidates=[],
                binding=dict(capture_state={**current['capture_state'], 'selection_key': 'whole_shape'},
                             scope='whole_shape_visible_meshes',
                             document_epoch=current['host_identity']['document_epoch'],
                             display_sha256=current['display_snapshot']['sha256']),
                _first_look_source=expected_source,
                _first_look_regions_sha256=hashlib.sha256(b'[]').hexdigest())

        self.host.whole_shape_observe = scan
        self.server = LiveSpatialMCPServer(self.service, default_session_id='first-look',
                                           whole_shape_first_look=True)
        with patch('human_eye_plugin.scene_rendering.MAX_MESH_SCAN_ROWS', 1):
            reply, body = self.request()
        card = self.assert_original(reply, body, 'overview_render_work_limit')
        anchor, = scans
        self.assertEqual(anchor['capture_state'], self.header['capture_state'])
        self.assertEqual(anchor['capture_state']['revision'], 2)
        self.assertEqual(body['whole_shape_first_look']['reason'], 'principal_whole_subject_ambiguous')
        self.assertEqual(self.host.calls, 2)

        pick, point = self.request(query=dict(mode='registered_frame_pick', frame=card['frame'],
            pixel=dict(row=4, column=8, width=80, height=60)))
        self.assertFalse(pick['isError'], point)
        self.assertEqual(point['status'], 'observed')

    def test_grid_refusals_preserve_current_native_frame_and_pick(self):
        self.host.data['capture_state']['selection_key'] = hashlib.sha256(b'["scene"]').hexdigest()
        self.server = LiveSpatialMCPServer(self.service, default_session_id='first-look',
                                           whole_shape_first_look=True)

        for reason in ('unusually_wide_subject_outside_registered_scan_budget',
                       'whole_shape_grid_budget', 'whole_shape_grid_precision_unavailable'):
            with self.subTest(reason=reason):
                def scan(**_kwargs):
                    raise HostRemoteError(dict(type='ValueError', message=reason, mutation_uncertain=False))

                self.host.whole_shape_observe = scan
                captures = self.host.calls
                with patch('human_eye_plugin.scene_rendering.MAX_MESH_SCAN_ROWS', 1):
                    reply, body = self.request()
                card = self.assert_original(reply, body, 'overview_render_work_limit')
                self.assertEqual(self.host.calls - captures, 3)
                self.assertEqual(body['action_eligibility']['status'], 'not_evaluated')
                self.assertEqual(body['whole_shape_first_look']['status'], 'unknown')
                self.assertEqual(body['whole_shape_first_look']['reason'], reason)
                self.assertEqual(body['whole_shape_first_look']['candidates'], [])
                pick, point = self.request(query=dict(mode='registered_frame_pick', frame=card['frame'],
                    pixel=dict(row=4, column=8, width=80, height=60)))
                self.assertFalse(pick['isError'], point)
                self.assertEqual(point['status'], 'observed')

    def test_grid_refusal_does_not_offer_an_unproved_native_frame(self):
        self.host.data['capture_state']['selection_key'] = hashlib.sha256(b'["scene"]').hexdigest()
        self.server = LiveSpatialMCPServer(self.service, default_session_id='first-look',
                                           whole_shape_first_look=True)
        for mode in ('display', 'geometry', 'unclassified', 'uncertain'):
            with self.subTest(mode=mode):
                def scan(**_kwargs):
                    if mode == 'display':
                        set_display(self.host.data, visible=False)
                    elif mode == 'geometry':
                        self.host.data['meshes'][0]['vertices'][0][0] += .25
                    raise HostRemoteError(dict(type='ValueError', mutation_uncertain=mode == 'uncertain',
                        message='unrelated numerical failure' if mode == 'unclassified' else 'whole_shape_grid_budget'))

                original = copy.deepcopy(self.host.data)
                self.host.whole_shape_observe = scan
                with patch('human_eye_plugin.scene_rendering.MAX_MESH_SCAN_ROWS', 1):
                    reply, body = self.request()
                self.host.data = original
                self.assertTrue(reply['isError'])
                self.assertNotIn('registered_frame_pick', body)
                self.assertEqual(len(reply['content']), 1)
                if mode in ('display', 'geometry'):
                    self.assertEqual(body['error'], 'whole_shape_first_look_scene_changed')

    def test_implicit_pair_block_preserves_analysis_and_action_refusal(self):
        self.pair()
        with patch('human_eye_plugin.geometry_safety.MAX_DENSE_ELEMENTS', 1):
            reply, body = self.request()
        self.assertEqual(body['status'], 'blocked')
        self.assertEqual(body['observation_status'], 'unavailable')
        self.assertEqual(body['routing']['route'], 'blocked')
        self.assertEqual(body['reason_codes'], ['geometry_resource_limit'])
        self.assertFalse(body['routing']['geometry_work_budget']['within_budget'])
        self.assertIsNone(body['query_result'])
        self.assertEqual(body['action_eligibility']['status'], 'blocked')
        self.assertFalse(body['action_eligibility']['execution_authority'])
        self.assert_original(reply, body, 'geometry_resource_limit')

    def test_explicit_intent_text_only_and_configured_requests_skip_fallback(self):
        with patch('human_eye_plugin.scene_rendering.MAX_MESH_SCAN_ROWS', 1):
            for args in ({'include_image': False}, {'query': {'mode': 'overview'}},
                         {'focal_id': 'host-panel'}, {'task_instruction': 'unresolved measurement'}):
                with self.subTest(args=args):
                    reply, body = self.request(**args)
                    self.assertNotIn('native_first_look', body)
                    self.assertEqual(len(reply['content']), 1)
            self.service.config['focal_name'] = 'Box'
            self.assertNotIn('native_first_look', self.request()[1])
        self.assertEqual(self.rendered, 0)

    def test_existing_render_and_unclassified_numeric_omission_skip_fallback(self):
        reply, body = self.request()
        self.assertEqual(len(reply['content']), 2)
        self.assertNotIn('native_first_look', body)
        self.assertNotIn('registered_frame_pick', body)
        with patch('human_eye_plugin.live_service.render_scene_canvas',
                   side_effect=ValueError('Rendering resource budget exceeded; geometry must not be silently simplified')):
            reply, body = self.request()
        self.assertEqual(len(reply['content']), 1)
        self.assertNotIn('native_first_look', body)
        self.assertEqual(self.rendered, 0)

    def test_unavailable_native_domains_do_not_alter_old_block(self):
        self.pair()
        for fault in (None, ValueError('native_appearance_orthographic_rgb_camera_required'),
                      HostRemoteError(dict(type='ValueError', message='native_appearance_opacity_unproved',
                                           mutation_uncertain=False))):
            with self.subTest(fault=fault):
                self.host.render_native_appearance = None if fault is None else self.fail_native(fault)
                with patch('human_eye_plugin.geometry_safety.MAX_DENSE_ELEMENTS', 1):
                    reply, body = self.request()
                self.assertTrue(reply['isError'])
                self.assertEqual(body['reason_codes'], ['geometry_resource_limit'])
                self.assertNotIn('registered_frame_pick', body)
                self.assertEqual(len(reply['content']), 1)

    @staticmethod
    def fail_native(error):
        def fail(_deadline):
            raise error
        return fail

    def test_unknown_host_and_deadline_errors_are_not_successes(self):
        self.pair()
        for fault in (ValueError('numerical failure'), HostTransportError('broken host response'),
                      RequestBudgetError('expired', 'native-render')):
            with self.subTest(fault=fault):
                self.host.render_native_appearance = self.fail_native(fault)
                with patch('human_eye_plugin.geometry_safety.MAX_DENSE_ELEMENTS', 1):
                    reply, body = self.request()
                self.assertTrue(reply['isError'])
                self.assertNotIn('registered_frame_pick', body)
                self.assertEqual(len(reply['content']), 1)
                self.assertIn(str(fault), body['error'])

    def test_malformed_native_original_and_disabled_service_do_not_offer_a_card(self):
        def bad_original(deadline):
            return {**self.render(deadline), 'image_sha256': '0' * 64}

        self.host.render_native_appearance = bad_original
        with patch('human_eye_plugin.scene_rendering.MAX_MESH_SCAN_ROWS', 1):
            reply, body = self.request()
            self.assertTrue(reply['isError'])
            self.assertEqual(body['error'], 'native_appearance_png_mismatch')
            self.assertEqual(len(reply['content']), 1)
            self.assertNotIn('registered_frame_pick', body)
            self.service.config['enabled'] = False
            disabled, body = self.request()
            self.assertTrue(disabled['isError'])
            self.assertEqual(body['status'], 'disabled')
            self.assertNotIn('registered_frame_pick', body)
        self.assertEqual(self.rendered, 1)

    def test_changed_source_during_native_first_look_never_issues_token(self):
        original = copy.deepcopy(self.host.data)
        for change in ('display', 'epoch', 'geometry', 'document', 'same_name_instance'):
            with self.subTest(change=change):
                self.host.data = copy.deepcopy(original)

                def moved(deadline):
                    if change == 'display':
                        set_display(self.host.data, visible=False)
                    elif change == 'epoch':
                        self.host.data['capture_state']['epoch'] += 1
                    elif change == 'geometry':
                        self.host.data['meshes'][0]['vertices'][0][0] += .25
                    elif change == 'document':
                        self.host.data['host_identity']['document_epoch'] = 'b' * 64
                    else:
                        self.host.data['host_identity']['object_instances']['host-panel'] = '108'
                        set_display(self.host.data)
                    return self.render(deadline)

                self.host.render_native_appearance = moved
                with patch('human_eye_plugin.scene_rendering.MAX_MESH_SCAN_ROWS', 1):
                    reply, body = self.request()
                self.assertFalse(reply['isError'], body)
                self.assertEqual(body['status'], 'overview')
                self.assertNotIn('registered_frame_pick', body)
                self.assertNotIn('native_first_look', body)
                self.assertEqual(len(reply['content']), 1)


if __name__ == '__main__':
    unittest.main()
