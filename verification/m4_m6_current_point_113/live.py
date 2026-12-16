"""Owner-side Blender verification. No incoming script is executed by the host."""
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_m6_registered_strip_live_112"))
# Reuse the closed-loop fixture, pinned-template receiver and wire verifier.
from harness import blender, canonical, data, need, pin, put, read, verified


def observe(plan, port, out, *, expected="observed", box=None):
    spec = read(plan["binding"])
    cmd = [sys.executable, "-IB", str(verified(spec["reader"])), "--binding-sha256",
           plan["binding"]["sha256"], "--port", str(port), "--current-file",
           str(verified(plan["current"])), "--out", str(out)]
    request = dict(region_xyxy_px=plan["region"] if box is None else box)
    start = time.perf_counter()
    proc = subprocess.run(cmd, cwd=out.parent, input=canonical(request)+b"\n",
                          capture_output=True, timeout=60)
    record = dict(cmd=cmd, request=request, returncode=proc.returncode,
                  elapsed_s=time.perf_counter()-start, stdout=proc.stdout.decode("utf8", "replace"),
                  stderr=proc.stderr.decode("utf8", "replace"))
    put(out.parent/(out.name+"_EXIT.json"), record)
    if expected == "rejection":
        need(proc.returncode == 1 and not (out/"SEAL.json").exists(), "missing_refusal")
        return {"status": "rejected", "reason": data(out/"REJECTED.json")["reason"]}
    need(proc.returncode == 0, "owner_error_" + record["stderr"][:160])
    pins = json.loads(proc.stdout)
    live, result, seal = (read(pins[k]) for k in ("live", "observation", "seal"))
    need(seal["method"] == plan["binding"] and seal["observation"] == pins["observation"] and
         seal["live"] == pins["live"] and result["request"] == request and live["selection"] == request["region_xyxy_px"]
         and not result["writes"] and result["geometry_edit_authorized"] is False, "bad_owner_reply")
    need(result["status"] == expected or expected == "either", "unexpected_" + result["status"])
    return dict(status=result["status"], point=result["point"], observation=pins["observation"],
                live=pins["live"], seal=pins["seal"], elapsed_ns=live["elapsed_ns"])


def run(plan, folder):
    with blender(plan, folder) as (port, control):
        result = observe(plan, port, folder/"primary", expected="either")
        put(folder/"RESULT.json", result)
    print(json.dumps(dict(result=result, closed=pin(folder/"CLOSED.json"), wire=pin(folder/"WIRE.json"))))


if __name__ == "__main__":
    run(data(Path(sys.argv[1])), Path(sys.argv[2]).resolve())
