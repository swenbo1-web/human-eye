"""Fix one second location using only the old public ordinary comparison and standing permission."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_subdivided_skin_vertex_visibility_090_review"))
import audit_090 as previous


def pick():
    leaf=previous.R/"engineering/s01/B_dev"
    w=previous.Wires(leaf)
    receipt,body,_=w.get("ACTUAL_GALLERY_AND_INITIAL_BOX")
    _,prepared,_=w.get("GENUINE_MEDIUM_PREPARATION")
    assert receipt["request"]["op"]=="compare_reference" and body["writes"]==0
    gallery=previous.J(previous.R/"fixture/dev/GALLERY.json")["cases"]["artec"]["sources"]
    xyz,faces,_=previous.prev.native(gallery["current"])
    old,oldfaces,_=previous.prev.native(gallery["historical"])
    license_data=previous.J(previous.geom.recheck.PREVIOUS/"artec_input/INPUT.json")["expression_repair"]["licensed"]
    protected=previous.J(previous.geom.FORMAL/"artec_A/independent_082_native/ACTUAL_SCOPE_HARD_PROTECTION.json")["value"]["hard_protected_vertices"]
    allowed=set(license_data).difference(*map(set, protected.values()))
    familiar={73242,73246,73251,73258,73260,73270,73271,73276,73295,73358,73362}
    anchor=prepared["selection"]["target"]
    assert anchor["triangle"]==73260
    view=gallery["current"]["views"]["front"]
    camera_plane=np.array(view["world_camera"])[:3,:2]
    pool=[]
    for v in body["target"]["material_points"]:
        if v.get("status")!="matched" or v.get("paired_visibility")!="two_registered_first_layers_each":
            continue
        current,hist=v["current"],v["historical"]
        tri,old_tri=int(current["triangle"]),int(hist["triangle"])
        dist=float(np.linalg.norm((np.array(current["world"])-anchor["world"])@camera_plane)*1000)
        if tri in familiar or not set(faces[tri]).issubset(allowed) or dist<1. or not v["signed_outward_mm"]<-.021:
            continue
        pool.append((float(v["signed_outward_mm"]),int(v["grid_index"]),v,dist))
    if not pool:
        return {"status":"no_eligible_location","do_not_replace":True}
    signed,i,row,dist=min(pool,key=lambda a:(a[0],a[1]))
    endpoint={}
    for role,p,f in [("current",xyz,faces),("historical",old,oldfaces)]:
        v=row[role]
        bary=np.array(v["barycentric"])
        assert np.all(bary>=0) and abs(bary.sum()-1)<1e-8
        mismatch=float(np.linalg.norm(bary@p[f[v["triangle"]]]-v["world"])*1000.)
        assert mismatch<.008
        endpoint[role]={"asset":gallery[role]["source"],"registration_image":v["image_ref"],
                        "pixel_xy":v["pixel"],"native_triangle":v["triangle"],"native_vertices":f[v["triangle"]].tolist(),
                        "barycentric":v["barycentric"],"world_m":v["world"],"world_reconstruction_error_mm":mismatch}
    return {"status":"locked_public_material_pair","readout":(leaf/"ACTUAL_GALLERY_AND_INITIAL_BOX.json").as_posix(),
            "readout_sha256":hashlib.sha256((leaf/"ACTUAL_GALLERY_AND_INITIAL_BOX.json").read_bytes()).hexdigest(),
            "ordinary_rpc_id":receipt["rpc_id"],"ordinary_target_grid_rows":len(body["target"]["material_points"]),
            "selection_rule":"Dev current-origin published 9x9 grid. Both registered views of both endpoints. Three current corners licensed and not hard-protected. At least 1 mm away from the 090 fixed dev point in its frontal camera plane. Exclude listed familiar faces. Choose the largest proven inward offset above .021 mm. Break ties by original grid index. No stroke or outcome input.",
            "excluded_familiar_faces":sorted(familiar),"eligibles":len(pool),"selected_grid_index":i,
            "original_signed_current_minus_history_mm":signed,"distance_from_fixed_dev_point_in_camera_plane_mm":dist,
            "endpoints":endpoint,"do_not_replace":True,"candidate_or_RMS_observed_for_selection":False,
            "scope":"A second point on a different current/history variant of the same Artec subject and pose. No independent subject claim."}


if __name__=="__main__":
    ans=pick()
    data=(json.dumps(ans,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode("utf-8")
    f=HERE/"HOLDOUT.json"
    if sys.argv[1:]==["--check"]:
        assert f.read_bytes()==data
    elif not sys.argv[1:]:
        f.write_bytes(data)
    else:
        raise ValueError("Unexpected argument")
    print(ans["status"],ans.get("eligibles"),{k:e["native_triangle"] for k,e in ans.get("endpoints",{}).items()},hashlib.sha256(data).hexdigest())
