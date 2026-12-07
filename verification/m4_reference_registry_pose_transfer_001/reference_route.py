"""Opt-in internal adapter for a trusted local registry. No file or network discovery, writes, renderer or edit operation."""
from itertools import islice
import numpy as np
from registered_pose import resolve,checked_array
def route_exact(current, registry, read_snapshot):
 """Return (decision, verified resident array). The caller keeps its original observation on fallback.

 The local service supplies the source/capture binding and the snapshot reader. Do not use public tool arguments for them.
 No statement about an unobserved surface or a real-world abnormality is made here.
 """
 def fallback(reason):
  return {'route':'existing_observation','reference_status':'unknown','reason':reason},None
 entries=list(islice(iter(registry),257))
 if len(entries)>256:return fallback('registry_scan_budget')
 try:q=resolve(current,entries,policy='exact',metric=True)
 except (AttributeError,KeyError,TypeError,ValueError):return fallback('invalid_registered_metadata')
 if q['status']!='resolved':return fallback(q['reason'])
 ids=q['candidates']
 if len(ids)!=1:return fallback('ambiguous_reference')
 same=[x for x in entries if x.get('id')==ids[0]]
 if not same:return fallback('reference_missing')
 fields=('issuer','asset','units','skin','topology','materials','action_receipt','pose','array_sha','frame','bound_by_loader')
 if any(tuple(y.get(k) for k in fields)!=tuple(same[0].get(k) for k in fields) for y in same[1:]):return fallback('conflicting_registered_id')
 chosen=same[0]
 try:
  arr=np.asarray(read_snapshot(chosen))
  if arr.dtype.kind!='f' or arr.ndim!=2 or arr.shape[1]!=3 or not 3<=len(arr)<=1_000_000 or not np.isfinite(arr).all():return fallback('invalid_reference_array')
  # A private copy excludes mutation by this adapter's downstream consumer during comparison.
  v=np.array(arr,copy=True,order='C');checked_array(chosen,v);v.flags.writeable=False
 except (OSError,KeyError,TypeError,ValueError):return fallback('reference_bytes_unavailable_or_changed')
 return {'route':'compare_registered_pose','reference_status':'verified','reference_id':chosen['id'],'reference_digest':chosen['array_sha']},v
