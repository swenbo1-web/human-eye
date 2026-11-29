"""Replay camera budgeting from already proved, time-ordered capture evidence."""

from bisect import bisect_right

import numpy as np


def spans(addresses):
    result=[]
    for y,x in sorted(addresses):
        if result and y==result[-1][0] and x==result[-1][2]+1:
            row,a,_=result.pop()
            result.append((row,a,x))
        else:
            result.append((y,x,x))
    return result


def spread_out(addresses,count):
    """Deterministic median-first traversal of the 2D lattice with cyclic row offset."""
    intervals=spans(addresses)
    ends=[]
    for _,left,right in intervals:
        ends.append((ends[-1] if ends else 0)+right-left+1)
    pool=[(0,len(addresses))]
    order=[]
    while pool and len(order)<count:
        a,b=min(pool,key=lambda q:(q[0]-q[1],q[0],q[1]))
        pool.remove((a,b))
        index=(a+b)//2
        i=bisect_right(ends,index)
        row,left,right=intervals[i]
        offset=index-(ends[i-1] if i else 0)
        order.append((row,left+(offset+row)%(right-left+1)))
        pool.extend(q for q in ((a,index),(index+1,b)) if q[0]<q[1])
    return order


def replay(arm,feedback,local,eligible,front,geometry):
    """Verify decisions use only evidence already available to that camera at that step."""
    names=[n for n in local['uniform_poses'] if n in feedback['candidates']]
    if set(names)!=set(feedback['candidates']):
        raise ValueError('allocation_contains_camera_never_in_nominal_eligible_scope')
    if any(local['candidates'][name]['eligible_pixel_centres']!=len(eligible[name]) or len(eligible[name])<16
           for name in names):
        raise ValueError('false_nominal_scout_eligibility')
    state={n:{'available':set(eligible[n]),'ordinary':spread_out(eligible[n],64),
              'tested':set(),'hits':0,'excluded':0,'n':0,'almost_visible':False}
           for n in names}
    decisions=[]
    by_phase={'scout':0,'early_finish':0,'ranked':0}
    batch=0
    total=0
    done=None

    def attempt(name,phase,reserved=0):
        nonlocal batch,total,done
        item=state[name]
        allowance=64-total-reserved
        available=item['available']
        if min(allowance,len(available))+item['hits']<16 or done is not None:
            return False
        n=min(8,allowance,len(available))
        expected=(spread_out(available,n) if item['excluded']
                  else [rc for rc in item['ordinary'] if rc not in item['tested']][:n])
        if not expected:
            return False
        if batch>=len(feedback['batches']):
            raise ValueError('allocation_stopped_with_a_viable_candidate_and_unspent_budget')
        trace=feedback['batches'][batch]
        start=item['n']
        stop=start+len(expected)
        record=local['candidates'][name]
        selected=record['samples'][start:stop]
        semantic='feedback' if item['excluded'] else 'scout' if phase=='scout' else 'ordinary_remainder'
        if (trace['candidate']!=name or trace['sample_range']!=[start,stop]
                or trace['reserved_samples']!=reserved or trace['phase']!=semantic
                or trace['available_before']!=len(available) or front.addresses(selected)!=expected):
            raise ValueError('actual_camera_priority_or_frozen_sample_order_differs')
        source_a,source_b=trace['source_range']
        excluded=set()
        for face in feedback['candidates'][name]['sources'][source_a:source_b]:
            excluded.update(geometry.parse_spans(face.get('excluded_spans',[]),record['pose']))
        prior={n:{'hits':state[n]['hits'],'excluded':state[n]['excluded'],'remaining':len(state[n]['available'])}
               for n in names}
        hits=sum(r['target_hit'] for r in selected)
        available.difference_update(expected)
        available.difference_update(excluded)
        item['tested'].update(expected)
        item['hits']+=hits
        item['excluded']+=len(excluded)
        item['n']=stop
        if phase=='scout' and start==0:
            item['almost_visible']=len(expected)==8 and hits>=7
        if (trace['available_after_update']!=len(available) or trace['hits_in_batch']!=hits
                or trace['candidate_hits']!=item['hits']):
            raise ValueError('allocation_updated_state_from_wrong_camera_or_future_observation')
        by_phase[phase]+=len(expected)
        total+=len(expected)
        decisions.append({'observed_candidate':name,'allocation_stage':phase,'receipt_stage':semantic,
                          'samples':len(expected),'same_angle_hits':hits,'remaining_allowance_before':allowance,
                          'available_candidates_before':prior,'reserved_samples':reserved})
        batch+=1
        if item['hits']>=16:
            done=name
        return True

    for i,name in enumerate(names):
        scout=1 if arm=='B' and len(names)>1 else 2
        for _ in range(scout):
            if not attempt(name,'scout') or done is not None:
                break
        if arm=='A' or len(names)==1:
            item=state[name]
            if not item['almost_visible'] and item['excluded'] and len(item['available'])<=64-total:
                reserve=16 if i+1<len(names) else 0
                while done is None and attempt(name,'early_finish',reserve):
                    pass
        if done is not None:
            break
    while done is None:
        ranking=sorted(names,key=lambda n:(-state[n]['hits'],-state[n]['excluded'],names.index(n)))
        if not any(attempt(name,'ranked') for name in ranking):
            break
    if batch!=len(feedback['batches']) or total!=local['samples_checked'] or done!=local['selected_candidate']:
        raise ValueError('allocated_work_or_selected_view_unaccounted_after_stop')
    return {'nominal_eligible_camera_order':names,'actual_decisions':decisions,'allocation_stage_counts':by_phase,
            'all_distinct_candidate_pixel_samples':total,'selected_camera':done,
            'same_angle_total_hits':{n:state[n]['hits'] for n in names}}


def clip_binary64(points):
    for axis in range(3):
        for bound,sign in ((-1.,1.),(1.,-1.)):
            output=[]
            for a,b in zip(points,[*points[1:],*points[:1]],strict=True):
                u,v=sign*(a[axis]-bound),sign*(b[axis]-bound)
                if u>=0:
                    output.append(a)
                if (u<0)!=(v<0):
                    t=u/(u-v)
                    q=a*(1-t)+b*t
                    q[axis]=bound
                    output.append(q)
            points=output
    return points


def binary64_first_depth(capture,pose,display,location):
    """Reference only for a binary64 raster shared edge where the exact ray disagrees."""
    height,width=pose['size_px'][1],pose['size_px'][0]
    x=location[1]+.5
    y=location[0]+.5
    view,clip=(np.asarray(pose[k],dtype=np.float64) for k in ('view_matrix','projection_matrix'))
    best=np.inf
    result=None
    for oid,mesh in enumerate(capture['meshes']):
        if not display[mesh['object_id']]:
            continue
        camera=np.asarray(mesh['vertices'])@view[:3,:3].T+view[:3,3]
        xyz=np.column_stack((camera@clip[:3,:3].T+clip[:3,3],-camera[:,2]))
        for rid,ids in enumerate(mesh['faces']):
            poly=clip_binary64([xyz[i] for i in ids])
            for j in range(1,len(poly)-1):
                t=np.array([poly[0],poly[j],poly[j+1]])
                ax,bx,cx=(t[:,0]+1)*(width-1)/2
                ay,by,cy=(1-t[:,1])*(height-1)/2
                area=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
                if abs(area)<=np.finfo(float).eps*width*height*8:
                    continue
                if not (max(0,np.floor(min(ax,bx,cx)))+.5<=x<=min(width-1,np.ceil(max(ax,bx,cx)))+.5
                        and max(0,np.floor(min(ay,by,cy)))+.5<=y<=min(height-1,np.ceil(max(ay,by,cy)))+.5):
                    continue
                u=((bx-x)*(cy-y)-(by-y)*(cx-x))/area
                v=((cx-x)*(ay-y)-(cy-y)*(ax-x))/area
                w=1-u-v
                z=u*t[0,3]+v*t[1,3]+w*t[2,3]
                if min(u,v,w)>=-1e-10 and 0<z<best:
                    best=z
                    result=(oid,rid,float(z))
    return result
