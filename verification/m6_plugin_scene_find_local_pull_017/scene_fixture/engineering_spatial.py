"""Independent source and visibility tests on saved native geometry."""

from __future__ import annotations

import numpy as np

COMMON_ANGLES={0.,-25.,25.}
EPS=2e-5


def get_view(views,yaw):
    unique=[spec for key,spec in views.items() if float(key)==float(yaw)]
    if len(unique)!=1:
        raise ValueError("Witness has no unique registered view")
    return unique[0]


def ray(view,pixel_rc):
    row,col=np.asarray(pixel_rc,dtype=float)
    width,height=int(view["width"]),int(view["height"])
    if not (0<=row<height and 0<=col<width):
        raise ValueError("Native observation pixel outside registered field")
    back=np.asarray(view["camera_back"],dtype=np.float64)
    right=np.asarray(view["camera_right"],dtype=np.float64)
    up=np.asarray(view["up_world"],dtype=np.float64)
    center=np.asarray(view["world_center"],dtype=np.float64)
    step=float(view["world_step_per_pixel"])
    r=float(view["camera_range_before_aim_point"])
    origin=center+r*back+(col+.5-.5*width)*step*right+(.5*height-row-.5)*step*up
    return origin,-back


def triangle_hit(origin,direction,tri):
    """Compute first aligned triangle hit distances independently of Blender BVH."""
    a,u,v=tri[:,0],tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]
    cross=np.cross(direction,v)
    det=np.einsum("ij,ij->i",u,cross)
    permitted=np.abs(det)>1.e-12
    q=origin-a
    bary_v=np.cross(q,u)
    weight_b=np.divide(np.einsum("ij,ij->i",q,cross),det,out=np.zeros_like(det),where=permitted)
    weight_c=np.divide(np.einsum("ij,j->i",bary_v,direction),det,out=np.zeros_like(det),where=permitted)
    t=np.divide(np.einsum("ij,ij->i",v,bary_v),det,out=np.zeros_like(det),where=permitted)
    valid=permitted & (weight_b>=-1.e-7) & (weight_c>=-1.e-7) & (weight_b+weight_c<=1+1.e-7) & (t>=0)
    return np.where(valid,t,np.inf)


def ray_aabb(origin,direction,box):
    if box is None:
        return np.inf
    lower,upper=np.asarray(box)
    first,last=0.,np.inf
    for i in range(3):
        if abs(direction[i])<1.e-14:
            if not lower[i]-EPS<=origin[i]<=upper[i]+EPS:
                return np.inf
            continue
        a,b=sorted(((lower[i]-origin[i])/direction[i],(upper[i]-origin[i])/direction[i]))
        first=max(first,a)
        last=min(last,b)
    return first if first<=last else np.inf


class Source:
    def __init__(self,arrays,blocker):
        self.world=arrays["world"]
        self.vertices=arrays["triangles"]
        self.triangle_xyz=self.world[self.vertices]
        self.polygon_ids=arrays["polygon_ids"]
        self.blocker=blocker

    def hits(self,view,pixel):
        origin,direction=ray(view,pixel)
        precise=triangle_hit(origin,direction,self.triangle_xyz)
        first=int(np.argmin(precise))
        return origin,direction,first,precise,ray_aabb(origin,direction,self.blocker)

    def verify(self,note,views):
        target=float(note["yaw"])
        view=get_view(views,target)
        if note["status"]!="verified_visible_native_surface":
            raise ValueError("Tool did not report a first native surface")
        tri,poly=int(note["triangle"]),int(note["polygon"])
        if not (0<=tri<len(self.vertices)):
            raise ValueError("Native triangle out of source bounds")
        if self.vertices[tri].tolist()!=note["vertices"] or int(self.polygon_ids[tri])!=poly:
            raise ValueError("Triangle does not match saved vertex and polygon IDs")
        bary=np.asarray(note["barycentric"],dtype=np.float64)
        position=np.asarray(note["xyz_world"],dtype=np.float64)
        if bary.shape!=(3,) or position.shape!=(3,) or abs(bary.sum()-1.)>EPS or min(bary)<-EPS:
            raise ValueError("Returned barycentrics are not on the cited triangle")
        local_error=float(np.linalg.norm(bary@self.triangle_xyz[tri]-position))
        if local_error>EPS:
            raise ValueError("Returned native point differs from barycentric reconstruction")
        origin,direction,nearest,all_dist,occlusion=self.hits(view,note["pixel_rc"])
        depth=float(note["camera_ray_distance_world"])
        first_depth=float(all_dist[nearest])
        if not np.isfinite(all_dist[tri]) or abs(all_dist[tri]-first_depth)>EPS or occlusion+EPS<all_dist[tri]:
            raise ValueError("Native point was not the current first visible surface")
        error=float(np.linalg.norm(origin+depth*direction-position))
        if abs(all_dist[tri]-depth)>EPS or error>EPS:
            raise ValueError("Cited pixel and depth do not produce the claimed source point")
        return dict(yaw=target,registered_common_angle=target in COMMON_ANGLES,triangle=tri,polygon=poly,
                    vertices=self.vertices[tri].tolist(),xyz_world=position.tolist(),
                    barycentric=bary.tolist(),ray_residual=error,barycentric_residual=local_error)

    def first_blocker(self,view,pixel):
        _,_,nearest,distance,occlusion=self.hits(view,pixel)
        return bool(np.isfinite(occlusion) and occlusion+EPS<distance[nearest])


def projected_overlap(points,view):
    """Read the hidden support only after the observed output is sealed."""
    center=np.asarray(view["world_center"],dtype=np.float64)
    right=np.asarray(view["camera_right"],dtype=np.float64)
    up=np.asarray(view["up_world"],dtype=np.float64)
    step=float(view["world_step_per_pixel"])
    row=.5*float(view["height"])-((points-center)@up)/step-.5
    col=.5*float(view["width"])+((points-center)@right)/step-.5
    a=np.column_stack((row,col))
    return a.min(axis=0)-1.,a.max(axis=0)+1.
