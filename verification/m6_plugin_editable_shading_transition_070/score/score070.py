"""Freeze and score real files at unchanged optics, color spaces and native indices."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw, ImageFont


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_local_shading_repair_069" / "yunhex"))
import yunhex069 as yunhex
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_local_shading_repair_069" / "appearance"))
import run_wind069 as wind

SCORE = Path("D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/score")
OLD = SCORE.parents[1] / "M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069"
YUNHEX = OLD / "yunhex/fixture_002"
WIND = OLD / "appearance/wind_001"
PIN, READ, PUT, ARRAY = yunhex.pin, yunhex.read, yunhex.put, yunhex.load
ORDINARY = OLD / "ordinary/physical_002"
ANGLE_GATE = .05
HALF_DECODE_TOLERANCE = .035
FRAMES = ("front", "target_angle", "portrait", "closeup")


def checked(row):
    actual = PIN(row["path"])
    assert all(actual[name] == row[name] for name in actual), row["path"]
    return Path(row["path"])


def rms(values):
    return float(np.sqrt(np.mean(np.square(values)))) if values.size else None


def stats(values):
    return {"n": len(values), "rms": rms(values), "max": float(np.max(np.abs(values))) if values.size else None}


def png(path, rect=None):
    with Image.open(path) as handle:
        content = handle.convert("RGB")
        if rect is not None:
            content = content.crop(rect)
        return np.asarray(content, dtype=np.float64)


def pinned_delivery(path):
    result = READ(path)
    assert result["status"] == "saved_verified"
    receipt = result["delivery"]
    return PIN(checked(receipt))


def expected_half(original, approved, loops):
    source = original[loops].astype(float)
    target = approved[loops].astype(float)
    source /= np.linalg.norm(source, axis=1)[:, None]
    target /= np.linalg.norm(target, axis=1)[:, None]
    center = source + target
    assert np.all(np.linalg.norm(center, axis=1) > 1e-8)
    return center / np.linalg.norm(center, axis=1)[:, None]


def y_native_pairs(arrays, permission):
    edited = np.isin(np.arange(len(arrays["loops"])), permission)
    pairs, seam = [], set()
    for start, count, *_ in arrays["polys"]:
        nodes = np.arange(start, start + count)
        next_rows = np.roll(nodes, -1)
        on_edge = edited[nodes] ^ edited[next_rows]
        for a, b in zip(nodes[on_edge], next_rows[on_edge], strict=True):
            pairs.append((int(a), int(b)))
            seam.add(tuple(sorted((int(arrays["loops"][a]), int(arrays["loops"][b])))))
    assert len(pairs) == 16 and len(seam) == 8
    return np.array(pairs, dtype=np.int32), sorted(seam)


def same_yunhex_camera_boxes(folders):
    boxes = {}
    for role in yunhex.VIEWS:
        result = READ(folders["normal"] / "RESULT.json")
        optics = result["views"][role]
        boxes[role] = optics["box"]
        for state, directory in folders.items():
            expected = READ(directory / "RESULT.json")
            for parameter in ("world_matrix", "scale", "box", "size"):
                assert expected["views"][role][parameter] == optics[parameter], (state, role, parameter)
    return boxes


def freeze_yunhex(root):
    permission = READ(YUNHEX / "public/GUIDE.json")["allowed_loops"]
    scope = READ(YUNHEX / "VISIBILITY_AND_CUSTODY.json")["scope_polygons"]
    boxes = READ(YUNHEX / "FROZEN_INPUTS.json")["scoring_plan"]["boxes"]
    archived = YUNHEX / "readback_private"
    assets = {
        "healthy": PIN(archived / "normal/NATIVE.npz"),
        "damaged": PIN(archived / "normal_only/NATIVE.npz"),
        "full_069": PIN(YUNHEX / "ordinary_readback/NATIVE.npz"),
    }
    pairs, native_edges = y_native_pairs(ARRAY(checked(assets["healthy"])), permission)
    repeat_source = READ(YUNHEX / "FROZEN_INPUTS.json")["sources"]["normal_only"]
    repeat = root / "yunhex_same_damage"
    yunhex.run(repeat_source, repeat, permission, boxes)
    folders = {"normal": archived / "normal", "repeat_normal": archived / "repeat_normal",
               "normal_only": archived / "normal_only", "full_069": YUNHEX / "ordinary_readback",
               "repeat_damage": repeat}
    boxes = same_yunhex_camera_boxes(folders)
    locks, maps = {}, {"native_pairs": pairs}
    for role in yunhex.VIEWS:
        rays = {state: ARRAY(folder / f"{role}_RAYS.npz") for state, folder in folders.items()}
        matching = rays["normal"]["faces"] >= 0
        for state, value in rays.items():
            matching &= ((value["faces"] == rays["normal"]["faces"]) &
                         (np.abs(value["depths"] - rays["normal"]["depths"]) <= 2e-6))
        inside = matching & np.isin(rays["normal"]["faces"], scope)
        center = matching & (rays["normal"]["faces"] == 21836)
        maps.update({f"{role}_inside": inside, f"{role}_outside": matching & ~inside,
                     f"{role}_center": center, f"{role}_visible": matching})
        for axis in (0, 1):
            left, right = [np.take(inside, range(start, inside.shape[axis]-1+start), axis=axis) for start in (0,1)]
            ahead, back = [np.take(matching, range(start, inside.shape[axis]-1+start), axis=axis) for start in (0,1)]
            maps[f"{role}_edges_{axis}"] = (left ^ right) & ahead & back
        repeats = (("normal", "repeat_normal"), ("normal_only", "repeat_damage"))
        noise = {one: np.abs(png(folders[one] / f"{role}.png", boxes[role]) -
                             png(folders[two] / f"{role}.png", boxes[role])).max().item() for one,two in repeats}
        captures = {name: {"picture": PIN(folder / f"{role}.png"), "rays": PIN(folder / f"{role}_RAYS.npz"),
                           "receipt": PIN(folder / "RESULT.json")} for name,folder in folders.items()}
        locks[role] = {"box": boxes[role], "repeat_global_arrival_noise_dn": noise,
                       "minimum_center_rgb_rms_improvement_dn": max(2., max(noise.values())+1.),
                       "minimum_cross_edge_residual_gain_dn": max(1., 2 * max(noise.values())),
                       "captures": captures}
    file = root / "YUNHEX_FIXED_COHORTS.npz"
    with file.open("xb") as stream:
        np.savez_compressed(stream, **maps)
    return {"permission_loops": permission, "permissions_source": PIN(YUNHEX / "public/GUIDE.json"),
            "source_native": assets, "native_edges": native_edges, "source_native_pairs": len(pairs),
            "fixed": PIN(file), "views": locks,
            "half_angle_decode_tolerance_deg": HALF_DECODE_TOLERANCE, "boundary_angle_minimum_gain_deg": ANGLE_GATE,
            "reference_arrays_remain_in_scoring_only": True}


def wind_worker(output, pinned, recipe):
    output.mkdir()
    private = output / "input.blend"
    shutil.copyfile(checked(pinned), private)
    assert PIN(private)["sha256"] == pinned["sha256"]
    job = output / "JOB.json"
    PUT(job, {**recipe, "source": pinned, "mode": "closed_candidate", "map": True})
    profile = output / "private_profile"
    profile.mkdir()
    flags = [str(wind.BLENDER), "-b", "--factory-startup", "--disable-autoexec", "-t", "2", str(private),
             "--python-exit-code", "5", "--python", str(HERE / "native_wind070.py"), "--", str(job)]
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    env["BLENDER_USER_RESOURCES"] = str(profile)
    begun = perf_counter_ns()
    with (output / "BLENDER.log").open("xb") as log:
        with subprocess.Popen(flags, cwd=output, env=env, stdin=subprocess.DEVNULL, stdout=log,
                              stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW) as child:
            PUT(output / "SPAWN.json", {"argv": flags, "pid": child.pid})
            try:
                exit_code = child.wait(timeout=210)
            except subprocess.TimeoutExpired:
                child.kill()
                exit_code = child.wait(timeout=15)
    intact = PIN(checked(pinned)) == pinned and PIN(private)["sha256"] == pinned["sha256"]
    PUT(output / "CLOSED.json", {"exit": exit_code, "wall_ns": perf_counter_ns()-begun,
                                  "pid": child.pid, "opened_source_unchanged": intact})
    assert intact and exit_code == 0
    return PIN(output / "ACTUAL.json")


def wind_view_delta(before_frame, other_frame, maps, frozen_views, image_group, *, repeat_frame=None):
    locks = {}
    for role, view in frozen_views.items():
        source_view = before_frame["pixels_raycast_only_geometric"][role]
        checked_view = other_frame["pixels_raycast_only_geometric"][role]
        assert source_view["full_raster_box"] == view["trace"]["full_raster_box"] == checked_view["full_raster_box"]
        box = source_view["full_raster_box"]
        first = before_frame["images"][role]
        second = other_frame["images"][role]
        assert first["camera"] == second["camera"] and first["camera"]["full_resolution"] == [1440,1440]
        initial = np.load(checked(view["trace"]["native_first_polygons"]), allow_pickle=False)
        matching = initial == np.load(checked(source_view["native_first_polygons"]), allow_pickle=False)
        matching &= initial == np.load(checked(checked_view["native_first_polygons"]), allow_pickle=False)
        repeat = (repeat_frame or other_frame)["images"][role]
        assert repeat["camera"] == first["camera"]
        p, r, q = (png(checked(item["source_image"]),box) for item in (first,repeat,second))
        row = {"first": first, "second": second, "full_sampling_window_native_disagreements": int((~matching).sum()),
               "visibility_source": "frozen same native first-hit polygon in both matching camera frames", "regions": {}}
        for part in view["domains"]:
            mask = maps[f"{role}_{part}_mask"]
            pairs = maps[f"{role}_{part}_pairs"]
            y,x,dy,dx,_ = pairs.T
            usable = np.logical_and.reduce([matching[y+i*dy,x+i*dx] for i in (-2,-1,0,1,2,3)])
            row["regions"][part] = {**wind.stats(q,p,r,mask & matching,pairs[usable]),
                                     "frozen_pixels_excluded": int((mask & ~matching).sum()),
                                     "frozen_cross_edge_pairs_excluded": int((~usable).sum())}
        row["render_group"] = image_group
        locks[role] = row
    return locks


def freeze_wind(root):
    already = READ(WIND / "FROZEN.json")
    recipe = READ(checked(already["plan"]))
    before = root / "wind_before"
    repeat = root / "wind_repeat"
    full = root / "wind_full_069"
    full_source = pinned_delivery(ORDINARY / "wind/RESULT.json")
    wind_worker(before, recipe["source"], recipe)
    wind_worker(repeat, recipe["source"], recipe)
    wind_worker(full, full_source, recipe)
    views = wind_view_delta(READ(before/"ACTUAL.json"), READ(repeat/"ACTUAL.json"),
                            ARRAY(checked(already["fixed_masks"])), already["views"], "same_source_repeat")
    return {"frozen_069": PIN(WIND / "FROZEN.json"), "before": PIN(before / "ACTUAL.json"),
            "repeat": PIN(repeat / "ACTUAL.json"), "full_069": PIN(full / "ACTUAL.json"),
            "same_state_views": views, "render_form": "same independently evaluated mesh proxy for before, full and half",
            "visible_edge_language": "Wind has no healthy reference. Quantify paired brightness and local slope-removed steps only.",
            "original_before_068_picture_receipt": PIN(wind.CACHE / "frames_00/NATIVE.json")}


def freeze(directory):
    directory.mkdir(parents=True, exist_ok=False)
    begun = perf_counter_ns()
    clock = {"freeze_entry_ns": begun, "contract": "3558039327e702fd016c559f51b91c19aadf9572",
             "half_definition": "normalized sum of the existing and approved unit directions, exactly half rotation",
             "inputs_not_delivered_to_candidate_solver": True,
             "unchanged_geometry_comparison": "authored and evaluated integer/float arrays on same shape",
             "reference_mode": "healthy only for independent Yunhex analysis; historical design check only for Wind",
             "optics": "source camera, material and pose; comparisons use a full 1440px render at recorded cropped windows",
             "seam": "frozen 8 physical Yunhex native polygon edges, angle of one allowed and one retained corner separately per incident face"}
    PUT(directory / "PLAN.json", clock)
    clock["wind"] = freeze_wind(directory)
    clock["yunhex"] = freeze_yunhex(directory)
    clock["freeze_wall_ns"] = perf_counter_ns() - begun
    PUT(directory / "FROZEN.json", clock)


def lock_opposite(directory):
    evidence = SCORE.parents[1] / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048" / "registration/BASE_POINTS.json"
    reference = READ(evidence)["reference"][6][14]["front"]
    freeze = READ(directory / "FROZEN.json")
    baseline = READ(checked(freeze["wind"]["before"]))
    arrays = ARRAY(checked(baseline["native"]))
    row = reference["row"]
    assert int(arrays["triangle_polygons"][row]) == reference["polygon"]
    material = arrays["slots"][reference["polygon"]]
    assert int(material) == reference["material"]
    object_pose = arrays["matrix"]
    point = np.asarray(reference["barycentric"]) @ arrays["coords"][arrays["faces"][row]]
    world = (object_pose @ np.append(point,1.))[:3]
    front = baseline["images"]["portrait"]
    camera = front["camera"]
    local = np.linalg.solve(camera["world_camera"],np.append(world,1.))
    n = camera["full_resolution"][0]
    px = np.asarray((.5+local[0]/camera["scale"], .5-local[1]/camera["scale"])) * n
    half = 3.5 * .001 * n / camera["scale"]
    box = np.concatenate((np.floor(px-half),np.ceil(px+half))).astype(int).tolist()
    assert min(box) >= 0 and max(box) <= n
    repeated = READ(checked(freeze["wind"]["repeat"]))["images"]["portrait"]
    assert front["camera"] == repeated["camera"]
    delta = np.abs(png(checked(front["source_image"]),box)-png(checked(repeated["source_image"]),box)).max()
    return PUT(directory / "OPPOSITE_EYE.json",
        {"appearance_only":True,"anchor_source":PIN(evidence),"source_triangle":row,"source_polygon":reference["polygon"],
         "world_anchor":world.tolist(),"portrait_pixel_center":px.tolist(),"box":box,
         "formal_window_width_mm":7,"repeat_max_dn":int(delta),
         "baseline":front,"same_state_repeat":repeated,
         "geometry_and_normals_scope_guard": "Evaluate separately over all outside vertices and normals, without relying on this image box."})


def score_yunhex(root, locked, half, full=None):
    inputs = READ(YUNHEX / "FROZEN_INPUTS.json")
    before, healthy, legacy = [ARRAY(checked(locked["source_native"][name])) for name in ("damaged", "healthy", "full_069")]
    zones = ARRAY(checked(locked["fixed"]))
    loops = np.asarray(locked["permission_loops"], dtype=np.int32)
    chosen = np.isin(np.arange(len(before["loops"])), loops)
    injured = np.any(before["raw"] != healthy["raw"], axis=1)
    assert int(injured.sum()) == 275 and int((injured & ~chosen).sum()) == 263
    seam = zones["native_pairs"]
    angle_target = wind.angles(healthy["normal"][seam[:,0]], healthy["normal"][seam[:,1]])
    half_target = expected_half(before["normal"], healthy["normal"], loops)
    half_expected = before["normal"].astype(float).copy()
    half_expected[loops] = half_target
    stages = {"original": before, "full_069": legacy, "half_prediction_directions_only": {"normal": half_expected}}
    actual = {}
    for key, path in (("half",half), ("full_070",full)):
        if path is None:
            continue
        folder = root / f"yunhex_{key}"
        source = pinned_delivery(path)
        report = yunhex.run(source,folder,loops.tolist(),inputs["scoring_plan"]["boxes"])
        assert report["source"] == source
        stages[key] = ARRAY(checked(report["native"]))
        actual[key] = {"capture": folder, "receipt": PIN(folder / "RESULT.json"), "verified_delivery": PIN(path)}
    normals, native_guard = {}, {}
    for state, sample in stages.items():
        if "raw" in sample:
            native_guard[state] = {
                "non_shading_fields_exact": {k:np.array_equal(before[k],sample[k]) for k in before
                                               if k not in {"raw","base_raw","normal"}},
                "evaluated_changed_outside_rows": int(np.any(before["normal"][~chosen]!=sample["normal"][~chosen],axis=1).sum()),
                "encoded_changed_off_scope": int(np.any(before["raw"][~chosen]!=sample["raw"][~chosen],axis=1).sum()),
                "original_base_rows_changed_outside": int(np.any(before["base_raw"][~chosen]!=sample["base_raw"][~chosen],axis=1).sum()),
                "changed_outside_injury_withheld": int(np.any(before["normal"][injured & ~chosen] != sample["normal"][injured & ~chosen],axis=1).sum()),
            }
        field = sample["normal"]
        error = wind.angles(field,healthy["normal"])
        angle = wind.angles(field[seam[:,0]],field[seam[:,1]])
        normals[state] = {"center_to_known_healthy_deg": stats(error[chosen]),
                          "excluded_injury_deg": stats(error[injured & ~chosen]),
                          "unaffected_healthy_deg": stats(error[~injured & ~chosen]),
                          "boundary_16_face_local_turn_deg": angle.tolist(),
                          "boundary_turn_error_deg": stats(angle-angle_target),
                          "decode_from_half_prediction_deg": stats(wind.angles(field[loops],half_target))}
    photos = {role: score_yunhex_view(view,zones,role,actual) for role,view in locked["views"].items()}
    for role, view in locked["views"].items():
        compare_board(root / f"yunhex_{role}_comparison.png",
                      [("损伤原稿",checked(view["captures"]["normal_only"]["picture"])),
                       ("半量 070", actual["half"]["capture"] / f"{role}.png"),
                       ("全量 069",checked(view["captures"]["full_069"]["picture"]))], crop=view["box"])
    concordance = bool(normals["half"]["decode_from_half_prediction_deg"]["max"] <= locked["half_angle_decode_tolerance_deg"] and
                       abs(normals["half"]["boundary_turn_error_deg"]["rms"] -
                           normals["half_prediction_directions_only"]["boundary_turn_error_deg"]["rms"]) <= HALF_DECODE_TOLERANCE)
    native_benefit = normals["original"]["boundary_turn_error_deg"]["rms"] - normals["half"]["boundary_turn_error_deg"]["rms"]
    guard = native_guard["half"]
    clean = all(guard["non_shading_fields_exact"].values()) and not any(v for k,v in guard.items() if k!="non_shading_fields_exact")
    return {"params": {"edge_ids": locked["native_edges"], "loop_pairs": seam.tolist(), "angle_healthy_deg": angle_target.tolist()},
            "native_angles":normals,"native_guard":native_guard,"captures":actual_serializable(actual),
            "photos":photos,"half_angle_decoded_matches_prediction":concordance,
            "half_improves_boundary_over_original_deg":native_benefit,
            "kept_local_measured_benefit": clean and concordance and native_benefit >= ANGLE_GATE and
                    all(value["half_center_improves_over_frozen_noise_gate"] for value in photos.values())}


def actual_serializable(actual):
    return {key: {k:str(v) if isinstance(v,Path) else v for k,v in result.items()} for key,result in actual.items()}


def score_yunhex_view(view, zones, role, actual):
    captures = view["captures"]
    paths = {name:checked(data["picture"]) for name,data in captures.items()}
    anchor = READ(checked(captures["normal"]["receipt"]))["views"][role]
    template = ARRAY(checked(captures["normal"]["rays"]))
    matches = zones[f"{role}_visible"].copy()
    for name, info in actual.items():
        paths[name] = info["capture"] / f"{role}.png"
        candidate = READ(checked(info["receipt"]))["views"][role]
        assert all(candidate[k] == anchor[k] for k in ("world_matrix","scale","box","size"))
        visible = ARRAY(info["capture"] / f"{role}_RAYS.npz")
        matches &= ((visible["faces"] == template["faces"]) &
                    (np.abs(visible["depths"] - template["depths"]) <= 2e-6))
    where = {name: zones[f"{role}_{name}"] & matches for name in ("inside","outside","center")}
    pairs = {}
    for axis in (0,1):
        current, adjacent = [np.take(matches, range(start,matches.shape[axis]-1+start),axis=axis) for start in (0,1)]
        pairs[axis] = zones[f"{role}_edges_{axis}"] & current & adjacent
    y,x = np.indices(matches.shape)
    basis = np.stack((x,y,np.ones_like(x)),axis=-1)
    reference = png(paths["normal"],view["box"])
    scores = {}
    for name,img in paths.items():
        raw = png(img,view["box"]) - reference
        luma = raw @ np.array([.2126,.7152,.0722])
        residual = luma - (basis @ np.linalg.lstsq(basis[matches],luma[matches],rcond=None)[0])
        edge = np.concatenate([np.diff(residual,axis=i)[region] for i,region in pairs.items()])
        scores[name] = {"rgb_rms_dn": {name:rms(raw[roi]) for name,roi in where.items()},
                        "detrended_luminance_rms_dn": {name:rms(residual[roi]) for name,roi in where.items()},
                        "detrended_boundary_rms_dn":rms(edge),
                        "detrended_boundary_edges_over_2_dn": int(np.count_nonzero(np.abs(edge)>=2))}
    center_gain = scores["normal_only"]["rgb_rms_dn"]["center"]-scores["half"]["rgb_rms_dn"]["center"]
    area_gain = scores["normal_only"]["rgb_rms_dn"]["inside"]-scores["half"]["rgb_rms_dn"]["inside"]
    edge_gain = scores["normal_only"]["detrended_boundary_rms_dn"]-scores["half"]["detrended_boundary_rms_dn"]
    return {"fixed_counts": {name:int(zones[f"{role}_{name}"].sum()) for name in where},
            "verified_counts": {name:int(value.sum()) for name,value in where.items()},
            "paired_scope_boundary_edges": sum(int(m.sum()) for m in pairs.values()),
            "half_center_rgb_gain_dn":center_gain,"half_permitted_region_rgb_gain_dn": area_gain,
            "half_center_improves_over_frozen_noise_gate":min(center_gain,area_gain) >= view["minimum_center_rgb_rms_improvement_dn"],
            "half_boundary_luminance_gain_dn":edge_gain,
            "half_boundary_improvement_resolved":edge_gain >= view["minimum_cross_edge_residual_gain_dn"],
            "pictures":{name:PIN(path) for name,path in paths.items()},"rows":scores}


def compare_board(output, panels, crop=None):
    tiles = []
    for label,source in panels:
        with Image.open(source) as handle:
            tiles.append((label,handle.convert("RGB").crop(crop) if crop else handle.convert("RGB")))
    w,h = tiles[0][1].size
    assert all(image.size == (w,h) for _,image in tiles)
    body = Image.new("RGB",(w*len(tiles),h+36),"#edf1f5")
    labeler = ImageDraw.Draw(body)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",18)
    for i,(label,image) in enumerate(tiles):
        labeler.text((i*w+6,5),label,fill="#174052",font=font)
        body.paste(image,(w*i,36))
    body.save(output)
    return PIN(output)


def score_wind(root, locked, half, full=None):
    immutable = READ(checked(locked["frozen_069"]))
    recipe = READ(checked(immutable["plan"]))
    masks = ARRAY(checked(immutable["fixed_masks"]))
    baseline = READ(checked(locked["before"]))
    repeated = READ(checked(locked["repeat"]))
    normal = ARRAY(checked(baseline["native"]))
    target = ARRAY(checked(recipe["historical_input"]))
    normal_encoding = ARRAY(checked(locked["before"]).parent / "ENCODINGS.npz")
    states = {"full_069": READ(checked(locked["full_069"]))}
    for name, path in (("half",half), ("full_070",full)):
        if path:
            output = root / f"wind_{name}"
            pinned = pinned_delivery(path)
            states[name] = READ(checked(wind_worker(output,pinned,recipe)))
    dosage = normal["allowed"]
    assert int(dosage.sum()) == 17
    expected = expected_half(normal["normal"],target["normal"],np.flatnonzero(dosage))
    result = {"expected_half_angular_from_historical_reference_deg": stats(wind.angles(target["normal"][dosage],expected)),
              "scores":{}}
    for name,data in states.items():
        snapshot = ARRAY(checked(data["native"]))
        data_path = Path(data["native"]["path"]).parent
        raw = ARRAY(data_path / "ENCODINGS.npz")
        zero_external_change = not np.any(normal["normal"][~dosage]!=snapshot["normal"][~dosage])
        result["scores"][name] = {
            "file":data["source"],"different_normals_inside":int(np.any(normal["normal"][dosage]!=snapshot["normal"][dosage],axis=1).sum()),
            "normal_different_outside":int(np.any(normal["normal"][~dosage]!=snapshot["normal"][~dosage],axis=1).sum()),
            "same_evaluated_coordinates":np.array_equal(normal["coords"],snapshot["coords"]),
            "same_native_shape_key_state": READ(data_path/"STATIC.json")["shape_keys"] == READ(checked(locked["before"]).parent/"STATIC.json")["shape_keys"],
            "same_original_base_exterior_encoded":np.array_equal(normal_encoding["raw_base"][~dosage],raw["raw_base"][~dosage]),
            "same_evaluated_exterior_encoded":np.array_equal(normal_encoding["raw"][~dosage],raw["raw"][~dosage]),
            "outside_normal_exact":zero_external_change,
            "error_to_historical_orientation_deg":stats(wind.angles(snapshot["normal"][dosage],target["normal"][dosage])),
            "decode_error_from_half_deg":stats(wind.angles(snapshot["normal"][dosage],expected)),
            "views":wind_view_delta(baseline,data,masks,immutable["views"],name,repeat_frame=repeated)}
    figures = {}
    archive = READ(checked(locked["original_before_068_picture_receipt"]))["images"]
    for role in FRAMES:
        pictures = []
        for label,value in [("原修前", archive[role]), ("068 几何基准",baseline["images"][role]),
                            ("半量 070",states["half"]["images"][role]),
                            ("全量 070" if full else "全量 069",states["full_070" if full else "full_069"]["images"][role])]:
            assert value["camera"] == baseline["images"][role]["camera"]
            pictures.append((label,checked(value["source_image"])))
        # Preserve native full pixels and jointly show both eyes. A separate plate crops the
        # exact ray window without scaling, for visual inspection of both skin and protected lid.
        frame = baseline["pixels_raycast_only_geometric"][role]["full_raster_box"]
        figures[role] = compare_board(root / f"wind_{role}_comparison.png",pictures,crop=None if role=="portrait" else frame)
    result["unresized_photos"] = figures
    return result


def check_wind_opposite(root, lock):
    if not lock.is_file():
        return
    fixed = READ(lock)
    base = png(checked(fixed["baseline"]["source_image"]),fixed["box"])
    states = {}
    for state in ("half","full_070"):
        receipt = root / f"wind_{state}" / "ACTUAL.json"
        if not receipt.is_file():
            continue
        shot = READ(receipt)["images"]["portrait"]
        assert shot["camera"] == fixed["baseline"]["camera"]
        pixels = png(checked(shot["source_image"]),fixed["box"])
        delta = np.abs(pixels-base).max(axis=2)
        states[state] = {"n":int(delta.size),"pixels_different":int(np.count_nonzero(delta)),
                         "pixels_over_registered_noise":int(np.count_nonzero(delta > fixed["repeat_max_dn"])),
                         "max_delta_dn":float(delta.max(initial=0)), "picture":shot}
    PUT(root / "WIND_OPPOSITE_EYE.json", {"before_candidate_lock":PIN(lock),"states":states})


def score(args):
    begun = perf_counter_ns()
    freeze_path = args.freeze_root / "FROZEN.json"
    frozen = READ(freeze_path)
    out = SCORE / args.run_id
    out.mkdir(parents=True,exist_ok=False)
    assets = {kind: {"half": getattr(args,kind+"_half"),"full":getattr(args,kind+"_full")} for kind in ("wind","yunhex")}
    assert any(data["half"] for data in assets.values()), "Pass at least one genuinely saved ordinary draft"
    assert all(not data["full"] or data["half"] for data in assets.values())
    manifest = {"frozen":PIN(freeze_path),**{kind: {dose: PIN(path) for dose,path in data.items() if path}
                                           for kind,data in assets.items() if data["half"]}}
    PUT(out/"PLAN.json",manifest)
    result = {"plan": manifest}
    for kind, method in (("wind", score_wind),("yunhex", score_yunhex)):
        entry = assets[kind]
        if entry["half"] is not None:
            result[kind] = method(out,frozen[kind],entry["half"],entry["full"])
            PUT(out / (kind.upper()+".json"),result[kind])
        if kind == "wind" and entry["half"] is not None:
            check_wind_opposite(out,args.freeze_root/"OPPOSITE_EYE.json")
    result["score_wall_ns"] = perf_counter_ns()-begun
    PUT(out/"RESULT.json",result)


def remeasure_wind_sections(args):
    sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_eye_surface_reconstruction_066"))
    from present066 import bilateral

    began = perf_counter_ns()
    out = SCORE / args.run_id
    out.mkdir(parents=True,exist_ok=False)
    original = OLD / "shape/reopened_001/RESULTS.json"
    before = READ(original)["original"]
    raw = READ(checked(before["native"]))
    registration = READ(OLD / "intake/frozen_002/INPUTS.json")["cases"]["wind"]["registration"]
    states = {}
    for key, path in (("half",args.wind_half),("full",args.wind_full)):
        source = pinned_delivery(path)
        capture = bilateral(out / key, Path(source["path"]), registration)
        assert PIN(source["path"]) == source
        actual = READ(checked(capture["native"]))
        identical = actual["verified_current_same_material_rays"] == raw["verified_current_same_material_rays"]
        states[key] = {"source":source,"verified_product_receipt":PIN(path),
                       "all_actual_material_points_visibility_and_depth_exact":identical,
                       "original_069_section_matches": all(capture[key] == before[key] for key in
                                   ("sides","center_difference_target_minus_reference_mm","paired_depth_relative_to_row_chord")),
                       "capture":capture,
                       "whole_region_facts_known":False,"health_target_depth_mm":None}
    PUT(out / "RESULT.json", {"original_069":PIN(original),"paired_denominator":377,
                             "unknowns_remain_unfilled":True,"states":states,
                             "wall_ns":perf_counter_ns()-began})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="operation",required=True)
    make = commands.add_parser("freeze")
    make.add_argument("freeze_root",type=Path)
    opposite = commands.add_parser("lock-opposite")
    opposite.add_argument("freeze_root",type=Path)
    evaluate = commands.add_parser("score")
    evaluate.add_argument("freeze_root",type=Path)
    evaluate.add_argument("run_id")
    evaluate.add_argument("--wind-half",type=Path)
    evaluate.add_argument("--yunhex-half",type=Path)
    evaluate.add_argument("--wind-full",type=Path)
    evaluate.add_argument("--yunhex-full",type=Path)
    profile = commands.add_parser("wind-profile")
    profile.add_argument("run_id")
    profile.add_argument("--wind-half",type=Path,required=True)
    profile.add_argument("--wind-full",type=Path,required=True)
    args = cli.parse_args()
    if args.operation == "freeze":
        freeze(args.freeze_root)
    elif args.operation == "lock-opposite":
        print(lock_opposite(args.freeze_root))
    elif args.operation == "wind-profile":
        remeasure_wind_sections(args)
    else:
        score(args)
