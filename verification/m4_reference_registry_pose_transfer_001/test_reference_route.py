import unittest,numpy as np
from reference_route import route_exact
from registered_pose import array_sha
class RegistryTest(unittest.TestCase):
 def setUp(self):
  self.arr=np.arange(36,dtype='d').reshape(-1,3);self.ref=dict(issuer='trusted loader',asset='ordinal mesh',units='metres',skin='bone weights and bind',topology='faces and corners',materials='ordered material ids',pose='all registered bone matrices',action_receipt='registered clip',name='frame',frame=19,id='issued locally',array_sha=array_sha(self.arr),bound_by_loader=True);self.calls=0
 def load(self,row):self.calls+=1;return self.arr
 def test_exact_private_copy(self):
  d,v=route_exact(self.ref,[self.ref],self.load);self.assertEqual(d['route'],'compare_registered_pose');self.assertEqual(self.calls,1);self.assertFalse(v.flags.writeable);self.assertFalse(np.shares_memory(v,self.arr));self.assertTrue(np.array_equal(v,self.arr))
 def test_binding_and_scope(self):
  for key,value in [('issuer','other'),('asset','other'),('units','relative'),('pose','stale'),('topology','different'),('materials','other'),('skin','another'),('action_receipt','same label different clip'),('bound_by_loader',False)]:
   with self.subTest(key=key):
    d,v=route_exact({**self.ref,key:value},[self.ref],self.load);self.assertEqual(d['route'],'existing_observation');self.assertIsNone(v)
  self.assertEqual(self.calls,0)
 def test_budget_or_ambiguous(self):
  for regs in [[],[self.ref]*257,[self.ref]*65,[self.ref,dict(self.ref,array_sha='x')],[dict(self.ref,pose='other'),self.ref]]:
   d,v=route_exact(self.ref,regs,self.load);self.assertEqual(d['route'],'existing_observation');self.assertIsNone(v)
  self.assertEqual(self.calls,0)
 def test_bad_loaded_geometry(self):
  for a in [self.arr*2,np.resize(self.arr,(6,2)),np.array([[np.nan,1,2]]*3)]:
   d,v=route_exact(self.ref,[self.ref],lambda ref:a);self.assertEqual(d['route'],'existing_observation');self.assertIsNone(v)
 def test_missing_ignores_request_expense(self):
  d,v=route_exact({},[],self.load);self.assertEqual(self.calls,0);self.assertEqual(d['route'],'existing_observation')
if __name__=='__main__':unittest.main()
