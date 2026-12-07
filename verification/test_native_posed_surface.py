"""Bound native observation on a posed, opaque source, including failure to observe the render graph."""
from contextlib import contextmanager
from types import SimpleNamespace as N
import time
import unittest
from unittest.mock import patch
from human_eye_plugin import native_appearance as n


class NativePosedSurfaceTests(unittest.TestCase):
    def test_culling_uses_wound_source_face(self):
        v=[(0,0,0),(1,0,0),(0,1,0)]
        self.assertTrue(n._front_normal(v,(0,1,2),(0,0,-1)))
        for f,d in [((0,2,1),(0,0,-1)), ((0,1,2),(1,0,0)), ((0,0,1),(0,0,-1))]:
            self.assertFalse(n._front_normal(v,f,d))

    def test_only_bounded_same_deformer_modes(self):
        rig=N(type='ARMATURE',is_instancer=False,modifiers=[],pose=N(bones=[object()]))
        mod=N(type='ARMATURE',show_viewport=True,show_render=True,object=rig)
        mesh=N(modifiers=[mod],data=N(shape_keys=None))
        self.assertIs(n._deform_rig(mesh),rig)
        mod.show_viewport=False
        with self.assertRaisesRegex(ValueError,'armature_state'):n._deform_rig(mesh)
        mod.show_viewport=True;mod.show_render=False
        with self.assertRaisesRegex(ValueError,'armature_state'):n._deform_rig(mesh)
        mod.show_render=True;mesh.modifiers=[mod,mod]
        with self.assertRaisesRegex(ValueError,'evaluated_visibility'):n._deform_rig(mesh)
        mesh.modifiers=[mod];rig.pose.bones=[0]*513
        with self.assertRaisesRegex(ValueError,'armature_state'):n._deform_rig(mesh)

    def test_render_graph_identity_and_cleanup(self):
        ob=N(type='MESH',hide_render=False,visible_camera=True,is_holdout=False,is_shadow_catcher=False)
        ob.original=ob
        scene=N(name='S',frame_current=2,frame_subframe=0.,objects=[ob],camera='camera')
        handlers=[]
        host=N(bpy=N(app=N(handlers=N(frame_change_post=handlers))),scene=scene,view_layer=N(name='Layer'),object_id=lambda x:'id')
        stop=time.perf_counter_ns()+15_000_000_000
        pose={'size_px':[64,64]};hdr={'camera':pose,'evaluated_surfaces':{'id':'geometry'}}
        for case in ['valid','missing','viewport','wrong_geometry','wrong_camera','occluder','wrong_layer','wrong_frame','duplicate_views','render_exception']:
            with self.subTest(case=case):
                @contextmanager
                def render(_host,_limit,_counter):
                    if case=='render_exception':raise RuntimeError('renderer failed')
                    if case!='missing':
                        g=N(mode='VIEWPORT' if case=='viewport' else 'RENDER',
                            view_layer=N(name='other' if case=='wrong_layer' else 'Layer'),
                            object_instances=[N(object=ob,show_self=True,is_instance=case=='occluder')])
                        actual=scene if case!='wrong_frame' else N(original=scene,frame_current=3,frame_subframe=0.)
                        for _ in range(5 if case=='duplicate_views' else 1):handlers[-1](actual,g)
                    yield ('test','ok',0)
                with patch.object(n,'_render_file',render),patch.object(n,'_camera_pose',return_value={} if case=='wrong_camera' else pose),patch.object(n,'_surface_signature',return_value='wrong' if case=='wrong_geometry' else 'geometry'):
                    if case=='valid':
                        with n._checked_render(host,stop,hdr) as res:self.assertEqual(res[3]['callback_count'],1)
                    else:
                        with self.assertRaises((ValueError,RuntimeError)):
                            with n._checked_render(host,stop,hdr):self.fail('unproved frame escaped')
                self.assertEqual(handlers,[])


if __name__=='__main__':unittest.main()
