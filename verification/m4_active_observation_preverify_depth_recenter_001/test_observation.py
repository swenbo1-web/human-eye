"""Run with python -m unittest test_observation in this directory. Requires NumPy."""
from copy import deepcopy
import unittest
import numpy as np
import recenter
import member_lookup as member

class CenterTests(unittest.TestCase):
    def setUp(self):
        y,x=np.mgrid[:51,:51]
        self.base=10+.05*x+.02*y
        self.pit=self.base+.23*np.exp(-((x-30)**2+(y-25)**2)/10)
        self.cam={'0':{'width':51,'height':51,'world_step_per_pixel':.1}}
        self.rows=[{'key':[0,'local_recess_of_visible_surface',25,25,'ordinary']}]
    def shift(self,depth):
        return recenter.fit(self.rows,self.cam,{'0':depth})[0]['new_rc']
    def test_tilted_plane(self):
        self.assertEqual(self.shift(self.base),[25,25])
    def test_registered_depression(self):
        self.assertEqual(self.shift(self.pit),[25,30])
    def test_discontinuity(self):
        self.pit[:,27]=np.inf
        self.assertLess(self.shift(self.pit)[1],27)
    def test_unique_direct_quota(self):
        k=self.rows[0]['key']; g=[[25,25],[25,25],[25,24],[24,25]]
        self.assertEqual(recenter.samples(k,g,[25,30]),[[25,30],[25,25],[25,24]])

class MemberTests(unittest.TestCase):
    def setUp(self):
        def key(c):return [0,'shape',3,c,'ordinary']
        def witness(c,yaw=0):
            return {'yaw':yaw,'pixel_rc':[3,c],'status':member.VISIBLE,'source_object_id':'body','source_uid':'doc-a/1','triangle':c,'xyz_world':[c*.01,0.,0.]}
        def item(c,trial):
            return {'key':key(c),'ordinal':trial,'witnesses':[witness(c),witness(c+1)],'cross_view_witnesses':[witness(c,30)],'proposal':{'grid_samples':[[3,c]]}}
        self.st={'case':'control','source_pins':['capture'],'registered_views':{'0':{'yaw':0},'30':{'yaw':30}},'verified':[item(4,1),item(7,2)],'merged':[{'key':key(4),'contributors':[key(4),key(7)]}]}
        self.pk={'public':[{**deepcopy(self.st['merged'][0]),'proposal':{'scope':'synthetic'}}]}
        self.snap='1'*64
        ix=member.compile_index('control',self.st,self.pk,self.snap);card=ix['cards'][0]
        self.req=member.request(ix,card,card['members'][1])
    def resolve(self,**kwargs):
        return member.resolve('control',self.st,self.pk,self.snap,{**self.req,**kwargs})
    def test_reuse_contributor(self):
        result=self.resolve()
        self.assertEqual(result['reference']['pixel_rc'],[3,7])
        self.assertEqual(result['parent_public_group'][3],4)
    def test_no_other_group_or_trial(self):
        with self.assertRaises(ValueError):self.resolve(ordinal=2)
        with self.assertRaises(ValueError):self.resolve(trial=1)
        with self.assertRaises(ValueError):self.resolve(member='broken')
    def test_stale_witness(self):
        self.st['verified'][1]['witnesses'][0]['triangle']=98
        with self.assertRaises(ValueError):self.resolve()
    def test_removal_of_second_view(self):
        self.st['verified'][1]['cross_view_witnesses']=[]
        with self.assertRaises(ValueError):self.resolve()

if __name__=='__main__':unittest.main()
