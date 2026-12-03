"""Fixed-denominator 046 area metrics for the Yanyite original quad correspondence."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from math import fsum
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_transition_guide_046"))
from score046 import TOLERANCE_MM, RMS_NUMERIC_FLOOR_MM, area_metrics, exact_mean_squared, unit_axis
from overlay060 import FourCornerSplit, NativeSurface, area, require, same_native_domain

PAIRED_SENSITIVITY_MM = 0.006
DOSE_LIMIT_MM = 0.006


@dataclass(frozen=True)
class Cell:
    damaged_row: int
    truth_nodes: np.ndarray
    area_mm2: float
    tile: object = None
    uncertainty_reason: str | None = None


def score_scope(damaged, score_rows, mark_rows, guide_edges):
    """Use both original triangle sides of each public emitted guide edge."""
    marks = set(mark_rows)
    scored = set(score_rows)
    require(len(scored)==len(score_rows) and len(marks)==len(mark_rows)
            and all(type(row) is int and 0 <= row < len(damaged.triangles) for row in scored | marks),
            "Private scoring rows or public mark faces invalid")
    guide = set()
    for edge in guide_edges:
        require(len(edge)==2 and edge[0]!=edge[1] and all(type(v) is int and 0<=v<len(damaged.world) for v in edge),
                "A published guide edge is invalid")
        faces = np.flatnonzero(np.isin(damaged.triangles,edge).sum(axis=1)==2)
        require(len(faces)==2,"The public guide edge has no two incident native faces")
        guide.update(map(int,faces))
    input_faces = sorted(marks | guide)
    banned = set(damaged.triangles[input_faces].ravel())
    retained = [row for row in sorted(scored) if not banned.intersection(damaged.triangles[row])]
    require(retained,"No unmarked triangle retained from the fixed footprint")
    return {"seed_rows":sorted(scored), "mark_rows":sorted(marks), "guide_both_incident_rows":sorted(guide),
            "excluded_input_corners":sorted(map(int,banned)), "excluded_score_rows":sorted(scored-set(retained)),
            "retained_rows":retained}


class FixedDomain:
    """Stable healthy reference areas, including cells with explicitly unknown correspondence."""

    def __init__(self, damaged, healthy, scope, scale_mm, changed_polygon, invisible_rows=()):
        same_native_domain(damaged,healthy)
        require(scale_mm > 0 and np.isfinite(scale_mm), "The native unit has no valid conversion to millimeters")
        self.damaged, self.healthy, self.scope, self.scale_mm = damaged,healthy,scope,scale_mm
        self.cells = []
        self.unknown_polygons = {}
        self.split = None
        if changed_polygon is not None:
            try:
                self.split = FourCornerSplit(damaged,healthy,changed_polygon,scale_mm)
            except ValueError as error:
                self.unknown_polygons[changed_polygon] = str(error)
        self.changed_polygon = changed_polygon
        self._bind_cells(set(invisible_rows))
        require(self.cells, "No predeclared scoring area could be retained")

    def _bind_cells(self, invisible):
        unavailable = defaultdict(list)
        for row in self.scope["retained_rows"]:
            face = self.damaged.raw_face(row)
            reason = "no_registered_common_visibility" if row in invisible else None
            if self.split is not None and face.polygon == self.split.polygon:
                for tile in self.split.tiles:
                    if tile.damaged_row == row:
                        points=self.split.nodes(self.healthy,tile)
                        self.cells.append(Cell(row,points,area(points,self.scale_mm),tile,reason))
                continue
            match = self.healthy.matching_face(face)
            if match is None or face.polygon in self.unknown_polygons:
                unavailable[face.polygon].append(row)
                continue
            points=self.healthy.loop_xyz(face.loops)
            self.cells.append(Cell(row,points,area(points,self.scale_mm),uncertainty_reason=reason))
        for polygon, rows in unavailable.items():
            raw = self.healthy.by_polygon.get(polygon,[])
            require(raw, "Healthy original failed to retain even a fixed polygon area denominator")
            identifier = self.unknown_polygons.setdefault(polygon,"source_triangle_correspondence_unavailable")
            original_rows = [face.row for face in self.damaged.by_polygon.get(polygon,[])]
            require(original_rows,"Unavailable polygon has no original damaged source")
            if set(original_rows) != set(rows):
                identifier += ":polygon_area_is_conservative_upper_only"
            # Keep the whole known reference polygon area as explicit
            # unresolved area. A partial unknown face cannot qualify the gate.
            for ref in raw:
                points = self.healthy.loop_xyz(ref.loops)
                self.cells.append(Cell(rows[0],points,area(points,self.scale_mm),uncertainty_reason=identifier))
        require(all(cell.area_mm2 > 0 and np.isfinite(cell.area_mm2) for cell in self.cells),
                "Reference area must be strictly positive")

    def receipt(self):
        return {"scope":self.scope,"independent_area_mm2":fsum(cell.area_mm2 for cell in self.cells),
                "cell_count":len(self.cells),"included_original_face_count":len(set(cell.damaged_row for cell in self.cells)),
                "area_reference":"actual healthy 3D area on fixed native material footprint",
                "quad_common_split":self.split.receipt() if self.split else None,"unknown_polygons":self.unknown_polygons,
                "known_fixed_area_before_candidate":not any("conservative_upper" in
                     (cell.uncertainty_reason or "") for cell in self.cells)}

    def values(self, surface, unavailable_rows=()):
        same_native_domain(self.damaged,surface)
        unavailable = set(unavailable_rows)
        world = np.full((len(self.cells),3,3),np.nan)
        reasons = []
        has_split = self.split is not None and any(cell.tile is not None for cell in self.cells)
        quad_proven = None
        if has_split:
            try:
                quad_proven=self.split.check_surface(surface)
            except ValueError:
                quad_proven=None
        for i, cell in enumerate(self.cells):
            if cell.uncertainty_reason or cell.damaged_row in unavailable:
                reasons.append(cell.uncertainty_reason or "unknown_saved_reopen_visibility")
                continue
            if cell.tile is not None:
                if quad_proven is None:
                    reasons.append("saved_quad_repeat_lacks_original_native_uv_correspondence")
                    continue
                world[i] = self.split.nodes(surface,cell.tile)
            else:
                face = self.damaged.raw_face(cell.damaged_row)
                if surface.matching_face(face) is None:
                    reasons.append("saved_triangle_changed_outside_frozen_common_subdivision")
                    continue
                world[i]=surface.loop_xyz(face.loops)
            reasons.append(None)
        return world,reasons,quad_proven


def _affine_scalar_area(row, level):
    """Area fraction where the scalar affine field is strictly above level."""
    if max(row) <= level:
        return 0.
    if min(row) >= level:
        return 1.
    poly=[(0.,0.,row[0]),(1.,0.,row[1]),(0.,1.,row[2])]
    clipped=[]
    for a,b in pairwise((*poly,poly[0])):
        if (a[2]>level)!=(b[2]>level):
            t=(level-a[2])/(b[2]-a[2])
            clipped.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
        if b[2]>level:
            clipped.append(b[:2])
    if len(clipped)<3:
        return 0.
    return abs(fsum(a[0]*b[1]-a[1]*b[0] for a,b in pairwise((*clipped,clipped[0]))))


def state_metrics(domain, surface, outward, read_error_mm, *, unavailable_rows=()):
    """Score continuous residual vectors. Never discard unavailable cells."""
    xyz, missing, verified_split = domain.values(surface,unavailable_rows)
    truth = np.stack([cell.truth_nodes for cell in domain.cells])
    areas = np.asarray([cell.area_mm2 for cell in domain.cells])
    errors = (xyz-truth)*domain.scale_mm
    reference_areas = {"face_ids":list(range(len(areas))),"vertex_ids":list(range(3*len(areas))),
                       "areas_mm2":areas.tolist(),"area_mm2":fsum(areas)}
    virtual = np.arange(len(areas)*3).reshape(-1,3)
    norms = area_metrics(errors.reshape(-1,3),virtual,reference_areas,TOLERANCE_MM,read_error_mm)
    sensitivity = area_metrics(errors.reshape(-1,3),virtual,reference_areas,TOLERANCE_MM,
                               max(read_error_mm,PAIRED_SENSITIVITY_MM/2))
    included = np.isfinite(errors).all(axis=(1,2))
    accum = defaultdict(list)
    unknown_area = defaultdict(float)
    for cell, why in zip(domain.cells,missing,strict=True):
        if why is not None:
            unknown_area[why] += cell.area_mm2
    for idx,node_rms in norms["known_face_rms_mm"].items():
        cell=domain.cells[int(idx)]
        accum[cell.damaged_row].append((cell.area_mm2,node_rms))
    face_stats = {}
    for row, members in accum.items():
        covered=fsum(a for a,_ in members)
        target=fsum(cell.area_mm2 for cell in domain.cells if cell.damaged_row==row)
        face_stats[row]={"rms_mm":float(np.sqrt(fsum(a*v*v for a,v in members)/covered)),
                         "measured_area_mm2":covered,"complete":covered==target}
    signed = errors[included] @ unit_axis(outward)
    axial_bounds = {}
    for label, sign in (("inward", -1.),("outward",1.)):
        def extent(level):
            return fsum(a*_affine_scalar_area(sign*row,level) for a,row in zip(areas[included],signed,strict=True))
        axial_bounds[label]={"over_0p105_area_bounds_mm2":[extent(TOLERANCE_MM+read_error_mm),
                             min(fsum(areas),extent(TOLERANCE_MM-read_error_mm)+norms["unknown_area_mm2"])],
                             "extremal_observed_mm":float(np.maximum(0.,sign*signed).max()) if len(signed) else None}
    status = {"surface":norms,"paired_guard_sensitivity":sensitivity,"private_source_face_rms":face_stats,
              "unknown_area_by_reason_mm2":dict(unknown_area),"axial":axial_bounds,"actual_quad":verified_split}
    return status,errors


def repeat_precision(same_state, scale_mm):
    known = []
    for reads in same_state:
        require(len(reads)>=2,"Each same-state precision group needs two physical readbacks")
        reference=reads[0]
        for repeat in reads[1:]:
            same_native_domain(reference,repeat)
            known.append(float(np.linalg.norm((repeat.world-reference.world)*scale_mm,axis=1).max()))
    require(known,"No same-state precision input")
    return {"read_difference_maxima_mm":known,"single_state_error_mm":max(RMS_NUMERIC_FLOOR_MM,*known),
            "separate_pair_sensitivity_mm":PAIRED_SENSITIVITY_MM}


def movement(domain, surface, authorized, hard, read_error_mm):
    same_native_domain(domain.damaged,surface)
    base, healthy = domain.damaged.world,domain.healthy.world
    distance=np.linalg.norm((surface.world-base)*domain.scale_mm,axis=1)
    initial=np.linalg.norm((base-healthy)*domain.scale_mm,axis=1)
    changed=np.any(surface.world!=base,axis=1)
    keep=np.zeros(len(base),dtype=bool)
    keep[list(authorized)]=True
    protected=np.zeros(len(base),dtype=bool)
    protected[list(hard)]=True
    require(not np.any(keep & protected),"Public authorization overlaps hard protection")
    normal=(initial+read_error_mm)<=TOLERANCE_MM
    return {"exact_changed_count":int(changed.sum()),"inside_permission_changed":int((changed & keep).sum()),
            "outside_permission_changed":np.flatnonzero(changed & ~keep).tolist(),
            "hard_vertices_changed":np.flatnonzero(changed & protected).tolist(),
            "known_normal_vertices_moved_over_repeat":np.flatnonzero(normal & (distance>read_error_mm)).tolist(),
            "known_normal_max_motion_mm":float(distance[normal].max(initial=0.)),
            "total_mm":fsum(distance), "peak_mm":float(distance.max(initial=0.))}


def change_result(a,b,dose_a,dose_b,repeat):
    read_gap=2*repeat
    rms_a,rms_b = (row["surface"]["rms_mm"] for row in (a,b))
    rms_gain=rms_a-rms_b if rms_a is not None and rms_b is not None else None
    area_gain=a["surface"]["excess_area_bounds_with_metrology_mm2"][0]-b["surface"]["excess_area_bounds_with_metrology_mm2"][1]
    conservative_area=a["paired_guard_sensitivity"]["excess_area_bounds_with_metrology_mm2"][0]-b["paired_guard_sensitivity"]["excess_area_bounds_with_metrology_mm2"][1]
    delta_dose=dose_b["total_mm"]-dose_a["total_mm"]
    faces_a,faces_b=(row["private_source_face_rms"] for row in (a,b))
    face_gains={key:faces_a[key]["rms_mm"]-faces_b[key]["rms_mm"] for key in faces_a.keys() & faces_b.keys()
                if faces_a[key]["complete"] and faces_b[key]["complete"]}
    return {"positive_means_improvement":True,"rms_gain_mm":rms_gain,"repeat_pair_guard_mm":read_gap,
            "strict_minimum_known_excess_area_reduction_mm2":area_gain,
            "sensitivity":{"pair_guard_mm":max(read_gap,PAIRED_SENSITIVITY_MM),
                           "strict_minimum_excess_area_reduction_mm2":conservative_area,
                           "rms_gain_over_sensitivity":rms_gain is not None and rms_gain>max(read_gap,PAIRED_SENSITIVITY_MM)},
            "improved_faces":sorted(key for key,v in face_gains.items() if v>read_gap),
            "worsened_faces":sorted(key for key,v in face_gains.items() if v< -read_gap),
            "actual_dose_delta_mm":delta_dose,"peak_dose_delta_mm":dose_b["peak_mm"]-dose_a["peak_mm"],
            "comparable_dose":abs(delta_dose)<=DOSE_LIMIT_MM and dose_b["peak_mm"]<=dose_a["peak_mm"],
            "both_area_metrics_pass":rms_gain is not None and rms_gain>read_gap and area_gain>0
                 and a["surface"]["unknown_area_mm2"]==b["surface"]["unknown_area_mm2"]==0.}
