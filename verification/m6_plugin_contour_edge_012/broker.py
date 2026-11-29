"""Owned 012 MCP wire adapter over the fixed 011 Blender broker."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "m6_plugin_reference_contour_011/native_service.py"
LEGACY_PROTOCOL = "2025-03-26"


def load_prior():
    spec = importlib.util.spec_from_file_location("contour_011_broker", PREVIOUS)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    return old


def serve(engine, root, profile, pack, save, custody_root):
    count = 0
    wire = root / "WIRE.jsonl"
    with wire.open("xb") as journal, (root / "MCP_IN.bin").open("xb") as incoming, (root / "MCP_OUT.bin").open("xb") as outgoing:
        for raw in sys.stdin.buffer:
            started = perf_counter_ns()
            if len(raw) > 262144:
                raise ValueError("MCP line size exceeded")
            recv = incoming.tell()
            incoming.write(raw)
            incoming.flush()
            frame = json.loads(raw)
            count += 1
            method = frame.get("method")
            if profile == "fixed" and method == "initialize" and "id" in frame:
                reply = {"jsonrpc": "2.0", "id": frame["id"],
                         "result": {"protocolVersion": LEGACY_PROTOCOL,
                                    "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False}},
                                    "serverInfo": {"name": "current-blender", "version": "012"}}}
            elif method == "tools/call" and profile == "isolated" and "id" in frame and not own_business(custody_root, root, save):
                reply = {"jsonrpc": "2.0", "id": frame["id"],
                         "error": {"code": -32000, "message": "Existing session process owns the Blender actions"}}
            else:
                reply = engine.response(frame)
            encoded = pack(reply) + b"\n" if reply is not None else b""
            sent = outgoing.tell()
            outgoing.write(encoded)
            outgoing.flush()
            journal.write(pack({"n": count, "method": method, "id": frame.get("id"), "received_ns": started,
                                "before_reply_ns": perf_counter_ns(), "input_offset": recv, "input_bytes": len(raw),
                                "output_offset": sent, "output_bytes": len(encoded)}) + b"\n")
            journal.flush()
            if encoded:
                sys.stdout.buffer.write(encoded)
                sys.stdout.buffer.flush()
    save(root / "STDIO_CLOSED.json", {"calls": engine.call_count, "pending_edit": engine.pending,
                                     "normal_eof": True, "blender_pid": engine.blender_pid,
                                     "wire_requests": count, "closed_ns": perf_counter_ns()})


def own_business(scope, instance, save):
    lease = scope / "BUSINESS_OWNER.json"
    current = {"pid": os.getpid(), "relative_instance": str(instance.relative_to(scope))}
    try:
        save(lease, current)
    except FileExistsError:
        try:
            return json.loads(lease.read_bytes()) == current
        except (OSError, ValueError):
            return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    source = load_prior()
    cfg = source.read(args.config)
    profile = cfg.get("profile", "isolated")
    if profile not in ("echo", "fixed", "isolated"):
        raise ValueError("unsupported 012 transport profile")
    scope = Path(cfg["root"]).resolve(strict=True)
    if profile == "isolated":
        instance = scope / "instances" / str(os.getpid())
        instance.mkdir(parents=True, exist_ok=False)
        source.save(instance / "INSTANCE.json", {"pid": os.getpid(), "custody": scope.name, "started_ns": perf_counter_ns()})
        cfg = {**cfg, "root": str(instance)}
    engine = source.Broker(cfg)
    serve(engine, engine.root, profile, source.pack, source.save, scope)


if __name__ == "__main__":
    main()
