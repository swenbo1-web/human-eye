"""Score a model's actual original-image point or box without providing a proposal to it."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_prepare_selected_reference_081/scoring"))
import evidence081 as prior
from score079 import FACING_MIN, MAX_RAY_WORLD, RAY_TIE_WORLD, ScreenMesh, Study
from score078 import artec_data

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082")
ORDER = ("artec_A","artec_B","wind_readonly")
CONTRACT = "85a03217aa10f2d0de050d77439d0456b7dd1de6"
FRONT_IMAGE = "36044ad5d9353d9b94279ad9e324937a4cf9ce60760b7568c1d2d6fde199795e"
CASEBOOK_PATH = "verification/m6_m4_guided_refine_082/CASEBOOK.json"
wire = prior.wire
wire.ROOT = ROOT
read,save,pin = wire.read,wire.save,wire.pin


def _cross(x,y):
    return x[...,0]*y[...,1]-x[...,1]*y[...,0]


class Nomination:
    def __init__(self):
        self.geometry = Study("artec")
        self.current = self.geometry.source["current"]
        fixed, settings, before, after, faces, legal, injured, hard, region = artec_data()
        self.faces = faces
        self.world = before
        self.basis = settings["direction"]
        self.delta = (before-after)@self.basis
        self.injured = injured
        self.eligible = legal
        self.hard = hard
        self.region = region
        self.repeat = fixed["metric"]["repeat_mm"]
        self.box_cache = {}
        if self.current.data["views"]["front"]["file"]["sha256"] != FRONT_IMAGE:
            raise ValueError("Frozen normal front photograph no longer matches")

    def material_point(self, row, barycentric):
        face = self.faces[row]
        weights = np.asarray(barycentric)
        if weights.shape != (3,) or not np.isfinite(weights).all() or min(weights) < -1e-7 or abs(weights.sum()-1.)>1e-7:
            raise ValueError("A claimed material point has invalid barycentric weights")
        signed = float(weights @ self.delta[face])
        return {"native_triangle":int(row),"ordered_vertices":face.tolist(),"barycentric":weights.tolist(),
                "independent_world_mm":(weights@self.world[face]).tolist(),"material_delta_current_minus_history_mm":signed,
                "looks_inward_beyond_repeat":signed < -self.repeat,
                "has_any_frozen_damaged_corner":bool(self.injured[face].any()),"in_524_unmarked_faces":bool(self.region[row]),
                "writable_corners":int(np.count_nonzero(self.eligible[face])),
                "hard_protected_corners":{label:int(np.count_nonzero(mask[face])) for label,mask in self.hard.items()}}

    def point(self, ref, xy):
        basis = self.geometry.refs.get(ref)
        if not basis:
            return {"image_ref":ref,"point":xy,"status":"unregistered_image"}
        source, view = basis
        facts = {"image_ref":ref,"source":source,"view":view,"original_pixel":xy}
        if source != "current":
            return {**facts,"status":"selected_historical_image_not_current_target"}
        data = self.geometry.sample(source,view,xy)
        if "native_triangle" not in data:
            return {**facts,"status":data.get("unknown"),"first_hit":data}
        outcome = self.material_point(data["native_triangle"],data["barycentric"])
        return {**facts,"status":"scored_archived_first_layer", "first_hit":data,**outcome,
                "same_material_correspondence_two_views": "paired" in data}

    def box(self, ref, coords):
        basis = self.geometry.refs.get(ref)
        facts = {"image_ref":ref,"box_inclusive_px":coords,"basis":"enumerated integer pixel centers in the original raster"}
        if not basis or basis[0] != "current":
            return {**facts,"status":"not_the_registered_current_image"}
        key = (ref,*coords)
        if key in self.box_cache:
            return self.box_cache[key]
        camera = self.current.screen(basis[1])
        x0,y0,x1,y1 = coords
        if not (0<=x0<=x1<camera.camera.size and 0<=y0<=y1<camera.camera.size):
            return {**facts,"status":"empty_reversed_or_off_image"}
        left,top,right,bottom = int(np.ceil(x0)),int(np.ceil(y0)),int(np.floor(x1)),int(np.floor(y1))
        if left > right or top > bottom:
            return {**facts,"status":"no_pixel_centers"}
        shape = (bottom-top+1,right-left+1)
        scene = np.full(shape,np.inf)
        rows = np.full(shape,-1,dtype=np.int32)
        tied = np.zeros(shape,dtype=bool)
        depths = np.zeros(shape)
        candidates = np.flatnonzero(((camera.low <= [right,bottom]) & (camera.high >= [left,top])).all(axis=1))
        for index in candidates:
            self._cover_bin(camera,index,left,top,right,bottom,scene,rows,tied,depths)
        visible = rows>=0
        visible &= ~tied
        recorded = rows[visible]
        normal_corners = self.world[self.faces[recorded]]
        vectors = np.cross(normal_corners[:,1]-normal_corners[:,0],normal_corners[:,2]-normal_corners[:,0])
        okay = ((vectors@camera.front) > FACING_MIN*np.linalg.norm(vectors,axis=1)) & np.isin(
            self.current.slots[recorded],self.current.allowed)
        known = int(np.count_nonzero(okay))
        real_damage = self.injured[self.faces[recorded]].any(axis=1)
        damaged = int(np.count_nonzero(okay & real_damage))
        threshold = int(np.count_nonzero(okay & (depths[visible] < -self.repeat)))
        pixels = int(np.prod(shape))
        unit_projection = (camera.camera.pixel_pitch*self.current.unit_mm)**2
        result = {**facts,"status":"scored_original_projection","view":basis[1],"pixel_centers":pixels,
                  "front_registered_skin_pixels":known,"unknown_pixels":pixels-known,"equal_depth_unknown":int(tied.sum()),
                  "pixels_on_any_frozen_damaged_triangle":damaged,"frozen_damage_footprint_projected_mm2":damaged*unit_projection,
                  "inward_above_repeat_pixels":threshold,"inward_above_repeat_projected_mm2":threshold*unit_projection,
                  "within_box_damage_precision_all_pixels":damaged/pixels,
                  "within_box_inward_precision_all_pixels":threshold/pixels,
                  "within_box_inward_precision_resolved_skin":threshold/known if known else None,
                  "covers_any_verified_damage":bool(threshold),"repeat_mm":self.repeat}
        self.box_cache[key] = result
        return result

    def _cover_bin(self,camera,index,left,top,right,bottom,scene,rows,tied,depths):
        x0,y0 = np.maximum(np.ceil(camera.low[index]).astype(int),[left,top])
        x1,y1 = np.minimum(np.floor(camera.high[index]).astype(int),[right,bottom])
        if x0 > x1 or y0 > y1:
            return
        corners = camera.uv[index]
        a,b = corners[1]-corners[0],corners[2]-corners[0]
        denom = _cross(a,b)
        if abs(denom) <= 1e-14:
            return
        yy,xx = np.mgrid[y0:y1+1,x0:x1+1]
        q = np.stack([xx,yy],axis=-1)-corners[0]
        v,w = _cross(q,b)/denom,_cross(a,q)/denom
        bary = np.stack([1.-v-w,v,w],axis=-1)
        face = self.faces[index]
        depth = bary@camera.depth[face]
        good = (bary >= -1e-10).all(axis=-1) & (depth>0.) & (depth<=MAX_RAY_WORLD)
        coords = np.s_[y0-top:y1-top+1,x0-left:x1-left+1]
        view,mask = scene[coords],tied[coords]
        nearer = good & (depth < view-RAY_TIE_WORLD)
        mask[good & (np.abs(depth-view)<=RAY_TIE_WORLD)] = True
        mask[nearer] = False
        view[nearer] = depth[nearer]
        rows[coords][nearer] = index
        depths[coords][nearer] = (bary@self.delta[face])[nearer]


if __name__ == "__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--requests",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    evaluator=Nomination()
    source=read(args.requests)
    rows=[evaluator.point(item["image_ref"],item["pixel"]) if "pixel" in item else evaluator.box(item["image_ref"],item["box"])
          for item in source]
    save(args.out,{"input":pin(args.requests),"scores":rows})
