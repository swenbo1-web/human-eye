import numpy as np
import normal_outline as cue

def test_normal_and_outline():
 y,x=np.mgrid[:101,:101];z=np.full((101,101),3.);pitch=.001
 normal=np.stack((np.zeros_like(z),np.zeros_like(z),np.ones_like(z)),-1)
 cam={'0':{'height':101,'width':101,'world_step_per_pixel':pitch}}
 def run(d,arr,xy=(50,44),extra=None):
  k=lambda r:{'key':[0,'local_recess_of_visible_surface',*r,'plain']};return cue.fit([k(xy)]+([] if extra is None else [k(extra)]),cam,{'0':d},{'0':arr})
 def vec(a):return np.stack([np.sin(a),np.zeros_like(z),np.cos(a)],axis=-1)
 tilt=np.radians(25)*np.exp(-((x-50)**2+(y-50)**2)/18.);nm=vec(tilt);test={}
 q=run(z,nm)[0];assert q['decision']=='move' and q['new_rc']==[50,50] and q['new_channels'][0]>=1;test['localized_tilt']=q
 for name,nn in [('global_winding',-nm),('alternating_winding',nm*np.where((x+y)%2,-1,1)[...,None])]:
  v=run(z,nn)[0];assert v['new_rc']==q['new_rc'] and np.allclose(v['new_channels'],q['new_channels']);test[name]=True
 assert run(z,normal)[0]['decision']=='no_gain';test['plane']=True
 dz=z.copy();dz[:,47]=np.inf;assert run(dz,nm)[0]['new_rc'][1]<47;test['empty_break']=True
 dz=z.copy();dz[:,47:]+=.1;assert run(dz,nm)[0]['new_rc'][1]<47;test['depth_break']=True
 assert run(z,nm,extra=(50,50))[0]['new_rc']!=[50,50];test['reserved_center']=True
 zz=np.where(x>=20,z,np.inf);p=cue.prepare(zz,normal,pitch);assert np.max(cue.window(p,50,22)[1])<1e-12;test['straight_outline']=True
 edge=20+np.rint(5*np.exp(-((np.arange(101)-50)**2)/18));zz=np.where(x>=edge[:,None],z,np.inf)
 new=run(zz,normal,(46,29))[0];assert new['new_channels'][1]>=1 and new['decision']=='move' and new['new_channels'][0]<.001;test['localized_outline']=new
 assert not run(np.full_like(z,np.inf),normal)[0]['eligible'];test['empty']=True
 try:cue.prepare(z,normal*.1,pitch)
 except ValueError:test['invalid_length']=True
 else:raise AssertionError('invalid')
 return test

if __name__=="__main__":
 assert len(test_normal_and_outline())>=10
 print("Analytic controls passed")
