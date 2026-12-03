"""The stock host only signs native pixels when the whole sequencer is empty."""
from pathlib import Path
import struct
import time
from types import SimpleNamespace
import unittest

from human_eye_plugin.blender_host import BlenderSceneHost


PIPELINE = 'native_appearance_image_pipeline_unsupported'


def editor(*, strips=(), key='strips_all'):
    properties = {key: SimpleNamespace(type='COLLECTION')}
    return SimpleNamespace(bl_rna=SimpleNamespace(properties=properties), **{key: strips})


class ZeroCountWithStrip:
    def __len__(self):
        return 0

    def __iter__(self):
        yield object()


class UnreadableStrips:
    def __len__(self):
        return 0

    def __iter__(self):
        raise ReferenceError('RNA became unavailable')


class Identity:
    def normalized(self):
        return self

    def inverted(self):
        return self

    def __iter__(self):
        return iter(tuple(tuple(int(i == j) for j in range(4)) for i in range(4)))


class Host:
    """In-memory stock host boundary with no renderer or geometry engine."""

    def __init__(self):
        import threading

        self._lock = threading.RLock()
        layer = SimpleNamespace(name='layer', use=True, material_override=None,
                                layer_collection=SimpleNamespace(exclude=False, holdout=False, indirect_only=False,
                                    collection=SimpleNamespace(hide_render=False, objects=[]), children=[]))
        self.view_layer = layer
        self.scene = SimpleNamespace(
            name='scene', frame_current=1, world=None, view_layers=[layer], objects=[],
            sequence_editor=editor(),
            render=SimpleNamespace(engine='BLENDER_EEVEE', use_compositing=False, use_sequencer=True,
                filepath='//original/', image_settings=SimpleNamespace(file_format='PNG', color_depth='8', color_mode='RGB'),
                resolution_x=32, resolution_y=32, resolution_percentage=100, pixel_aspect_x=1, pixel_aspect_y=1),
        )
        camera = SimpleNamespace(
            name='camera', matrix_world=Identity(),
            data=SimpleNamespace(type='ORTHO', dof=SimpleNamespace(use_dof=False), clip_start=0.1, clip_end=5.0),
            calc_matrix_camera=lambda *_args, **_kwargs: Identity(),
        )
        camera.evaluated_get = lambda graph: camera
        self.scene.camera = camera
        self.source_revision = 'source-a'
        self.before_render = lambda: None
        self.render_calls = 0
        self.bpy = SimpleNamespace(app=SimpleNamespace(driver_namespace={}),
                                   ops=SimpleNamespace(render=SimpleNamespace(render=self.render)))
        self._residency = SimpleNamespace(enabled=True, token=lambda selection: {
            'instance_id': 'fixture', 'epoch': 1, 'revision': 2, 'selection_key': selection,
        })

    def _main_thread(self):
        pass

    def _depsgraph(self):
        return None

    def _objects(self, graph):
        return []

    def _scale(self):
        return 1

    def _capture(self, *, _resident):
        return {'revision': self.source_revision, 'meshes': [], 'host_identity': {},
                'display_snapshot': {'status': 'captured', 'view_layer': {'name': 'layer'},
                                     'objects': [], 'sha256': 'display'}}

    def render(self, **kwargs):
        self.render_calls += 1
        self.before_render()
        Path(self.scene.render.filepath).write_bytes(
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR' + struct.pack('>II', 32, 32)
        )
        return {'FINISHED'}


class NativeAppearanceSequencerTests(unittest.TestCase):
    def setUp(self):
        # Match the live source validation and compilation entry point.
        loader = SimpleNamespace(_readonly_checked_module=BlenderSceneHost._readonly_checked_module)
        self.native = BlenderSceneHost._native_appearance_module(loader)
        self.host = Host()

    def deadline(self):
        return time.perf_counter_ns() + 10_000_000_000

    def test_enabled_empty_editor_issues_same_header_as_disabled_or_absent(self):
        original = self.native.render(self.host, self.deadline())
        self.host.scene.render.use_sequencer = False
        self.host.scene.sequence_editor = editor(strips=(object(),))
        disabled = self.native.render(self.host, self.deadline())
        self.host.scene.render.use_sequencer = True
        self.host.scene.sequence_editor = None
        absent = self.native.render(self.host, self.deadline())
        self.assertEqual(original['binding'], disabled['binding'])
        self.assertEqual(original['binding'], absent['binding'])
        self.assertTrue(original['render_restored'])
        self.assertEqual(self.host.scene.render.filepath, '//original/')

    def test_documented_legacy_recursive_collection(self):
        self.host.scene.sequence_editor = editor(key='sequences_all')
        self.assertTrue(self.native.render(self.host, self.deadline())['render_restored'])

    def test_top_level_nested_and_unreadable_states_refuse_before_render(self):
        nested = editor(strips=(object(),))
        nested.strips = ()
        only_top_level = SimpleNamespace(strips=())
        falsely_declared = editor()
        falsely_declared.bl_rna.properties['strips_all'].type = 'POINTER'
        broken_modern = editor(strips=UnreadableStrips())
        broken_modern.bl_rna.properties['sequences_all'] = SimpleNamespace(type='COLLECTION')
        broken_modern.sequences_all = ()
        for each in (editor(strips=(object(),)), nested, only_top_level, falsely_declared,
                     editor(strips=ZeroCountWithStrip()), broken_modern):
            with self.subTest(editor=each):
                self.host.scene.sequence_editor = each
                with self.assertRaisesRegex(ValueError, PIPELINE):
                    self.native.render(self.host, self.deadline())
        self.assertEqual(self.host.render_calls, 0)

    def test_compositor_still_refuses_an_empty_editor(self):
        self.host.scene.render.use_compositing = True
        self.host.scene.compositing_node_group = SimpleNamespace(nodes=[object()])
        with self.assertRaisesRegex(ValueError, PIPELINE):
            self.native.render(self.host, self.deadline())
        self.assertEqual(self.host.render_calls, 0)

    def test_before_and_after_render_required_to_issue_a_frame(self):
        current = self.host.scene.sequence_editor.strips_all = []
        self.host.before_render = lambda: current.append(object())
        with self.assertRaisesRegex(ValueError, PIPELINE):
            self.native.render(self.host, self.deadline())
        self.assertEqual(self.host.render_calls, 1)
        self.assertEqual(self.host.scene.render.filepath, '//original/')
        self.assertIs(self.host.scene.render.use_sequencer, True)
        self.assertEqual(self.host.bpy.app.driver_namespace, {})

    def test_issued_frame_rechecks_strip_and_preserves_source_guard(self):
        current = self.host.scene.sequence_editor.strips_all = []
        original = self.native.render(self.host, self.deadline())['native_frame_id']
        current.append(object())
        with self.assertRaisesRegex(ValueError, PIPELINE):
            self.native.pick(self.host, original, {}, self.deadline())
        current.clear()
        # Without Blender's ray engine, passing the restored pipeline can be
        # demonstrated by reaching the existing pixel argument check.
        with self.assertRaisesRegex(ValueError, 'native_appearance_pixel_invalid'):
            self.native.pick(self.host, original, {}, self.deadline())
        self.host.source_revision = 'source-b'
        with self.assertRaisesRegex(ValueError, 'native_appearance_current_source_mismatch'):
            self.native.pick(self.host, original, {}, self.deadline())


if __name__ == '__main__':
    unittest.main()
