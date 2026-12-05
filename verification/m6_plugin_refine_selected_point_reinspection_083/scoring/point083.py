"""Independently keep a continuous caller point apart from sampled native pixels."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import numpy as np

from trial_images083 import HERE, PRIOR_ROOT, ROOT, pin, read, save, wire
from nomination082 import Nomination
from handoff082 import REPROJECTION_TOLERANCE_MM, _screen


CONTRACT = "eb56793dd8cebce82e0077292f9b8f50646c6fc7"
PLAN_STUDY = "verification/m6_selected_point_reinspection_083"
CALIBRATION_HASH = "e2ea95f3e998e9ee6a5dc61b68350716bbaf877343c3098fc98fc02f4303612c"


def frozen(name):
    with bytes_from_git(name) as stream:
        return json.loads(stream.getvalue())


def bytes_from_git(name):
    from io import BytesIO
    payload=subprocess.check_output(["git","show",f"{CONTRACT}:{PLAN_STUDY}/{name}"],cwd=HERE.parents[2])
    if name=="POINT_CALIBRATION.json" and sha256(payload).hexdigest()!=CALIBRATION_HASH:
        raise ValueError("Planning calibration identity changed")
    return BytesIO(payload)


def xy(value):
    if isinstance(value,list) and len(value)==2 and all(type(item) in (int,float) and np.isfinite(item) for item in value):
        return [float(item) for item in value]
    return None


def selector(value):
    if not isinstance(value,dict):
        return None
    if at:=xy(value.get("pixel")):
        return {"mode":"literal_pixel","input":at,"continuous_pixel":at}
    box=value.get("box")
    if isinstance(box,dict) and all(type(box.get(k)) is int for k in ("x1","y1","x2","y2")):
        x1,y1,x2,y2=(box[k] for k in ("x1","y1","x2","y2"))
        if x1<=x2 and y1<=y2:
            return {"mode":"box_arithmetic_center","input":[x1,y1,x2,y2],"continuous_pixel":[(x1+x2)/2.,(y1+y2)/2.]}
    return None


def projected(world_m,camera):
    view=np.asarray(camera["view_matrix"],dtype=float)
    project=np.asarray(camera["projection_matrix"],dtype=float)
    clip=project @ view @ np.r_[world_m,1.]
    if not np.isfinite(clip).all() or abs(clip[3])<1e-12:
        return None
    uvw=clip[:3]/clip[3]
    width,height=camera["size_px"]
    return {"pixel":[float((0.5+0.5*uvw[0])*width),float((0.5-0.5*uvw[1])*height)],
            "within_clipping_planes":bool(abs(uvw[2])<=1.)}


def equal_point(a,b):
    if not a or not b or "independent_world_mm" not in a or "independent_world_mm" not in b:
        return {"status":"unverified_first_surface", "same_native_material_point":False}
    distance=float(np.linalg.norm(np.asarray(a["independent_world_mm"])-b["independent_world_mm"]))
    face=a["native_triangle"]==b["native_triangle"]
    order=a["ordered_vertices"]==b["ordered_vertices"]
    status="continuous_point_reidentified" if face and order and distance<=REPROJECTION_TOLERANCE_MM else (
        "same_face_but_distinct_position" if face else "different_native_face")
    return {"status":status,"point_separation_mm":distance,"same_triangle":face,"same_ordered_vertices":order,
            "similarity_limit_mm":REPROJECTION_TOLERANCE_MM,
            "same_native_material_point":status=="continuous_point_reidentified"}


class Caster:
    def __init__(self):
        self.nomination=Nomination()
        self.original=self.nomination.current.data["views"]["front"]["image_ref"]
        self.cached={}

    def original_point(self,target):
        requested=selector(target)
        if not requested:
            return {"status":"invalid_or_missing_point_or_box"}
        if target.get("image_ref") not in (None,self.original) or target.get("source") not in (None,"current") or target.get("view") not in (None,"front"):
            return {**requested,"status":"not_the_current_original_front"}
        return {**requested,**self.nomination.point(self.original,requested["continuous_pixel"])}

    def ray(self,camera,pixel):
        uv=xy(pixel)
        size=camera.get("size_px",[])
        if not uv or len(size)!=2 or not all(0.<=p<extent for p,extent in zip(uv,size)):
            return {"status":"outside_image","pixel":pixel}
        key=sha256(json.dumps(camera,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        if key not in self.cached:
            self.cached[key]=_screen(self.nomination,camera)
        screen=self.cached[key]
        if screen is None:
            return {"status":"unsupported_projection","pixel":uv}
        hit,reason=screen.front_face(np.asarray(uv))
        if hit is None:
            return {"status":reason,"pixel":uv}
        triangle,weights,world=hit
        actual=projected(world,camera)
        if not actual or not actual["within_clipping_planes"]:
            return {"status":"outside_clip_planes","pixel":uv}
        return {"status":"verified_physical_first_hit","pixel":uv,"camera_geometry_sha256":key,
                **self.nomination.material_point(triangle,weights)}

    def placed_rays(self,camera,original,stock_pixel=None):
        if "independent_world_mm" not in original:
            return {"status":"original_source_not_identified"}
        continuous=projected(np.asarray(original["independent_world_mm"])/1000.,camera)
        if not continuous or not continuous["within_clipping_planes"]:
            return {"status":"source_point_outside_clip_planes"}
        ray=self.ray(camera,continuous["pixel"])
        address=np.floor(continuous["pixel"]).astype(int).tolist()
        stock_sample=stock_pixel if stock_pixel is not None else address
        at=[p+.5 for p in stock_sample]
        sampled=self.ray(camera,at)
        return {"projected_continuous":[float(x) for x in continuous["pixel"]],"computed_stock_address":address,
                "actual_or_control_stock_address":stock_sample,"continuous_first_ray":ray,"stock_pixel_center_ray":sampled,
                "continuous_vs_original":equal_point(original,ray),"sampled_vs_original":equal_point(original,sampled)}


def _historical_camera(entry):
    wire_path=wire.checked(entry["wire"])
    photo=wire.checked(entry["file"]).read_bytes()
    for _,response,_ in wire.lines(wire_path):
        content=(response.get("result") or {}).get("content",[])
        for block in content:
            if block.get("type")!="text" or entry["frame"]["image_ref"] not in block.get("text",""):
                continue
            try:
                value=json.loads(block["text"])
            except ValueError:
                continue
            camera=(value.get("facts") or {}).get("native_appearance",{}).get("camera")
            if camera==entry["camera"] and b64decode(content[entry["content_index"]]["data"],validate=True)==photo:
                return camera,{"wire":pin(wire_path),"rpc":response["id"],"photo":entry["file"]}
    raise ValueError("Prior camera is missing the actual exact-image packet")


def calibration():
    truth=frozen("POINT_CALIBRATION.json")
    native=read(PRIOR_ROOT / "ENGINEERING.json")["independent_rendered_point_proof"]["native_camera_and_png"]
    frames={role:_historical_camera(entry) for role,entry in native.items()}
    scorer=Caster()
    audited={}
    for label,prior in truth["points"].items():
        original=scorer.original_point({"image_ref":scorer.original,"pixel":prior["original_xy"]})
        if original["native_triangle"]!=prior["original_triangle"]:
            raise ValueError(f"Private calibration original face differs: {label}")
        by_role={}
        for role,(camera,record) in frames.items():
            expected=prior[role]
            got=scorer.placed_rays(camera,original,expected.get("stock_column_row"))
            if expected["status"]=="outside_recorded_frame":
                clip=projected(np.asarray(original["independent_world_mm"])/1000.,camera)
                width,height=camera["size_px"]
                if clip and clip["within_clipping_planes"] and 0<=clip["pixel"][0]<width and 0<=clip["pixel"][1]<height:
                    raise ValueError(f"Prior outside-frame status did not reproduce: {label} {role}")
                by_role[role]={"archived_raw_frame":record,"status":"outside_recorded_frame","projected":clip}
                continue
            if (got["computed_stock_address"]!=expected["stock_column_row"] or
                    got["continuous_first_ray"]["native_triangle"]!=expected["continuous_ray"]["triangle"] or
                    got["stock_pixel_center_ray"]["native_triangle"]!=expected["stock_pixel_center"]["triangle"] or
                    not got["continuous_vs_original"]["same_native_material_point"] or
                    abs(got["sampled_vs_original"]["point_separation_mm"]-
                        expected["stock_pixel_center"]["distance_from_original_mm"])>1e-6):
                raise ValueError(f"Calibrated projection or pixel-center relation disagrees: {label} {role}")
            by_role[role]={"archived_raw_frame":record,**got}
        audited[label]={"original":original,"views":by_role}
    return {"state":"readonly historical qualification, no 083 native business", "frozen_calibration_sha256":CALIBRATION_HASH,
            "original_positions":audited}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--calibration-out",type=Path,required=True)
    args=cli.parse_args()
    save(args.calibration_out,calibration())
