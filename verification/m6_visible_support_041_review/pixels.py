"""Independently assign changed RGB samples to visible original triangle rows."""
import json

import numpy as np
from PIL import Image


def visible_rows(x, y, coords, faces, camera, tolerance):
    width, height = camera["full_resolution"]
    inverse = np.linalg.inv(np.array(camera["world_camera"]))
    eye = coords @ inverse[:3,:3].T + inverse[:3,3]
    zoom = width / camera["scale"]
    uv = np.stack((width/2 + zoom*eye[:,0], height/2 - zoom*eye[:,1]), axis=1)[faces]
    low, high, z = uv.min(axis=1), uv.max(axis=1), eye[faces,2]
    size = 32
    tile = x//size + ((width+size-1)//size)*(y//size)
    ids = np.full(len(x), -1, dtype=int)
    for block in np.unique(tile):
        idx = np.flatnonzero(tile == block)
        pts = np.stack((x[idx]+.5, y[idx]+.5), axis=1)
        near = np.flatnonzero((low <= pts.max(axis=0)).all(axis=1) & (high >= pts.min(axis=0)).all(axis=1))
        winner = np.full(len(idx),-1, dtype=int)
        front = np.full(len(idx),-np.inf)
        runner = front.copy()
        inset = np.zeros(len(idx))
        for face in near:
            corners = uv[face]
            u, v = corners[1:]-corners[0]
            det = u[0]*v[1]-v[0]*u[1]
            if abs(det) < 1e-10:
                continue
            offset = pts - corners[0]
            b = (offset[:,0]*v[1]-offset[:,1]*v[0])/det
            c = (u[0]*offset[:,1]-u[1]*offset[:,0])/det
            a = 1-b-c
            inside = np.minimum(np.minimum(a,b),c)
            depth = a*z[face,0] + b*z[face,1] + c*z[face,2]
            hit = (inside >= -1e-12) & (depth > -8) & (depth < -.01)
            ahead = hit & (depth > front)
            runner = np.where(ahead,front,np.where(hit,np.maximum(runner,depth),runner))
            front[ahead] = depth[ahead]
            winner[ahead] = face
            length = max(np.linalg.norm(u),np.linalg.norm(v),np.linalg.norm(u-v))
            inset[ahead] = inside[ahead]*abs(det)/length
        ok = (inset >= 1) & (front > runner+tolerance)
        ids[idx[ok]] = winner[ok]
    return ids


def pixel_check(root, dose, faces, endpoints, reg, frozen, boundary):
    base = root / "independent/visual_001"
    expected = json.loads((base/"RESULT.json").read_bytes())["comparisons"][dose]["closeup"]["native_source_color_counts"]
    images = []
    camera = None
    for name in ("before",f"prior_{dose}",f"candidate_{dose}"):
        meta = json.loads((base/name/"RENDER.json").read_bytes())
        current = meta["images"]["closeup"]["camera"]
        if camera is None:
            camera = current
        assert current == camera and meta["repeat_closeup_bytes_exact"]
        with Image.open(base/name/"closeup.png") as im:
            images.append(np.array(im.convert("RGB"),dtype=np.int16))
    diffs = [np.max(np.abs(images[i]-images[2]),axis=2) >= 4 for i in (0,1)]
    # Only points that could contribute to either threshold count need a visibility calculation.
    y,x = np.where(diffs[0] | diffs[1])
    old,full,new = [visible_rows(x,y,world,faces,camera,2e-6/reg["units_m"]) for world in endpoints]
    valid = (old >= 0) & (old == full) & (old == new)
    groups = {"boundary_faces":boundary, "frozen_faces":np.isin(np.arange(len(faces)),frozen),
              "lid_all_corners_protected":np.isin(faces,reg["hard_regions"]["lower_lid"]).all(axis=1),
              "outside_all_corners":~np.isin(faces,reg["transition_vertices"]).any(axis=1)}
    counts = {}
    for name, mask in groups.items():
        assigned = valid & mask[old]
        counts[name] = {}
        for label, diff in zip(("before_to_new","old_to_new"), diffs):
            count = int(np.count_nonzero(assigned & diff[y,x]))
            assert count == expected[name][label]["channel_delta_ge_4"], (name,label,count)
            counts[name][label] = count
    return counts
