"""Synthetic checks only, before seeing any release or private scoring array."""
import numpy as np
from context105 import delta
from score105 import atlas,photo

a=np.full((20,40,3),90,dtype=np.uint8)
truth=a.copy()
truth[17,5]=[180,100,90]
truth[7,6]=[130,90,150]
change=np.array([[5,2,20,0,0]],np.int32)
b,tally=delta(a,change)
q=atlas(a,truth,b,change)
assert not tally and q['ten_percent'] and q['numeric_gate_only']
assert q['before_l1']==200 and q['after_l1']==180 and q['damaged_left_untouched']==1
change=np.array([[6,12,40,1,310],[8,13,-90,-100,-70]],np.int32)
b,tally=delta(a,change)
q=atlas(a,truth,b,change)
assert tally==2 and q['mixed']==1 and q['normal_changed']==1 and q['worse_channels']==5
assert q['hindsight_l1_bounds']['allow_independent_attenuation_toward_truth_within_proposed_channel_magnitude']['max_reduction_dn']==100
z=photo(a,b,truth,dict(x1=6,x2=7,y1=7,y2=8))
assert z['inside']['mixed']==1 and z['outside']['prior_exact_now_off']==1 and z['whole']['worse_channels']==5
z=atlas(a,a,a,np.empty((0,5),np.int32))
assert z['reduction_fraction'] is None and z['numeric_gate_only'] is False
print("synthetic pass")
