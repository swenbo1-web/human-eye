"""Locate visible edge reversals in source-registered image controls."""
from time import perf_counter_ns

import numpy as np


EDGE_MIN_DN = 3.
LUMA = np.array([.2126, .7152, .0722])
SIDES = ("screen_left", "screen_right")
MAX_REGIONS = 3
MAX_FRACTION = .25


def _image(image, size=None):
    value = np.asarray(image)
    if (value.dtype != np.uint8 or value.ndim != 3 or value.shape[2] not in (3, 4)
            or not 256 <= min(value.shape[:2]) <= max(value.shape[:2]) <= 1440
            or (size is not None and value.shape != size)):
        raise ValueError("visible_seam_requires_native_rgb_or_rgba_controls")
    return value


def _band(corners, shape):
    points = np.asarray(corners,dtype=float)
    height,width = shape
    if (points.shape != (2,2) or not np.isfinite(points).all() or (points < 0).any()
            or (points[:,0] >= width).any() or (points[:,1] >= height).any()):
        raise ValueError("visible_seam_bad_coarse_eye_corners")
    (lx,ly),(rx,ry) = points[np.argsort(points[:,0],kind="stable")]
    span = rx-lx
    if not .045*width <= span <= .35*width or abs(ry-ly) > .35*span:
        raise ValueError("visible_seam_bad_eye_scale_or_direction")
    a = max(0,int(lx-.1*span))
    b = max(0,int(min(ly,ry)))
    c = min(width,int(rx+.1*span)+1)
    d = min(height,int(max(ly,ry)+.42*span)+1)
    x,y = np.meshgrid(np.arange(a,c),np.arange(b,d))
    line = ly+(x-lx)*(ry-ly)/span
    eligible = y >= line+.10*span
    return {"box":(a,b,c,d),"eligible":eligible,"span":span,
            "half_width":round(.09*span),"half_height":round(.07*span)}


def _luma_edges(image, box):
    a,b,c,d = box
    tile = image[b:d+1,a:c+1]
    tone = tile[:,:,:3] @ LUMA
    vertical = np.diff(tone,axis=0,append=tone[-1:,:])
    horizontal = np.diff(tone,axis=1,append=tone[:,-1:])
    gradients = [vertical[:d-b,:c-a],horizontal[:d-b,:c-a]]
    if tile.shape[2] == 4:
        opaque = tile[:,:,3] == 255
        for axis,grad in enumerate(gradients):
            edge_opaque = opaque & np.roll(opaque,-1,axis=axis)
            grad[~edge_opaque[:d-b,:c-a]] = 0.
    return np.stack(gradients)


def _control_fields(current, controls, box, eligible):
    original = _luma_edges(current,box)
    fields, altered = [],[]
    for _, image in controls:
        diagnosis = _luma_edges(image,box)
        strength = np.minimum(np.abs(original),np.abs(diagnosis))
        reversal = (original*diagnosis < 0.) & (strength >= EDGE_MIN_DN)
        fields.append(np.where(reversal & eligible, strength, 0.))
        altered.append(diagnosis)
    return original,np.stack(altered),np.stack(fields)


def _intersects(a,b):
    return max(a[0],b[0]) < min(a[2],b[2]) and max(a[1],b[1]) < min(a[3],b[3])


def _windows(side, band, fields, pixel):
    a,b,c,d = band["box"]
    half_x,half_y = band["half_width"],band["half_height"]
    eligible = band["eligible"]
    if pixel is None:
        x,y = np.meshgrid(np.arange(half_x,c-a-half_x,3),np.arange(half_y,d-b-half_y,3))
        x,y = x.ravel(),y.ravel()
    else:
        x,y = np.array([pixel[0]-a]),np.array([pixel[1]-b])
        if (x[0] < half_x or x[0] >= c-a-half_x or y[0] < half_y or y[0] >= d-b-half_y):
            return []
    x,y = x[eligible[y,x]],y[eligible[y,x]]
    # An edge can reverse in both controls. Count it once at its strongest measured strength.
    mass = fields.max(axis=0).sum(axis=0)
    integral = np.pad(mass,((1,0),(1,0))).cumsum(0).cumsum(1)
    x0,y0,x1,y1 = x-half_x,y-half_y,x+half_x+1,y+half_y+1
    scores = integral[y1,x1]-integral[y0,x1]-integral[y1,x0]+integral[y0,x0]
    return [{"screen_side":side,"center":[int(a+xx),int(b+yy)],
             "image_box":[int(a+l),int(b+t),int(a+r),int(b+q)],"mass_dn":float(score),
             "span":float(band["span"])}
            for xx,yy,l,t,r,q,score in zip(x,y,x0,y0,x1,y1,scores,strict=True) if score >= EDGE_MIN_DN-1e-9]


def _edge(candidate, band, fields, controls):
    a,b,_,_ = band["box"]
    x,y,r,d = candidate["image_box"]
    current,altered,strength = fields
    sub = strength[:,:,y-b:d-b,x-a:r-a]
    control,axis,yy,xx = np.unravel_index(int(sub.argmax()),sub.shape)
    src = float(current[axis,y-b+yy,x-a+xx])
    dst = float(altered[control,axis,y-b+yy,x-a+xx])
    first = [int(x+xx),int(y+yy)]
    second = [int(x+xx+(axis==1)),int(y+yy+(axis==0))]
    return {"strongest_edge":[first,second],"control":controls[control][0],
            "edge_delta_dn":{"current":src,"controlled":dst},
            "control_mass_dn":{name:float(sub[index].sum()) for index,(name,_) in enumerate(controls)},
            "source":"projected_image_only","write_permission":False}


def rank_visible_seams(eyes,current,repeat,*,normal_only=None,lighting_only=None,pixel=None):
    """Rank disjoint optical leads or measure one specified native image position.

    The caller verifies source, camera and allowed optical intervention. An
    edge response is a reason to inspect a place, with its geometry and cause
    still unverified. Rough image masks do not encode protected mesh regions.
    """
    start = perf_counter_ns()
    current = _image(current)
    repeat = _image(repeat,current.shape)
    controls = [(name,_image(image,current.shape)) for name,image in
                (("normal_only",normal_only),("lighting_only",lighting_only)) if image is not None]
    if set(eyes) != set(SIDES):
        raise ValueError("visible_seam_requires_two_registered_eye_spans")
    bands = {side:_band(eyes[side],current.shape[:2]) for side in SIDES}
    if _intersects(*(band["box"] for band in bands.values())):
        raise ValueError("visible_seam_rough_eye_ranges_overlap")
    if pixel is not None and (not isinstance(pixel,(list,tuple)) or len(pixel)!=2 or
            any(type(value) is not int for value in pixel)):
        raise ValueError("visible_seam_requires_integer_native_image_pixel")
    eligible = sum(int(data["eligible"].sum()) for data in bands.values())
    budget = int(MAX_FRACTION*eligible)
    coverage = {side:{"image_box":list(data["box"]),"area_px2":int(data["eligible"].sum()),
                      "coarse_box_px2":int(data["eligible"].size)} for side,data in bands.items()}
    result = {"status":"no_signal","mode":"automatic" if pixel is None else "specified_pixel",
              "candidates":[],"coverage":coverage,"eligible_area_px2":eligible,"area_budget_px2":budget,
              "allocated_window_area_px2":0,"write_permission":False,
              "interpretation":"optical edge response only; geometry, material and ideal skin shape need independent evidence"}
    different = np.any(current != repeat,axis=2)
    result["same_state_changed_pixels"] = int(different.sum())
    if different.any():
        result.update(status="repeat_unstable")
    elif not controls:
        result.update(status="no_verified_intervention")
    else:
        options,all_fields = [],{}
        for side,band in bands.items():
            all_fields[side] = _control_fields(current,controls,band["box"],band["eligible"])
            options.extend(_windows(side,band,all_fields[side][2],pixel))
        allocated = 0
        selected = []
        for row in sorted(options,key=lambda item:(-round(item["mass_dn"],9),*item["center"])):
            box = row["image_box"]
            span = row.pop("span")
            area = (box[2]-box[0])*(box[3]-box[1])
            if allocated+area > budget or any(_intersects(box,prior) for prior in selected):
                continue
            if any(np.hypot(row["center"][0]-previous["center"][0],
                            row["center"][1]-previous["center"][1]) < .20*span for previous in result["candidates"]):
                continue
            side = row["screen_side"]
            row.update(index=1+len(selected),area_px2=area,**_edge(row,bands[side],all_fields[side],controls))
            result["candidates"].append(row)
            selected.append(box)
            allocated += area
            if len(selected) == MAX_REGIONS:
                break
        result["allocated_window_area_px2"] = allocated
        result["control_fields"] = [name for name,_ in controls]
        if result["candidates"]:
            result["status"] = "optical_leads" if pixel is None else "specified_optical_lead"
        elif pixel is not None:
            result["status"] = "no_signal_or_eligible_window_at_specified_pixel"
    result["timing"] = {"elapsed_ns":perf_counter_ns()-start}
    return result
