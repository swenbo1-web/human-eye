"""Production registration and public empty-request boundary for whole-shape first look."""
from __future__ import annotations

import io
import json
import unittest
from unittest.mock import Mock, patch

from human_eye_plugin import live_spatial_mcp, production_server
from verification.test_live_spatial_mcp import FakeService


def observe(server, arguments):
    return server.handle_jsonrpc_message({
        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {'name': 'human_eye_scene_observe', 'arguments': arguments},
    })['result']


class WholeShapeFirstLookMCPTests(unittest.TestCase):
    def test_only_enabled_empty_observe_adds_read_only_hint(self):
        service = FakeService()
        service._check_request_budget = Mock()
        standard = live_spatial_mcp.LiveSpatialMCPServer(service, 'same-session')
        enabled = live_spatial_mcp.LiveSpatialMCPServer(
            service, 'same-session', whole_shape_first_look=True)
        baseline = observe(standard, {})
        for arguments in (
            {'include_image': False},
            {'focal_id': 'moving', 'reference_id': 'fixed'},
            {'query': {'mode': 'overview'}},
            {'query': {'mode': 'whole_shape_observe'}},
        ):
            with self.subTest(arguments=arguments):
                self.assertEqual(observe(standard, arguments), observe(enabled, arguments))
                self.assertNotIn('whole_shape_first_look', service.calls[-1][2])

        original_observe = service.observe
        first_look = {'status': 'unknown', 'reason': 'subject_ambiguous',
                      'candidates': [], 'execution_authority': False}

        def with_first_look(session_id, **kwargs):
            result = original_observe(session_id, **kwargs)
            if kwargs.get('whole_shape_first_look') is True:
                return {**result, 'whole_shape_first_look': first_look}
            return result

        service.observe = with_first_look
        result = observe(enabled, {})
        self.assertIs(service.calls[-1][2]['whole_shape_first_look'], True)
        self.assertFalse(result['isError'])
        overview = json.loads(result['content'][0]['text'])
        self.assertEqual(next(iter(overview)), 'whole_shape_first_look')
        self.assertEqual(overview.pop('whole_shape_first_look'), first_look)
        self.assertEqual(overview, json.loads(baseline['content'][0]['text']))
        self.assertEqual(result['content'][1:], baseline['content'][1:])
        service._check_request_budget.assert_called_once_with('before_task_publication')

    def test_public_rejects_client_opt_in_and_unrequested_output(self):
        service = FakeService()
        enabled = live_spatial_mcp.LiveSpatialMCPServer(service, whole_shape_first_look=True)
        result = observe(enabled, {'whole_shape_first_look': True})
        self.assertTrue(result['isError'])
        self.assertEqual(service.calls, [])
        service.observation['whole_shape_first_look'] = {'status': 'unknown'}
        result = observe(enabled, {'query': {'mode': 'overview'}})
        self.assertTrue(result['isError'])
        self.assertNotIn('whole_shape_first_look":', result['content'][0]['text'])

    def test_native_first_look_preserves_existing_frame_card_and_png_block(self):
        service = FakeService()
        service._check_request_budget = Mock()
        png = service.observation.pop('routing')['image']
        native = {'reason': 'geometry_resource_limit'}
        service.observation['_native_first_look'] = native
        card = {'image_ref': 'registered-example', 'image_sha256': 'existing'}
        encoded = {'content': [
            {'type': 'text', 'text': json.dumps({'registered_frame_pick': [card], 'status': 'complete'})},
            png,
        ], 'isError': False}
        with patch.object(live_spatial_mcp, '_active_observation_content', return_value=encoded) as content:
            baseline = observe(live_spatial_mcp.LiveSpatialMCPServer(service), {})
            service.observation['whole_shape_first_look'] = {'status': 'unknown', 'candidates': []}
            enabled = live_spatial_mcp.LiveSpatialMCPServer(service, whole_shape_first_look=True)
            result = observe(enabled, {})
        self.assertEqual(content.call_count, 2)
        metadata = json.loads(result['content'][0]['text'])
        self.assertEqual(list(metadata)[:2], ['registered_frame_pick', 'whole_shape_first_look'])
        self.assertEqual(metadata.pop('whole_shape_first_look'), service.observation['whole_shape_first_look'])
        self.assertEqual(metadata, json.loads(baseline['content'][0]['text']))
        self.assertEqual(result['content'][1:], baseline['content'][1:])

    def test_production_opt_in_only_adds_first_look_and_continuation(self):
        service = FakeService()
        enabled_options = {'paired_closeup': True, 'whole_shape_first_look': True}
        with patch.object(production_server, 'resolve_config'), \
                patch.object(production_server, 'construct_live_service', return_value=service), \
                patch.object(live_spatial_mcp, 'run_stdio_mcp_server') as serve:
            self.assertEqual(production_server.main(['--paired-closeup', '--whole-shape-first-look']), 0)
            serve.assert_called_once_with(service, **enabled_options)
        for conflicting in ('--demo', '--spatial-task-only'):
            with self.subTest(conflicting=conflicting), patch('sys.stderr', new_callable=io.StringIO) as error:
                with self.assertRaises(SystemExit) as rejected:
                    production_server.main([conflicting, '--whole-shape-first-look'])
                self.assertEqual(rejected.exception.code, 2)
                self.assertIn('requires the live scene observation tool', error.getvalue())

        tools = []
        request = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}
        for options in ({'paired_closeup': True}, enabled_options):
            outgoing = io.StringIO()
            live_spatial_mcp.run_stdio_mcp_server(
                service, io.StringIO(json.dumps(request) + '\n'), outgoing, **options)
            tools.append(json.loads(outgoing.getvalue())['result']['tools'])
        before = tools[0][0]
        after = tools[1][0]
        description = after.pop('description')
        self.assertIn('whole_shape_first_look', description)
        self.assertIn('continue_from', description)
        after['description'] = before['description']
        schema = after['inputSchema']
        rule = schema['allOf'].pop()
        self.assertEqual(rule['then']['properties']['include_image'], {'const': False})
        self.assertEqual(rule['then']['required'], ['include_image'])
        query = schema['properties']['query']
        self.assertEqual(query['properties'].pop('continue_from'), query['properties']['evidence_ref'])
        mode_rule = query['allOf'][0]
        self.assertEqual(mode_rule['then'].pop('not'), {'required': ['evidence_ref', 'continue_from']})
        self.assertEqual(mode_rule['then']['properties'].pop('continue_from'), {})
        self.assertIs(mode_rule['else']['properties'].pop('continue_from'), False)
        self.assertEqual(tools[0], tools[1])

    def test_continuation_requires_opt_in_reference_and_explicit_no_image(self):
        service = FakeService()
        enabled = live_spatial_mcp.LiveSpatialMCPServer(service, whole_shape_first_look=True)
        standard = live_spatial_mcp.LiveSpatialMCPServer(service)
        reference = 'whole-shape:' + 'a' * 64
        query = {'mode': 'whole_shape_observe', 'continue_from': reference}
        good = {'query': query, 'include_image': False}
        for server, arguments in (
            (standard, good),
            (enabled, {'query': query}),
            (enabled, {**good, 'include_image': True}),
            (enabled, {**good, 'task_instruction': 'Inspect the top edge'}),
            (enabled, {**good, 'query': {**query, 'evidence_ref': reference}}),
            (enabled, {**good, 'query': {**query, 'continue_from': 'a' * 64}}),
        ):
            with self.subTest(arguments=arguments):
                self.assertTrue(observe(server, arguments)['isError'])
        self.assertEqual(service.calls, [])
        service._check_request_budget = Mock()
        service.observation = {'result_kind': 'whole_shape_observe', 'status': 'no_remaining_supported_region',
                               'candidates': [], 'artistic_defect_confirmed': False}
        result = observe(enabled, good)
        self.assertFalse(result['isError'])
        self.assertEqual(service.calls[-1][2]['query'], query)
        self.assertIs(service.calls[-1][2]['whole_shape_first_look'], True)
        self.assertEqual(len(result['content']), 1)
        self.assertEqual(json.loads(result['content'][0]['text']), service.observation)


if __name__ == '__main__':
    unittest.main()
