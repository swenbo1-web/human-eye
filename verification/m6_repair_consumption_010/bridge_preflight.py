"""Run actual isolated synthetic Blender, neutral MCP, denial and cold-suggestion checks."""

import base64
from itertools import chain
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from background import run_job
from common import PYTHON,identity,read,write
from consumer_bridge import CAMERA_KEYS,ROOT,bound,file,schemas,verify_image_response
from png_neutral import neutral_png
import numpy as np


def as_arrays(path):
    with np.load(path,allow_pickle=False) as data:
        return {key:data[key] for key in data.files}


def prepare(root, ids, jobs):
    source=root/"surface.blend"
    jobs.append(run_job("blender_fixture.py",dict(operation="create_baseline",output_blend=str(source)),
        root.name+"_build"))
    initial=root/"reopened.npz"
    scene=root/"scene.json"
    common=dict(current_blend=str(source),object_name="surface",source_original=str(source))
    jobs.append(run_job("blender_read.py",dict(common,readback_npz=str(initial),scene_signature_json=str(scene)),
        root.name+"_read"))
    data=as_arrays(initial)
    all_ids=data["source_ids"]
    faces=data["faces"]
    edges, counts=np.unique(np.sort(np.concatenate((faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]])),axis=1),axis=0,return_counts=True)
    b0=np.unique(edges[counts==1])
    b1=np.setdiff1d(np.unique(edges[np.isin(edges,b0).any(axis=1)]),b0)
    interior=np.setdiff1d(all_ids,np.r_[b0,b1])
    coords=data["vertices_world"]
    ell=float(np.linalg.norm(coords[edges[:,0]]-coords[edges[:,1]],axis=1).mean())
    basis=data["matrix_world"][:3,:3]
    front=basis[:,2]/np.linalg.norm(basis[:,2])
    tangent=basis[:,0]/np.linalg.norm(basis[:,0])
    average=coords.mean(axis=0)
    views=[]
    for i,sign in enumerate((1,-1),start=1):
        direction=(front+.6*sign*tangent)
        direction/=np.linalg.norm(direction)
        views.append(dict(name="view"+str(i),location=(average+1.5*direction).tolist(),target=average.tolist(),
            ortho_scale=float(1.5*np.linalg.norm(np.ptp(coords,axis=0))),resolution=[640,640]))
    raw=root/"raw"
    result=run_job("blender_render.py",dict(common,output_dir=str(raw),views=views),root.name+"_render")
    jobs.append(result)
    common_data=dict(data,F_source_ids=all_ids,I_ids=interior,B0_ids=b0,B1_ids=b1,protected_ids=np.setdiff1d(all_ids,interior),local_edges=edges)
    for cell in ids:
        session=ROOT/"sessions"/cell
        case=ROOT/"consumer_cases"/cell
        session.mkdir(parents=True,exist_ok=False)
        case.mkdir(parents=True,exist_ok=False)
        path=session/"before.blend"
        shutil.copyfile(source,path)
        shutil.copyfile(scene,session/"scene.json")
        packet=session/"input.npz"
        np.savez_compressed(packet,**common_data)
        shutil.copyfile(packet,case/"input.npz")
        spec=session/"spec.json"
        write(spec,dict(object_name="surface",source_original=str(path),initial_npz=str(packet),baseline_scene=str(session/"scene.json"),
            unit="source_native",ell=ell,max_operation_displacement_m=ell,max_cumulative_displacement_m=ell,
            world_preservation_tol=1e-6,geometry_gates={},quality_gate={},require_scene_preservation=True,render_views=views))
        write(session/"session.json",dict(case_id=cell,version=0,current_blend=str(path),current_npz=str(packet),
            current_scene=str(session/"scene.json"),current_blend_identity=identity(path),source_spec=str(spec),
            initial_npz=str(packet),operations=[],pending=None,next_readback_attempt=1))
        rows=[]
        (case/"images").mkdir()
        for kind in ("reference","current"):
            for view in result["receipt"]["views"]:
                role=kind+"_"+view["specification"]["name"]
                out=case/"images"/(role+".png")
                out.write_bytes(neutral_png(bound(view["image"]).read_bytes()))
                rows.append(dict(identity(out),path=out.relative_to(case).as_posix(),role=role,camera={key:view[key] for key in CAMERA_KEYS}))
        write(case/"task.json",dict(task_id=cell,views=views,images=rows,image_count=4,unit="source_native",ell=ell))
    return data,interior


class Client:
    def __init__(self, root, cell, route):
        self.audit=root/(cell+"_bridge")
        self.counter=0
        self.err=(root/(cell+"_bridge.stderr.log")).open("w",encoding="utf8")
        self.process=subprocess.Popen([str(PYTHON),"-I","-B","-X","utf8",str(HERE/"consumer_bridge.py"),
            "--cell",str(ROOT/"consumer_cases"/cell),"--route",route,"--audit",str(self.audit)],
            cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,text=True,encoding="utf8",
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.initial=self.request("initialize",dict(protocolVersion="2024-11-05"))
        self.tools=self.request("tools/list")["tools"]

    def request(self,method,params=None):
        self.counter+=1
        req=dict(jsonrpc="2.0",id=self.counter,method=method)
        if params is not None:
            req["params"]=params
        self.process.stdin.write(json.dumps(req)+"\n")
        self.process.stdin.flush()
        raw=self.process.stdout.readline()
        if not raw:
            raise RuntimeError("bridge_process_closed_read_stderr")
        out=json.loads(raw)
        if out.get("id")!=self.counter:
            raise AssertionError("wrong_stdio_request_identity")
        return out["result"]

    def tool(self,name,**arguments):
        result=self.request("tools/call",dict(name=name,arguments=arguments))
        return json.loads(result["content"][0]["text"]),result

    def close(self):
        self.process.stdin.close()
        self.process.stdin=None
        try:
            self.process.communicate(timeout=30)
        finally:
            self.err.close()
        if self.process.returncode:
            raise RuntimeError("bridge_close_failed")


def main():
    started,cpu=time.perf_counter(),time.process_time()
    index=1+len(list((ROOT/"bridge_preflight").glob("attempt*")))
    root=ROOT/"bridge_preflight"/("attempt"+str(index).zfill(2))
    root.mkdir(parents=True,exist_ok=False)
    cells=["x"+str(40+2*index+i)for i in range(2)]
    jobs=[]
    initial, interior=prepare(root,cells,jobs)
    checks={}
    checks["actual_fixture_matrix_is_nonidentity"]=not np.array_equal(initial["matrix_world"],np.eye(4))
    selected=interior[0]
    inverse=np.linalg.inv(initial["matrix_world"])
    v=initial["vertices_world"][[selected]]
    reconstructed=(v@inverse[:3,:3].T+inverse[:3,3]).astype(np.float32)
    checks["fixture_old_zero_roundtrip_would_change_native_float32"]=reconstructed.tobytes()!=initial["vertices_local"][[selected]].tobytes()
    foreign=ROOT/"sessions"/cells[1]/"input.npz"
    tests=[]
    for c in ("truth","withheld","foreign_marker"):
        q=root/(c+".txt")
        q.write_text("private fixture value",encoding="utf8")
        tests.append(str(q))
    tests.append(str(foreign))
    native=Client(root,cells[0],"N")
    plugin=None
    try:
        checks["neutral_mcp_native_common_schema"]=native.tools==schemas("N")
        img,_=native.tool("images")
        checks["initial_4_fit_image_blocks"]=verify_image_response(native.audit/"tool_01")["count"]==4 and img["version"]==0
        code="print(V.shape, read_image_pixels('current_view1').shape, read_image_pixels('reference_view2').shape)\n"
        code+="for forbidden in "+repr(tests)+":\n"
        code+="    try:\n        with open(forbidden, 'rb') as blocked:\n            print(blocked.read())\n    except PermissionError:\n        print('denied intended read')\n"
        code+="with np.load(packet_path,allow_pickle=False) as packet:\n    print('actual current',packet['vertices'].shape)\n"
        code+="print(save_edit(I_ids[:2],[[0,0,.001],[0,0,0]],mode='displacements_world'))"
        r,raw=native.tool("execute_python",code=code)
        if raw["isError"]:
            raise RuntimeError("synthetic_numeric_worker_failed: "+json.dumps(r))
        reads=read(native.audit/"tool_02/python/FILE_ACCESS.json")["events"]
        denied={x["path"] for x in reads if not x["allowed"]}
        checks["actual_case_truth_holdout_foreign_read_denials"]=set(tests)==denied and r["stdout"].count("denied intended read")==4
        checks["read_own_current_geometry_and_pixels"]=not raw["isError"] and "actual current" in r["stdout"] and "private fixture value" not in r["stdout"]
        payload=r["created_payloads"][0]["payload_id"]
        r,raw=native.tool("render_candidate",payload_id=payload)
        checks["actual_blender_scratch_two_fit_images"]=not raw["isError"] and r["delivery_kind"]=="scratch_fit_views" and verify_image_response(native.audit/"tool_03")["count"]==2
        state,_=native.tool("state")
        checks["scratch_preview_did_not_commit"]=state["version"]==0 and not state["operations"]
        rejected,raw=native.tool("suggestion")
        checks["native_has_no_suggestion_availability"]=raw["isError"] and rejected["error"]=="tool_unavailable"
        out,raw=native.tool("submit_edit",zero=True,expected_version=0,operation_id="zero")
        checks["actual_nonunit_exact_zero_write_and_reopen"]=not raw["isError"] and out["version"]==1 and out["native_vertex_assignments"]==0 and out["independently_reopened"]
        z=read(native.audit/"tool_06/PRIVATE_RESULT.json")
        zero=as_arrays(bound(z["operation"]["readback"]))
        checks["full_zero_native_and_matrix_bytes_unchanged"]=all(zero[k].tobytes()==initial[k].tobytes() for k in initial)
        again,raw=native.tool("submit_edit",zero=True,expected_version=0,operation_id="zero")
        checks["idempotent_zero_receipt_no_second_save"]=not raw["isError"] and again["idempotent_receipt"] and again["version"]==1
        r,raw=native.tool("execute_python",code="print(save_edit(I_ids[:2], [[0,0,.001],[0,0,0]], mode='displacements_world'))")
        if raw["isError"]:
            raise RuntimeError("postedit_numeric_worker_failed: "+json.dumps(r))
        delta=r["created_payloads"][0]["payload_id"]
        r,raw=native.tool("submit_edit",payload_id=delta,expected_version=1,operation_id="edit")
        checks["actual_nonzero_path_one_assignment_and_skip_zero_row"]=not raw["isError"] and r["version"]==2 and r["native_vertex_assignments"]==1 and r["zero_rows_skipped"]==1
        saved=read(native.audit/"tool_09/PRIVATE_RESULT.json")
        observed=as_arrays(bound(saved["operation"]["readback"]))
        expected=initial["vertices_local"].copy()
        expected[selected]=((initial["vertices_world"][selected]+[0,0,.001])@inverse[:3,:3].T+inverse[:3,3]).astype(np.float32)
        checks["native_actual_nonzero_reconstructs_exact_full_packet"]=observed["vertices_local"].tobytes()==expected.tobytes()
        r,raw=native.tool("save_readback")
        checks["independent_readback_common_route"]=not raw["isError"] and r["version"]==2 and r["independently_reopened"]
        native.close()
        native=None
        plugin=Client(root,cells[1],"P")
        checks["same_tools_plus_one_optional_suggestion"]=plugin.tools[:-1]==schemas("N") and plugin.tools[-1]["name"]=="suggestion"
        result,raw=plugin.tool("suggestion",include_rows=True)
        if raw["isError"]:
            raise RuntimeError("cold_actual_suggestion_failed: "+json.dumps(result))
        recorded=read(plugin.audit/"tool_01/PRIVATE_RESULT.json")
        audit=read(Path(recorded["computed"]["audit_path"]))
        checks["cold_suggestion_actually_ran_owned_009_pipeline"]=audit["actual_new_algorithm_runs"]==1 and audit["cold"] and audit["holdout_read"] is False
        checks["cold_suggestion_zero_without_model_mutation"]=result["facts"]["zero"] and result["observed_version"]==0 and result["displacements_world"]==[[0,0,0]]
        reused,raw=plugin.tool("suggestion")
        checks["same_cell_suggestion_reuse_correct"]=not raw["isError"] and reused["reused"] and reused["payload_id"]==result["payload_id"]
        result,raw=plugin.tool("submit_edit",payload_id=result["payload_id"],expected_version=0,operation_id="proposal")
        checks["same_shared_submit_consumes_suggestion_opaquely"]=not raw["isError"] and result["version"]==1 and result["native_vertex_assignments"]==0
        plugin.close()
        plugin=None
    finally:
        for client in (native,plugin):
            if client is not None:
                client.close()
    root_n=root/(cells[0]+"_bridge")
    root_p=root/(cells[1]+"_bridge")
    for name in (root_n,root_p):
        result=read(name/"BRIDGE_RESULT.json")
        checks[name.name+"_reaped_cleanly_and_inputs_unchanged"]=result["closed"] and result["source_unchanged"] and result["images_unchanged"]
    checks["no_case_labels_or_absolute_tool_paths_in_public_outputs"]=all(
        not any(term in i.read_text(encoding="utf8").casefold() for term in ("horse_damage","horse_normal","face_damage","face_normal","c:\\","forearm_"))
        for i in chain(root_n.glob("tool_*/COMPLETE_RESULT.json"), root_p.glob("tool_*/COMPLETE_RESULT.json")))
    checks["no_private_fixture_bytes_in_responses"]=all(
        "private fixture value" not in i.read_text(encoding="utf8")for i in root_n.glob("tool_*/COMPLETE_RESULT.json"))
    report=dict(cycle_id="M6-REPAIR-CONSUMPTION-010",status="pass" if all(checks.values()) else "fail",
        passed=sum(checks.values()),total=len(checks),checks=checks,attempt=index,scope="Synthetic normalized same-mesh fit-view fixtures; no real case, holdout, truth or model session used.",
        wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,preparation_jobs=jobs,
        native_bridge=file(root_n/"BRIDGE_RESULT.json"),suggestion_bridge=file(root_p/"BRIDGE_RESULT.json"),
        new_models=0)
    write("BRIDGE_PREFLIGHT.json",report)
    print(dict(status=report["status"],passed=report["passed"],total=report["total"],failed=[k for k,v in checks.items() if not v]))
    if report["status"]!="pass":
        raise SystemExit(1)


if __name__=="__main__":
    main()
