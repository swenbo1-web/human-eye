"""Native context camera and restoration contracts without starting Blender."""
from pathlib import Path
import struct
import time
from types import SimpleNamespace
import unittest

from human_eye_plugin.blender_host import BlenderSceneHost
from human_eye_plugin.native_appearance import native_context_window
from verification.test_native_appearance_sequencer import Host


def address(row, column, width=600, height=600):
    return dict(row=row, column=column, width=width, height=height)


class ContextHost(Host):
    def __init__(self):
        super().__init__()
        self.scene.render.resolution_x = self.scene.render.resolution_y = 600
        camera = self.scene.camera
        self.camera_data = camera.data
        self.camera_data.ortho_scale = 2.4
        self.camera_data.shift_x = 0.03
        self.camera_data.shift_y = -0.04
        self.camera_data.animation_data = None
        camera.calc_matrix_camera = self.camera_projection
        self._revision = 0
        self._residency.token = lambda selection: dict(instance_id='fixture', epoch=1,
            revision=self._revision, selection_key=selection)

    def camera_projection(self, graph, *, x, y, scale_x, scale_y):
        size = self.camera_data.ortho_scale
        return [[2 / size, 0, 0, -2 * self.camera_data.shift_x],
                [0, 2 / size, 0, -2 * self.camera_data.shift_y],
                [0, 0, -0.4, -1.04],
                [0, 0, 0, 1]]

    def render(self, **kwargs):
        self.render_calls += 1
        self._revision += 1
        self.before_render()
        size = self.scene.render.resolution_x, self.scene.render.resolution_y
        Path(self.scene.render.filepath).write_bytes(
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR' + struct.pack('>II', *size)
        )
        return {'FINISHED'}


class NativeContextHostTests(unittest.TestCase):
    def setUp(self):
        loader = SimpleNamespace(_readonly_checked_module=BlenderSceneHost._readonly_checked_module)
        self.native = BlenderSceneHost._native_appearance_module(loader)
        self.host = ContextHost()
        self.parent = self.native.render(self.host, self.deadline())
        self.parent_id = self.parent['native_frame_id']

    @staticmethod
    def deadline():
        return time.perf_counter_ns() + 10_000_000_000

    def assert_restored(self):
        data = self.host.camera_data
        self.assertEqual((data.ortho_scale, data.shift_x, data.shift_y), (2.4, 0.03, -0.04))
        self.assertEqual(self.host.scene.render.filepath, '//original/')

    def test_real_canvas_window_geometry(self):
        self.assertEqual(native_context_window(address(0, 598)),
                         dict(top=0, left=400, width=200, height=200))
        self.assertEqual(native_context_window(address(240, 397, 640, 480)),
                         dict(top=161, left=291, width=212, height=159))
        with self.assertRaisesRegex(ValueError, 'canvas_unsupported'):
            native_context_window(address(1, 1, 4, 3))

    def test_context_allows_both_registered_views_after_restore(self):
        def verify_during_render():
            self.assertAlmostEqual(self.host.camera_data.ortho_scale, 2.4 / 3)
            self.assertNotEqual(self.host.scene.render.filepath, '//original/')

        self.host.before_render = verify_during_render
        child = self.native.render_context(self.host, self.parent_id, address(45, 589), self.deadline())
        self.assertEqual(child['parent_native_frame_id'], self.parent_id)
        self.assertEqual(child['parent_window'], dict(top=0, left=400, width=200, height=200))
        self.assertEqual(child['capture_state_before'], self.parent['binding']['capture_state'])
        self.assertEqual(child['parent_binding']['capture_state'], child['binding']['capture_state'])
        self.assertNotEqual(child['capture_state_before'], child['binding']['capture_state'])
        parent = child['parent_binding']['camera']
        pose = child['binding']['camera']
        for key in ('view_matrix', 'clip_start_m', 'clip_end_m', 'size_px'):
            self.assertEqual(parent[key], pose[key])
        # A child center maps to the declared continuous parent address,
        # including both axes at the clamped image edges.
        for row, col in ((0, 0), (599, 599), (280, 371)):
            for axis, coord, origin, sign in ((0, col, 400, 1), (1, row, 0, -1)):
                child_proj = pose['projection_matrix'][axis]
                world = (sign * (2 * (coord + 0.5) / 600 - 1) - child_proj[3]) / child_proj[axis]
                parent_proj = parent['projection_matrix'][axis]
                parent_ndc = parent_proj[axis] * world + parent_proj[3]
                self.assertAlmostEqual(600 * (1 + sign * parent_ndc) / 2 - 0.5,
                                       origin + (coord + 0.5) / 3 - 0.5, places=10)
        self.assert_restored()
        for identity in (self.parent_id, child['native_frame_id']):
            with self.assertRaisesRegex(ValueError, 'pixel_invalid'):
                self.native.pick(self.host, identity, {}, self.deadline())

    def test_failed_render_restores_parent_and_does_not_issue_child(self):
        def fail():
            raise RuntimeError('renderer aborted')

        self.host.before_render = fail
        receipt = self.native.render_context(self.host, self.parent_id, address(300, 300), self.deadline())
        self.assertEqual(receipt['context_error'], 'native_appearance_context_failed')
        self.assertEqual(self.parent['binding']['camera'], receipt['parent_binding']['camera'])
        self.assertNotEqual(receipt['capture_state_before'], receipt['parent_binding']['capture_state'])
        self.assertNotIn('native_frame_id', receipt)
        self.assertNotIn('image_base64', receipt)
        self.assert_restored()
        with self.assertRaisesRegex(ValueError, 'pixel_invalid'):
            self.native.pick(self.host, self.parent_id, {}, self.deadline())
        self.host.before_render = lambda: None
        self.assertIn('native_frame_id',
                      self.native.render_context(self.host, self.parent_id, address(300, 300), self.deadline()))

    def test_stale_parent_refused_without_rendering(self):
        self.host.source_revision = 'changed-source'
        with self.assertRaisesRegex(ValueError, 'current_source_mismatch'):
            self.native.render_context(self.host, self.parent_id, address(300, 300), self.deadline())
        self.assertEqual(self.host.render_calls, 1)
        self.assert_restored()


if __name__ == '__main__':
    unittest.main()
