"""Robust contrast after the protective constraints have changed the axial fields.

This is a diagnostic on G/H only. It cannot promote a numerical comparison
to a scope, a replacement for evidence, or a decision to apply either step.
"""
from fractions import Fraction as F
from pathlib import Path
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,save,loaded,verify,verify_sources,sources_lock,HERE,ensure_isolated,read,hashed
from stroke import evaluate
from scope_shift import study_rows,read_keys
import bench
import chart
import windows
import box_audit
import replicate

TAU = F(.021)
HALF = F(2)
T = windows.TICKS
CUTOFF = int(T*TAU)
METHODS = ('A','E','B','D')


def from_dict(mesh,d):
    p=mesh.at(d['face'],tuple(map(F,d['encoded_weights'])))
    need(list(mesh.faces[p.face])==d['ordered_vertices'])
    need(list(map(float,p.data[:2]))==d['xy'])
    return p


def values_at(mesh,p,sign):
    """Two independent procedures must report the same worst margin."""
    a = box_audit.extrema(mesh,p,HALF)
    r = dict(gap_mm=float(p.gap),sign_kept=p.gap*sign>0,
             at_point=bool(sign*p.gap>TAU),lost_at_point=bool(abs(p.gap)<=TAU),
             inverted_at_point=bool(sign*p.gap < -TAU),
             direction_free=box_audit.verdict(a,"independent",TAU))
    r['kept_2px']=r['direction_free'] and r['sign_kept']
    if not a['inside']:
        return dict(r,worst_signed_gap_mm=None)
    x,y=p.data[:2]
    pts=[]
    area=0
    for tri in mesh.tris.values():
        if any(min(v[d] for v in tri)>p.data[d]+HALF or max(v[d] for v in tri)<p.data[d]-HALF for d in (0,1)):
            continue
        section=[q for _,q in replicate.possible(tri,x,y,HALF)]
        if section:
            pts.extend(section)
            area+=replicate.hull_area(section)
    need(area==4*HALF**2)
    d=1 if p.gap>0 else -1
    need(min(q[2]*d for q in pts)-max(q[3]*d for q in pts)==a["independent"])
    l=min(q[2]*sign for q in pts)
    u=max(q[3]*sign for q in pts)
    r.update(worst_signed_gap_mm=float(l-u),signed_left_min=str(l),signed_right_max=str(u))
    need((l-u>TAU)==r["kept_2px"])
    return r


def prepare_sets(root,site):
    folder,panel,entry,base=study_rows(root,site)
    alt=loaded(read(root/'shift01/SUPPLEMENT.json')['cases'][site])
    plan=loaded(loaded(entry['measurement'])['plans'])
    c=loaded(plan['current']['current'])['current']
    view=c['views']['front']
    need(view["full_resolution"]==[640,640] and not view["crop"] and c['units_m']==1.
       and view['world_camera']==[[1,0,0,0],[0,1,0,0],[0,0,1,.25],[0,0,0,1]])
    scale=F(640)/F(view["scale"])
    jobs={}
    axes={}
    pairs={}
    for tag in ('base','split','smooth'):
        arm=panel['plans'][tag]
        measured=loaded(entry["study"][tag])
        need(measured==loaded(arm["request"]) and arm['status']=='guarded')
        j,keys=bench.revisit(folder,site,arm)
        post=base if tag=='base' else alt[tag]
        need(post['status']=='checked' and post['collision']['ok'])
        if not post['D']['visibility']['ok']:
            keys.pop("D",None)
        else:
            keys["D"]=read_keys(post,j)
        if jobs:
            other=jobs['base']
            need(np.array_equal(j.tri,other.tri) and np.array_equal(j.xyz,other.xyz)
                 and np.array_equal(j.support,other.support) and np.array_equal(j.free,other.free))
        jobs[tag]=j
        if not axes:
            for i in sorted(set(j.patch.ravel().tolist())):
                x,y=map(F,map(float,j.xyz[i,:2]))
                axes[i]=(F(320)+scale*x,F(320)-scale*y)
        raw=F(measured['candidate']['fraction'])
        need(raw==F(measured['candidate']['numerator'],64))
        data={'initial':{i:(F(float(j.xyz[i,2]))-F(float(j.target[i,2])))*raw*1000 if j.moving[i] else F(0)
                      for i in axes}}
        for method in METHODS:
            if method in keys:
                dest=evaluate(j.xyz[:,2],keys[method])
                data[method]={i:(F(float(j.xyz[i,2]))-F(float(dest[i])))*1000 for i in axes}
        gains={m:float(j.statistics(keys[m])['improved_mm']) for m in METHODS if m in keys}
        pairs[tag]=dict(data=data,gains=gains,strict=post['D']['can_reach'])
    faces={int(i):tuple(map(int,j.tri[i])) for i in j.support}
    return entry,jobs,pairs,faces,axes


def layout(grid,r,sg):
    """Lower bounds on min(s L), min(-s R) for every admissible position."""
    k=(2*r).bit_length()-1
    part=grid.blocks[k]
    off=2*r-2**k
    q=windows.minima(part,off) if off else part
    i,j=(0,3) if sg>0 else (1,2)
    return q[:,:,i],q[:,:,j]


def envelope(ls,rs,variant):
    """Same policy on both arms vs policies unknown separately."""
    cols=[a+b for a,b in zip(ls,rs)]
    if variant=='coupled':
        q=np.minimum.reduce(cols)
    else:
        need(variant=='independent')
        q=np.minimum.reduce(ls)+np.minimum.reduce(rs)
    return q


def multi(tests,old,mode_set,sign,variant):
    """Compare policies with no discretionary target or sign change. Allow old inset peak as a control."""
    grids=[tests[m]['grid'] for m in mode_set]
    peaks=[tests[m]["peak"] for m in mode_set]
    need(all(g.shape==grids[0].shape and g.nodes.keys()==grids[0].nodes.keys() for g in grids))
    if any(abs(v.gap)<=TAU for v in peaks):
        return dict(status='no_centre_on_one_field',acceptable=False)
    def margins(r):
        l,u=zip(*(layout(g,r,sign) for g in grids))
        return envelope(l,u,variant)
    valid=np.logical_and.reduce([tests[m]["allowed"] for m in mode_set])
    r=4
    q=margins(r)
    allowed=valid[r:r+q.shape[0],r:r+q.shape[1]]
    indexes=allowed & (q+2>CUTOFF)
    approx=int(q[indexes].max(initial=windows.BAD))
    # All rounding ties, plus the old signed position even if off-grid.
    choices=[grids[0].spot((j+r,i+r)) for j,i in zip(*np.nonzero(indexes & (q+2>approx)))]
    choices.append(old)
    candidates=[]
    for choice in choices:
        bounds=[]
        for peak,g in zip(peaks,grids):
            p=g.mesh.at(choice.face,choice.bary)
            if sign*p.gap<=TAU or 2*sign*p.gap<abs(peak.gap):
                break
            vals=box_audit.extrema(g.mesh,p,HALF)
            if not vals["inside"] or vals["independent"]<=TAU:
                break
            left,right=vals["independent_where"]
            bounds.append((sign*left[2],-sign*right[3]))
        if len(bounds)==len(grids):
            margin=(min(a+b for a,b in bounds) if variant=='coupled'
                    else min(a for a,b in bounds)+min(b for a,b in bounds))
            if margin>TAU:
                candidates.append((margin,choice))
    if not candidates:
        # Any 2 px square contains a half pixel centred 1.5 px square. No barycentric or amplitude filter.
        raw=margins(3)
        excluded=(int(raw.max())+2<=CUTOFF)
        return dict(status="no_square_anywhere" if excluded else "unresolved_off_grid_or_amplitude",
                    acceptable=False,all_plane_outer_gap_mm=(int(raw.max())+2)/T)
    value,choice=max(candidates,key=lambda x:(x[0],-x[1].data[1],-x[1].data[0]))
    sides=[]
    for g in grids:
        witness=g.mesh.at(choice.face,choice.bary)
        item=values_at(g.mesh,witness,sign)
        need(item['kept_2px'])
        sides.append((F(item['signed_left_min']),-F(item['signed_right_max'])))
    need((min(a+b for a,b in sides) if variant=='coupled' else
          min(a for a,b in sides)+min(b for a,b in sides))==value)
    return dict(status='proved',acceptable=True,center_face=choice.face,bary=list(map(str,choice.bary)),
           xy=list(map(float,choice.data[:2])),min_gap_mm=float(value),min_gap_exact=str(value))


def compare(fields,old,entry,jobs,tag,tris,xy):
    sign=1 if old["difference_mm"]>0 else -1
    base,peer=fields["base"],fields[tag]
    tests={}
    results={}
    for method in ('initial',*METHODS):
        if method not in base['data'] or method not in peer['data']:
            results[method]=dict(unverified=True)
            continue
        a,b=base['data'][method],peer['data'][method]
        mesh=chart.Chart({i:(*xy[i],a[i],b[i]) for i in xy},tris,TAU)
        peak=mesh.peak()
        old_spot=from_dict(mesh,old)
        current=values_at(mesh,old_spot,sign)
        raw_face=max(mesh.vertices,key=lambda v:abs(a[v]-b[v]))
        point=chart.Spot(None,(),mesh.vertices[raw_face])
        ray=box_audit.extrema(mesh,point,HALF)
        support=jobs['base'].anchor
        index,weights=support
        need(index in tris)
        gap=sum((a[n]-b[n])*F(float(c)) for n,c in zip(mesh.faces[index],weights))
        if method=="initial":
            need(abs(float(old_spot.gap)-old['difference_mm'])<1.e-13)
            need(current['kept_2px']==((old['radii']['independent']['half_width_px'] or 0)>=2))
            best=entry['pairs'][tag]['window']['centres']['S']
        else:
            selected=windows.choose(mesh)
            best=selected['centres']['S']
        new=from_dict(mesh,best)
        grid=windows.Windows(mesh)
        allowed=grid.candidates(peak)
        for k,(_,_,_,n,_) in grid.nodes.items():
            if n*sign<=0:
                allowed[k]=False
        tests[method]=dict(grid=grid,peak=peak,allowed=allowed)
        fresh=values_at(mesh,new,sign)
        width=best["radii"]["independent"]["half_width_px"]
        need(((width or 0)>=2)==fresh["direction_free"])
        valid_material=method!='initial' and min(base['gains'][method],peer['gains'][method])>.021
        results[method]=dict(at_old=current,at_new=fresh,peak_mm=float(peak.gap),
           fresh_sign_changed=new.gap*sign<0,fresh_face=new.face,fresh_px=best["xy"],new_width=width,
           raw_peak_id=int(raw_face),raw_peak_mm=float(point.gap),
           raw_box=box_audit.verdict(ray,'independent',TAU),station2_mm=float(gap),
           both_gains_at_scale=valid_material,
           both_D_constructive=method=='D' and base["strict"]==peer["strict"]=="constructive",
           both_signs_over_scale=min(a[i]-b[i] for i in a)<-TAU and max(a[i]-b[i] for i in a)>TAU)
    summary={}
    for name,modes in (('AEB',('A','E','B')),('AEB_D',METHODS),('same_prior',('initial',*METHODS))):
        if all(m in tests for m in modes):
            summary[name]={v:multi(tests,from_dict(tests[modes[0]]['grid'].mesh,old),modes,sign,v)
                           for v in ('coupled','independent')}
    return dict(guards=results,combined=summary)


def run(root):
    source=pin(root/'shift01/SUPPLEMENT.json')
    guide=loaded(source)
    verify_sources(loaded(guide["lock"])["new_code"])
    out=root/'witness01'
    out.mkdir()
    head=save(out/'LOCK.json',dict(source=source,kind='exploratory_only',files=sources_lock([Path(__file__).resolve()])))
    records={}
    for site in guide['cases']:
        t=time.perf_counter()
        entry,jobs,fields,faces,axes=prepare_sets(root,site)
        rows={tag:compare(fields,entry['pairs'][tag]['window']['centres']['S'],entry,jobs,tag,faces,axes)
              for tag in ('split','smooth')}
        records[site]=save(out/(site+'.json'),dict(elapsed_s=time.perf_counter()-t,site=site,pairs=rows))
        print(site,round(time.perf_counter()-t,2),flush=True)
    verify_sources(loaded(head)['files'])
    return save(out/'SUMMARY.json',dict(lock=head,cases=records))


if __name__=="__main__":
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True)))
