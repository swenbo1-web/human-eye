"""Independent first-layer enumeration on authored evidence and detached ray controls."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess

import numpy as np

from freeze090 import CASEBOOK
from freeze_holdout089 import ROOT as PREVIOUS
from rays090 import ROOT, RaySet, assert_that, checked, pin, read, save
from development089 import DevelopmentOracle


VIEWS = ("front","oblique")


def static_support(ray_set, vertex, point, optics):
    visible = ray_set.incident_on(vertex)
    choice = ray_set.verify(point,visible,[0],optics)
    assert_that(choice["status"]=="verified_first_linked_surface",
                "Native target's exact vertex is not unoccluded at the registered pose")
    return visible,choice


def patch_at(point, optics, width_mm, signed_depth_mm):
    t = np.asarray(optics["world_camera"])
    x, y, z = t[:3,:3].T
    half_width = width_mm/2000.
    center = point + signed_depth_mm/1000.*z
    return np.array([center-half_width*x-half_width*y,center+half_width*x-half_width*y,
                     center+half_width*x+half_width*y,center-half_width*x+half_width*y])


def append(ray_set, extra_points, extra_faces, *, material=0, object_id=0):
    source = np.arange(len(extra_faces))+ray_set.polygons.max()+1
    return RaySet(np.vstack((ray_set.world,extra_points)),
                  np.vstack((ray_set.faces,len(ray_set.world)+np.asarray(extra_faces))),
                  np.append(ray_set.material,np.full(len(extra_faces),material)),
                  ray_set.unit_mm/1000,np.append(ray_set.polygons,source),
                  np.append(ray_set.objects,np.full(len(extra_faces),object_id)))


def detached_diagnostics(destination):
    frozen = json.loads(subprocess.check_output(["git","show",CASEBOOK],cwd=Path(__file__).parent))
    oracle = DevelopmentOracle(PREVIOUS/"gallery/dev_002/PAIR_INDEX.json","retessellated")
    role_views = {}
    for role,record in frozen["blender_read_only_and_disposable_foreground"]["actual_surfaces"].items():
        source = oracle.gallery[role]
        real = RaySet.from_native(checked(source["native"]),source["units_m"])
        vertex = record["native_vertex"]
        point = real.world[vertex]
        views = {name:source["views"][name] for name in VIEWS}
        alpha,width = record["foreground_depth_mm"],record["square_width_mm"]
        member,clean = static_support(real,vertex,point,views["front"])
        assert_that(set(real.polygons[member])==set(record["eligible_adjacent_polygons"]),
                    "Detached control polygon list no longer describes the pinned original exact corner")
        # Both opposite-depth patches use exactly the same width, basis, and independent vertices.
        # They are alternative numerical scenes. The actual Blender control receipts are scored separately.
        first_face = clean["nearest_ten_mm"][0]["triangle"]
        points = {label:patch_at(point,views["front"],width,offset) for label,offset in (
            ("foreground_same_object_same_skin",alpha),("behind_same_object_same_skin",-alpha),
            ("physically_near_front",.00001),("equivalent_depth_behind",-.00000025))}
        controls = {label:append(real,quad,[[0,1,2],[0,2,3]]) for label,quad in points.items()}
        duplicate = real.world[real.faces[first_face]]
        controls.update({"coincident_disconnected_same_material":append(real,duplicate,[[0,1,2]]),
                         "coincident_disconnected_wrong_material":append(real,duplicate,[[0,1,2]],material=91),
                         "separate_foreground_same_mat":append(real,points["foreground_same_object_same_skin"],[[0,1,2],[0,2,3]],object_id=1)})
        # Strictly interior samples from the actual corner's incident faces must stay visible.
        inner_points = []
        for tri in member:
            w = np.full(3,.02)
            w[real.faces[tri]==vertex] = .96
            inner_points.append((int(tri),w@real.corners[tri]))
        output = {}
        for label,mesh in {"clear":real,**controls}.items():
            exact = {name:mesh.verify(point,member,[0],metadata) for name,metadata in views.items()}
            inner = {name:[mesh.verify(p,[triangle],[0],metadata)["status"]
                           for triangle,p in inner_points] for name,metadata in views.items()}
            output[label] = {"exact":exact,"interior_visible_count":{name:sum(x=="verified_first_linked_surface" for x in rows)
                                                                      for name,rows in inner.items()}}
        assert_that(all(output[label]["exact"]["front"]["status"] == expected for label,expected in (
            ("foreground_same_object_same_skin","occluded_or_foreign_first_layer"),
            ("behind_same_object_same_skin","verified_first_linked_surface"),
            ("physically_near_front","occluded_or_foreign_first_layer"),
            ("equivalent_depth_behind","ambiguous_foreign_coincident"),
            ("coincident_disconnected_same_material","ambiguous_foreign_coincident"),
            ("coincident_disconnected_wrong_material","ambiguous_foreign_coincident"),
            ("separate_foreground_same_mat","occluded_or_foreign_first_layer"))),
            "An independent numerical first-layer expectation failed")
        assert_that(output["foreground_same_object_same_skin"]["exact"]["oblique"]["status"]=="verified_first_linked_surface" and
                    output["behind_same_object_same_skin"]["exact"]["oblique"]["status"]=="verified_first_linked_surface" and
                    all(n==len(member) for n in output["foreground_same_object_same_skin"]["interior_visible_count"].values()),
                    "The narrow foreground did not isolate the exact vertex from both-view interior samples")
        role_views[role] = {"source":source["source"],"native":source["native"],"corner":vertex,"incident_rows":member.tolist(),
                            "width_mm":width,"front_back_depth_mm":alpha,"actual_world_point":point.tolist(),"scenarios":output}
    save(destination,{"kind":"independent numerical variants, not new Blender or product dispatches",
                       "roles":role_views,"casebook":CASEBOOK})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=ROOT/"scoring/DETACHED_AUDIT_RAYS_090.json")
    args = cli.parse_args()
    detached_diagnostics(args.out)
    print(json.dumps(pin(args.out)))
