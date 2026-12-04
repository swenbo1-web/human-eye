"""Validate an owned coarse shape-repair permit and reference provenance."""
from copy import deepcopy
from pathlib import Path
import re

from .local_refine_coarse_eye_config import validate as validate_coarse


def validate(raw, workspace, output):
    fields = {"observation", "box", "side", "method", "direction", "licensed", "support",
              "upper_lid_y", "radius_mm", "aperture_mm", "ring_mm", "total_mm", "peak_mm", "references"}
    if type(raw) is not dict or not fields <= raw.keys() or raw.keys() - fields - {"same_side_history"}:
        raise ValueError("local_refine_expression_owned_config_invalid")
    cfg = deepcopy(raw)
    cfg["observation"] = validate_coarse(cfg["observation"])
    size = cfg["observation"]["cameras"]["front"]["full_resolution"][0]
    box = cfg["box"]
    if (type(box) is not list or len(box) != 4 or any(type(value) is not int for value in box)
            or not 0 <= box[0] < box[2] <= size or not 0 <= box[1] < box[3] <= size
            or cfg["side"] not in ("screen_left", "screen_right")
            or cfg["method"] not in ("local_geometry", "expression_modes", "continuous_total", "continuous_peak",
                                     "same_side_continuous", "same_side_baseline")
            or type(cfg["upper_lid_y"]) is not int or not 0 < cfg["upper_lid_y"] < box[3]):
        raise ValueError("local_refine_expression_coarse_region_invalid")
    world = cfg["observation"]["cameras"]["front"]["world_camera"]
    direction = [row[2] for row in world[:3]]
    if (type(cfg["direction"]) is not list or len(cfg["direction"]) != 3
            or any(type(a) not in (float,int) or not abs(a-b)<1e-6 for a,b in zip(cfg["direction"],direction,strict=True))):
        raise ValueError("local_refine_expression_requires_explicit_outward_permit")
    for key in ("licensed","support"):
        ids = cfg[key]
        if (type(ids) is not list or not 1 <= len(ids) <= 2048 or any(type(i) is not int or i < 0 for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("local_refine_expression_native_domain_invalid")
    for key,lo,hi in (("radius_mm",1.5,8.5),("aperture_mm",1.0,8.5),("total_mm",.005,40.0),("peak_mm",.005,1.5)):
        if type(cfg[key]) not in (int,float) or not lo<=cfg[key]<=hi:
            raise ValueError("local_refine_expression_bounded_amount_invalid")
    ring = cfg["ring_mm"]
    if (type(ring) is not list or len(ring) != 2 or any(type(v) not in (float,int) for v in ring)
            or not cfg["aperture_mm"] < ring[0] < ring[1] <= 18 or cfg["radius_mm"] < cfg["aperture_mm"]):
        raise ValueError("local_refine_expression_ring_invalid")
    refs = cfg["references"]
    names = set()
    if type(refs) is not list or len(refs) > 12:
        raise ValueError("local_refine_expression_reference_count_invalid")
    for item in refs:
        if (type(item) is not dict or item.keys() != {"name","path","sha256","bytes"}
                or type(item["name"]) is not str or not item["name"] or item["name"] in names
                or type(item["sha256"]) is not str or not re.fullmatch(r"[a-f0-9]{64}",item["sha256"])
                or type(item["bytes"]) is not int or not 0<item["bytes"]<=8*1024**2):
            raise ValueError("local_refine_expression_reference_identity_invalid")
        path = Path(item["path"]).resolve(strict=True)
        if not path.is_relative_to(workspace) or path.is_relative_to(output) or path.suffix != ".npz" or not path.is_file():
            raise ValueError("local_refine_expression_reference_outside_owned_inputs")
        item["path"] = str(path)
        names.add(item["name"])
    registered_history = cfg["method"] in ("same_side_continuous", "same_side_baseline")
    if ("same_side_history" in cfg) != registered_history or (registered_history and len(refs) != 1):
        raise ValueError("local_refine_same_side_requires_one_registered_history")
    if registered_history:
        from .local_refine_same_side_config import bounds

        cfg["same_side_history"] = bounds(cfg["same_side_history"], cfg)
    return cfg
