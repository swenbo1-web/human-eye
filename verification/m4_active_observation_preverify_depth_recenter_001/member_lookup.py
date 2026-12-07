"""Offline replay of verified member lookup from an existing public region. No geometric query occurs here."""
from hashlib import sha256
import json
from copy import deepcopy

VISIBLE='verified_visible_native_surface'
def hashed(x):return sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')).hexdigest()
def address(w):return (w['yaw'],*w['pixel_rc'])
def center(row):
 k=row['key'];direct=row['witnesses'];extra=row['cross_view_witnesses'];adr=(k[0],*k[2:4])
 at=[w for w in direct if address(w)==adr and w['status']==VISIBLE]
 if not at or len({hashed(w) for w in at})!=1:return None
 w=at[0];owner=(w['source_object_id'],str(w['source_uid']))
 others={address(v) for v in direct+extra if v['status']==VISIBLE and (v['source_object_id'],str(v['source_uid']))==owner}-{adr}
 if len(others)<2 or not any(abs((y-adr[0]+180)%360-180)>=25 for y,_,_ in others):return None
 return w
def compile_index(case,stock,packet,snapshot):
 if stock['case']!=case or len(packet['public'])>4 or len(stock['verified'])>48:raise ValueError('wrong case or budget')
 if len(snapshot)!=64:raise ValueError('missing frozen source')
 merged={tuple(z['key']):z for z in stock['merged']};verified={tuple(z['key']):z for z in stock['verified']}
 if len(merged)!=len(stock['merged']) or len(verified)!=len(stock['verified']):raise ValueError('ambiguous source row')
 state=hashed([case,snapshot,stock['source_pins'],stock['registered_views'],packet['public']]);cards=[];unbound=[]
 for ordinal,card in enumerate(packet['public'],1):
  key=tuple(card['key']);g=merged.get(key)
  if g is None or g['contributors']!=card.get('contributors'):unbound.append(ordinal);continue
  ch=hashed([state,ordinal,card['key'],card['proposal'],g['contributors']]);members=[]
  for k in g['contributors']:
   trial=verified.get(tuple(k))
   if trial is None:continue
   w=center(trial)
   if w is None:continue
   token=hashed([ch,trial['ordinal'],k,w,trial['witnesses'],trial['cross_view_witnesses']])
   members.append({'trial':trial['ordinal'],'key':k,'token':token})
  cards.append({'ordinal':ordinal,'card':ch,'key':list(key),'members':members})
 return {'case':case,'state':state,'cards':cards,'unbound':unbound}
def request(index,card,member):
 return {'case':index['case'],'state':index['state'],'ordinal':card['ordinal'],'card':card['card'],'trial':member['trial'],'member':member['token']}
def resolve(case,stock,packet,snapshot,req,exclude=()):
 ix=compile_index(case,stock,packet,snapshot)
 if req['case']!=case or req['state']!=ix['state']:raise ValueError('different observation')
 groups=[c for c in ix['cards'] if c['ordinal']==req['ordinal'] and c['card']==req['card']]
 group=groups[0] if len(groups)==1 else None
 if group is None:raise ValueError('different public group')
 found=[m for m in group['members'] if req['trial']==m['trial'] and req['member']==m['token']]
 if len(found)!=1:raise ValueError('unverified group member')
 item=found[0];row=next(z for z in stock['verified'] if z['key']==item['key'] and z['ordinal']==item['trial'])
 w=center(row);k=row['key'];held=set(map(tuple,exclude))|{address(z) for z in row['witnesses']+row['cross_view_witnesses']}|{(k[0],*rc) for rc in row['proposal'].get('grid_samples',[])}
 return {'reference':deepcopy(w),'view':deepcopy(stock['registered_views'][str(k[0])]),'held_out':sorted(map(list,held)),'original_region_key':list(k),'parent_public_group':group['key'],'original_public_ordinal':group['ordinal'],'reason':'explicit_verified_member_of_current_public_group'}
