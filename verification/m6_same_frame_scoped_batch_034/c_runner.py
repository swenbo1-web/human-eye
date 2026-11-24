"""Two serial positive native C controls, only with an authorized owned window.

One business execute_code call per fresh Blender; no full QA acquisition is
inserted before or inside that business window. Generic launcher protection
and its wire meter remain active and their complete cost is reported.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/"private"

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

def run(tag,window_path,repeats=2):
    native=module("_034_owned_C",HERE/"native.py")
    comparator=module("_034_comparator_C",HERE/"native_c.py")
    qa=module("_034_independent_C",HERE/"qa_c.py")
    resources=module("_034_counters024",HERE.parent/"m6_bvh_entry_qualification_024/entry.py")
    frozen=native.read(HERE/"private/inputs/FROZEN.json");window=native.read(window_path)
    native.require(window["status"]=="available"and window["cycle_id"]=="M6-SAME-FRAME-SCOPED-BATCH-034","existing serial C QA window required")
    reference=qa.OUT/"RESULTS.json";independent=native.read(reference)
    native.require(independent["status"]=="pass","independent exact C QA must pass before actual native work")
    qa.checked(independent["candidate_source"]);qa.checked(independent["input_manifest"])
    native.require(1<=repeats<=2,"only two fixed actual positive controls authorized")
    out=PRIVATE/"c_runs"/tag;out.mkdir(parents=True,exist_ok=False)
    started=time.perf_counter_ns();support=native.prepare();prepared=time.perf_counter_ns()
    source=Path(comparator.__file__).read_text(encoding="utf8");source_ref=native.artifact(comparator.__file__)
    plan=dict(schema="m6-034-native-C-positive-controls-v1",window=native.artifact(window_path),input=native.artifact(HERE/"private/inputs/FROZEN.json"),
        independent_QA=native.artifact(reference),sources={name:native.artifact(HERE/name)for name in("native_c.py","qa_c.py","c_runner.py","native.py")},
        resource_counter_source=native.artifact(resources.__file__),support=support,
        filtered_request_template=comparator.make_request(frozen,0),absolute_deadline_policy="set once before payload sealing; original30s includes payload preparation",
        native_business_calls_per_control=1,repeat_count=repeats,extra_full_geometry_QA_reads=0,
        generic_read_only_worker_protection="unchanged pinned owned helper before/after scene custody; included in outer wall and CPU",
        support_preparation_ns=prepared-started)
    native.save(out/"PLAN.json",plan)
    rows=[];report=dict(status="fail",plan=native.artifact(out/"PLAN.json"),rows=rows,Blender_launches=0,models=0)
    try:
        for repeat in range(1,repeats+1):
            folder=out/("control_%02d"%repeat);folder.mkdir();owned=None
            row=dict(control=repeat,status="fail");cold_mark=time.perf_counter_ns()
            try:
                owned=native.Owned(folder/"native",frozen["asset"],support,window);report["Blender_launches"]+=1
                row["startup"]=owned.start_proof
                payload_mark=time.perf_counter_ns();job=comparator.make_request(frozen,payload_mark+int(frozen["production_budget_s"]*1e9))
                native.save(folder/"REQUEST.json",job)
                code=("import hashlib,json\n_c034_source="+repr(source)+"\nassert hashlib.sha256(_c034_source.encode('utf8')).hexdigest()=="+repr(source_ref["sha256"])+
                    "\n_c034_namespace={'__name__':'_native_c034_readonly','__file__':"+repr(source_ref["path"])+"}\n"+
                    "exec(compile(_c034_source,"+repr(source_ref["path"])+",'exec'),_c034_namespace)\n"+
                    "_c034_result=_c034_namespace['run']("+repr(job)+")\n"+
                    "_m2_native_last_work=_c034_result.get('work')\nprint(json.dumps(_c034_result,ensure_ascii=False,allow_nan=False,separators=(',',':')))\n")
                code_path=folder/"BUSINESS_CODE.py"
                with code_path.open("x",encoding="utf8",newline="\n")as stream:stream.write(code)
                before=resources.counters(owned.pid);business_mark=time.perf_counter_ns()
                receipt=owned.native.run(code,timeout_s=float(frozen["production_budget_s"]))
                verified_receive=time.perf_counter_ns()
                native.require(receipt["response"]["status"]=="success","native business failed")
                body=json.loads(receipt["response"]["result"]["result"]);complete=time.perf_counter_ns()
                after=resources.counters(owned.pid)
                native.save(folder/"NATIVE_RECEIPT.json",receipt);native.save(folder/"BODY.json",body)
                quality_mark=time.perf_counter_ns();quality=qa.verify(body,reference);quality_end=time.perf_counter_ns()
                native.save(folder/"QUALITY.json",quality)
                row.update(status="pass",request=native.artifact(folder/"REQUEST.json"),business_code=native.artifact(code_path),
                    raw_receipt=native.artifact(folder/"NATIVE_RECEIPT.json"),body=native.artifact(folder/"BODY.json"),quality=native.artifact(folder/"QUALITY.json"),
                    costs=dict(native_business_to_complete_ns=complete-business_mark,helper_direct_elapsed_ns=receipt["elapsed_ns"],
                        verified_helper_run_ns=verified_receive-business_mark,final_body_decode_ns=complete-verified_receive,
                        payload_preparation_before_send_ns=business_mark-payload_mark,cold_to_complete_ns=complete-cold_mark,
                        independent_quality_outside_business_ns=quality_end-quality_mark,
                        before=before,after=after,process_CPU_delta_s=after["cpu_s"]-before["cpu_s"],
                        process_peak_RSS_bytes=after["peak_working_set_bytes"]),
                    logical_native_work=body["work"],native_section_timings=body["timings"],
                    scope="direct native TCP control, no MCP stdio business request and no model session")
            except Exception:row["traceback"]=traceback.format_exc()
            finally:
                if owned is not None:
                    row["close"]=owned.close()
                    row["full_cold_lifecycle_ns"]=time.perf_counter_ns()-cold_mark
                    index=native.read(owned.workspace/"WIRE/INDEX.json")
                    native.require(len(index)==2 and all(r["response_sendall_completed"]for r in index),"one native business exchange plus one close exchange required")
                    business=index[0];wire=owned.workspace/"WIRE"/str(business["sequence"]).zfill(3)
                    row["actual_wire"]=dict(**business,request=native.artifact(wire/"REQUEST.bin"),response=native.artifact(wire/"RESPONSE.bin"),
                        close_exchange=index[1],business_exchanges=1,all_native_exchanges=2)
            native.save(folder/"CONTROL.json",row);rows.append(row)
            if row["status"]!="pass":raise AssertionError("native control failed; preserve attempt, no automatic retry")
        for ref in plan["sources"].values():qa.checked(ref)
        report.update(status="pass",actual_positive_controls=len(rows),actual_native_business_exchanges=len(rows),
            native_mesh_sets_read=sum(r["logical_native_work"]["evaluated_mesh_sets_read"]for r in rows))
    except Exception:report["traceback"]=traceback.format_exc()
    native.save(out/"RESULTS.json",report)
    print(json.dumps(dict(status=report["status"],receipt=native.artifact(out/"RESULTS.json"))))
    return int(report["status"]!="pass")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("tag");p.add_argument("--window",type=Path,required=True);p.add_argument("--repeats",type=int,default=2)
    args=p.parse_args();raise SystemExit(run(args.tag,args.window,args.repeats))
