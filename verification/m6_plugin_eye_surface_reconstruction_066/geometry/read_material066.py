"""Qualify the Wind supplemental read material from native source edges."""

import json
from pathlib import Path

import numpy as np

from public_scope066 import ROOT, RUNS, pin, read


if __name__ == "__main__":
    scope = ROOT/"SETTINGS.json"
    old = ROOT/"forecast_002/wind/NATIVE_FORECAST.json"
    source = RUNS/"M6-PLUGIN-REFINE-OPPOSITE-EYE-048/native/base/NATIVE.npz"
    data = read(scope)
    with np.load(source, allow_pickle=False) as mesh:
        f, world, material = mesh["triangles"], mesh["world"], mesh["material_slots"]
        # Verify the nominal enrolled source and an independent archived first-hit
        # reference witness. Those positions are read-only.
        expected = {"target":int(material[50570]),"reference":int(material[16734])}
        if expected != {"target":4, "reference":0}:
            raise ValueError("Unexpected native skin material IDs")
        edges = f[:, [[0,1],[1,2],[2,0]]].reshape(-1,2)
        edge_keys = np.min(edges,axis=1).astype(np.int64)*len(world)+np.max(edges,axis=1)
        order = np.argsort(edge_keys,kind="stable")
        _, first, counts = np.unique(edge_keys[order],return_index=True,return_counts=True)
        first = first[counts==2]
        adjacent = order[np.column_stack([first,first+1])]//3
        both = adjacent[np.all(np.sort(material[adjacent],axis=1)==[0,4],axis=1)]
        xyz = world[f]
        near = np.linalg.norm((xyz.mean(1)-data["wind"]["target"]["center_world"])[:,1:],axis=1) < .010
        normals = np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
        normals /= np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-30)
        dihedral_cos = np.sum(normals[both[:,0]]*normals[both[:,1]],axis=1)
        local = both[np.any(near[both],axis=1)]
        local_tangent = both[np.any(near[both],axis=1) & (dihedral_cos>=.82)]
        if not len(local_tangent):
            raise ValueError("No qualifying original two-incident bridge joins projected cheek")
    data["wind"]["reference_material"] = "Material 01"
    data["wind"]["support_materials"] = ["Material 01"]
    data["read_material_correction"] = {
        "original_settings":pin(scope), "last_actual_forecast":pin(old), "source_native":pin(source),
        "nominal_material_slots":expected, "near_10mm_two_incident_material_transition_edges":len(local),
        "near_10mm_orientation_qualifying_edges":len(local_tangent),
        "near_qualifying_native_triangles":local_tangent.tolist(),
        "decision":"Supplement read-only opposite and contiguous same-side skin after the real zero opposite coverage. The writable material, native scope, field coordinates and caps are unchanged."}
    with (ROOT/"SETTINGS_002.json").open("x",encoding="utf-8") as out:
        json.dump(data,out,indent=2,allow_nan=False)
        out.write("\n")
