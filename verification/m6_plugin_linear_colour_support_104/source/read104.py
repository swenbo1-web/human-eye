"""Reopen diagnostic EXRs in Blender and measure same-material single-tap contributions."""
from pathlib import Path
from time import perf_counter_ns
import sys

import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import source104 as src
from witness104 import SIZE,N,geometry


def read_exr(record):
    import bpy
    buf=bpy.data.images.load(str(src.check(record["exr"])),check_existing=False)
    assert tuple(buf.size)==(SIZE,SIZE)
    values=np.array(buf.pixels[:],dtype=np.float32).reshape(SIZE,SIZE,4)[:,:,:3]
    bpy.data.images.remove(buf)
    assert src.sha(values.tobytes())==record["hash_rgb32"]
    return values.astype(float)


def srgb(rgb):
    return 255*np.where(rgb<=.0031308,12.92*rgb,1.055*rgb**(1/2.4)-.055)


def read_inputs(entry,edge):
    import bpy
    image=bpy.data.images.load(str(src.check(entry['colour_source']['current']['image'])),check_existing=False)
    values=np.empty(edge*edge*4,dtype=np.float32)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    return np.rint(values.reshape(edge,edge,4)[::-1,:,:3]*255).astype(np.uint8)


def ray_batch(scene,owner,triangle,shot,samples):
    import bpy
    from mathutils import Vector
    graph=bpy.context.evaluated_depsgraph_get()
    mat=np.array(shot['matrix'])
    axis=Vector(-mat[:3,2])
    steps=shot['ortho_scale']/SIZE
    truth=(samples@np.array(shot['to_bary']))@triangle
    first=np.zeros(len(samples),bool)
    offset=np.full(len(samples),np.inf)
    for i,position in enumerate(mat[:3,3]+steps*(samples[:,:2]@mat[:3,:2].T)):
        ok,where,_,face,obj,_=scene.ray_cast(graph,Vector(position),axis)
        if ok and obj.original==owner and face==shot['native']:
            first[i]=True
            offset[i]=float(np.linalg.norm(np.array(where)-truth[i]))*1000
    return first,offset


def survey(root,group):
    import bpy
    plans=src.read(root.with_name(root.name+"_inputs")/(group+"_PLAN.json"))
    edge=plans["edge"]
    eps=plans["margin"]
    current=src.read(src.check(plans['source']))[group]
    archive=[src.read(root/group/tag/'FRAMES.json') for tag in ('texture','healthy')]
    xyz,faces,uv=geometry(current['texture'],edge)
    tex,ref=[read_inputs(current[k],edge) for k in ('texture','healthy')]
    assert int(np.sum(np.any(tex!=ref,axis=2)))==197
    changed=(tex!=ref).any(axis=2)
    bpy.ops.wm.open_mainfile(filepath=str(src.check(current['texture']['blend'])),load_ui=False,use_scripts=False)
    scene,obj,tex_node=src.actual(current['texture'],'Linear')
    y,x=np.indices((SIZE,SIZE))
    xy1=np.c_[x.ravel()-N,y.ravel()-N,np.ones(SIZE*SIZE)]
    data=[]
    for a,b in zip(archive[0]['frames'],archive[1]['frames'],strict=True):
        for k in ('tag','native','view','variant','axis','sign','texel','filter','to_uv','to_bary','matrix','ortho_scale'):
            assert a[k]==b[k]
        left,right=read_exr(a),read_exr(b)
        delta=(srgb(left)-srgb(right)).reshape(-1,3)
        lookup=np.array(a["to_uv"])
        mapping=np.array(a["to_bary"])
        assert np.allclose(mapping@uv[a['native']],lookup,atol=1e-8,rtol=0)
        centers=xy1@lookup
        radii=.5*np.abs(lookup[:2]).sum(0)
        tap=np.array(a['texel'])
        col,row=tap
        delta_tap=tex[row,col].astype(float)-ref[row,col]
        amplitude=np.max(np.abs(delta),axis=1)
        nominal=centers-(tap+.5)
        weight=np.prod(np.maximum(0,1.-np.abs(nominal)),axis=1)
        predicted=weight[:,None]*delta_tap
        expected=np.max(np.abs(delta-predicted),axis=1)
        i=N*SIZE+N
        base=dict(view=a['view'],tag=a['tag'],mode=a['variant'],face=a['native'],texel=tap.tolist(),
                  original_texels=[tex[row,col].tolist(),ref[row,col].tolist()],texel_delta=delta_tap.tolist(),
                  center_hit_error_mm=a["hit_mm"],center_uv=centers[i].tolist(),center_delta=delta[i].tolist(),
                  center_floor=np.floor(centers[i]).astype(int).tolist(),center_weight=float(weight[i]),
                  center_linear_expectation=predicted[i].tolist(),center_barycentric=mapping[2].tolist(),
                  pixel_uv_half_span=radii.tolist(),margin=eps,exr=[a["exr"],b["exr"]])
        if a["tag"]=='witness':
            self_tap=np.floor(centers[i]-.5).astype(int)
            taps=[]
            for tx in range(self_tap[0],self_tap[0]+2):
                for ty in range(self_tap[1],self_tap[1]+2):
                    w=float(np.prod(1.-np.abs(centers[i]-np.array([tx,ty])-.5)))
                    taps.append(dict(x=tx,y=ty,changed=bool(changed[ty,tx]),weight=w))
            assert sum(t["changed"] for t in taps)==1
            assert (amplitude[i]==0 if a["filter"]=="Closest" else expected[i]<.1)
            data.append(dict(base,taps=taps))
            continue
        # The entire pixel square must lie inside the same projected triangle, and all other
        # tap footprints intersecting the square must contain unchanged pixels in the atlas.
        native=np.min(xy1@mapping-.5*np.abs(mapping[:2]).sum(0),axis=1)>0
        axis=a['axis']
        direction=a['sign']
        along=nominal[:,axis]*direction
        only=native & (np.abs(nominal[:,1-axis])<.45) & (along>.5+eps+radii[axis])
        for other in np.column_stack(np.where(changed))[:,::-1]:
            if not np.array_equal(tap,other):
                only &= ~np.all(np.abs(centers-(other+.5))<=1+eps+radii,axis=1)
        first,errors=ray_batch(scene,obj,xyz[faces[a['native']]],a,xy1[only])
        assert first.any()
        active=only.copy()
        active[only]=first & (errors<.001)
        inside=active & (along+radii[axis]<1.-eps)
        outside=active & (along-radii[axis]>1.+eps)
        band=active & ~(inside|outside)
        assert inside.any() and outside.any()
        nonzero=active & (amplitude>0)
        assert nonzero.any()
        def marker(k):
            return dict(exr_bottom_left_index=[int(k%SIZE),int(k//SIZE)],uv=centers[k].tolist(),
                        barycentric=(xy1[k]@mapping).tolist(),distance=float(along[k]),weight=float(weight[k]),
                        expected_delta=predicted[k].tolist(),actual_delta=delta[k].tolist())
        peak=np.argmax(np.where(nonzero,along,-np.inf))
        base.update(fully_inside_triangle=int(native.sum()),isolated_single_changed_tap=int(only.sum()),
            first_layer_identical=int(first.sum()),max_ray_error_mm=float(errors[first].max()),
            eligible_centers=int(active.sum()),unqualified_other_pixels=int(len(xy1)-active.sum()),
            inside=int(inside.sum()),inside_changed=int((inside & nonzero).sum()),
            uncertainty_band=int(band.sum()),band_changed=int((band&nonzero).sum()),
            outside=int(outside.sum()),outside_changed=int((outside&nonzero).sum()),
            max_outside_delta=float(amplitude[outside].max()),farthest_changed=marker(peak),
            far_control=marker(np.argmax(np.where(outside,along,-np.inf))),
            added_region=marker(np.argmin(np.where(inside,np.abs(along-.75),np.inf))),
            maximum_observed_weight_error=float((expected[active]/np.max(np.abs(delta_tap))).max()),
            observed_outer_excess_in_margins=float((along[peak]-1.)/eps))
        data.append(base)
    return data


def compute(folder,source):
    results={}
    begin=perf_counter_ns()
    for group in ('cases','lee'):
        cases=survey(source,group)
        src.dump(folder/(group+"_RESULTS.json"),cases)
        sweeps=[q for q in cases if q["tag"]!="witness"]
        witness=[q for q in cases if q["tag"]=="witness"]
        totals={k:sum(t[k] for t in sweeps) for k in ('eligible_centers','inside','inside_changed','uncertainty_band',
                                                       'band_changed','outside','outside_changed')}
        results[group]=dict(totals=totals,witness=witness,
                        extremes={mode:{k:max(row[k] for row in sweeps if row["mode"]==mode) for k in
                                 ('max_outside_delta','max_ray_error_mm','maximum_observed_weight_error',
                                  'observed_outer_excess_in_margins')} for mode in ('fine','wide')})
    src.dump(folder/'RESULTS.json',dict(groups=results,elapsed_ns=perf_counter_ns()-begin))


if __name__=='__main__':
    if '--' in sys.argv:
        folder=Path(sys.argv[-1])
        compute(folder,src.RAW/'samples_001')
    else:
        print(src.run(sys.argv[1],Path(__file__).resolve()))
