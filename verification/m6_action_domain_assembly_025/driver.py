"""Own the real P1 capture, ordinary preview, and private QA save/reopen runs."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
import zipfile

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/"private"
ROOT=HERE.parents[1]
PREVIOUS=HERE.parent/"m6_bvh_entry_qualification_024"
SETUP=PRIVATE/"setup"
SLOT=Path("D:/he_m4_assembly_cross_asset_product_native_001/slots/P1")
ASSET=SLOT/"native/input.blend"
ARCHIVE=SLOT/"initial_capture/TERMINAL_SOURCE.json"
ASSET_HASH="91129d2e82749162bd0c9f4b232be10bd74d422be53c73e248325c0894b14a85"
ARCHIVE_HASH="f2c3274773f14334aa766e44683b2c9bed99764943d7bba100892aa7ca731e3c"
CYCLE="M6-ACTION-DOMAIN-ASSEMBLY-025"
BASE="c4d5a47474aa94ec81da665f0fa1eb40555fe90a"
CONTRACT="0814d53dfce36d41bf186e7c22aeb4577e9c4653"
PRODUCT="e800667077a6c390dbc1f49aa46ba9a01b153de5"
RUNTIME=SETUP/"product"
MOVER="N20"
REFERENCE="N23"
PYTHON=Path("D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe")
BLENDER=Path("D:/Tools/blender5.2/blender.exe")
TASK=dict(mover="N20",domain=[["-101/100","0"],["-13/50","0"]],preferred=["-1","-1/4"],
    start=["0","0"],gap="1/1024",positive_witness=["-4/5","-3/20"],readback_gap="9/10000",
    max_displacement_error_m="1/100000")


def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    sys.modules[name]=mod
    spec.loader.exec_module(mod)
    return mod


transport=load_module("entry024_for_025",PREVIOUS/"entry.py")
artifact,read,fresh,verify,counters=transport.artifact,transport.read,transport.fresh,transport.verify,transport.counters


def plan():
    if subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()!=BASE:
        raise ValueError("unexpected 025 implementation base")
    original=artifact(ASSET)
    archive=artifact(ARCHIVE)
    if (original["sha256"],archive["sha256"])!=(ASSET_HASH,ARCHIVE_HASH):
        raise ValueError("fixed P1 source bytes differ")
    started=time.perf_counter()
    SETUP.mkdir(parents=True,exist_ok=False)
    pinned=SETUP/"ORIGINAL.blend"
    shutil.copyfile(ASSET,pinned)
    snapshot=SETUP/"ARCHIVED_SOURCE.json"
    shutil.copyfile(ARCHIVE,snapshot)
    if (artifact(pinned)["sha256"],artifact(snapshot)["sha256"])!=(ASSET_HASH,ARCHIVE_HASH):
        raise ValueError("private archived copies differed")
    names=("human_eye_plugin","human_eye_module1_operators","human_eye_hook.py","human_eye_foveated_renderer.py",
           "native_3d_spatial_scratchpad.py","module_2_low_token_mcp_scene_bridge.py",
           "module_3_1_mcp_protocol_ipc_engine.py","module_3_2_vlm_grounding_closed_loop_agent.py",
           "module_3_3_closed_loop_control_engine.py","pyproject.toml","README.md")
    archive_path=SETUP/"E800_SOURCE.zip"
    subprocess.run(["git","archive","--format=zip",f"--output={archive_path}",PRODUCT,"--",*names],cwd=ROOT,check=True)
    files=[]
    with zipfile.ZipFile(archive_path) as bundle:
        for row in bundle.infolist():
            if row.is_dir():
                continue
            path=(RUNTIME/row.filename).resolve()
            if not path.is_relative_to(RUNTIME):
                raise ValueError("runtime archive escaped owned path")
            path.parent.mkdir(parents=True,exist_ok=True)
            raw=bundle.read(row)
            with path.open("xb") as stream:
                stream.write(raw)
            files.append(dict(relative=row.filename,sha256=hashlib.sha256(raw).hexdigest(),
                git_blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()))
    expected={}
    out=subprocess.check_output(["git","ls-tree","-r","-z",PRODUCT,"--",*names],cwd=ROOT)
    for line in out.split(b"\0"):
        if line:
            meta,relative=line.split(b"\t")
            expected[relative.decode()]=meta.split()[2].decode()
    if {row["relative"]:row["git_blob"] for row in files}!=expected:
        raise ValueError("Git archive source did not match the selected product tree")
    support={}
    for name in ("owned_native.py","wire_meter.py"):
        relative="verification/m2_tight_directory_001/measurement/"+name
        raw=subprocess.check_output(["git","show",PRODUCT+":"+relative],cwd=ROOT)
        path=SETUP/name
        with path.open("xb") as stream:
            stream.write(raw)
        support[name]=artifact(path)
    instructions=subprocess.check_output(["git","show",CONTRACT+":docs/M6_ACTION_DOMAIN_ASSEMBLY_025_TASK.md"],cwd=ROOT)
    record=fresh(SETUP/"PLAN.json",dict(cycle_id=CYCLE,base=BASE,contract=CONTRACT,contract_sha256=hashlib.sha256(instructions).hexdigest(),
        product=PRODUCT,task=TASK,original=original,archived_capture=archive,
        private_input=artifact(pinned),private_archive=artifact(snapshot),product_sources=files,
        transport_helpers=support,stdio_launcher=artifact(PREVIOUS/"entry_server.py"),
        geometry_capture=artifact(HERE/"geometry_io.py"),blender=artifact(BLENDER),
        projection=dict(rule="one common binary32 location search, nearest exact XY displacement in a fixed ULP neighborhood",
            ulp_each_side=64,minimum_certified_solve_gap="1/1024",coordinate_reserve_m="1/1000000000",
            post_reopen_floor_m="9/10000",actual_error_bound_m="1/100000"),
        setup_wall_s=time.perf_counter()-started))
    print(record,flush=True)


def verify_setup():
    p=read(SETUP/"PLAN.json")
    for ref in (p["original"],p["archived_capture"],p["private_input"],p["private_archive"],
                p["stdio_launcher"],*p["transport_helpers"].values()):
        verify(ref)
    addendum=SETUP/"QA_SOURCE_ADDENDUM.json"
    if addendum.is_file():
        revisions=read(addendum)
        verify(revisions["capture_worker_original"])
        verify(revisions["qa_worker"])
        if revisions["capture_worker_original"]["sha256"]!=p["geometry_capture"]["sha256"]:
            raise ValueError("original live capture worker checksum changed")
    else:
        verify(p["geometry_capture"])
    for row in p["product_sources"]:
        if artifact(RUNTIME/row["relative"])["sha256"]!=row["sha256"]:
            raise ValueError("isolated product source changed")
    return p


def owned(p,folder):
    helper=load_module("native_025",SETUP/"owned_native.py")
    start=time.perf_counter_ns()
    native=helper.NativeSession.start(blender=str(BLENDER),asset=verify(p["private_input"]),workspace=folder,
        deadline_ns=start+590*10**9,expected_asset_sha256=ASSET_HASH,max_calls=32)
    return native,(time.perf_counter_ns()-start)/1e9


def initial(tag):
    p=verify_setup()
    root=PRIVATE/tag
    root.mkdir(exist_ok=False)
    result=dict(cycle_id=CYCLE,origin=p["private_input"])
    native=peer=None
    t=time.perf_counter()
    try:
        native,result["blender_start_wall_s"]=owned(p,root/"native")
        source=(HERE/"geometry_io.py").read_text(encoding="utf8")
        response=native.run(source+"\nprint(json.dumps(scene_packet(),ensure_ascii=False,allow_nan=False))\n",timeout_s=30)
        result["blender_call"]=fresh(root/"CAPTURE_RECEIPT.json",response)
        if response["response"]["status"]!="success":
            raise RuntimeError("owned Blender full scene capture failed")
        packet=json.loads(response["response"]["result"]["result"])
        if len(packet["objects"])!=28 or packet["source"]["asset_sha256"]!=ASSET_HASH:
            raise RuntimeError("the full registered P1 source was not recovered")
        result["live_source"]=fresh(root/"LIVE_SOURCE.json",packet)
        transport.runtime_path=lambda arm,instrumented=False:RUNTIME
        mark=time.perf_counter()
        peer=transport.Product(root/"product","A",native)
        peer.initialize()
        row=peer.observe({"mode":"directory"})
        result["ordinary_directory"]=dict(timing=row["timing"],valid=not row["tool_error"],
            receipt=artifact(peer.folder/(row["timing"]["id"]+".OBSERVE.json")))
        body=row["body"]
        if row["tool_error"] or body.get("status")!="complete":
            raise RuntimeError("the standard product directory did not complete")
        live={x["name"]:x["object_id"] for x in body["objects"]}
        if live!={x["name"]:x["object_id"] for x in packet["objects"]}:
            raise RuntimeError("standard directory differs from owned full geometry capture identity")
        result["ordinary_directory_wall_s"]=time.perf_counter()-mark
        result["status"]="captured_and_directory_checked"
    except Exception as error:
        result["status"]="failed"
        result["failure"]=dict(error=repr(error),traceback=traceback.format_exc())
    finally:
        if peer is not None:
            result["product_close"]=peer.close()
        if native is not None:
            result["native_close"]=native.close()
        result["wall_s"]=time.perf_counter()-t
        ref=fresh(root/"INITIAL.json",result)
    print(ref,flush=True)
    return 0 if result["status"]=="captured_and_directory_checked" else 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("plan","initial"))
    parser.add_argument("--tag",default="capture")
    args=parser.parse_args()
    if args.command=="plan":
        plan()
        return 0
    return initial(args.tag)


if __name__=="__main__":
    raise SystemExit(main())
