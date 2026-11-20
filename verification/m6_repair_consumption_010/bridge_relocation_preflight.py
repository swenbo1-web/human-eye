"""Check both stdio routes against the data-only packet relocation recovery."""

import json
from pathlib import Path
import shutil
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from bridge_preflight import Client
from common import identity,read,write
from consumer_bridge import ROOT,schemas,verify_image_response


def materialize(alias):
    source=ROOT/"sessions/x50"
    case=ROOT/"consumer_cases"/alias
    session=ROOT/"sessions"/alias
    shutil.copytree(ROOT/"consumer_cases/x50",case)
    session.mkdir()
    for name in ("before.blend","scene.json"):
        shutil.copyfile(source/name,session/name)
    task=read(case/"task.json")
    task["task_id"]=alias
    write(case/"task.json",task)
    packet=session/"input.npz"
    shutil.copyfile(case/"input.npz",packet)
    spec=read(source/"spec.json")
    spec.update(source_original=str(session/"before.blend"),initial_npz=str(packet),baseline_scene=str(session/"scene.json"))
    write(session/"spec.json",spec)
    state=dict(case_id=alias,version=0,initial_npz=str(packet),current_npz=str(packet),
        current_scene=str(session/"scene.json"),current_blend=str(session/"before.blend"),
        current_blend_identity=identity(session/"before.blend"),source_spec=str(session/"spec.json"),
        pending=None,operations=[],next_readback_attempt=1)
    write(session/"session.json",state)
    return case,session,state


def call_ok(client,name,**args):
    value,raw=client.tool(name,**args)
    if raw["isError"]:
        raise RuntimeError("layout_fixture_tool_failed_"+name+"_"+str(value.get("error")))
    return value


def main():
    started,cpu=time.perf_counter(),time.process_time()
    root=ROOT/"bridge_relocation_preflight"
    root.mkdir(exist_ok=False)
    n,sn,ns=materialize("x96")
    p,sp,ps=materialize("x97")
    checks={}
    clients=[]
    try:
        for route,case,foreign,session,state in (("N",n,p,sn,ns),("P",p,n,sp,ps)):
            c=Client(root,case.name,route)
            clients.append(c)
            checks[route+"_exact_tool_schema"]=c.tools==schemas(route)
            status=call_ok(c,"state")
            checks[route+"_split_state_version0"]=status==dict(version=0,pending=False,operations=[])
            call_ok(c,"images")
            checks[route+"_actual_four_neutral_fit_images"]=verify_image_response(c.audit/"tool_02")["count"]==4
            code="print(V.shape, read_image_pixels('reference_view1').shape)\n"
            code+="with np.load(packet_path,allow_pickle=False) as own:\n    print(own['vertices'].shape)\n"
            code+="try:\n    with open("+repr(str(foreign/"input.npz"))+",'rb') as unopened:\n        print(unopened.read(64))\nexcept PermissionError:\n    print('foreign input denied')"
            result=call_ok(c,"execute_python",code=code)
            checks[route+"_actual_current_numeric_and_foreign_read_denial"]="foreign input denied" in result["stdout"] and "(100, 3)" in result["stdout"]
            checks[route+"_foreign_read_audited"]=any(not row["allowed"] and Path(row["path"])==foreign/"input.npz"
                for row in read(c.audit/"tool_03/python/FILE_ACCESS.json")["events"])
            alternate=case/"input.npz"
            for index,name,other in ((4,"unrelocated_case_input",alternate),(5,"different_cell_packet",foreign/"input.npz")):
                write(session/"session.json",dict(state,current_npz=str(other)))
                value,raw=c.tool("state")
                reason=read(c.audit/("tool_"+str(index).zfill(2))/"PRIVATE_ERROR.json")["message"]
                checks[route+"_rejects_"+name]=raw["isError"] and value["error"]=="tool_execution_failed" and reason=="session_state_artifact_outside_cell"
            write(session/"session.json",state)
            checks[route+"_restored_own_state"]=call_ok(c,"state")["version"]==0
            checks[route+"_byte_identical_input_copy"]=(session/"input.npz").read_bytes()==(case/"input.npz").read_bytes()
            c.close()
            clients.remove(c)
    finally:
        for c in clients:
            c.close()
    status="pass" if all(checks.values()) else "fail"
    write("BRIDGE_RELOCATION_PREFLIGHT.json",dict(cycle_id="M6-REPAIR-CONSUMPTION-010",status=status,checks=checks,
        passed=sum(checks.values()),total=len(checks),scope="Existing synthetic RGB and geometry retained. Case packet was copied byte exact into its own session and only fixture state paths were rebound. Shared stdio tools invoked on N and P. No formal cell or model used.",
        distinct_cells=["x96","x97"],wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,
        new_Blender_processes=0,new_model_sessions=0,bridge_source=identity(HERE/"consumer_bridge.py"),
        evidence=identity(root/"x96_bridge/BRIDGE_RESULT.json"),evidence_P=identity(root/"x97_bridge/BRIDGE_RESULT.json")))
    print(dict(status=status,passed=sum(checks.values()),total=len(checks),failed=[name for name,ok in checks.items() if not ok]))
    if status!="pass":
        raise SystemExit(1)


if __name__=="__main__":
    main()
