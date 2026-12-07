"""Read-only reference selection. The caller owns the trusted manifest and current capture. Geometry and lineage are never accepted from a public tool argument."""
import numpy as np, hashlib, json
def digest(value):
 return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def array_sha(a):
 a=np.ascontiguousarray(a);return hashlib.sha256(str((a.shape,a.dtype.str)).encode()+a.tobytes()).hexdigest()
def resolve(current,entries,policy='exact',metric=True):
 def denied(reason):return {'status':'unknown','reason':reason,'candidates':[]}
 if not current or not entries:return denied('reference_missing')
 if not current.get('bound_by_loader') or not current.get('asset'):return denied('unbound_current_capture')
 if metric and current.get('units')!='metres':return denied('metric_units_not_registered')
 if not all(isinstance(current.get(k),str) and current[k] for k in ('issuer','asset','skin','topology','materials','units')):return denied('incomplete_registration')
 if policy not in ('exact','rest','earlier'):return denied('unsupported_reference_policy')
 rr=[x for x in entries if x.get('bound_by_loader') and all(current[k]==x.get(k) for k in ('issuer','asset'))]
 if not rr:return denied('source_lineage_mismatch')
 for k in ('units','topology','skin','materials'):
  rr=[x for x in rr if current[k]==x.get(k)]
  if not rr:return denied(k+'_mismatch')
 if policy=='rest':rr=[x for x in rr if x.get('name')=='rest']
 elif policy=='exact':
  if not current.get('pose') or not current.get('action_receipt'):return denied('pose_not_registered')
  rr=[x for x in rr if x.get('pose')==current['pose'] and x.get('action_receipt')==current['action_receipt']]
 else:
  rr=[x for x in rr if isinstance(x.get('frame'),int) and isinstance(current.get('frame'),int) and x['frame']<current['frame'] and x.get('action_receipt')==current.get('action_receipt') and x.get('action_receipt')]
 if not rr:return denied('no_registered_pose')
 if len(rr)>64:return denied('reference_pool_limit')
 # Conflicting geometry recorded for one authoritative pose/time is an ambiguity, never a nearest match.
 groups={}
 for x in rr:
  if not x.get('array_sha') or not x.get('id'):return denied('reference_receipt_missing')
  slot=x['frame'] if policy=='earlier' else 'selected_pose'
  if slot in groups and groups[slot]['array_sha']!=x['array_sha']:return denied('ambiguous_reference')
  groups[slot]=min([x,groups.get(slot,x)],key=lambda y:y['id'])
 return {'status':'resolved','policy':policy,'candidates':[x['id'] for x in sorted(groups.values(),key=lambda y:(y['frame'],y['id']))]}
def checked_array(row,values):
 if row['array_sha']!=array_sha(values):raise ValueError('registered_reference_bytes_changed')
 return values
