"""Verify symmetric model-facing catalog against both real stdio installs with no model or Blender call."""
from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace
import traceback

from app import App, EFFORT, MODEL, RAW, check, need, pin, save
from run import A, B, installed, public_catalog, service_link, validate_app_config, validate_gate


def smoke(output):
    validate_gate()
    output.mkdir()
    catalogs = {}
    receipts = {}
    for label, manifest in (("r01", A), ("r02", B)):
        folder = output / label
        folder.mkdir()
        workspace = folder / "work"
        workspace.mkdir()
        # These methods use local construction and do not connect to Blender.
        owner = SimpleNamespace(host="127.0.0.1", port=1)
        cfg = service_link(folder, owner, installed(manifest))
        app = App(folder, workspace, cfg)
        receipt = {}
        try:
            receipt["launch"] = app.launch()
            validate_app_config(app, workspace)
            thread = app.request("thread/start", {"model": MODEL, "modelProvider": "nearest_study_chatgpt",
                "approvalPolicy": "never", "sandbox": "read-only", "cwd": str(workspace),
                "ephemeral": True, "allowProviderModelFallback": False, "experimentalRawEvents": False}, timeout_s=45)
            save(folder / "NO_TURN_THREAD.json", thread)
            need(thread["model"] == MODEL and thread["reasoningEffort"] == EFFORT and
                 not thread["thread"]["turns"] and not thread["instructionSources"], "bad no-turn context")
            catalogs[label] = public_catalog(app, thread["thread"]["id"])
            save(folder / "CATALOG.json", catalogs[label])
        except BaseException:
            receipt["error"] = traceback.format_exc()
        finally:
            receipt["close"] = app.close()
            receipt["source"] = pin(manifest)
        receipts[label] = receipt
        save(folder / "RESULT.json", receipt)
    one = catalogs.get("r01")
    both = one is not None and one == catalogs.get("r02")
    good = both and all("error" not in v and not v["close"]["forced"] and not v["close"]["pids"]
                        for v in receipts.values())
    record = dict(status="pass" if good else "fail", equal=both, arms=receipts, model_requests=0,
                  Blender_connections=0, switches_validated=bool(both), sources=[pin(__file__)])
    save(output / "RESULT.json", record)
    if both:
        save(output / "COMMON_CATALOG.json", one)
    print({k: record[k] for k in ("status", "equal", "model_requests", "Blender_connections")})
    for label, data in receipts.items():
        if "error" in data:
            print(label, data["error"])
    return good


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    output = p.parse_args().output.resolve()
    need(output.parent == RAW.resolve(), "invalid output location")
    raise SystemExit(0 if smoke(output) else 1)

