"""Read-only qualification of the archived Yanyite mesh correspondence for a separate repair study."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite")
SOURCES = {"reference":("pb6034e22d260","049a9f60d89b57f3282dcc9614f8126682d459d888a5597945c4cc3c33b711ec"),
           "current":("p043ea1f0bbf2","69fd0dd13705402c58e020e1954d37068902e669a95152a83b60ef413fe8e96b")}


def source(key):
    name, pin = SOURCES[key]
    path = ROOT/"private"/("read_"+name)
    archive = path/"NATIVE.npz"
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == pin
    capture = json.loads((path/"RESULT.json").read_bytes())
    file = capture["source"]
    assert hashlib.sha256(Path(file["path"]).read_bytes()).hexdigest() == file["sha256"]
    return archive, file["sha256"], capture["pid"]


def connected(edges, root, size):
    adjacency = [[] for _ in range(size)]
    for i, j in edges:
        adjacency[i].append(j)
        adjacency[j].append(i)
    member = np.zeros(size, dtype=bool)
    member[root] = True
    stack = [root]
    while stack:
        for j in adjacency[stack.pop()]:
            if not member[j]:
                member[j] = True
                stack.append(j)
    return member


def area(points):
    return np.linalg.norm(np.cross(points[...,1,:]-points[...,0,:],points[...,2,:]-points[...,0,:]),axis=-1)/2


def det(a, b):
    return a[0]*b[1]-a[1]*b[0]


def common_quad(a, b, rows):
    # The two diagonal segments have one intersection in the shared face-corner UV domain.
    # Each of the four subtriangles belongs to exactly one saved triangle on each side.
    l0, l1 = (snap["triangle_loops"][rows] for snap in (a,b))
    corners = np.unique(l0)
    np.testing.assert_array_equal(corners,np.unique(l1))
    face, = np.unique(a["polygon_ids"][rows])
    start, count = a["polys"][face,:2]
    assert count == 4 and np.array_equal(corners,np.arange(start,start+count))
    uv = a["uv_0"].astype(float)
    verts = a["loops"].astype(int)
    diag0, diag1 = np.intersect1d(*l0), np.intersect1d(*l1)
    assert len(diag0) == len(diag1) == 2 and not set(diag0)&set(diag1)
    p0,p1 = uv[diag0]
    q0,q1 = uv[diag1]
    t,u = np.linalg.solve(np.column_stack((p1-p0,q0-q1)),q0-p0)
    assert 0 < min(t,u) <= max(t,u) < 1
    center_uv = p0+t*(p1-p0)
    np.testing.assert_allclose(center_uv,q0+u*(q1-q0),rtol=0,atol=1e-14)
    boundary = uv[corners]
    signed_subareas = np.array([det(v-center_uv,w-center_uv)/2 for v,w in zip(boundary,np.roll(boundary,-1,axis=0))])
    assert np.min(signed_subareas) > 0
    worlds = []
    for capture, loops, diagonal, frac in ((a,l0,diag0,t),(b,l1,diag1,u)):
        signed_faces = [det(tr[1]-tr[0],tr[2]-tr[0])/2 for tr in uv[loops]]
        assert min(signed_faces) > 0 and abs(sum(signed_faces)-signed_subareas.sum()) < 1e-16
        world = capture["world"]
        mid = (1-frac)*world[verts[diagonal[0]]] + frac*world[verts[diagonal[1]]]
        ordered = world[verts[corners]]
        pieces = np.stack((np.tile(mid,(4,1)),ordered,np.roll(ordered,-1,axis=0)),axis=1)
        np.testing.assert_allclose(area(pieces).sum(),area(world[capture["triangles"][rows]]).sum(),rtol=1e-12,atol=0)
        worlds.append(pieces)
    diff = worlds[1]-worlds[0]
    weight = area(worlds[0])
    meansq = (np.sum(diff**2,axis=(1,2))+np.sum(np.sum(diff,axis=1)**2,axis=1))/12
    return {"source_polygon":int(face),"two_triangle_rows":rows.tolist(),"diagonal_parameters":[float(t),float(u)],
            "uv_area":float(signed_subareas.sum()),"pieces":len(weight),"source_reference_area":float(weight.sum()),
            "rms_position_in_source_units":float(np.sqrt(weight@meansq/weight.sum())),
            "max_x_displacement_over_quad":float(diff[:,:,0].max()),
            "diagonal_intersection_displacement_world":diff[0,0].tolist()}


def screen():
    left,pin0,pid0 = source("reference")
    right,pin1,pid1 = source("current")
    assert pid0 != pid1
    with np.load(left) as a,np.load(right) as b:
        for field in ("edges","polys","polygon_ids","loops","uv_0","matrix_world"):
            np.testing.assert_array_equal(a[field],b[field])
        ref = a["world"]
        delta = b["world"]-ref
        shifted = np.any(delta != 0,axis=1)
        assert (delta[shifted,0] < 0).all() and not delta[:,1:].any()
        anchor = json.loads((ROOT/"public/SKIN_ANCHOR_001.json").read_bytes())["principal_anchor"]["reference"]
        tri = a["triangles"]
        np.testing.assert_array_equal(tri[anchor["source_triangle"]],anchor["source_vertices"])
        member = connected(a["edges"],anchor["source_vertices"][0],len(ref))
        far = (np.linalg.norm(delta,axis=1) > .000105) & member
        fully = far[tri].all(axis=1)
        weights = area(ref[tri])
        changed = np.flatnonzero(np.any(tri!=b["triangles"],axis=1))
        np.testing.assert_array_equal(changed,np.flatnonzero(np.any(a["triangle_loops"]!=b["triangle_loops"],axis=1)))
        assert len(changed) == 2 and fully[changed].all()
        shared = ~np.isin(a["polygon_ids"],a["polygon_ids"][changed])
        away = ~np.isin(tri,np.unique(tri[changed])).any(axis=1)
        quad = common_quad(a,b,changed)
        assert quad["max_x_displacement_over_quad"] < -.000105
        report = {"reference_file_sha256":pin0,"current_file_sha256":pin1,"distinct_archive_pids":[pid0,pid1],
                  "original_vertices":len(ref),"native_triangles":len(tri),"vertices_on_anchor_component":int(member.sum()),
                  "moved_in_component":int((member&shifted).sum()),"moved_elsewhere":int((~member&shifted).sum()),
                  "legacy_threshold_source_units":.000105,"component_vertices_over_old_threshold":int(far.sum()),
                  "reference_faces_all_corners_over":int(fully.sum()),"same_triangulation_faces_all_corners_over":int((fully&shared).sum()),
                  "faces_away_from_changed_quad_corners_all_over":int((fully&away).sum()),
                  "reference_area_away_from_changed_quad_corners_source_units_squared":float(weights[fully&away].sum()),
                  "changed_quad":quad,
                  "scope":"Historical geometry and a face-internal comparison. Visibility, an edit scope, guide, physical unit conversion and final unmarked scoring area require ordinary on-scene qualification."}
        assert (report["moved_in_component"],report["moved_elsewhere"],report["component_vertices_over_old_threshold"]) == (124,48,97)
        assert (report["reference_faces_all_corners_over"], report["same_triangulation_faces_all_corners_over"],
                report["faces_away_from_changed_quad_corners_all_over"]) == (159,157,145)
        return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path)
    args = cli.parse_args()
    rendered = json.dumps(screen(),ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    if args.output:
        args.output.write_bytes(rendered.encode("utf-8"))
    else:
        print(rendered,end="")
