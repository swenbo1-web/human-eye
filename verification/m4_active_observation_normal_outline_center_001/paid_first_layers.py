"""Map previously paid rays to the real originating trials, before merge or issue.
A non-passing trial does not issue a region. This is a read-only source for later experiments.
"""
from collections import Counter
from math import isfinite
import numpy as np

VISIBLE='verified_visible_native_surface'
def address(w):return (w['yaw'],*w['pixel_rc'])
def project(registered,scheduled,rays):
 if len(scheduled)>48 or len(rays)>864:raise ValueError('budget')
 seen={};trace=[];cursor=0;bytrial=[];rows=[]
 def visit(y,r,c,tid,route):
  nonlocal cursor
  cam=registered.get(str(y))
  if cam is None:raise ValueError('wrong camera')
  if not(0<=r<cam['height'] and 0<=c<cam['width']):return None
  a=(y,r,c)
  if a not in seen:
   if cursor>=len(rays) or address(rays[cursor])!=a:raise ValueError('order or camera mismatch')
   w=rays[cursor];sl={'index':cursor,'address':[y,r,c],'status':w['status'],'use':[]}
   if w['status']==VISIBLE:
    if len(w['vertices'])!=3 or len(w['barycentric'])!=3 or len(w['xyz_world'])!=3 or not all(isfinite(q) for q in [*w['xyz_world'],*w['barycentric']]):raise ValueError('invalid current witness')
    sl['current']={n:w[n] for n in ('source_object_id','source_uid','triangle','polygon','vertices','barycentric','xyz_world')}
   rows.append(sl);seen[a]=cursor;cursor+=1
  i=seen[a];rows[i]['use'].append([tid,route]);trace.append([i,tid,route]);return rays[i]
 for tid,obj in enumerate(scheduled,1):
  y,kind,r,c,flavor=obj['key'];p=obj['proposal'];s=p['grid_samples']
  if obj['ordinal']!=tid or list(s[0])!=[r,c]:raise ValueError('trial address')
  before=len(trace);ok=[];blocks=0
  for q in dict.fromkeys(map(tuple,s[:7 if kind=='localized_outline_turn' else 11])):
   w=visit(y,*q,tid,'direct')
   if w is not None:
    if w['status']==VISIBLE:ok.append(w)
    elif w['status']=='blocked_by_other_scene_geometry':blocks+=1
  passed=len(ok)>=3 and blocks<len(ok);verdict='verified' if passed else 'obstructed' if blocks else 'insufficient'
  if obj['status']!=verdict:raise ValueError('trial status')
  if passed:
   for sy,cam in registered.items():
    yy=int(sy)
    if yy==y:continue
    back=np.array(cam['camera_back']);delta=np.array(ok[0]['xyz_world'])-(np.array(cam['world_center'])+cam['camera_range_before_aim_point']*back)
    if -(delta@back)<=0:continue
    pitch=cam['world_step_per_pixel'];rr=round(cam['height']*.5-.5-(delta@cam['up_world'])/pitch);cc=round(cam['width']*.5-.5+(delta@cam['camera_right'])/pitch)
    visit(yy,rr,cc,tid,'cross')
  bytrial.append({'trial':tid,'key':obj['key'],'status':verdict,'references':trace[before:]})
 if cursor!=len(rays):raise ValueError('unaccounted receipt')
 return {'rows':rows,'trials':bytrial}
