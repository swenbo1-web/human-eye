"""Exercise the private serialized and parsed nearest paths against their public copying APIs."""
from copy import deepcopy
import json
import unittest

from human_eye_plugin.scene_residency import SceneDeltaDecoder
from verification.test_m4_capture_001 import capture
from verification.test_source_region_display_host import display_fixture


class NearestOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.host, self.objects = display_fixture(resident=True)
        self.addCleanup(self.host.close_residency)

    def test_writer_has_identical_bytes_and_public_delta_stays_detached(self):
        original = capture(self.host)
        decoder = SceneDeltaDecoder()
        for known in (None, 'warm'):
            if known == 'warm':
                known = decoder.baseline()
            public = self.host.capture_delta(original, known)
            expected = json.dumps(dict(protocol_version='1.0', id='example', result=public),
                                  ensure_ascii=True, allow_nan=False, separators=(',', ':'))
            wire = self.host._nearest_delta_json(original, known, 'example')
            self.assertEqual(wire, expected)
            public['capture']['coverage'].clear()
            public['capture']['capture']['meshes'].clear()
            taken = decoder._decode(json.loads(wire)['result'], owned_payload=True)
            self.assertEqual(taken, original)
            taken['coverage'].clear()
            taken['capture']['capture_state']['epoch'] = -1
            taken['capture']['meshes'][0]['vertices'][0][0] += 55
            self.assertEqual(self.host._nearest_delta_json(original, known, 'example'), expected)
        self.assertEqual(capture(self.host), original)

    def test_failed_owned_delta_does_not_commit_or_damage_previous_geometries(self):
        original = capture(self.host)
        decoder = SceneDeltaDecoder()
        decoder.apply(self.host.capture_delta(original))
        known = decoder.baseline()
        packet = self.host.capture_delta(original, known)
        before = deepcopy(packet)
        public = decoder.apply(packet)
        public['coverage'].clear()
        self.assertEqual(packet, before)
        broken = deepcopy(packet)
        broken['capture']['capture']['meshes'][-1]['_scene_resource']['revision'] += 1
        with self.assertRaisesRegex(ValueError, 'missing_resource'):
            decoder._decode(broken, owned_payload=True)
        self.assertEqual(decoder.baseline(), known)
        self.assertEqual(decoder.apply(packet), original)

    def test_writer_handles_unbound_capture_and_changed_display(self):
        scene = dict(capture=dict(meshes=[], metadata={'name':'\N{SNOWMAN}'}))
        text = self.host._nearest_delta_json(scene, None, 'id')
        self.assertEqual(json.loads(text)['result'], scene)
        first = capture(self.host)
        self.objects[0].effective_visible = False
        changed = capture(self.host)
        self.assertEqual(first['capture']['revision'], changed['capture']['revision'])
        packet = json.loads(self.host._nearest_delta_json(changed, None, 'id'))['result']
        self.assertEqual(SceneDeltaDecoder()._decode(packet, owned_payload=True), changed)
        self.assertNotEqual(changed['capture']['display_snapshot'], first['capture']['display_snapshot'])
