"""Run locally with Python and NumPy in the same directory as reference_surface.py."""
import numpy as np
from reference_surface import surface,markers
def mesh():
 side=31;i,j=np.indices((side,side));v=np.column_stack((i.ravel()*.002,j.ravel()*.002,np.zeros(side*side)));a=np.arange(side*side).reshape(side,side)[:-1,:-1].ravel();F=np.vstack((np.column_stack((a,a+1,a+side)),np.column_stack((a+1,a+side+1,a+side))))
 return dict(v=v,f=F,lineage='fixture_pair',units=1.,mat=np.zeros(len(F),dtype=int),slots=[0],materials_known=True,loops=np.arange(3*len(F)).reshape(-1,3),pol=np.arange(len(F)))
def test():
 h=mesh();now={**h,'v':h['v'].copy()};xy=now['v'][:,:2];now['v'][:,2]=.004*np.exp(-np.sum((xy-[.03,.03])**2,axis=1)/(.006**2));info,regions=surface(now,h,.0001);assert info['status']=='localized_surface_difference' and len(regions)==1 and info['faces_over_3mm']>0
 for bad,status in [(None,'reference_missing'),({**h,'lineage':'other'},'reference_lineage_mismatch'),({**h,'units':.001},'metric_units_not_registered'),({**h,'loops':h['loops'][:,::-1]},'ordered_topology_mismatch'),({**h,'materials_known':False},'material_correspondence_unknown')]:
  out,pool=surface(now,bad,.0001);assert out['status']==status and out['fallback'] and not pool
 R=np.array([[0.,1,0],[-1.,0,0],[0.,0,1.]])
 out,regions=surface({**h,'v':h['v']@R+[.05,-.025,.004]},h,.0001);assert out['status']=='no_supported_change' and not regions
 assert surface({**h,'v':h['v']*2.},h,.0001)[0]['status']=='pose_outside_reference_support'
 grid=h['v'][::50];now=grid.copy();now[2,2]+=.016
 for a in [False,True]:
  assert markers(grid,[grid,grid,grid],1,a)[1]==[]
  assert markers(now,[grid,grid,grid],1,a)[1]==[2]
 print('Registered synthetic change, rigid and scale controls, reference refusals and marker spikes passed.')
if __name__=='__main__':test()
