"""Apply two event-bounded curves to the fixed 097 trial in memory. Both keep marginal source poses unchanged."""
from pathlib import Path
import json
import sys

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from qualify import frozen_source, take_pose, bits, time_from_bits
from cold import ROOT, KEY, read, digest, open_mesh, geometry, signature, contacts


def load_context():
    from human_eye_plugin import posed_garment_contact_native as native
    spec=read(ROOT/"fixture/release_001/PUBLIC.json")["cases"]["midpose"]
    scene,_=open_mesh(spec["blend"],spec["object_name"])
    scene,subjects,rig=native._parts(spec)
    parts=native._registration(spec)
    roles={k:v["rows"].tolist() for k,v in parts.items()}
    packet=read(ROOT/"engineering/b_physical_001/midpose/PREVIEW.json")["value"]
    v,=map(int,packet["proposal"]["displacements"])
    return spec,(scene,subjects,parts,roles,spec["units_m"]),rig,packet,v


def cutover_weights(ctx,rig,packet,v,edges):
    from human_eye_plugin.posed_garment_repair_skin import world_maps
    delta=np.asarray(packet["proposal"]["displacements"][str(v)])
    base=dict(packet["conditioned_knots"])
    fixed_margin, adaptive = dict(base),dict(base)
    marginal=[]
    fitting=set(base)
    for event in edges.values():
        left,right=event["coarse_interval"]
        cross=bits(event["crossing"]["requested"])
        clear=bits(event["clear"]["requested"])
        # Resolve the immediate native-time neighbourhood and use the same two-sided stencil at each event.
        ticks=set(range(min(cross,clear)-6,max(cross,clear)+7))
        ticks.update(bits(left)+(bits(right)-bits(left))*i//8 for i in range(1,8))
        for tick in sorted(ticks):
            frame=time_from_bits(tick)
            sample=take_pose(ctx,frame)
            fitting.add(frame)
            fixed_margin[frame]=adaptive[frame]=0.
            if sample["category"]!="observed" or sample["marginal_intersection_pairs"]:
                marginal.append(frame)
                continue
            if not sample["crossing_pairs"]:
                continue
            motion=world_maps(ctx[1]["sleeve"],rig,{v})[v] @ delta * 1000
            values=[]
            for w in sample["witnesses"]:
                if w["relation"]!="transverse_crossing":
                    continue
                assert v in w["sleeve"]["vertices"]
                face=sample["coordinates"][w["arm"]["vertices"]]
                n=np.cross(face[1]-face[0],face[2]-face[0])
                n/=np.linalg.norm(n)
                if n@motion<0:
                    n=-n
                deficit=-float((sample["coordinates"][v]-face[0])@n)*1000
                assert deficit>0
                gain=float(n@motion)
                values.append(((deficit+.005)/gain,(deficit+min(.005,deficit))/gain))
            assert len(values)==sample["crossing_pairs"]
            fixed_margin[frame],adaptive[frame]=map(float,np.max(values,axis=0))
    return (fixed_margin,adaptive),set(marginal),fitting


def set_curve(block,table):
    curve,=[f for f in block.id_data.animation_data.drivers if f.data_path==block.path_from_id("value")]
    times=sorted(table)
    step=min(b-a for a,b in zip(times,times[1:]))
    scale=2.**float(np.ceil(-np.log2(step)))
    first=times[0]
    curve.driver.expression=f"(frame-{first})*{scale}"
    curve.keyframe_points.clear()
    for t in times:
        p=curve.keyframe_points.insert((t-first)*scale,table[t],options={"FAST"})
        p.interpolation="LINEAR"
    curve.update()
    assert len(times)==len(curve.keyframe_points)
    assert all(abs(curve.evaluate((t-first)*scale)-table[t])<1e-7 for t in times)
    return len(times),scale


def times_to_test(oracle,edges,fitting):
    old={r["frame"] for r in oracle["source_frame_receipts"]}
    times=set(old)|fitting
    adjacent_ticks=[]
    for edge in edges.values():
        left,right=map(bits,edge["coarse_interval"])
        cross,clear=bits(edge["crossing"]["requested"]),bits(edge["clear"]["requested"])
        ticks=range(min(cross,clear)-12,max(cross,clear)+13)
        adjacent_ticks.append([time_from_bits(i) for i in ticks])
        times.update(adjacent_ticks[-1])
        # 61 interior stations distinct from the eight knots used to propose the curve.
        times.update(time_from_bits(left+(right-left)*j//62) for j in range(1,62))
    return sorted(times),old,adjacent_ticks


def max_speed(trajectory,times,fps):
    coordinates=np.stack([trajectory[t] for t in times])
    elapsed=np.diff(times)/fps
    return float(np.max(np.linalg.norm(np.diff(coordinates,axis=0),axis=1)/elapsed))


def score(spec,ctx,vertex,oracle,edges,tables,marginal,fitting):
    times,old_times,adjacent=times_to_test(oracle,edges,fitting)
    before={}
    original_coords={}
    scene,cloth=open_mesh(spec["blend"],spec["object_name"])
    roles=ctx[3]
    fps=scene.render.fps/scene.render.fps_base
    for t in times:
        w,tri=geometry(scene,cloth,t)
        pairs,gap=contacts(w,tri,roles["sleeve"],roles["arm"])
        original_coords[t]=w[vertex]
        before[t]=(signature(w,vertex),pairs,gap)
    results={}
    for name,table in zip(("fixed_005mm","depth_limited_margin"),tables):
        scene,cloth=open_mesh(oracle["ordinary_save"],spec["object_name"])
        block=cloth.data.shape_keys.key_blocks[KEY]
        count,scale=set_curve(block,table)
        remaining=[]
        moved_clear=[]
        shifted_unknown=[]
        track={}
        middle=None
        for t in times:
            w,tri=geometry(scene,cloth,t)
            protected,pairs,original_gap=before[t]
            assert signature(w,vertex)==protected
            track[t]=w[vertex]
            move=float(np.linalg.norm(track[t]-original_coords[t])*1000)
            new_pairs,gap=contacts(w,tri,roles["sleeve"],roles["arm"]) if move else (pairs,original_gap)
            if not pairs and move:
                moved_clear.append(dict(frame=t,move_mm=move,original_gap_mm=original_gap))
            if t in marginal and move:
                shifted_unknown.append(t)
            if new_pairs:
                remaining.append(dict(frame=t,pairs=len(new_pairs),weight=block.value,
                                      originally_marginal=t in marginal,in_097_score=t in old_times))
            if t==49.5:
                middle=dict(frame=t,move_mm=move,gap_mm=gap)
        grids=dict(grid256=[49+i/256 for i in range(257)],grid512=[49+i/512 for i in range(513)],
                   fine_entry=adjacent[0],fine_exit=adjacent[1])
        speed={label:dict(source_m_s=max_speed(original_coords,stations,fps),trial_m_s=max_speed(track,stations,fps)) for label,stations in grids.items()}
        results[name]=dict(points=count,driver_scale=scale,middle=middle,changed_clear=moved_clear,changed_known_marginal=shifted_unknown,
                           remaining=remaining,peak_vertex_speed=speed,whole_mesh_except_one_vertex_bitwise=True)
    digest(oracle["ordinary_save"])
    digest(spec["blend"])
    return dict(poses=len(times),old_097_poses=len(old_times),fresh_poses_beyond_fit_and_097=len(set(times)-fitting-old_times),
                source_crossing_poses=sum(bool(p) for _,p,_ in before.values()), known_marginal=sorted(marginal),profiles=results,
                scope="Numerical counterfactual on a real posed mesh. Unknown entry/exit poses have zero requested weight. No changes to the product or source file.")


if __name__=="__main__":
    with frozen_source():
        spec,ctx,rig,packet,vertex=load_context()
        edges=read(HERE/"BOUNDARY.json")["edges"]
        tables,marginal,fitting=cutover_weights(ctx,rig,packet,vertex,edges)
        oracle=read(ROOT/"fixture/oracle_b_physical_003/COLD_READBACK.json")
        result=score(spec,ctx,vertex,oracle,edges,tables,marginal,fitting)
    (HERE/"PROFILES.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
