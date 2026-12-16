"""Additional origin-only experiment. Original pair and release remain read-only."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from stage import pin, save, need, verified
from verify import audit


def run(folder, expected):
    batch=pin(folder/"PLAN.json")
    need(expected==batch["sha256"],"plan")
    spec=json.loads(verified(batch).read_bytes())
    binding=json.loads(verified(spec["binding"]).read_bytes())
    method=json.loads(verified(binding["method"]).read_bytes())
    fixed=json.loads(verified(method["contract"]).read_bytes())
    cmd=[str(verified(method["python"])),"-IB",str(verified(binding["reader"])),spec["binding"]["sha256"]]
    calls={}
    save(folder/"BEGIN.json",dict(plan=batch,runner=pin(Path(__file__))))
    for slot,xy in spec["origins"].items():
        where=folder/slot
        contract=dict(fixed,request=dict(fixed["request"],origin_xy_px=xy))
        c=save(where/"CONTRACT.json",contract)
        m=save(where/"METHOD.json",dict(method,phase="additional_origin",cases=[binding["case"]],
               slot=slot,base_method=binding["method"],contract=c,plan=batch,reader=binding["reader"]))
        tx=save(where/"TX.json",dict(origin_xy_px=xy))
        before=time.perf_counter()
        reply=subprocess.run(cmd,cwd=where,input=verified(tx).read_bytes(),
                             timeout=40,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        elapsed=time.perf_counter()-before
        row=dict(exit=reply.returncode,seconds=elapsed,request=tx,command=cmd)
        if reply.stderr:
            with (where/"STDERR.bin").open("xb") as f:
                f.write(reply.stderr)
            row["stderr"]=pin(where/"STDERR.bin")
        raw=where/("OBSERVATION.json" if reply.returncode==0 else "REJECTED.bin")
        with raw.open("xb") as f:
            f.write(reply.stdout)
        row["output"]=pin(raw)
        calls[slot]=save(where/"PROCESS.json",row)
        if reply.returncode:
            continue
        obs=json.loads(reply.stdout)
        need(obs["request"]==contract["request"] and obs["evidence"]["registration"]==binding["registration"]
             and obs["evidence"]["pair"]==binding["pair"] and obs["case"]==binding["case"], "cross_origin")
        save(where/"SEAL.json",dict(schema="m4.reference_strip.seal.v1",case=obs["case"],
            slot=slot,observation=pin(raw),**obs["evidence"],contract=c,method=m,read_only=True,
            geometry_edit_authorized=False,writes=0,reader_process=calls[slot]))
    result={}
    for slot,tx in calls.items():
        where=folder/slot
        value=dict(process=tx)
        if (where/"SEAL.json").exists():
            p=pin(where/"SEAL.json")
            value["seal"]=p
            try:
                verified_input=audit(verified(p))
            except Exception as exc:
                value["audit_error"]=repr(exc)
            else:
                value["audit"]=save(where/"INDEPENDENT.json",verified_input)
                value["observed"]=verified_input["observed"]
        result[slot]=value
    print(json.dumps(save(folder/"RESULT.json",dict(plan=batch,binding=spec["binding"],
                     base_method=binding["method"],calls=result))))


if __name__=="__main__":
    run(Path(sys.argv[1]),sys.argv[2])
