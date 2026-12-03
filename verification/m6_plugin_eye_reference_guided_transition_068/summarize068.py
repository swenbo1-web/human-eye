"""Draw closed-file measurements and itemize the recorded ordinary-client times."""
import json
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import wind068 as wind


PALETTE = {"修前": "#8c735c", "既有稿": "#7653aa", "稿件 1": "#087b83"}


def costs(leaf):
    result = wind.read(leaf / "RESULT.json")
    messages = (leaf / "production/TX.jsonl").read_text(encoding="utf-8").splitlines()
    calls = []
    for line in messages:
        message = json.loads(line)
        number = message.get("id")
        if number is None:
            continue
        params = message.get("params", {})
        args = params.get("arguments", {})
        clock = wind.read(leaf / "production" / f"{number:03}_CLOCK.json")
        calls.append({"id": number, "method": message["method"], "tool": params.get("name"),
                      "operation": args.get("op"), "view_set": args.get("view_set"),
                      "wall_ns": clock["received_ns"] - clock["start_ns"],
                      "tx_bytes": clock["tx_bytes"], "rx_bytes": clock["rx_bytes"]})
    verified = result.get("reopen", {})
    contact = result.get("review", {}).get("checks", {}).get("contact_and_face_orientation", {})
    draft = result.get("preview", {}).get("deformation_visibility", {})
    nested = {key: draft.get(key, {}).get("wall_ns") for key in ("before", "after")}
    nested["selected_contact_and_orientation"] = contact.get("wall_ns")
    nested["snapshot_collection_after_write"] = draft.get("actual_capture_wall_ns")
    nested["selected_visible_support"] = result.get("preview", {}).get("surface_estimate", {}).get(
        "optional_visible_support", {}).get("wall_ns")
    return {"status": result["status"], "host_and_client_wall_ns": result["wall_ns"], "rpc_exclusive": calls,
            "owner_close_ns": result.get("owned_close", {}).get("elapsed_ns"),
            "reopen_tool_internal_ns": verified.get("product", {}).get("elapsed_ns"),
            "native_snapshot_internal_ns": verified.get("native", {}).get("wall_ns"),
            "nested_in_above_calls_do_not_sum": nested,
            "independent_product_reopen": verified.get("product", {}).get("verified")}


def diagram(path, geom, pictures, lane):
    result = wind.read(lane / "RESULT.json")
    original = wind.open_arrays(geom["input_native"]["arrays"])
    old = wind.open_arrays(geom["historic_052_native"]["arrays"])
    draft = wind.open_arrays(geom["actual_candidate_native"])
    centers = result["guide_assessment"]["surface_estimate"]["guide_points_verified"]
    triangle = original["faces"][centers[0]["triangle"]]
    origin = np.array(centers[0]["barycentric"]) @ original["world"][triangle]
    mm = (original["world"] - origin) * 1000
    union = np.any((old["world"] != original["world"]) | (draft["world"] != original["world"]), axis=1)
    reach_side, reach_height = np.abs(mm[union, 1:]).max(axis=0)
    factor = min(150 / reach_side, 250 / reach_height)

    canvas = Image.new("RGB", (1460, 790), "#f9fafc")
    draw = ImageDraw.Draw(canvas)
    regular = "C:/Windows/Fonts/msyh.ttc"
    bold = "C:/Windows/Fonts/msyhbd.ttc"
    title = ImageFont.truetype(bold, 29)
    label = ImageFont.truetype(bold, 21)
    body = ImageFont.truetype(regular, 18)
    draw.text((32, 20), "风持眼下 · 摆位与真实重开结果", font=title, fill="#223043")
    for x, name, positions in ((34, "既有稿 052", old), (394, "研究稿 068", draft)):
        draw.text((x, 77), name, font=label, fill="#223043")
        changes = np.linalg.norm(positions["world"] - original["world"], axis=1) * 1000
        real = np.flatnonzero(changes > 0)
        # Use the same physical plot scale and a fixed range for both closed files.
        box = (x, 129, x+324, 661)
        draw.rectangle(box, fill="#f0f3f7", outline="#d6dde7")
        px, py = x+162, 394
        draw.line((x, py, x+324, py), fill="#c4cbd4")
        draw.line((px, 129, px, 661), fill="#c4cbd4")
        for index in real:
            _, side, height = mm[index]
            xx, yy = px+factor*side, py-factor*height
            assert box[0] <= xx <= box[2] and box[1] <= yy <= box[3]
            opacity = min(1., changes[index] / .56)
            color = tuple(round(a+(b-a)*opacity) for a,b in zip((172,211,218),(1,77,94),strict=True))
            draw.ellipse((xx-4,yy-4,xx+4,yy+4), fill=color)
        for point in centers:
            xy = point["xy_mm"]
            xx, yy = px+factor*xy[0], py-factor*xy[1]
            draw.rectangle((xx-4,yy-4,xx+4,yy+4), outline="#bd6529", width=2)
        draw.text((x, 676), f"{len(real)} 个真实动点 · 位置取修前", font=body, fill="#39495b")
        draw.text((x, 704), "橙框：068 用的五个导引位置", font=body, fill="#8c4d30")
        draw.line((x+264-factor, 638, x+264, 638), fill="#39495b", width=2)
        draw.text((x+274, 626), "1 mm", font=body, fill="#39495b")

    left, top, width, height = 829, 149, 563, 450
    low, high = -.25, 1.0
    draw.text((767, 77), "未参与求解的横线 · 往下睑 0.5 mm", font=label, fill="#223043")
    draw.text((767, 108), "该处相对对侧的深度差（mm）", font=body, fill="#39495b")
    for y in (-.25, 0., .25, .5, .75, 1.):
        py = top+(high-y)*height/(high-low)
        draw.line((left,py,left+width,py), fill="#d6dde7", width=1)
        draw.text((769,py-10), f"{y:+.2f}", font=body, fill="#39495b")
    grid = wind.ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048") / "registration/PATCH_GRID.npz"
    with np.load(grid, allow_pickle=False) as axes:
        row, = np.flatnonzero(axes["offset_up_mm"] == .5)
    for slot, (name, report) in enumerate(pictures["independent_bilateral"].items()):
        target, reference = (report["sides"][side]["row_offsets"][row] for side in ("target", "reference"))
        previous = None
        for i, (a,b) in enumerate(zip(target,reference,strict=True)):
            if a is None or b is None:
                previous = None
                continue
            position = (left+i*width/(len(target)-1), top+(high-a+b)*height/(high-low))
            if previous is not None:
                draw.line((previous,position), fill=PALETTE[name],width=3)
            x,y = position
            draw.ellipse((x-3,y-3,x+3,y+3), fill=PALETTE[name])
            previous = position
        draw.text((left+slot*168, 639), name if name != "稿件 1" else "研究稿 068", font=body, fill=PALETTE[name])
    draw.text((767, 683), "断线：无法取得同层或两端证据。", font=body, fill="#39495b")
    draw.text((34, 750), "两侧可见的同一排采样只作对侧观察。图中的保护边界见正面及斜侧标注原件。", font=body, fill="#39495b")
    canvas.save(path)
    return wind.pin(path)


def protected_face(path, geometry, face=49682):
    original = wind.open_arrays(geometry["input_native"]["arrays"])
    legacy = wind.open_arrays(geometry["historic_052_native"]["arrays"])
    new = wind.open_arrays(geometry["actual_candidate_native"])
    faces, polygons = original["faces"], original["polygons"]
    root_polygon = polygons[face]
    corners = np.unique(faces[polygons == root_polygon])
    neighbors = np.unique(polygons[np.isin(faces, corners).any(axis=1)])
    ring = np.isin(polygons, neighbors)
    all_vertices, all_loops = np.unique(faces[ring]), np.unique(original["loops"][ring])
    face_loops = np.unique(original["loops"][polygons == root_polygon])
    states = {}
    for name, current in (("052", legacy), ("068", new)):
        assert np.array_equal(faces, current["faces"]) and np.array_equal(polygons, current["polygons"])
        states[name] = {"exact_neighbor_coordinates": np.array_equal(original["world"][all_vertices],
                                                                     current["world"][all_vertices]),
                        "exact_root_face_corner_normals": np.array_equal(original["normals"][face_loops],
                                                                           current["normals"][face_loops]),
                        "changed_neighbor_corner_normals": int(np.count_nonzero(np.any(
                            original["normals"][all_loops] != current["normals"][all_loops], axis=1)))}
    wind.put(path, {"native_triangle": face, "polygon": int(root_polygon), "neighbor_polygons": neighbors.tolist(),
                    "native_neighbor_vertices": all_vertices.tolist(), "comparison_against_v21": states,
                    "inputs": {key: geometry[key] for key in
                               ("input_native", "historic_052_native", "actual_candidate_native")}})


def main():
    root = wind.ROOT
    destination = root / "presentation/wind_001"
    comparison = wind.read(destination / "WIND_COMPARISON.json")
    if sys.argv[1:] == ["protected"]:
        protected_face(destination / "PROTECTED_CLOSED_FACE.json", comparison)
        return
    pictures = wind.read(destination / "open_images/PRESENTATION.json")
    plot = diagram(destination / "NATIVE_COMPARISON.png", comparison, pictures, root / "ordinary/physical_002/wind")
    photos = {label: {role: {key: item[key] for key in ("path", "sha256", "width", "height")}
                      for role, item in report["output"]["images"].items()}
              for label, report in pictures["same_pose_photo_receipts"].items()}
    wind.put(destination / "COMPARISON_INDEX.json", {"measured_figures": plot, "unaltered_originals": photos})
    protected_face(destination / "PROTECTED_CLOSED_FACE.json", comparison)
    timings = {f"{generation}/{name}": costs(root / "ordinary" / generation / name)
               for generation, names in (("physical_001", ("wind", "face_tight", "face_normal", "face_light", "face_foreground")),
                                         ("physical_002", ("wind", "face_tight"))) for name in names}
    wind.put(root / "COSTS.json", {"ordinary": timings, "wind_guide_receipt": wind.pin(root / "method/wind_001/SOURCE_RELEASE.json"),
             "resource_units": "Nanoseconds, bytes. Host wall includes isolated start and cleanup. Nested implementation timings are not additive.",
             "wind_presentation_wall_ns": comparison["wall_ns"], "models": 0, "training": 0, "paid_api": 0})


if __name__ == "__main__":
    main()
