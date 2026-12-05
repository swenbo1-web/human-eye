"""Validate native color domains and opaque PNG evidence through the stock source loader."""
import base64
from io import BytesIO
import struct
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

from PIL import Image

from human_eye_plugin.blender_host import BlenderSceneHost
from verification.test_native_context_host import address, ContextHost


_REASON = 'native_appearance_rgba_opaque_png_required'


def chunk(kind, data=b''):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))


def rgba_png(size, encoded, *, interlace=0, before_data=b'', after_data=b''):
    header = struct.pack('>IIBBBBB', *size, 8, 6, 0, 0, interlace)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + before_data
            + chunk(b'IDAT', encoded) + after_data + chunk(b'IEND'))


def encoded_rows(rows, filters):
    """PNG encode a small varied RGBA fixture without using the stock verifier."""
    above = bytes(len(rows[0]))
    output = bytearray()
    for row, filter_type in zip(rows, filters, strict=True):
        output.append(filter_type)
        for i, sample in enumerate(row):
            left = row[i - 4] if i >= 4 else 0
            up = above[i]
            ul = above[i - 4] if i >= 4 else 0
            p = left + up - ul
            paeth = min((left, up, ul), key=lambda v: abs(p - v))
            predictor = (0, left, up, (left + up) // 2, paeth)[filter_type]
            output.append((sample - predictor) % 256)
        above = row
    return bytes(output)


class MaterialHost(ContextHost):
    def __init__(self):
        super().__init__()
        settings = self.scene.render
        settings.resolution_x = settings.resolution_y = 12
        settings.image_settings.color_mode = 'RGBA'
        self.opacity = SimpleNamespace(is_linked=False, default_value=1.)
        self.transmission = SimpleNamespace(is_linked=False, default_value=0.)
        shader = SimpleNamespace(mute=False, type='BSDF_PRINCIPLED',
                                 inputs={'Alpha': self.opacity, 'Transmission Weight': self.transmission})
        link = SimpleNamespace(is_valid=True, is_muted=False, from_node=shader)
        output = SimpleNamespace(type='OUTPUT_MATERIAL', is_active_output=True, target='ALL',
            inputs={'Surface': SimpleNamespace(links=[link]), 'Volume': SimpleNamespace(is_linked=False),
                    'Displacement': SimpleNamespace(is_linked=False)})
        mat = SimpleNamespace(name='material', use_backface_culling=False, use_nodes=True,
                              node_tree=SimpleNamespace(nodes=[output]))
        self.mesh = SimpleNamespace(name='mesh', type='MESH', hide_render=False, visible_camera=True,
                                    is_holdout=False, is_shadow_catcher=False, modifiers=[], particle_systems=[],
                                    material_slots=[SimpleNamespace(material=mat)])
        self.scene.objects = [self.mesh]
        self.view_layer.layer_collection.collection.objects = self.scene.objects

    def _objects(self, graph):
        return self.scene.objects

    @staticmethod
    def object_id(obj):
        return obj.name

    def _capture(self, *, _resident):
        capture = super()._capture(_resident=_resident)
        capture['meshes'] = [dict(object_id='mesh', faces=[(0, 1, 2)], vertices=[(0, 0, 0), (1, 0, 0), (0, 1, 0)])]
        capture['display_snapshot']['objects'] = [dict(host_id='mesh', visible_get=True)]
        return capture


class NativeAppearanceRgbaTests(unittest.TestCase):
    def setUp(self):
        loader = SimpleNamespace(_readonly_checked_module=BlenderSceneHost._readonly_checked_module)
        self.native = BlenderSceneHost._native_appearance_module(loader)
        self.host = MaterialHost()

    @staticmethod
    def deadline():
        return time.perf_counter_ns() + 10_000_000_000

    def test_png_filters_preserve_opaque_alpha_and_reject_a_single_nonfull_sample(self):
        rows = [bytes(value for j in range(4) for value in (13 * i, 43 * j, 5 * (i + j), 255))
                for i in range(5)]
        for first_filter in range(5):
            filters = [(j + first_filter) % 5 for j in range(5)]
            png = rgba_png((4, 5), zlib.compress(encoded_rows(rows, filters)))
            self.assertIsNone(self.native.verify_native_png(png, (4, 5), 'RGBA'))
            with Image.open(BytesIO(png)) as reference:
                self.assertEqual(reference.getchannel('A').getextrema(), (255, 255))
            damaged = [*rows[:2], rows[2][:-1] + b'\xfe', *rows[3:]]
            png = rgba_png((4, 5), zlib.compress(encoded_rows(damaged, filters)))
            with self.subTest(filters=filters), self.assertRaisesRegex(ValueError, _REASON):
                self.native.verify_native_png(png, (4, 5), 'RGBA')

    def test_false_format_interlace_crc_inflation_and_trailing_data_are_rejected(self):
        scanlines = (b'\x00' + b'\x01\x02\x03\xff' * 2) * 2
        good = rgba_png((2, 2), zlib.compress(scanlines))
        bad_idat = bytearray(good)
        bad_idat[43] ^= 1
        for png in (good[:-1], good + b'0', bad_idat,
                    rgba_png((2, 2), zlib.compress(scanlines), interlace=1),
                    rgba_png((2, 2), zlib.compress(scanlines + b'0' * 1000)),
                    rgba_png((2, 2), zlib.compress(scanlines) + zlib.compress(b'0')),
                    rgba_png((2, 2), zlib.compress(scanlines), before_data=chunk(b'acTL', bytes(8))),
                    rgba_png((2, 2), zlib.compress(scanlines), after_data=chunk(b'tRNS'))):
            with self.subTest(png=png[:50]), self.assertRaisesRegex(ValueError, _REASON):
                self.native.verify_native_png(png, (2, 2), 'RGBA')
        with self.assertRaisesRegex(ValueError, 'native_appearance_original_png_unavailable'):
            self.native.verify_native_png(good, (2, 2), 'RGB')

    def test_original_and_context_keep_rgba_and_user_settings(self):
        parent = self.native.render(self.host, self.deadline())
        child = self.native.render_context(self.host, parent['native_frame_id'],
                                           address(7, 6, 12, 12), self.deadline())
        self.assertNotEqual(parent['native_frame_id'], child['native_frame_id'])
        for issuance in (parent, child):
            self.assertEqual(issuance['binding']['color_mode'], 'RGBA')
            raw = base64.b64decode(issuance['image_base64'])
            with Image.open(BytesIO(raw)) as image:
                self.assertEqual((image.mode, image.size), ('RGBA', (12, 12)))
            with self.assertRaisesRegex(ValueError, 'native_appearance_pixel_invalid'):
                self.native.pick(self.host, issuance['native_frame_id'], {}, self.deadline())
        settings = self.host.scene.render
        self.assertEqual((settings.image_settings.color_mode, settings.filepath), ('RGBA', '//original/'))
        self.assertEqual(self.host.camera_data.ortho_scale, 2.4)

    def test_composited_full_alpha_does_not_authorize_materials_or_pipeline(self):
        # This renderer would produce 255 for every alpha over the background.
        for socket, field, bad in ((self.host.opacity, 'default_value', .6),
                                   (self.host.opacity, 'is_linked', True),
                                   (self.host.transmission, 'default_value', .1)):
            old = getattr(socket, field)
            setattr(socket, field, bad)
            with self.assertRaisesRegex(ValueError, 'native_appearance_opacity_unproved'):
                self.native.render(self.host, self.deadline())
            setattr(socket, field, old)
        self.host.scene.render.film_transparent = True
        with self.assertRaisesRegex(ValueError, 'native_appearance_render_configuration_unsupported'):
            self.native.render(self.host, self.deadline())
        self.assertEqual(self.host.render_calls, 0)

    def test_format_change_invalidates_old_binding_and_rgb_retains_legacy_shape(self):
        first = self.native.render(self.host, self.deadline())
        self.host.scene.render.image_settings.color_mode = 'RGB'
        with self.assertRaisesRegex(ValueError, 'native_appearance_current_source_mismatch'):
            self.native.pick(self.host, first['native_frame_id'], {}, self.deadline())
        with self.assertRaisesRegex(ValueError, 'native_appearance_current_source_mismatch'):
            self.native.render_context(self.host, first['native_frame_id'], address(6, 6, 12, 12), self.deadline())
        self.host.scene.render.image_settings.color_mode = 'RGBA'
        with self.assertRaisesRegex(ValueError, 'native_appearance_pixel_invalid'):
            self.native.pick(self.host, first['native_frame_id'], {}, self.deadline())
        self.host.scene.render.image_settings.color_mode = 'RGB'
        second = self.native.render(self.host, self.deadline())
        self.assertNotIn('color_mode', second['binding'])
        self.host.scene.render.image_settings.color_mode = 'RGBA'
        for frame in (first, second):
            with self.assertRaisesRegex(ValueError, 'native_appearance_current_source_mismatch'):
                self.native.pick(self.host, frame['native_frame_id'], {}, self.deadline())

    def test_deadline_during_png_proof_restores_file_and_does_not_sign(self):
        read = self.native._read_png
        clock = 0

        def run_after_deadline(*args):
            nonlocal clock
            raw = read(*args)
            clock = 110
            return raw

        with patch.object(self.native.time, 'perf_counter_ns', lambda: clock), \
                patch.object(self.native, '_read_png', run_after_deadline), \
                self.assertRaisesRegex(ValueError, 'native_appearance_deadline'):
            self.native.render(self.host, 100)
        self.assertEqual(self.host.bpy.app.driver_namespace, {})
        self.assertEqual(self.host.scene.render.filepath, '//original/')
        self.assertEqual(self.host.scene.render.image_settings.color_mode, 'RGBA')

    def test_bad_child_png_restores_parent_then_warm_pick_remains_available(self):
        parent = self.native.render(self.host, self.deadline())
        previous = self.host.bpy.ops.render.render
        def bad_image(*args, **kwargs):
            self.host._revision += 1
            Image.new('RGBA', (12, 12), (29, 93, 37, 253)).save(self.host.scene.render.filepath, format='PNG')
            return {'FINISHED'}
        self.host.bpy.ops.render.render = bad_image
        receipt = self.native.render_context(self.host, parent['native_frame_id'],
                                             address(6, 6, 12, 12), self.deadline())
        self.assertEqual(receipt['context_error'], _REASON)
        self.assertTrue(receipt['render_restored'])
        self.assertNotIn('native_frame_id', receipt)
        with self.assertRaisesRegex(ValueError, 'native_appearance_pixel_invalid'):
            self.native.pick(self.host, parent['native_frame_id'], {}, self.deadline())
        self.host.bpy.ops.render.render = previous
        valid = self.native.render_context(self.host, parent['native_frame_id'],
                                          address(6, 6, 12, 12), self.deadline())
        self.assertEqual(valid['binding']['color_mode'], 'RGBA')
        self.assertEqual(self.host.scene.render.filepath, '//original/')


if __name__ == '__main__':
    unittest.main()
