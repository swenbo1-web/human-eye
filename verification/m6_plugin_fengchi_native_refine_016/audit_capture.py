"""Equal, non-model-facing owned Blender snapshots around original native writes."""
from __future__ import annotations

from hashlib import file_digest
import ipaddress
import json
from pathlib import Path
import socket
from time import perf_counter_ns, process_time_ns
import traceback

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016")
NATIVE = HERE / "audit_native_snapshot.py"
MAX_RESPONSE = 262_144


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def remaining(deadline):
    seconds = (deadline-perf_counter_ns())/1e9
    if seconds <= 0:
        raise TimeoutError("absolute_native_audit_deadline")
    return seconds


def receive(sock, deadline, output):
    receipt = bytearray()
    with output.open("xb") as sink:
        while len(receipt) < MAX_RESPONSE:
            sock.settimeout(remaining(deadline))
            chunk = sock.recv(min(8192, MAX_RESPONSE-len(receipt)))
            if not chunk:
                raise EOFError("owned_native_socket_closed_before_snapshot_reply")
            sink.write(chunk)
            receipt.extend(chunk)
            try:
                reply = json.loads(receipt)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if not isinstance(reply, dict):
                raise ValueError("owned_native_snapshot_result_is_not_json_object")
            return reply
    raise ValueError("native_snapshot_reply_exceeds_audit_limit")


def capture(host, port, expected_pid, output_directory, *, phase, timeout_s=8.0, binding=None):
    """Return a private audit receipt independent of the original service reply."""
    address = ipaddress.ip_address(host)
    if not address.is_loopback or expected_pid <= 0:
        raise ValueError("capture_requires_owned_loopback_blender")
    output = Path(output_directory).resolve()
    if not output.is_relative_to(ROOT.resolve()) or output == ROOT.resolve():
        raise ValueError("capture_destination_outside_016_run")
    output.mkdir(parents=True, exist_ok=False)
    start, cpu = perf_counter_ns(), process_time_ns()
    deadline = start+int(timeout_s*1e9)
    globals_ = {"EXPECTED_PID": expected_pid, "OUTPUT_DIRECTORY": str(output), "PHASE": phase}
    script = "import runpy\nrunpy.run_path(" + repr(str(NATIVE)) + ", init_globals=" + repr(globals_) + ")"
    request = json.dumps({"type": "execute_code", "params": {"code": script}}, separators=(",", ":")).encode("utf8")
    tx, rx = output / "NATIVE_TX.bin", output / "NATIVE_RX.bin"
    tx.write_bytes(request)
    receipt = {"status": "unknown", "phase": phase, "binding": binding, "host": host, "port": port,
               "expected_pid": expected_pid, "began_ns": start, "absolute_deadline_ns": deadline,
               "snapshot_source": pin(NATIVE)}
    try:
        with socket.create_connection((host, port), timeout=remaining(deadline)) as sock:
            sock.settimeout(remaining(deadline))
            sock.sendall(request)
            reply = receive(sock, deadline, rx)
        if reply.get("status") != "success":
            raise ValueError("native_snapshot_read_refused")
        answer = reply["result"]
        console = answer["result"] if isinstance(answer, dict) else answer
        line, = [text.split("=", 1)[1] for text in console.splitlines() if text.startswith("NATIVE_AUDIT=")]
        proof = json.loads(line)
        facts = pin(output / "NATIVE.json")
        if proof["pid"] != expected_pid or proof["metadata_digest"] != facts["sha256"]:
            raise ValueError("native_snapshot_pid_or_metadata_mismatch")
        receipt.update(status="captured", proof=proof, geometry=pin(output / "NATIVE.npz"), scene_facts=facts)
    except Exception:
        receipt["error"] = traceback.format_exc()
    finally:
        receipt.update(end_ns=perf_counter_ns(), client_cpu_ns=process_time_ns()-cpu,
                       native_tx=pin(tx), native_rx=pin(rx) if rx.is_file() else None)
        save(output / "RESULT.json", receipt)
    return receipt
