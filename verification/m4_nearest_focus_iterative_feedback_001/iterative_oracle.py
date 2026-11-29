"""Independent clipping, pixel-mask, timing and first-depth checks for each recorded feedback batch."""

from fractions import Fraction as F

import numpy as np


def clip(poly, signed):
    result=[]
    for a,b in zip(poly,poly[1:]+poly[:1],strict=True):
        u,v=signed(a),signed(b)
        if u>=0:
            result.append(a)
        if u*v<0:
            t=u/(u-v)
            x,y=a
            result.append((x+t*(b[0]-x),y+t*(b[1]-y)))
    return result


def strict_region(capture,pose,identity,target,shape,guard,clip_guard,pixel,foreground):
    """Recover view clip and depth halfplanes from original current triangles, independently."""
    if guard<=0 or not 0<clip_guard<1:
        raise ValueError('negative_conservative_depth_margin')
    source=foreground.face(capture,pose,target,pixel)
    blocker=foreground.face(capture,pose,identity,pixel)
    u=[p[:2] for p in blocker]
    if pixel.signed(*u)==0:
        return {'overlap':[],'permitted':[],'before':[],'after':[]}
    overlap=pixel.intersection(shape,u)
    if not abs(pixel.area(overlap)):
        return {'overlap':[],'permitted':[],'before':[],'after':[]}
    def depth(point, triangle):
        return foreground.interpolate(point,triangle,3,pixel)
    def projected_z(point, triangle):
        return foreground.interpolate(point,triangle,2,pixel)
    def gap(point):
        return depth(point,source)-depth(point,blocker)
    before=[gap(p) for p in overlap]
    if not all(-1<p[2]<1 and p[3]>0 for p in source):
        raise ValueError('selected_target_triangles_not_strictly_in_original_orthographic_view')
    permitted=overlap
    permitted=clip(permitted,lambda p:projected_z(p,blocker)+1-clip_guard)
    permitted=clip(permitted,lambda p:1-clip_guard-projected_z(p,blocker))
    permitted=clip(permitted,lambda p:depth(p,blocker)-guard)
    permitted=clip(permitted,lambda p:gap(p)-guard)
    if not abs(pixel.area(permitted)):
        permitted=[]
    side=pose['size_px'][0]
    area_target=abs(pixel.signed(*source))
    area_foreground=abs(pixel.signed(*blocker))
    expected=(max(abs(p[3]) for p in (*source,*blocker))
              *max(side**2/area_target,side**2/area_foreground,F(1))/(1<<36))
    return {'overlap':overlap,'permitted':permitted,'before':before,'guard':expected,'clip_guard':clip_guard,
            'after':[gap(p) for p in permitted],'gap':gap,'blocker_xy':u,
            'clip_z':lambda p:tuple(projected_z(p,t) for t in (source,blocker)),
            'depths':lambda p:tuple(depth(p,t) for t in (source,blocker))}


def same_shape(raw,actual,pixel):
    reported=[tuple(map(F,row)) for row in raw]
    a,b=abs(pixel.area(reported)),abs(pixel.area(actual))
    if not a or not b:
        return a==b==0
    overlap=abs(pixel.area(pixel.intersection(reported,pixel.boundary(actual))))
    return float(max(a,b)-overlap)<=max(1e-7,float(b)*2e-9)


def parse_spans(raw,pose):
    width,height=pose['size_px']
    result=set()
    for y,a,b in raw:
        if not all(type(x) is int for x in (y,a,b)) or not 0<=y<height or not 0<=a<=b<width:
            raise ValueError('invalid_current_camera_exclusion_address')
        row={(y,x) for x in range(a,b+1)}
        if result & row:
            raise ValueError('duplicate_current_camera_removal_inside_face')
        result.update(row)
    return result


def certified_pixels(coords,proof,guard,pixel):
    for y,x in coords:
        p=pixel.pixel_center(y,x)
        if not proof['permitted'] or not pixel.inside(p,proof['blocker_xy'],strict=True):
            return False
        source_z,blocker_z=proof['clip_z'](p)
        clip_guard=proof['clip_guard']
        if (proof['gap'](p)<=guard or not -1<source_z<1
                or not -1+clip_guard<blocker_z<1-clip_guard):
            return False
        source_depth,blocker_depth=proof['depths'](p)
        if not (source_depth>0 and blocker_depth>guard):
            return False
    return True


def pixel_regions(frame,oid,source_row=0):
    """Count connected source regions in closed frame arrays, preserving thin disjoint evidence."""
    with np.load(frame['NPZ']['path'],allow_pickle=False) as f:
        source=(f['owners']==oid)&(f['triangle_ids']==f['face_patch_offsets'][oid]+source_row)
        source&=np.isfinite(f['depth'])&(f['depth']>0)
        todo=set(zip(*np.where(source),strict=True))
    components=[]
    while todo:
        start=min(todo)
        todo.remove(start)
        component=[start]
        queue=[start]
        while queue:
            y,x=queue.pop()
            adjacent={(y-1,x),(y+1,x),(y,x-1),(y,x+1)}&todo
            todo.difference_update(adjacent)
            queue.extend(adjacent)
            component.extend(adjacent)
        regions=list(zip(*component,strict=True))
        components.append({'pixels':len(component),'row_bounds':[int(min(regions[0])),int(max(regions[0]))],
                           'column_bounds':[int(min(regions[1])),int(max(regions[1]))]})
    return sorted(components,key=lambda item:(-item['pixels'],item['row_bounds'],item['column_bounds']))
