"""Prove physical openings/closures in the blinded models and produce independent calibrated source masks."""
from pathlib import Path
from hashlib import sha256
import sys
import math

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import CASES,LAST,PREV,prior
from scope_optics import raster,subject,check_frame

def missing_area(pieces, bounds):
    # In a vertical slab with no vertex or edge crossing, a union of triangle sections has linear length.
    x0,x1,y0,y1=bounds
    area=(x1-x0)*(y1-y0)
    stops={x0,x1}
    segments=[]
    for tri in pieces:
        stops.update(float(x) for x in tri[:,0] if x0<x<x1)
        for a,b in zip(tri,np.roll(tri,-1,axis=0)):
            if abs(a[0]-b[0])<1e-15:continue
            slope=(b[1]-a[1])/(b[0]-a[0])
            intercept=a[1]-slope*a[0]
            lo,hi=sorted((a[0],b[0]))
            segments.append((lo,hi,slope,intercept))
            if abs(slope)>1e-15:
                for y in (y0,y1):
                    x=(y-intercept)/slope
                    if x0<x<x1 and lo<x<hi:stops.add(float(x))
    for i,(lo,hi,m,q) in enumerate(segments):
        for lj,hj,mj,qj in segments[:i]:
            if abs(m-mj)<1e-14:continue
            x=(qj-q)/(m-mj)
            if max(x0,lo,lj)<x<min(x1,hi,hj):stops.add(float(x))
    covered=0.
    stops=sorted(stops)
    for a,b in zip(stops,stops[1:]):
        if b-a<1e-15:continue
        x=(a+b)/2;sections=[]
        for tri in pieces:
            hits=[]
            for (xj,yj),(xk,yk) in zip(tri,np.roll(tri,-1,axis=0)):
                if min(xj,xk)<x<max(xj,xk):
                    hits.append(yj+(yk-yj)*(x-xj)/(xk-xj))
            if len(hits)==2:
                lo,hi=max(y0,min(hits)),min(y1,max(hits))
                if hi>lo:sections.append((lo,hi))
        end=y0
        for lo,hi in sorted(sections):
            covered+=(b-a)*max(0.,hi-max(end,lo));end=max(end,hi)
    return float(max(0.,area-covered)),float(area)


def shell(cap,t):
    # Test the actual visible triangles for six continuous faces of the interior chamber.
    Q=np.array(t['rotation']);origin=np.array(t['origin'])
    limits=np.array([[t['back_edge'],t['front_edge']],[-t['half_width'],t['half_width']],[t['bottom'],t['height']]])
    byid={o['host_id']:o['visible_get'] for o in cap['display_snapshot']['objects']}
    planes={}
    for axis in range(3):
        uv=[j for j in range(3) if j!=axis]
        lo,hi=limits[uv]
        domain=(*lo,*hi)
        for side in range(2):
            pieces=[]
            for m in cap['meshes']:
                if not byid[m['object_id']]:continue
                loc=(np.array(m['vertices'])-origin)@Q
                for ids in m['faces']:
                    v=loc[ids]
                    if np.max(np.abs(v[:,axis]-limits[axis,side]))<2e-14:
                        tri=np.round(v[:,uv],14)
                        if abs(np.linalg.det(tri[1:]-tri[0]))>1e-15:pieces.append(tri)
            area,total=missing_area(pieces,domain)
            planes[str(axis)+str(side)]=dict(missing_m2=area,area_m2=total,covered=area<1e-12)
    closed=all(x['covered'] for x in planes.values())
    assert closed==t['closed'],(t['shape'],planes)
    return dict(fully_closed=closed,planes=planes)

def directions(t):
    rot=np.array(t['rotation'])
    limit=t['height']/(t['front_edge']+.05)
    if t['lip']:limit=min(limit,.55*t['height']/(t['front_edge']+.23))
    d={}
    for k,az in enumerate([0,90,180,270,25,-25]):
        w=math.radians(az)
        for j,slope in enumerate([limit*.58,limit*1.2,.41421356237309503,1.]):
            v=rot@np.array([math.cos(w),math.sin(w),slope])
            d['ORACLE_'+str(k)+'_'+str(j)]=v.tolist()
    d['TOP_ORACLE']=rot[:,2].tolist()
    return d

def build_one(k,t,site):
    from human_eye_plugin.source_region import prepare_region,display_state,_region_image_store,_capture_region_frame
    d=prior.source(k,HERE);cap=d['capture'];row=0;target=t['target'];oi=subject(cap,target)
    sg=shell(cap,t)
    dirs=directions(t);r=prepare_region(cap,{'region':{'object':{'name':target},'source_triangle_indices':[row]}},_camera_directions=list(dirs.items()))
    cover={};poses=[]
    for p in r.cameras['views']:
        o,rows,_,_=raster(cap,p);mask=(o==oi)&(rows==row);n=int(mask.sum())
        cover[p['name']]=dict(samples=n,direction=dirs[p['name']]);poses.append(p)
    assert len(cover)==len(dirs)
    if sg['fully_closed']:assert max(x['samples'] for x in cover.values())==0
    chosen=next((p['name'] for p in poses if cover[p['name']]['samples']>=16),poses[0]['name'])
    file=HERE/'holdout_runs/CAL'/k
    file.mkdir(parents=True,exist_ok=False)
    disp=display_state(cap);r.images=_region_image_store(r,file,disp)
    work=dict.fromkeys(('raster_attempts','raster_completed','PNG_bytes','NPZ_bytes','array_payload_bytes','local_verified_images',
                        'temporary_encoded_archive_bytes','frame_array_decodes','fresh_payload_reuses'),0)
    fr,sample=_capture_region_frame(r,chosen,None,disp,work,{},None,lambda _:None,sampled_pixel=True,primary_source_triangle_index=row)
    op=check_frame(cap,target,row,fr)
    assert op['selected']==cover[chosen]['samples']==sample['selected_surface_pixels']
    prior.write(file/'FRAME.json',fr);prior.write(file/'SAMPLE.json',sample)
    return dict(calibrated=op,reference=chosen,reach=op['selected']>=16,closed_proof=sg,
                grid=cover,independent_reference_rasters=1)

def main():
    site=Path(sys.argv[1]).resolve(strict=True);sys.path.insert(0,str(site))
    truth=prior.read(HERE/'TRUTH.json');result={}
    for k in CASES:
        result[k]=build_one(k,truth[k],site)
        print(k,result[k]['reference'],result[k]['calibrated']['selected'],result[k]['closed_proof']['fully_closed'],flush=True)
    prior.write(HERE/'CALIBRATED.json',result)
if __name__=='__main__':main()
