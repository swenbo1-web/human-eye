"""Complete displayed first hits in a fixed registered orthographic pixel lattice.

The varying pose is represented by an orthonormal camera basis. Axis-projected
triangle bounds are only conservative candidates for exact ray/triangle tests.
No depth grid, nominal source or horizontal-only world axis culls another layer.
"""
from collections import Counter, OrderedDict
from dataclasses import dataclass
from math import cos, radians, sin
from numbers import Integral, Real
from time import perf_counter_ns

import numpy as np


VISIBLE = "verified_visible_native_surface"
BLOCKED = "blocked_by_nearer_foreground"
AMBIGUOUS = "first_surface_order_ambiguous"
BACKGROUND = "missing_subject_surface"
ARCHIVE_MISMATCH = "nearest_hit_not_bound_to_source_triangle"
ANGLES = (0, 25, -25, 90, -90, 155, -155, 180)
MAX_SURVEY_RAYS = 1024
MAX_WIDTH = 768
HEIGHT = 304
MAX_TRIANGLES = 500_000
MAX_DISPLAY_MESHES = 32
MAX_CACHE = 2


def need(condition, why):
    if not condition:
        raise ValueError(why)


@dataclass(frozen=True)
class Camera:
    yaw: float
    pitch: float
    pivot: tuple
    near: float
    step: float
    width: int
    height: int

    def __post_init__(self):
        need(type(self.width) is int and 1 <= self.width <= MAX_WIDTH and type(self.height) is int
             and self.height == HEIGHT and len(self.pivot) == 3 and np.isfinite(
                 (*self.pivot, self.near, self.step, self.yaw, self.pitch)).all()
             and self.near>0 and self.step>0 and -180 <= self.yaw <= 180 and abs(self.pitch)<90,
             "invalid metric orthographic pose or viewport")
        axes = self.axes
        need(np.allclose(axes.T @ axes,np.eye(3),rtol=0,atol=2e-15)
             and np.linalg.det(axes)>0, "camera basis is not orthonormal")

    @classmethod
    def registered(cls, meta):
        yaw = meta["yaw_degrees"]
        need(type(yaw) is int and yaw in ANGLES, "unexpected originally registered yaw")
        view = cls(yaw, 0, tuple(map(float, meta["world_center"])),
                   float(meta["camera_range_before_aim_point"]), float(meta["world_step_per_pixel"]),
                   meta["width"], meta["height"])
        for name, vector in (("camera_right",view.right),("up_world",view.up),("camera_back",view.back)):
            need(np.asarray(meta[name]).shape==(3,) and
                 np.allclose(meta[name], vector, rtol=0, atol=1e-14), "original camera axes mismatch")
        need(meta["pixel_sample"] == "integer array indices, pixel centers",
             "original pixel-centre convention mismatch")
        return view

    @classmethod
    def moved(cls, meta, yaw_deg, pitch_deg):
        base = meta if isinstance(meta, cls) else cls.registered(meta)
        need(isinstance(yaw_deg, Real) and not isinstance(yaw_deg, bool) and
             isinstance(pitch_deg, Real) and not isinstance(pitch_deg, bool), "non-numeric candidate pose")
        return cls(float(yaw_deg),float(pitch_deg),base.pivot,base.near,base.step,base.width,base.height)

    @property
    def yaw_degrees(self):
        return self.yaw

    @property
    def pitch_degrees(self):
        return self.pitch

    @property
    def right(self):
        y = radians(self.yaw)
        return np.array([-sin(y), cos(y), 0.])

    @property
    def back(self):
        y,p = map(radians, (self.yaw,self.pitch))
        return np.array([cos(p)*cos(y), cos(p)*sin(y), sin(p)])

    @property
    def up(self):
        # Preserve the archive's *exact* (0,0,1) for horizontal views.
        if self.pitch == 0:
            return np.array([0.,0.,1.])
        return np.cross(self.back, self.right)

    @property
    def axes(self):
        return np.column_stack((self.right,self.up,self.back))

    @property
    def center(self):
        return np.asarray(self.pivot) + self.near*self.back

    def ray(self, row, col):
        xy = (col+.5-self.width*.5)*self.step
        z = (self.height*.5-row-.5)*self.step
        return self.center + xy*self.right + z*self.up, -self.back

    def project(self, points):
        local = (np.asarray(points,dtype=np.float64)-self.center) @ self.axes
        return (self.height*.5-.5-local[...,1]/self.step,
                local[...,0]/self.step+self.width*.5-.5, -local[...,2])

    def public(self):
        origin, inward = self.ray(0,0)
        pose = np.eye(4)
        pose[:3,:] = np.column_stack((self.step*self.right,-self.step*self.up,inward,origin))
        inverse = np.linalg.inv(pose)
        return {"yaw_degrees": self.yaw,"pitch_degrees": self.pitch,"width": self.width,"height": self.height,
                "world_center": list(self.pivot),"camera_range_before_aim_point": self.near,
                "world_step_per_pixel": self.step,"camera_right": self.right.tolist(),
                "camera_back": self.back.tolist(),"up_world": self.up.tolist(),
                "camera_origin_center_world": self.center.tolist(),
                "pixel_sample": "integer array indices, pixel centers",
                "matrix_input": ["column","row","ray_distance_m","homogeneous"],
                "world_from_column_row_distance": pose.tolist(),
                "column_row_distance_from_world": inverse.tolist()}


def specimen(world, faces, polygons):
    points = np.asarray(world,dtype=np.float64)
    order = np.asarray(faces)
    need(points.ndim==2 and points.shape[1]==3 and np.isfinite(points).all() and
         order.ndim==2 and order.shape[1]==3 and order.dtype.kind in "iu" and len(order)<=MAX_TRIANGLES,
         "invalid displayed ordered triangle source")
    need(not len(order) or (int(order.min())>=0 and int(order.max())<len(points)),
         "display geometry face references unknown source vertex")
    face_order = np.asarray(order,dtype=np.int64)
    if polygons is None:
        poly_order = np.full(len(order), -1,dtype=np.int64)
    else:
        polygon_source = np.asarray(polygons)
        need(polygon_source.shape==(len(order),) and polygon_source.dtype.kind in "iu" and
             (not len(order) or int(polygon_source.min())>=0), "invalid original polygon ownership")
        poly_order = np.asarray(polygon_source,dtype=np.int64)
    return points[face_order], face_order, poly_order


def display_order(record):
    subject = record["body"]["source_object_id"]
    scene = record["scene"]
    rows = scene["display_snapshot"]["objects"]
    need(len(rows) == len({row["host_id"] for row in rows}), "ambiguous ordered display identities")
    visible = [row["host_id"] for row in rows if row["visible_get"] is True
               and row["hide_get"] is False and row["hide_viewport"] is False]
    relevant = [row for row in scene["meshes"] if row["object_id"] in visible]
    need(len(relevant) == len({row["object_id"] for row in relevant}), "repeated visible source mesh")
    by_owner = {row["object_id"]:row for row in relevant}
    need(set(visible)==set(by_owner) and subject in by_owner and len(visible)<=MAX_DISPLAY_MESHES,
         "full displayed source does not bind every current visible mesh")
    subject_rows = specimen(*record["geometry"])
    result = []
    for owner in visible:
        row = by_owner[owner]
        if owner == subject:
            result.append((owner,*subject_rows))
        else:
            need("vertices" in row and "faces" in row, "visible blocker has no full ordered geometry")
            # The archived display type does not always carry external polygon provenance.
            result.append((owner,*specimen(row["vertices"],row["faces"],row.get("polygon_by_triangle"))))
    for owner, scene_surface in record.get("foreground_override") or ():
        triangles = np.asarray(scene_surface.xyz,dtype=np.float64)
        need(owner not in by_owner and owner not in [row[0] for row in result] and triangles.ndim==3
             and triangles.shape[1:]==(3,3) and np.isfinite(triangles).all(),
             "invalid already-registered display control geometry")
        face_order = np.arange(triangles.shape[0]*3,dtype=np.int64).reshape(-1,3)
        poly_order = np.full(len(triangles),-1,dtype=np.int64)
        result.append((owner,triangles,face_order,poly_order))
    need(len(result)<=MAX_DISPLAY_MESHES and sum(len(row[1]) for row in result)<=MAX_TRIANGLES,
         "complete display exceeds bounded optical geometry")
    return result


class Display:
    """One closed evaluated display source. Construct without opening any optical grid."""

    def __init__(self, record):
        ts = perf_counter_ns()
        self.subject = record["body"]["source_object_id"]
        self.uid = record["body"]["source_uid"]
        world,_,_ = record["geometry"]
        self.scale = float(np.ptp(world[:,2]))
        need(.01<=self.scale<=10000, "installed metric subject extent is out of bounds")
        self.distance_epsilon = self.scale*1e-10
        self.archive_tolerance = max(1e-7,self.scale*2e-5)
        self.cross_owner_tolerance = self.archive_tolerance
        meshes = display_order(record)
        self.owners = tuple(row[0] for row in meshes)
        self.triangles = np.concatenate([row[1] for row in meshes])
        self.vertices = np.concatenate([row[2] for row in meshes])
        self.polygon = np.concatenate([row[3] for row in meshes])
        self.ordinals = np.concatenate([np.arange(len(row[1]),dtype=np.int64) for row in meshes])
        self.owner_rows = np.repeat(np.arange(len(meshes),dtype=np.int64), [len(row[1]) for row in meshes])
        self.triangles_by_owner = {str(row[0]):len(row[1]) for row in meshes}
        self.subject_vertices = np.asarray(world,dtype=np.float64)
        self.e1 = self.triangles[:,1]-self.triangles[:,0]
        self.e2 = self.triangles[:,2]-self.triangles[:,0]
        self.normals = np.cross(self.e1,self.e2)
        lengths = np.linalg.norm(self.normals,axis=1)
        self.normals = np.divide(self.normals,lengths[:,None],out=np.zeros_like(self.normals),where=lengths[:,None]>0.)
        self.prepared = OrderedDict()
        self.counters = Counter()
        self.setup_ns = perf_counter_ns()-ts

    def source_stats(self):
        return {"subject_object_id":self.subject,"source_uid":self.uid,"displayed_triangles":len(self.triangles),
                "displayed_objects":len(self.owners),"source_order_counts":self.triangles_by_owner,
                "depth_tie_tolerance_m":self.distance_epsilon,"cross_owner_ambiguity_m":self.cross_owner_tolerance,
                "archive_binding_tolerance_m":self.archive_tolerance, "setup_ns":self.setup_ns}

    def _prepare(self, view):
        """Project conservatively into each actual camera's right/up plane."""
        if view in self.prepared:
            self.prepared.move_to_end(view)
            self.counters["camera_cache_hits"] += 1
            return self.prepared[view]
        ts=perf_counter_ns()
        local = (self.triangles-view.center) @ view.axes
        # Pitched full-frame rays may not silently lose something before their sampled ray origins.
        near = float(-local[:,:,2].max()) if len(local) else None
        far = float(-local[:,:,2].min()) if len(local) else None
        safe = near is None or near>self.distance_epsilon
        bounds = np.stack((local[:,:,:2].min(axis=1),local[:,:,:2].max(axis=1)),axis=0)
        ray = -view.back
        cross = np.cross(ray,self.e2)
        determinant = np.einsum("ij,ij->i",self.e1,cross)
        valid = abs(determinant)>self.scale**2*1e-15
        inv = np.divide(1.,determinant,out=np.zeros_like(determinant),where=valid)
        rows, cols, _ = view.project(self.subject_vertices)
        coverage = {"subject_bounds_pixel_rc": [[float(rows.min()),float(cols.min())],
                                                [float(rows.max()),float(cols.max())]],
                    "subject_vertices_with_centers_in_field": int(np.count_nonzero(
                        (rows>=-.5)&(rows<view.height-.5)&(cols>=-.5)&(cols<view.width-.5))),
                    "subject_vertices": len(rows),
                    "whole_subject_inside_viewport": bool(
                        rows.min()>=-.5 and rows.max()<view.height-.5 and cols.min()>=-.5 and cols.max()<view.width-.5),
                    "original_metric_viewport_m": [view.height*view.step,view.width*view.step],
                    "visible_scope_depth_range_m": [near,far], "full_display_behind_ray_origins":safe}
        data={"bounds":bounds, "cross":cross, "valid":valid, "inv":inv, "coverage":coverage}
        self.prepared[view]=data
        if len(self.prepared)>MAX_CACHE:
            self.prepared.popitem(last=False)
        self.counters["camera_geometry_builds"]+=1
        self.counters["projected_triangle_rows"]+=len(self.triangles)
        self.counters["camera_prepare_ns"]+=perf_counter_ns()-ts
        return data

    def _intersect(self, view, row, col, data):
        ts=perf_counter_ns()
        x=(col+.5-view.width*.5)*view.step
        y=(view.height*.5-row-.5)*view.step
        origin, ray=view.ray(row,col)
        where={"yaw":view.yaw,"pitch":view.pitch,"pixel_rc":[row,col],"meters_per_pixel":view.step,
               "ray_origin_world":origin.tolist(),"ray_direction_world":ray.tolist()}
        if not data["coverage"]["full_display_behind_ray_origins"]:
            self.counters["near_clip_refusals"]+=1
            return {**where,"status":"orthographic_near_plane_omits_display"}
        epsilon = max(self.distance_epsilon,self.scale*1e-12, view.step*1e-9)
        lo,hi=data["bounds"]
        ids=np.flatnonzero(data["valid"]&(lo[:,0]-epsilon<=x)&(x<=hi[:,0]+epsilon)
                          &(lo[:,1]-epsilon<=y)&(y<=hi[:,1]+epsilon))
        self.counters["exact_rays"]+=1
        self.counters["pixel_bbox_triangle_tests"]+=len(self.triangles)
        self.counters["exact_triangle_tests"]+=len(ids)
        start=origin-self.triangles[ids,0]
        u=np.einsum("ij,ij->i",start,data["cross"][ids])*data["inv"][ids]
        q=np.cross(start,self.e1[ids])
        v=(q @ ray)*data["inv"][ids]
        d=np.einsum("ij,ij->i",self.e2[ids],q)*data["inv"][ids]
        which=np.flatnonzero((u>=-1e-9)&(v>=-1e-9)&(u+v<=1+1e-9)&(d>=0))
        if not len(which):
            result={**where,"status":BACKGROUND}
        else:
            j=int(which[np.argmin(d[which])])
            i=int(ids[j])
            nearest_owner=int(self.owner_rows[i])
            same=self.owner_rows[ids[which]]==nearest_owner
            tie_tol=np.where(same,self.distance_epsilon,self.cross_owner_tolerance)
            tied=which[np.abs(d[which]-d[j])<=tie_tol]
            if len(tied)>1:
                result={**where,"status":AMBIGUOUS,"nearest_distance_m":float(d[j]),
                        "ambiguous_nearest_source_count":len(tied)}
            else:
                bary = np.array([1.-u[j]-v[j],u[j],v[j]])
                point = bary @ self.triangles[i]
                norm=self.normals[i]
                toward=norm if norm @ ray < 0 else -norm
                owner=self.owners[nearest_owner]
                triangle=int(self.ordinals[i])
                all_source={"first_object_id":owner,"triangle":triangle,
                            "polygon":int(self.polygon[i]) if self.polygon[i]>=0 else None,
                            "vertices":self.vertices[i].tolist(),"barycentric":bary.tolist(),
                            "xyz_world":point.tolist(),"camera_ray_distance_world":float(d[j]),
                            "normal_world":norm.tolist(),"normal_toward_camera_world":toward.tolist()}
                if owner==self.subject:
                    result={**where,**all_source,"source_object_id":owner,"source_uid":self.uid,"status":VISIBLE}
                else:
                    # Only the actual nearest occluder is reported. No subject point is exposed.
                    result={**where,**all_source,"nearer_object_id":owner,"nearer_triangle":triangle,
                            "nearer_xyz_world":point.tolist(),"status":BLOCKED}
        self.counters["ray_ns"]+=perf_counter_ns()-ts
        return result

    def probe(self, camera, row, col, archived_depth=None):
        return self.survey(camera,[(row,col)],archived_depth=archived_depth)["hits"][0]

    def survey(self, camera, addresses, archived_depth=None):
        previous=self.counters.copy()
        data=self._prepare(camera)
        raw=list(addresses)
        need(len(raw)<=MAX_SURVEY_RAYS,"bounded software observation address limit")
        points=[]
        for row,col in raw:
            need(isinstance(row,Integral) and not isinstance(row,bool) and
                 isinstance(col,Integral) and not isinstance(col,bool) and 0<=row<camera.height
                 and 0<=col<camera.width,"sample address is not a registered pixel center")
            points.append((int(row),int(col)))
        need(len(set(points))==len(points),"duplicate software observation address")
        if archived_depth is not None:
            need(isinstance(archived_depth,np.ndarray) and archived_depth.dtype.kind=="f" and
                 archived_depth.shape==(camera.height,camera.width),"archive depth image does not bind camera")
        hits=[]
        for row,col in points:
            result=self._intersect(camera,row,col,data)
            if archived_depth is not None:
                check=float(archived_depth[row,col])
                need(not np.isnan(check) and not np.isneginf(check) and check>=0,
                     "invalid archived selected pixel depth")
                result["archived_depth_m"]=check if np.isfinite(check) else None
                if result["status"]==VISIBLE:
                    valid = abs(result["camera_ray_distance_world"]-check)<=self.archive_tolerance
                    result["archive_depth_match"]=bool(valid)
                    if not valid:
                        result={k:result[k] for k in ("yaw","pitch","pixel_rc","meters_per_pixel",
                                "ray_origin_world","ray_direction_world","archived_depth_m","archive_depth_match")}
                        result["status"]=ARCHIVE_MISMATCH
            hits.append(result)
            self.counters[result["status"]]+=1
        return {"view":camera.public(),"coverage":data["coverage"],"hits":hits,
                "work":dict(self.counters-previous),"source":self.source_stats()}
