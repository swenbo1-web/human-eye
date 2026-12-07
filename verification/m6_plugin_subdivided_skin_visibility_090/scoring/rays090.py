"""Independent all-face Cartesian ray enumeration for registered exact points."""
from pathlib import Path
import sys

import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SUBDIVIDED-SKIN-VERTEX-VISIBILITY-090")
VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY/"m6_plugin_local_surface_correspondence_089/scoring"))
from freeze_holdout089 import assert_that, checked, pin, read, save


MATE_MM = .008
MIN_INCIDENCE = .15
# Collapse only numerically indistinguishable depths. The .008 mm material tolerance
# must never be used to make an independent shell equivalent to the expected surface.
ENUMERATION_DEPTH_MM = .000001


class RaySet:
    def __init__(self, world, faces, material, units_m=1.0, polygons=None, objects=None):
        self.world = np.asarray(world, dtype=np.float64)
        self.faces = np.asarray(faces)
        self.material = np.asarray(material)
        self.unit_mm = units_m*1000
        self.polygons = np.arange(len(faces)) if polygons is None else polygons
        self.objects = np.zeros(len(faces), dtype=int) if objects is None else objects
        self.corners = self.world[self.faces]
        self.low, self.high = self.corners.min(axis=1), self.corners.max(axis=1)

    @classmethod
    def from_native(cls, path, units_m=1.0):
        with np.load(path, allow_pickle=False) as n:
            arrays = {key: n[key] if key in n.files else None for key in
                      ("world", "triangles", "material_slots", "polygons", "object_ids")}
        return cls(arrays["world"], arrays["triangles"], arrays["material_slots"],
                   units_m, arrays["polygons"], arrays["object_ids"])

    def incident_on(self, vertex):
        return np.flatnonzero(np.any(self.faces==vertex, axis=1))

    def first_layers(self, point, optics):
        frame = np.asarray(optics["world_camera"], dtype=np.float64)
        outward = frame[:3, 2]/np.linalg.norm(frame[:3, 2])
        directed = -outward
        depth = float((frame[:3, 3]-point)@outward)
        assert_that(depth>0, "The material position was behind the registered camera")
        origin = point + depth*outward
        reach = float(optics.get("clip_end") or max(1.0, depth*2))
        nonzero = np.abs(directed)>1.e-15
        a = (self.low[:, nonzero]-origin[nonzero])/directed[nonzero]
        b = (self.high[:, nonzero]-origin[nonzero])/directed[nonzero]
        entry = np.maximum(np.minimum(a,b).max(axis=1), 0.)
        leave = np.minimum(np.maximum(a,b).min(axis=1), reach)
        tolerance = 1e-12
        flat = (origin[~nonzero] >= self.low[:, ~nonzero]-tolerance) & (origin[~nonzero] <= self.high[:, ~nonzero]+tolerance)
        likely = np.flatnonzero((entry<=leave+tolerance)&flat.all(axis=1))
        if not len(likely):
            return []
        p0, p1, p2 = self.corners[likely].transpose(1, 0, 2)
        e1, e2 = p1-p0, p2-p0
        p = np.cross(directed, e2)
        determinant = np.einsum("ij,ij->i", e1, p)
        normal = np.cross(e1,e2)
        norm = np.linalg.norm(normal, axis=1)
        good = (norm>0)&(np.abs(determinant)>1.e-12*norm)
        delta = origin-p0
        q = np.cross(delta, e1)
        u = np.divide(np.einsum("ij,ij->i", delta,p), determinant, where=good, out=np.zeros_like(determinant))
        v = np.divide(q@directed, determinant, where=good, out=np.zeros_like(determinant))
        distance = np.divide(np.einsum("ij,ij->i", e2,q), determinant, where=good, out=np.zeros_like(determinant))
        bary = np.column_stack((1-u-v,u,v))
        selected = np.flatnonzero(good & (bary>=-1e-9).all(axis=1) & (distance>0.) & (distance<=reach))
        order = selected[np.argsort(distance[selected], kind="stable")]
        return [{"triangle":int(likely[i]),"polygon":int(self.polygons[likely[i]]),
                 "object_id":int(self.objects[likely[i]]),"material_slot":int(self.material[likely[i]]),
                 "offset_from_material_point_mm":float((distance[i]-depth)*self.unit_mm),
                 "facing_cos":float(normal[i]@outward/norm[i]),"barycentric":bary[i].tolist()}
                for i in order]

    def verify(self, point, allowed_faces, slots, optics):
        hits = self.first_layers(point,optics)
        if not hits:
            return {"status":"unknown_no_ray_hit","layers_through_material_depth":[]}
        valid = set(map(int,allowed_faces))
        plausible = [row for row in hits if row["offset_from_material_point_mm"]<=MATE_MM]
        least = hits[0]["offset_from_material_point_mm"]
        first = [row for row in hits if row["offset_from_material_point_mm"]-least<=ENUMERATION_DEPTH_MM]
        own = [row for row in first if row["triangle"] in valid]
        unrelated = [row for row in first if row["triangle"] not in valid]
        if unrelated:
            status = "ambiguous_foreign_coincident" if own else "occluded_or_foreign_first_layer"
        elif not own or abs(least)>MATE_MM:
            status = "unknown_wrong_depth"
        elif any(row["facing_cos"]<=MIN_INCIDENCE or row["material_slot"] not in slots for row in own):
            status = "unknown_grazing_or_wrong_material"
        else:
            status = "verified_first_linked_surface"
        return {"status":status,"first_native_triangle_count":len(first),
                "nearest_ten_mm":hits[:10],"layers_through_material_depth":plausible,
                "layer_grouping_tolerance_mm":ENUMERATION_DEPTH_MM}
