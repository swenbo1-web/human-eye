"""The original dual-tool path starts from actual raster coordinates and preserves offsets."""
import numpy as np

from check083 import address, ensure, invoke, put, read, request
from paired082 import m4, M4Client, m4_frame, native_pick, packed_seed, pick_request


def index(camera, world):
    clip = np.asarray(camera["projection_matrix"]) @ np.asarray(camera["view_matrix"]) @ [*world, 1.]
    width, height = camera["size_px"]
    x = float((0.5 + clip[0] / clip[3] / 2) * width)
    y = float((0.5 - clip[1] / clip[3] / 2) * height)
    ensure(0 <= x < width and 0 <= y < height, "Original location projects outside the rendered parent")
    return {"column": int(x), "row": int(y), "width": width, "height": height}, [x, y]


def stock_chain(observer, rpc, leaf, session, sources, frame, route, tag, case):
    original = case["source_pick"]
    pixel, continuous = index(frame["camera"], original["world_m"])
    ideal = [int(x * frame["width"] / 1440) for x in case["original_xy"]]
    with m4.route_call(route, m4=True):
        parent = native_pick(observer, leaf, tag + "_M4_PARENT_RASTER_PICK", pixel, frame["token"])
    sampled = packed_seed(parent, sources)
    with m4.route_call(route, m4=True):
        child = m4_frame(observer, leaf, tag + "_M4_CHILD_OBLIQUE", pick_request(pixel, frame["token"],
                       intent="alternate_oblique_native"), sources["current"], front=False)
    correspondence = child["body"]["oblique_observation"]
    match, = correspondence["correspondences"]
    ensure(correspondence["status"] == "observed_same_surface" and
           correspondence["prior_frame"] == frame["token"] and correspondence["new_frame"] == child["token"], correspondence)
    with m4.route_call(route, m4=True):
        reread = native_pick(observer, leaf, tag + "_M4_CHILD_PICK", match["new_pixel"], child["token"])
    repicked = packed_seed(reread, sources)
    with np.load(sources["current"]["native"]["path"], allow_pickle=False) as mesh:
        on_face = np.asarray(repicked["barycentric"]) @ mesh["world"][repicked["ordered_vertices"]]
    residual = float(np.linalg.norm(on_face - repicked["world_m"]) * 1000)
    ensure(residual < .008, repicked)
    returned, _ = address(sources, {**repicked, "world_m": on_face.tolist()})
    measured = invoke(rpc, leaf, tag + "_M6_RECOGNIZES_SAMPLED_POINT", request(session, returned, same=True))
    claimed = invoke(rpc, leaf, tag + "_M6_RECOGNIZES_EXACT_ORIGINAL_POINT", request(session, case["addresses"], same=True))
    ensure(measured["target"]["triangle"] == repicked["face"] and claimed["target"]["triangle"] == original["face"], measured)
    return {"caller_original": original, "parent_projection": continuous, "actual_parent_pixel": pixel,
            "ideal_size_ratio_col_row": ideal, "native_parent_hit": sampled, "native_child_hit": repicked,
            "actual_child_frame": child["token"], "child_png": child["image"], "child_pixel": match["new_pixel"],
            "m6_recognized_sampled_point": measured["target"], "m6_recognized_original_point": claimed["target"],
            "same_parent_face": sampled["face"] == original["face"],
            "m4_child_point_to_its_actual_triangle_plane_mm": residual,
            "parent_world_shift_mm": float(np.linalg.norm(np.array(original["world_m"]) - sampled["world_m"]) * 1000)}


def manual(rpc, leaf, session, sources, routes, cases, *, third_only=False):
    route = routes["m4"]
    observer = M4Client(leaf / "m4_stdio", route["downstream"])
    try:
        hello = observer.initialize()
        ensure(hello["_meta"]["human_eye"]["source_sha256"] == m4.SOURCE, hello)
        put(leaf / "M4_IDENTITY.json", hello)
        put(leaf / "M4_TOOLS.json", observer.rpc("tools/list", {})["tools"])
        with m4.route_call(route, m4=True):
            frame = m4_frame(observer, leaf, "M4_STOCK_PARENT_FRAME", {"include_image": True, "response_detail": "full",
                             "query": {"mode": "native_appearance"}}, sources["current"])
        checks = {tag: stock_chain(observer, rpc, leaf, session, sources, frame, route, str(index+1) + "_STOCK", case)
                  for index, (tag, case) in enumerate(cases.items()) if not third_only or index == 2}
    finally:
        observer.close()
    put(leaf / "A_MANUAL_POINT_CHAIN.json", checks)
    return {"manual_points": checks, "ordinary_visible_business": "one original M4 parent plus three calls per point, then M6 rereads"}
