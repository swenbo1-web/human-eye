"""Lossless private adapter for independent Blender native and UV receipts."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import numpy as np

from score060 import score_scope
from overlay060 import NativeSurface, rational, require, same_native_domain, signed_triangle
from score046 import pin, read, verified

STATIC_CORNERS = ("loop_vertices","loop_uvs","polygon_loop_start","polygon_loop_count","polygon_material")
SHARED_CAPTURE = ("world","local","triangles","triangle_loops","polygons","matrix")


def native_capture(item, array):
    capture_path = verified(item)
    capture=read(capture_path)
    before=verified(array)
    raw=capture.get("array_file") or capture.get("arrays") or {}
    require(raw.get("sha256")==array["sha256"] and
            Path(raw.get("file") or raw.get("path")).resolve()==before,
            "Independent native capture does not pin the exact mesh arrays")
    with np.load(before,allow_pickle=False) as stream:
        data={key:stream[key] for key in stream.files}
    source=capture.get("source") or {"sha256":capture.get("source_sha256")}
    require(capture["status"]=="captured" and
            not capture.get("uncaptured_surface_reasons") and
            isinstance(capture["pid"],int) and isinstance(source["sha256"],str) and
            all(key in data for key in SHARED_CAPTURE),
            "Missing native source pose/readback certification")
    return capture,source["sha256"],data


def stage(native, array, uv=None):
    """Keep native and optionally re-read UV data bound to the same saved state."""
    reference, source, arrays = native_capture(native,array)
    receipts={"native":native,"arrays":array}
    if uv is not None:
        repeated, repeat_source, reread = native_capture(uv["native"],uv["arrays"])
        require(repeat_source==source and reference["pid"]!=repeated["pid"] and
                all(reference[field]==repeated[field] for field in ("scene","view_layer","frame"))
                and (not repeated.get("object") or repeated["object"] == reference.get("object")) and
                all(np.array_equal(arrays[field],reread[field]) for field in SHARED_CAPTURE) and
                all(field in reread for field in STATIC_CORNERS),
                "Separate UV readback did not come from an identical pinned scene and world state")
        arrays = {**arrays, **{key:reread[key] for key in STATIC_CORNERS}}
        receipts["independent_uv"]=uv
        receipts["uv_layer"]=repeated.get("UV_layer") or repeated.get("uv_layer")
        require(repeated.get("original_and_evaluated_UV_exact") is True,
                "Blender did not prove original and evaluated UVs are identical")
    else:
        require(all(field in arrays for field in STATIC_CORNERS),
                "Selected per-corner UV witness is absent")
        receipts["uv_layer"]=reference.get("UV_layer") or reference.get("uv_layer")
        require(reference.get("original_and_evaluated_UV_exact") is True,
                "Blender did not prove original and evaluated UVs are identical")
    require(isinstance(receipts["uv_layer"],str) and receipts["uv_layer"],"No actual Blender UV layer identified")
    return NativeSurface(arrays), {"source_sha256":source,"pose":reference["frame"],"receipts":receipts}


def changed_qualified_polygon(damaged, healthy):
    same_native_domain(damaged,healthy)
    left, right=damaged.by_triangle,healthy.by_triangle
    altered={polygon for polygon,_ in left.keys() ^ right.keys()}
    require(len(altered)<=1,"More than the fixed single original polygon changed its native triangulation")
    return next(iter(altered),None)


def _weights(uv, tri):
    a,b,c=tri
    signed=signed_triangle(a,b,c)
    require(signed!=0,"UV material triangle is degenerate")
    return (signed_triangle(uv,b,c)/signed,signed_triangle(a,uv,c)/signed,signed_triangle(a,b,uv)/signed)


def material_point(damaged, surface, row, values, split=None):
    """Evaluate the same material address even on the one proved opposite diagonal."""
    face=damaged.raw_face(row)
    bary=rational(values)
    require(len(bary)==3 and min(bary)>=0 and abs(float(sum(bary))-1.)<=1e-10,
            "Public mark has no valid native barycentric address")
    bary=tuple(w/sum(bary) for w in bary)
    if split is None or face.polygon!=split.polygon:
        related=surface.matching_face(face)
        if related is None:
            return None
        return {"polygon":face.polygon,"triangle":related.row,"loops":list(face.loops),
                "world":(np.asarray(bary,dtype=float)@surface.loop_xyz(face.loops)).tolist()}
    split.check_surface(surface)
    corners=list(map(rational,damaged.loop_uvs[list(face.loops)]))
    uv=tuple(sum(w*point[col] for w,point in zip(bary,corners,strict=True)) for col in range(2))
    hits=[]
    for ref in surface.by_polygon[face.polygon]:
        weights=_weights(uv,list(map(rational,surface.loop_uvs[list(ref.loops)])))
        if min(weights)>=0:
            world=(np.asarray(weights,dtype=float)@surface.loop_xyz(ref.loops)).tolist()
            hits.append({"polygon":face.polygon,"triangle":ref.row,"loops":list(ref.loops),"world":world,
                         "native_barycentric":list(map(float,weights)),"common_uv_exact":list(map(str,uv))})
    require(hits and all(np.linalg.norm(np.asarray(row["world"])-hits[0]["world"])*split.scale<=1e-8
                         for row in hits),"UV mark found no unique physical point at the joined edge")
    return hits[0]


def public_scope(spec, damaged):
    rows = spec["score_seed_triangle_rows"]
    frozen_public = verified(spec["public"])
    guide_edges = spec["public_guide_native_edges"]
    mark_rows = [item["triangle"] for item in spec["public_marks"]]
    result = score_scope(damaged,rows,mark_rows,guide_edges)
    return result,pin(frozen_public)
