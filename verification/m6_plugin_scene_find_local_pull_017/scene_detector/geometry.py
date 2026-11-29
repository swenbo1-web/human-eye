"""Current-only whole-surface candidate detection on registered orthographic ray grids."""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, radians, sin, cos

import numpy as np

# Frozen before the holdout. All dimensions are proportions of measured whole-object height.
HEIGHT_PIXELS = 288
ANGLES = (0, 25, -25, 90, -90, 155, -155, 180)
MAX_DETAILS = 12
MAX_RAW_REGIONS_PER_VIEW = 18
MIN_SUPPORTED_GRID_ROWS = 4
MIN_SUPPORTED_PATCH_POINTS = 8
MIN_LOCAL_SILHOUETTE = .006
MIN_LOCAL_DEPTH_MIRROR = .004
MIN_LOCAL_DEPTH_BOWL = .0025
PATCH_SEPARATION = .055
THRESHOLD_BORDER_PX = 2


@dataclass(frozen=True)
class View:
    yaw: int
    pivot: tuple
    near: float
    step: float
    width: int
    height: int

    @property
    def right(self):
        angle = radians(self.yaw)
        return np.array([-sin(angle), cos(angle), 0.])

    @property
    def back(self):
        angle = radians(self.yaw)
        return np.array([cos(angle), sin(angle), 0.])

    @property
    def center(self):
        return np.asarray(self.pivot) + self.near*self.back

    def ray(self, row, col):
        return self.center + (col+.5-.5*self.width)*self.step*self.right + \
               (.5*self.height-row-.5)*self.step*np.array([0.,0.,1.]), -self.back

    def project(self, point):
        pos = np.asarray(point)-self.center
        col = pos @ self.right / self.step + .5*self.width - .5
        row = self.height*.5 - pos[2]/self.step - .5
        return row, col, -(pos @ self.back)

    def public(self):
        return {"yaw_degrees": self.yaw,"width":self.width,"height":self.height,
                "world_center":list(self.pivot),"camera_range_before_aim_point":self.near,
                "world_step_per_pixel":self.step,"camera_right":self.right.tolist(),"camera_back":self.back.tolist(),
                "up_world":[0.,0.,1.],"pixel_sample":"integer array indices, pixel centers"}


def views(world):
    lower, upper = world.min(axis=0), world.max(axis=0)
    h = float(upper[2] - lower[2])
    if not .01 <= h <= 10000:
        raise ValueError("invalid_primary_scene_extent")
    mid = .5*(lower+upper)
    # A global whole-body median before mirrored sampling. Do not use an anatomy band.
    mm = float(np.median(world[:,1]))
    box_width = upper[1]-lower[1]
    if abs(mm-mid[1]) < .08*box_width:
        mid[1] = .5*(mm+mid[1])
    step = h/HEIGHT_PIXELS
    grid_h = HEIGHT_PIXELS+16
    radius = float(np.linalg.norm((world-mid)[:,:2],axis=1).max())
    grid_w = 2*(ceil(radius/step)+6)
    if grid_w > 500:
        raise ValueError("unusually_wide_subject_outside_registered_scan_budget")
    return h, {angle:View(angle,tuple(mid.tolist()),2.0*h+radius,step,grid_w,grid_h) for angle in ANGLES}


def box_average(values, valid, radius):
    def rolled(source):
        padded = np.pad(source, radius)
        integral=np.pad(padded,((1,0),(1,0))).cumsum(0).cumsum(1)
        length=2*radius+1
        return integral[length:,length:]-integral[:-length,length:]-integral[length:,:-length]+integral[:-length,:-length]
    weights = rolled(valid.astype(np.int32))
    total = rolled(np.where(valid, values, 0.))
    return np.divide(total,weights,out=np.zeros(values.shape,dtype=np.float64),where=weights!=0),weights


def supported_edges(valid):
    has = valid.any(axis=1)
    first = np.argmax(valid, axis=1)
    last = valid.shape[1]-1-np.argmax(valid[:,::-1],axis=1)
    return has, first, last


def smooth_rows(values, valid, near, wide):
    def moving(window):
        kernel = np.ones(2*window+1)
        den = np.convolve(valid.astype(np.float64),kernel, mode="same")
        total=np.convolve(np.where(valid,values,0.),kernel, mode="same")
        return np.divide(total,den,out=np.zeros_like(total),where=den>0)
    return moving(near)-moving(wide)


def raw_silhouette(depth, peer, view, h):
    own, left, right = supported_edges(np.isfinite(depth))
    corresponding, reflected_left, reflected_right = supported_edges(np.isfinite(peer))
    good = own & corresponding & ((right-left)>9) & ((reflected_right-reflected_left)>9)
    ncol=depth.shape[1]
    dims = []
    for side, outer, reflect in [(0,left,ncol-1-reflected_right),(1,right,ncol-1-reflected_left)]:
        outward = 2*side-1
        mirror = outward*(outer-reflect)*view.step
        own_fluct = outward*smooth_rows(outer.astype(float),good,2,12)*view.step
        local = smooth_rows(mirror,good,2,14)
        # A local outward/inward contour turn accompanied by a measurable
        # same-current-image mirrored disparity. The affected side is not inferred
        # simply from the sign of the pair difference.
        qualified = good & (abs(local)>=MIN_LOCAL_SILHOUETTE*h) & (abs(own_fluct)>=.0035*h) \
                         & (np.sign(local)==np.sign(own_fluct))
        row_ids=np.flatnonzero(qualified)
        groups=np.split(row_ids,np.flatnonzero((np.diff(row_ids)>2) | (np.diff(np.sign(local[row_ids]))!=0))+1)
        for group in groups:
            if len(group)<MIN_SUPPORTED_GRID_ROWS:
                continue
            order=group[np.argsort(np.abs(local[group]),kind="stable")[::-1]]
            pair_measure=np.median(np.abs(mirror[group]))
            rr=order[0]
            dims.append({"kind":"localized_outline_turn","row":int(rr),"column":int(outer[rr]),
                  "score":float(abs(local[rr])/h+min(pair_measure/h,.026)*.35 + .00032*min(18,len(group))),
                  "extent_px":[int(outer[group].min()),int(group.min()),int(outer[group].max())+1,int(group.max())+1],
                  "sign":"outward_of_local_profile" if local[rr]>0 else "inward_of_local_profile",
                  "amount_world":float(abs(local[rr])),"paired_edge_difference_world":float(abs(mirror[rr])),
                  "rows":int(len(group)),"grid_samples":[[int(q),int(outer[q])] for q in order[:7]]})
    return dims


def raw_depth(depth, peer, normal_alignment, view, h):
    own=np.isfinite(depth)
    paired=np.isfinite(peer[:,::-1])
    valid=own & paired
    mirror=np.subtract(depth,peer[:,::-1],out=np.zeros(depth.shape),where=valid)
    # Actual concavity against a wider neighborhood on the subject-facing side.
    outer,outer_size=box_average(depth,own,8)
    inner,_=box_average(depth,own,2)
    mm_wide,mirror_size=box_average(mirror,valid,10)
    mm_inner,_=box_average(mirror,valid,2)
    bowl=inner-outer
    local_mirror=mm_inner-mm_wide
    _, interior_n = box_average(depth,own,THRESHOLD_BORDER_PX)
    interior=(interior_n>=(2*THRESHOLD_BORDER_PX+1)**2) & (normal_alignment>.32)
    supported=valid & interior & (outer_size>=.88*17**2) & (mirror_size>=.72*21**2)
    passing = supported & (bowl>=MIN_LOCAL_DEPTH_BOWL*h) & (local_mirror>=MIN_LOCAL_DEPTH_MIRROR*h)
    weight=(.55*bowl+.72*local_mirror)/h
    # Quasi-connected region: contiguous accepted samples with 8-connected
    # occupancy. A one-point curvature spike is excluded.
    all_points=set(map(tuple,np.argwhere(passing)))
    regions=[]
    while all_points:
        seed=min(all_points)
        q=[seed]
        all_points.remove(seed)
        members=[]
        for y,x in q:
            members.append((y,x))
            for dy,dx in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,-1),(1,1),(-1,1)):
                cell=(y+dy,x+dx)
                if cell in all_points:
                    q.append(cell)
                    all_points.remove(cell)
        if len(members)<MIN_SUPPORTED_PATCH_POINTS:
            continue
        ys,xs=zip(*members)
        if max(ys)-min(ys)<2 or max(xs)-min(xs)<2:
            continue
        if max(ys)-min(ys)>.18*depth.shape[0] or max(xs)-min(xs)>.30*depth.shape[1]:
            # Separate structures can be reported as unmodelled large shape
            # differences, but do not get a small local repair claim.
            continue
        order=sorted(members,key=lambda point: (-weight[point],point))
        y,x=order[0]
        regions.append({"kind":"local_recess_of_visible_surface","row":int(y),"column":int(x),
             "score":float(weight[y,x]+.00024*min(32,len(members))),
             "extent_px":[int(min(xs)),int(min(ys)),int(max(xs))+1,int(max(ys))+1],
             "sign":"behind_wider_local_surface", "amount_world":float(bowl[y,x]),
             "mirror_local_contrast_world":float(local_mirror[y,x]),
             "support_pixels":len(members),"grid_samples":[[int(r),int(c)] for r,c in order[:11]]})
    return regions


def scan(depths, alignments, camera, h):
    candidates=[]
    for angle, view in camera.items():
        other=-angle if angle not in (0,180) else angle
        silhouettes=raw_silhouette(depths[angle],depths[other],view,h)
        patches=raw_depth(depths[angle],depths[other],alignments[angle],view,h)
        for row in sorted(silhouettes+patches,key=lambda hit: (-hit["score"],hit["kind"],hit["row"],hit["column"]))[:MAX_RAW_REGIONS_PER_VIEW]:
            candidates.append({"yaw":angle,**row})
    return sorted(candidates,key=lambda hit: (-hit["score"],ANGLES.index(hit["yaw"]),hit["row"],hit["column"]))
