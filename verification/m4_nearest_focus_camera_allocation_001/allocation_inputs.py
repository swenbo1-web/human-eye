"""Fixed physical scenes for comparing camera allocation on an unchanged public task."""
from hashlib import sha256
from pathlib import Path
import math
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
PREV = HERE.parents[2] / 'M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001' / 'review/admin'
sys.path.insert(0, str(PREV))
import independent_inputs as prior

# Sizes are screen coordinates only for constructing physical plates. Public requests receive no camera hint.
SPECS = {
    's01': ('q66', 0, 'anchored_wide', 7, 10, (3, -4)),
    's02': ('q62', 1, 'anchored_wide', 8, 9, (-4, 2)),
    's03': ('q66', 2, 'rgb_edge', 6, 5, (2, -2)),
    's04': ('q62', 2, 'long_baseline_pair', 4, 5, (-3, 1)),
    's05': ('q66', 1, 'distant_pair', 6, 5, (4, 0)),
    's06': ('q66', 0, 'two_inclines', 7, 9, (-2, 3)),
    's07': ('q66', 2, 'two_directions', 5, 8, (3, -2)),
    's08': ('q62', 1, 'two_directions', 6, 8, (-2, 3)),
    's09': ('q62', 2, 'two_directions', 4, 7, (-3, 0)),
    's10': ('q66', 0, 'two_islands', 4, 7, (2, 1)),
    's11': ('q66', 1, 'same_owner_closed', 4, 5, (-2, 1)),
    's12': ('q62', 0, 'fifteen', 5, 3, (2, -3)),
    's13': ('q62', 2, 'rgb_edge', 8, 6, (0, 3)),
    's14': ('q62', 2, 'unrelated_grids', 8, 6, (0, 3)),
    's15': ('q66', 1, 'rgb_edge', 4, 4, (-1, -2)),
    's16': ('q63', 0, 'inclined_y', 6, 7, (-2, -1)),
}

def project_xy(pose, world):
    matrix = np.asarray(pose['projection_matrix']) @ np.asarray(pose['view_matrix'])
    clip = matrix @ np.asarray([*world,1.0])
    xy = clip[:2] / clip[3]
    return (xy * [1,-1] + 1) * (np.asarray(pose['size_px']) - 1) / 2

def sheet(plane,holes,level,name):
    # Far-plane parallax may put the other window outside the primary viewport.
    xs=sorted({min(-30,min(r[0] for r in holes)-1),max(545,max(r[2] for r in holes)+1),*[v for r in holes for v in (r[0],r[2])]})
    ys=sorted({min(-30,min(r[1] for r in holes)-1),max(545,max(r[3] for r in holes)+1),*[v for r in holes for v in (r[1],r[3])]})
    vertices=[plane.point(x,y,level) for y in ys for x in xs]
    faces=[]
    for j,(t,b) in enumerate(zip(ys,ys[1:])):
        for i,(l,r) in enumerate(zip(xs,xs[1:])):
            if any(x0<=l<r<=x1 and y0<=t<b<=y1 for x0,y0,x1,y1 in holes):
                continue
            k=j*len(xs)+i
            faces.extend([[k,k+1,k+1+len(xs)],[k,k+1+len(xs),k+len(xs)]])
    return dict(name=name,object_id=name,vertices=vertices,faces=faces)

def double_direction(key, spec):
    base, best, mode, h, w, offset = spec
    data, _, _ = prior.base_scene(base)
    views = prior.proposed_poses(base)
    other = 1 if best == 0 else 0
    primary, secondary = views[best], views[other]
    roles = [(primary,h,w,offset),(secondary,3,4,(1,-2))]
    holes = []
    for pose, height, width, shift in roles:
        visible, _ = prior.full_mask(data['capture'],pose,'Piece',0)
        anchor = np.argwhere(visible).mean(axis=0) + shift
        holes.append(prior.rectangle_in_target(visible,height,width,anchor))
    p,q = prior.Plane(data,primary),prior.Plane(data,secondary)
    for j,level in enumerate((1/128,1.25)):
        x,y,r,b = holes[1]
        pts = np.asarray([project_xy(primary,q.point(cx,cy,level)) for cx,cy in ((x,y),(r,y),(r,b),(x,b))])
        low, high = pts.min(axis=0), pts.max(axis=0)
        rect = (math.floor(low[0]),math.floor(low[1]),math.ceil(high[0]),math.ceil(high[1]))
        panel=sheet(p,[holes[0],rect],level,'Slotted_'+str(j))
        prior.add_object(data['capture'],panel,True)
    data.update(id=key,shape='two_physical_windows_per_layer',clear_direction_world=primary['target_to_eye_unit'])
    prior.rebind(data)
    return data,dict(base=base,calibration_index=best,selected_source_index=0,
                     experiment=mode,world_depths_m=[1/128,1.25],secondary_index=other)

def grids(data):
    # Eight distinct display-visible meshes peripheral to the local target. They leave the target and its shell intact.
    origin = np.asarray(data['origin']); rot = np.asarray(data['rotation'])
    for j in range(8):
        vertices = []
        for y in range(9):
            for x in range(9):
                local = np.array([2.25 + (j%4)/3 + x/512,1.75+(j//4)/2+y/512,-.375+(x%2)/4096])
                vertices.append((origin+rot@local).tolist())
        faces = []
        for y in range(8):
            for x in range(8):
                i=y*9+x
                faces.extend([[i,i+1,i+10],[i,i+10,i+9]])
        name=f'Peripheral_{j:02d}'
        prior.add_object(data['capture'],dict(name=name,object_id=name,vertices=vertices,faces=faces),True)
    prior.rebind(data)

def generate(key,spec):
    if key == 's16':
        base,index,mode,h,w,offset=spec
        data,_,_=prior.base_scene(base)
        pose=prior.proposed_poses(base)[index]
        mask,_=prior.full_mask(data['capture'],pose,'Piece',0)
        cy,cx=np.argwhere(mask).mean(axis=0)+offset
        x,y=round(cx-w/2),round(cy-h/2)
        rect=(x,y,x+w,y+h)
        plane=prior.Plane(data,pose)
        panel,_=prior.grid_panel(plane,[rect],lambda x,y:1/32)
        prior.primitive(panel,prior.crossing(plane,cx,cy,-1/1024,1/4096,1/16384))
        prior.add_object(data['capture'],panel,True)
        data.update(id=key,shape='partly_overlapping_physical_window',clear_direction_world=pose['target_to_eye_unit'])
        prior.rebind(data)
        return data,dict(base=base,calibration_index=index,experiment=mode,selected_source_index=0,hole=rect)
    if spec[2] == 'two_directions':
        return double_direction(key,spec)
    geometry = (spec[0],spec[1],'rgb_edge',*spec[3:]) if spec[2]=='unrelated_grids' else spec
    data,desc = prior.case(key,geometry)
    if spec[2]=='unrelated_grids':
        grids(data)
        desc.update(experiment=spec[2],paired_control='s13',added_display_objects=8,added_triangles=1024)
    data['shape']='camera_allocation_holdout'
    return data,desc

def pin(where):
    folder=where/'holdout_inputs'
    folder.mkdir(parents=True,exist_ok=False)
    index={};truth={}
    for key,spec in SPECS.items():
        data,desc=generate(key,spec)
        raw=prior.g.canonical(data)
        (folder/(key+'.json')).write_bytes(raw)
        index[key]=dict(case=key,sha256=sha256(raw).hexdigest())
        truth[key]=desc
    (where/'TRUTH.json').write_bytes(prior.g.canonical(truth))
    (folder/'INDEX.json').write_bytes(prior.g.canonical(index))
    assert len({prior.g.canonical(prior.source(k,where)['arguments']) for k in index})==1
    print('Pinned',len(index),'geometries',sha256((folder/'INDEX.json').read_bytes()).hexdigest(),flush=True)

if __name__=='__main__':
    arm,where=sys.argv[1],Path(sys.argv[2])
    if arm=='pin':
        pin(where)
    else:
        prior.run(where,arm,Path(sys.argv[3]))
