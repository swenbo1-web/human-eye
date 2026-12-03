"""Stock native oblique camera and artifact contracts without starting Blender."""
import ast
import base64
from copy import deepcopy
from hashlib import sha256
from math import sqrt
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from human_eye_plugin.blender_host import BlenderSceneHost
from human_eye_plugin.blender_mcp_host import BlenderMCPHost
from verification.test_blender_mcp_host import ROOT, _reply, _server
from human_eye_plugin import native_appearance as appearance


AXES = [[1., 0., 0.], [0., sqrt(.5), -sqrt(.5)], [0., sqrt(.5), sqrt(.5)]]
SOURCE = dict(object_index=0, source_triangle_index=7, point_world_m=[0., 0., 0.])
CENTER = dict(row=320, column=320, width=640, height=640)


class _Camera:
    def __init__(self, data, name, eye=2):
        self.data = data
        self.name = name
        self.matrix_world = np.eye(4).tolist()
        self.matrix_world[2][3] = eye

    def evaluated_get(self, _):
        return self

    def calc_matrix_camera(self, graph, *, x, y, scale_x, scale_y):
        raise AssertionError('fixture camera override should be used')


class _Data(SimpleNamespace):
    def copy(self):
        clone = _Data(**deepcopy(vars(self)))
        self.owner.append(clone)
        return clone


class _TestHost:
    def __init__(self):
        self.cameras = []
        self.objects = []
        self.links = []
        self.render_calls = 0
        self.revision = 1
        self.light = 'red'
        self.fail_render = False
        self.source_revision = 'mesh'
        self.before_render = None
        camera_data = _Data(type='ORTHO', animation_data=None, ortho_scale=2.4, clip_start=.02, clip_end=5.,
                            shift_x=.03, shift_y=-.04, sensor_fit='AUTO', sensor_width=36., sensor_height=24.,
                            lens=50., dof=SimpleNamespace(use_dof=False))
        camera_data.owner = self.cameras
        self.camera = _Camera(camera_data, 'original camera')
        self.scene = SimpleNamespace(camera=self.camera, collection=SimpleNamespace(objects=SimpleNamespace(
            link=self.links.append)), name='fixture', frame_current=1, frame_subframe=0.,
            view_settings=SimpleNamespace(view_transform='Standard', look='None', exposure=0., gamma=1., use_curve_mapping=False),
            display_settings=SimpleNamespace(display_device='sRGB'),
            sequencer_colorspace_settings=SimpleNamespace(name='sRGB'),
            render=SimpleNamespace(filepath='//original', engine='BLENDER_EEVEE', pixel_aspect_x=1., pixel_aspect_y=1.,
                resolution_x=640, resolution_y=640, resolution_percentage=100, film_transparent=False,
                use_border=False, use_crop_to_border=False,
                image_settings=SimpleNamespace(file_format='PNG', color_mode='RGBA', color_depth='8')))
        self.view_layer = SimpleNamespace(update=lambda: None)
        self.bpy = SimpleNamespace(data=SimpleNamespace(
            cameras=SimpleNamespace(remove=self.remove_camera),
            objects=SimpleNamespace(new=self.create_object, remove=self.remove_object)),
            ops=SimpleNamespace(render=SimpleNamespace(render=self.render)),
            app=SimpleNamespace(driver_namespace={}))
        from threading import RLock
        self._lock = RLock()

    def create_object(self, name, data):
        generated = _Camera(data, name)
        self.objects.append(generated)
        return generated

    def remove_object(self, camera, *, do_unlink):
        if do_unlink:
            self.links.remove(camera)
        self.objects.remove(camera)

    def remove_camera(self, camera, *, do_unlink):
        self.cameras.remove(camera)

    def _main_thread(self):
        return None

    def _depsgraph(self):
        return None

    def _scale(self):
        return 1.

    def render(self, **kw):
        self.render_calls += 1
        self.revision += 1
        if self.before_render:
            self.before_render()
        if self.fail_render:
            raise RuntimeError('renderer aborted')
        Image.new('RGBA', (640,640), self.light).save(self.scene.render.filepath, format='PNG')
        return {'FINISHED'}


def _fixture_capture(host):
    points = [[0., 0., 0.], [0., 0., .7], [.05, 0., 0.]]
    return {'capture_state': dict(instance_id='fixture', epoch=1, revision=host.revision, selection_key='scene'),
            'meshes': [dict(object_id='visible', vertices=points)]}


def _fixture_pose(host, graph, camera, w, h):
    data = camera.data
    span = data.ortho_scale
    return dict(projection='orthographic', size_px=[w,h],
        view_matrix=np.linalg.inv(camera.matrix_world).tolist(), camera_name=camera.name,
        projection_matrix=[[2/span,0.,0.,-2*data.shift_x],
                           [0.,2/span,0.,-2*data.shift_y],
                           [0.,0.,-2/(data.clip_end-data.clip_start),
                            -(data.clip_end+data.clip_start)/(data.clip_end-data.clip_start)],
                           [0.,0.,0.,1.]],
        clip_start_m=data.clip_start, clip_end_m=data.clip_end,
        pixel_center='zero_based_top_left_row_column_pixel_center')


def _fixture_header(host, capture, _):
    return dict(capture_state=capture['capture_state'], source_revision=host.source_revision,
                camera=_fixture_pose(host, None, host.scene.camera, 640, 640), visible_host_ids=['visible'],
                color_mode='RGBA', opacity='opaque_only', engine='BLENDER_EEVEE')


class NativeObliqueStockTests(unittest.TestCase):
    def setUp(self):
        loader = SimpleNamespace(_readonly_checked_module=BlenderSceneHost._readonly_checked_module)
        self.native = BlenderSceneHost._native_appearance_module(loader)
        self.host = _TestHost()
        self.block_side = False
        self.rays = []
        self.original_before = deepcopy(self.host.scene.camera.matrix_world)
        patchers = [
            patch.object(self.native, '_capture', _fixture_capture),
            patch.object(self.native, '_camera_pose', _fixture_pose),
            patch.object(self.native, '_header', _fixture_header),
            patch.object(self.native, '_tree', return_value=('tree','mapping')),
            patch.object(self.native, '_ray_at', self.ray),
            patch.dict(sys.modules, {'mathutils': SimpleNamespace(Matrix=lambda rows: rows)}),
        ]
        for guarded in patchers:
            self.addCleanup(guarded.stop)
            guarded.start()
        self.parent = self.native.render(self.host, self.deadline())
        self.parent_id = self.parent['native_frame_id']

    def ray(self, tree, mapping, pose, rc):
        depth = self.native._project_native(pose, SOURCE['point_world_m'])[1]
        side = pose['camera_name'] != self.host.camera.name
        self.rays.append((side, rc))
        return ({**SOURCE, 'object_index': 1 if side and self.block_side else 0, 'depth_m': depth}, None)

    @staticmethod
    def deadline():
        return time.perf_counter_ns() + 10_000_000_000

    def assert_restored(self):
        self.assertIs(self.host.scene.camera, self.host.camera)
        self.assertEqual(self.host.camera.matrix_world, self.original_before)
        self.assertEqual(self.host.scene.render.filepath, '//original')
        self.assertEqual(self.host.camera.data.ortho_scale, 2.4)
        self.assertEqual((self.host.links, self.host.objects, self.host.cameras), ([], [], []))

    def oblique(self, axes=AXES, source=SOURCE):
        return self.native.render_oblique(self.host, self.parent_id, CENTER, axes, source, self.deadline())

    def test_pixel_and_continuous_oblique_are_bound_to_actual_rgba_in_fresh_render(self):
        value = self.oblique()
        self.assertEqual(value['render_attempts'], 1)
        self.assertEqual(self.host.render_calls, 2)
        self.assertEqual(len(self.rays), 3)
        self.assertFalse(self.rays[0][0])
        self.assertTrue(all(ray[0] for ray in self.rays[1:]))
        proof = value['same_surface']
        self.assertEqual(proof['pixel'], CENTER)
        self.assertTrue(all(abs(float(i) - 320) < 1e-10 for i in proof['continuous_pixel_rc']))
        self.assertAlmostEqual(proof['angle_degrees'], 45.)
        self.assertEqual(value['binding']['color_mode'], 'RGBA')
        self.assertEqual(value['parent_binding']['camera'], self.parent['binding']['camera'])
        raw = base64.b64decode(value['image_base64'], validate=True)
        self.assertEqual(sha256(raw).hexdigest(), value['image_sha256'])
        self.assertEqual(value['reproduction']['camera']['type'], 'ORTHO')
        self.assertAlmostEqual(value['reproduction']['camera']['ortho_scale'], .8)
        self.assertGreater(value['reproduction']['complete_depth']['nearest_world_depth_m'],
                           value['binding']['camera']['clip_start_m'])
        self.assert_restored()
        self.assertEqual(self.native.pick(self.host, value['native_frame_id'], CENTER, self.deadline())['hit']
                         ['source_triangle_index'], SOURCE['source_triangle_index'])

    def test_same_geometry_different_lighting_is_never_a_cached_old_original(self):
        old = self.oblique()
        self.host.light = 'blue'
        new = self.oblique()
        self.assertNotEqual(old['image_sha256'], new['image_sha256'])
        self.assertNotEqual(old['native_frame_id'], new['native_frame_id'])
        self.assertEqual(self.host.render_calls, 3)
        self.assert_restored()

    def test_obstructed_depth_keeps_original_and_creates_no_photo(self):
        self.block_side = True
        value = self.oblique()
        self.assertEqual(value['oblique_error'], 'native_oblique_same_front_surface_unproved')
        self.assertEqual(value['render_attempts'], 0)
        self.assertEqual(self.host.render_calls, 1)
        self.assertNotIn('image_base64', value)
        self.assert_restored()

    def test_technical_failure_restores_camera_and_consumes_exactly_one_render(self):
        self.host.fail_render = True
        value = self.oblique()
        self.assertEqual(value['oblique_error'], 'native_oblique_render_failed')
        self.assertEqual(value['render_attempts'], 1)
        self.assertTrue(value['render_restored'])
        self.assertNotIn('native_frame_id', value)
        self.assert_restored()
        self.host.fail_render = False
        self.assertIn('native_frame_id', self.oblique())
        self.assert_restored()


    def test_deadline_after_real_render_call_restores_and_issues_no_image(self):
        original_checkpoint = self.native.checkpoint

        def between_render_and_publication(deadline):
            if self.host.render_calls > 1 and self.host.scene.camera is not self.host.camera:
                raise ValueError('native_appearance_deadline')
            original_checkpoint(deadline)

        with patch.object(self.native, 'checkpoint', between_render_and_publication):
            reply = self.oblique()
        self.assertEqual(reply['oblique_error'], 'native_appearance_deadline')
        self.assertEqual(reply['render_attempts'], 1)
        self.assertNotIn('image_base64', reply)
        self.assert_restored()
        self.assertIn('image_base64', self.oblique())

    def test_actual_transport_sends_bounded_native_oblique_parameters(self):
        with _server(lambda request: _reply(request, {'echo': request['params']})) as (port, observed):
            host = BlenderMCPHost(ROOT, port=port)
            params = dict(native_frame_id=self.parent_id, pixel=CENTER, camera_axes=AXES, source=SOURCE,
                          deadline_ns=self.deadline())
            with host.observation_transaction():
                reply = host.render_native_oblique(**params)
            self.assertEqual(reply['echo'], params)
            self.assertEqual(len(observed), 1)
            command, outbound = observed[0]
            self.assertEqual(outbound['command'], 'render_native_oblique')
            ast.parse(command['params']['code'])
            host.close()

    def test_input_range_wrong_triangle_and_stale_source_do_not_reach_renderer(self):
        with self.assertRaisesRegex(ValueError, 'angle_out_of_scope'):
            self.oblique(axes=np.eye(3).tolist())
        with self.assertRaisesRegex(ValueError, 'prior_front_surface_unproved'):
            self.oblique(source={**SOURCE, 'source_triangle_index':8})
        self.host.source_revision = 'changed'
        with self.assertRaisesRegex(ValueError, 'current_source_mismatch'):
            self.oblique()
        self.assertEqual(self.host.render_calls, 1)
        self.assert_restored()

    def test_rejects_clipping_even_when_local_center_points_fit(self):
        base = self.parent['binding']['camera']
        with self.assertRaisesRegex(ValueError, 'complete_depth_unproved'):
            appearance._complete_depth(base, [[10., 10., 10.], [0., 0., 0.]])


if __name__ == '__main__':
    unittest.main()
