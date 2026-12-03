"""Run the existing raw-wire budget relay with a separate read-only gate."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_scene_find_local_pull_017"))
import budget_relay as ordinary


_READ_TOOLS = {"human_eye_scene_observe", "human_eye_connection_status", "human_eye_arm_twist_observe",
               "human_eye_surface_nearest"}
_REFINE = "human_eye_local_refine"
_CLEARANCE = "human_eye_clearance_segment"
_MUTATING_CATALOG = {"human_eye_transform", _CLEARANCE}
_REFINE_READS = {"review", "view_preview", "measure"}
TOOLS = tuple(sorted(_READ_TOOLS | {_REFINE} | _MUTATING_CATALOG))
_DENIAL = "readonly_policy"
_real_admit, _real_denials = ordinary.admit, ordinary.denials


def command(work, config, python):
    """Keep all seven catalog entries visible, with explicit permission per tool."""
    return {"command": str(python),
            "args": ["-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "--config", str(config)],
            "cwd": str(work), "required": True, "startup_timeout_sec": 90, "tool_timeout_sec": 185,
            "enabled_tools": list(TOOLS),
            "tools": {name: {"approval_mode": "prompt" if name in _MUTATING_CATALOG else "approve"} for name in TOOLS}}


def read_only(params):
    tool = params["name"]
    args = params.get("arguments", {})
    if tool in _READ_TOOLS:
        return True  # The provider has the entire authority over schema errors on these read-only routes.
    if type(args) is not dict:
        return False
    if tool == _REFINE:
        return type(args.get("op")) is str and args["op"] in _REFINE_READS
    # The App's approval policy independently disallows granting clearance execution.
    return tool == _CLEARANCE and args.get("execute", False) is False


def admit(db, namespace, frame, raw):
    if read_only(frame["params"]):
        return _real_admit(db, namespace, frame, raw)
    tool, ident = frame["params"]["name"], frame["id"]
    if type(tool) is not str or type(ident) not in (int, str):
        raise ValueError("invalid_tool_call_envelope")
    db.execute("BEGIN IMMEDIATE")
    try:
        entry = db.execute("""
            INSERT INTO requests(namespace,wrapper_pid,request_id,tool,sha256,admitted,decided_ns,reason)
            VALUES(?,?,?,?,?,0,?,?)
        """, (namespace, os.getpid(), json.dumps(ident), tool, sha256(raw).hexdigest(), perf_counter_ns(), _DENIAL)).lastrowid
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    return entry, _DENIAL, None


def denials(ident, reason):
    if reason == _DENIAL:
        message = json.dumps({"status": "error", "reason": "readonly_review_tool_action_not_permitted",
                              "execution_authority": False, "writes": 0}, separators=(",", ":"))
    elif reason == "budget":
        message = "The 12-call review budget has been used. No downstream tool was called."
    else:
        return _real_denials(ident, reason)
    return {"jsonrpc": "2.0", "id": ident, "result": {"isError": True, "content": [{"type": "text", "text": message}]}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    ordinary.admit = admit
    ordinary.denials = denials
    raise SystemExit(ordinary.relay(json.loads(args.config.read_bytes())))
