"""Freeze one genuinely new and separately scored Lee colour distribution."""
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_skin_appearance_layer_094" / "fixture"))
from prepare094 import (SIZE, VIEWS, pin, save, native_arrays, read_rgb, write_rgb, tri_square_members,
                        projection, visible, columns, gallery_source, role_image_ref)


def clip_native_cell(texcoords, x, y):
    poly = [(*[Fraction(float(s)) for s in uv], *[Fraction(int(i == j)) for j in range(3)])
            for i, uv in enumerate(texcoords)]
    for dim, line, direction in ((0,x,1),(1,y,1),(0,x+1,-1),(1,y+1,-1)):
        output = []
        for a,b in zip(poly[-1:] + poly[:-1], poly, strict=True):
            pa, pb = direction * (a[dim] - line), direction * (b[dim] - line)
            if (pa<0)!=(pb<0):
                t = pa/(pa-pb)
                output.append(tuple(u+t*(v-u) for u,v in zip(a,b,strict=True)))
            if pb>=0:
                output.append(b)
        poly = output
    return np.asarray([[float(z) for z in row[2:]] for row in poly])


def material_texture(actor):
    material = actor.data.materials[0]
    nodes = material.node_tree.nodes
    bsdf, = [n for n in nodes if n.type=="BSDF_PRINCIPLED"]
    anchor, = bsdf.inputs["Base Color"].links
    image = anchor.from_node
    assert image.type == "TEX_IMAGE" and image.interpolation=="Closest" and image.extension=="CLIP"
    return image


def image_table(entry):
    current = Path(entry["colour_source"]["current"]["image"]["path"])
    assert pin(current) == entry["colour_source"]["current"]["image"]
    pixels = bpy.data.images.load(str(current), check_existing=False)
    return read_rgb(pixels)


def stencil(dx,dy):
    # A narrow chevron cut from a compact diamond, with one isolated shoulder notch.
    return abs(dx + max(dy,0)) + abs(dy) <= 6 and not (dx >= 1 and -2 <= dy <= 0) and not (dx < -3 and dy > 0)


def authored_distribution(scene, skin, entry, control, tex, triangles, world):
    permitted = set(entry["writable_faces"]) - set(entry["protected_faces"])
    valid_rows = tex[list(sorted(permitted))]
    bounds = [valid_rows.min(axis=(0,1)),valid_rows.max(axis=(0,1))]
    source_rgb, prior_altered = image_table(entry), image_table(control)
    prior_excluded = np.any(prior_altered != source_rgb, axis=2)
    assert int(np.count_nonzero(prior_excluded)) == 197
    x0,y0 = np.floor(bounds[0]).astype(int)
    x1,y1 = np.ceil(bounds[1]).astype(int)
    cells = [(x,y) for y in range(max(0,y0),min(SIZE,y1))
             for x in range(max(0,x0),min(SIZE,x1)) if not prior_excluded[y,x]]
    eligible = {}
    for item, rows in zip(cells, tri_square_members(tex, np.asarray(cells)), strict=True):
        if len(rows) and set(rows) <= permitted:
            eligible[item] = rows.tolist()
    delta_mask = sorted((dx,dy) for dy in range(-6,7) for dx in range(-9,9) if stencil(dx,dy))
    # Pick a single held-out location by geometry only, before any candidate tool output.
    reference_center = np.argwhere(prior_excluded).mean(0)[::-1]
    leaders = []
    for x,y in eligible:
        full = {(x+dx,y+dy) for dx,dy in delta_mask}
        if not full <= eligible.keys():
            continue
        score = np.linalg.norm(np.asarray([x,y])-reference_center)
        leaders.append((score,x,y,full))
    assert leaders
    # Prefer a clean separation from old affected support and keep a small fixed stencil.
    _, x, y, coordinates = max(leaders, key=lambda item: (item[0], item[1], item[2]))
    owner_pieces = {}
    angles = {name: [] for name in VIEWS}
    for qx,qy in sorted(coordinates):
        owner_pieces[(qx,qy)] = []
        for face in eligible[(qx,qy)]:
            points = clip_native_cell(tex[face], qx, qy)
            if len(points) < 3:
                continue
            world_poly = points @ world[triangles[face]]
            middle = world_poly.mean(0)
            if not all(visible(scene,skin,middle,int(face),entry["views"][view]) for view in VIEWS):
                raise ValueError("Reference calibration centre exits actual visible licensed skin")
            for view in VIEWS:
                angles[view].extend(projection(entry["views"][view],world_poly))
            owner_pieces[(qx,qy)].append({"face":int(face),"barycentric":points.tolist()})
        assert owner_pieces[(qx,qy)]
    camera_boxes = {}
    for view, pts in angles.items():
        xy = np.asarray(pts)
        left,top = np.floor(xy.min(0) - 5.).astype(int)
        right,bottom = np.ceil(xy.max(0) + 5.).astype(int)
        camera_boxes[view] = dict(x1=int(left),y1=int(top),x2=int(right),y2=int(bottom))
    rect = camera_boxes["front"]
    assert (rect["x2"]-rect["x1"])*(rect["y2"]-rect["y1"]) < 95*65
    owner_faces = sorted({row["face"] for rows in owner_pieces.values() for row in rows})
    cam = projection(entry["views"]["front"],world[triangles[owner_faces]].reshape((-1,3))).reshape((-1,3,2))
    full = [face for face, xy in zip(owner_faces,cam,strict=True)
           if np.all((xy >= [rect["x1"],rect["y1"]]) & (xy < [rect["x2"],rect["y2"]]))]
    assert set(owner_faces)-set(full)
    current = source_rgb.copy()
    for row,col in coordinates:
        modulation = .65 + .35 * max(0., 1. - (abs(row-x) + abs(col-y))/12.)
        current[col,row] = np.clip(source_rgb[col,row].astype(float) + modulation*np.array([-37.,19.,-26.]),0,255).round()
    change = np.any(current != source_rgb,axis=2)
    assert np.count_nonzero(change)==len(coordinates) and not np.any(change & prior_excluded)
    return source_rgb,current,owner_pieces, camera_boxes, owner_faces, full, [x,y], prior_excluded


def stage(public, out_root, independent_dir):
    begin = time.perf_counter()
    cases = json.loads(public.read_bytes())["cases"]
    healthy, original = cases["healthy"], cases["texture"]
    clean_native = Path(healthy["blend"]["path"])
    assert pin(clean_native) == healthy["blend"]
    out_root.mkdir(exist_ok=False)
    independent_dir.mkdir(exist_ok=False)
    leaf=out_root/"novel"
    leaf.mkdir()
    bpy.ops.wm.open_mainfile(filepath=str(clean_native), load_ui=False)
    skin=bpy.context.scene.objects[healthy["object_name"]]
    mesh=skin.data
    mesh.calc_loop_triangles()
    tri=columns(mesh.loop_triangles,"vertices",3,np.int32)
    corners=columns(mesh.loop_triangles,"loops",3,np.int32)
    uv=columns(mesh.uv_layers[healthy["uv_map"]].data,"uv",2,np.float32).astype(float)[corners]*SIZE
    native=columns(mesh.vertices,"co",3,np.float32).astype(float)
    pose=np.asarray(skin.matrix_world,dtype=np.float64)
    world=native@pose[:3,:3].T+pose[:3,3]
    reference, modified, scoring, boxes, owners, full_owners, center, old_damage = authored_distribution(
        bpy.context.scene,skin,healthy,original,uv,tri,world)
    texture=leaf/"CURRENT_COLOR.png"
    write_rgb(texture,modified)
    tex_node=material_texture(skin)
    old=tex_node.image
    image=bpy.data.images.load(str(texture),check_existing=False)
    image.name="Registered colour source"
    image.pack()
    tex_node.image=image
    # The genuine same-source reference stays a separately registered old photo and colour file.
    if old.users==0:
        bpy.data.images.remove(old)
    assert np.array_equal(read_rgb(tex_node.image),modified)
    assert sha256(bytes(image.packed_file.data)).hexdigest()==pin(texture)["sha256"]
    bpy.context.view_layer.update()
    scene=bpy.context.scene
    bpy.context.preferences.filepaths.save_version=0
    path=leaf/"INPUT.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=False)=={"FINISHED"}
    entry=deepcopy(healthy)
    entry["blend"]=pin(path)
    entry["native"],entry["native_signatures"]=native_arrays(skin, leaf/"NATIVE.npz")
    assert entry["native_signatures"]==healthy["native_signatures"]
    entry["colour_source"]["current"]={"image":pin(texture),"packed_sha256":pin(texture)["sha256"]}
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
    scene=bpy.context.scene
    kept=bpy.context.scene.objects[healthy["object_name"]]
    assert sha256(bytes(material_texture(kept).image.packed_file.data)).hexdigest()==pin(texture)["sha256"]
    views={}
    for role,record in healthy["views"].items():
        scene.camera=scene.objects[role]
        assert np.allclose(np.asarray(scene.camera.matrix_world),record["world_camera"],atol=0.)
        assert scene.camera.data.ortho_scale==record["scale"]
        file=leaf/(role+".png")
        scene.render.filepath=str(file)
        start=time.perf_counter_ns()
        assert bpy.ops.render.render(write_still=True)=={"FINISHED"}
        views[role]={**record,"file":pin(file),"image_ref":role_image_ref("holdout",role,file),
                     "elapsed_ns":time.perf_counter_ns()-start}
    entry["views"]=views
    src=gallery_source(entry,views,"Live registered same-source photo")
    old=gallery_source(healthy,healthy["views"],"Archived healthy registered same-source photo")
    entry["source_gallery"]=save(leaf/"GALLERY.json",{"cases":{"artec":{"sources":{"current":src,"historical":old}}}})
    assert pin(path)==entry["blend"] and pin(clean_native)==healthy["blend"]
    score=[]
    yy,xx=np.where(old_damage)
    for (x,y), supports in sorted(scoring.items()):
        score.append({"x_bottom":x,"y_bottom":y,"healthy_RGB":reference[y,x].tolist(),
                      "observed_affected_RGB":modified[y,x].tolist(), "native_complete_owner_pieces":supports})
    policy=save(independent_dir/"INDEPENDENT_FROZEN.json",
         {"native_positive": entry["blend"], "from_same_pose_native_source":healthy["blend"],
          "new_mask_center_uv_bottom_origin":center, "new_effected_count":len(score),"license":entry["writable_faces"],
          "protected":entry["protected_faces"],"ordinary_before_photo_bounds":boxes,"whole_owner_faces_inside":full_owners,
          "new_owner_faces":owners, "original_mask_size":len(xx), "overlap_old_affected_mask_count":0,
          "expectation":"Only the complete registered whole footprint may be restored to public healthy RGB; eligible unknown retained with source evidence and no damage elsewhere.",
          "score_points":score, "before_candidate_tool_output":True, "source_stage_pid":os.getpid(),
          "elapsed_s":time.perf_counter()-begin})
    freeze_view=views["front"]
    save(out_root/"PUBLIC.json",{"cases":{"holdout":entry,"healthy":healthy},
          "frozen_public_selection":{"photo_sha256":freeze_view["file"]["sha256"],"image_ref":freeze_view["image_ref"],
                                     "box":boxes["front"]},
          "input_provenance":pin(public),"scope":"One authorized held-out patch with standard camera and approved registered source."})
    print(policy["sha256"])


if __name__=="__main__":
    stage(*[Path(x).resolve() for x in sys.argv[sys.argv.index("--")+1:]])
