"""Keep the ordinary turn controller and account for exact empty host metadata."""
from __future__ import annotations

import traceback

from setup018 import EFFORT, MODEL, need, now, pin, save
from host_metadata import HostMetadataGuard

DISALLOWED = {"commandExecution", "fileChange", "webSearch", "collabAgentToolCall",
              "dynamicToolCall", "imageView"}


def run(app, thread, folder, number, prompt, deadline, allowed):
    out = folder / f"turn_{number}"
    out.mkdir()
    prompt_path = out / "PROMPT.json"
    request = {"threadId": thread, "model": MODEL, "effort": EFFORT,
               "input": [{"type": "text", "text": prompt, "text_elements": []}]}
    save(prompt_path, request)
    save(out / "SUBMISSION_INTENT.json", {"at_ns": now(), "prompt": pin(prompt_path)})
    result = {"status": "fail", "posted_ns": None, "turn_id": None, "turn_terminal_ns": None,
              "final_ns": None, "final": None, "budget_deadline_ns": deadline}
    starts, calls, messages, visibility, errors, usage, route_changes = {}, [], [], [], [], [], []
    host_metadata = HostMetadataGuard()
    try:
        request_id, posted = app.send_request("turn/start", request)
        result.update(request_id=request_id, posted_ns=posted)
        while result["turn_terminal_ns"] is None:
            if failure := app.route_failure(posted):
                result["route_failure"] = failure
                raise RuntimeError("Owned App reported a route failure")
            try:
                stamp, frame = app.read_before(min(deadline, now() + 500_000_000))
            except TimeoutError:
                if now() >= deadline:
                    raise
                continue
            app.reject_server_request(frame)
            if frame.get("id") == request_id:
                result["ack_ns"] = stamp
                need("error" not in frame, "Actual turn/start was rejected")
                result["turn_id"] = frame["result"]["turn"]["id"]
                continue
            method, data = frame.get("method"), frame.get("params") or {}
            need(data.get("threadId") in (None, thread), "Stray thread event")
            if method == "item/agentMessage/delta":
                visibility.append({"at_ns": stamp, "event": method, "item_id": data["itemId"], "text": data["delta"]})
            elif method in ("item/started", "item/completed"):
                item = data["item"]
                kind = item["type"]
                need(kind not in DISALLOWED, "An unrelated callable was used")
                if kind == "mcpToolCall":
                    if host_metadata.consume(method, data, thread, result["turn_id"], stamp):
                        continue
                    need(item["tool"] in allowed.get(item["server"], ()), "MCP call escaped the approved read-only list")
                    if method == "item/started":
                        starts[item["id"]] = {"at_ns": stamp, "item": item}
                    else:
                        calls.append({"begin_ns": starts.get(item["id"], {}).get("at_ns"),
                                      "closed_ns": stamp, "item": item})
                if kind == "agentMessage" and method == "item/completed":
                    messages.append((stamp, item))
                    visibility.append({"at_ns": stamp, "event": method, "item_id": item["id"],
                                       "phase": item.get("phase"), "text": item["text"]})
            elif method == "thread/tokenUsage/updated":
                usage.append({"at_ns": stamp, **data})
            elif method == "error":
                errors.append({"at_ns": stamp, **data})
            elif method == "turn/completed":
                terminal = data["turn"]
                need(terminal["id"] == result["turn_id"], "Turn completion association changed")
                result.update(terminal=terminal, turn_terminal_ns=stamp)
                host_metadata.require_complete()
            elif method and (method.startswith("model/") or "serviceTier" in method or "rateLimit" in method):
                route_changes.append({"at_ns": stamp, "method": method, "params": data})
        finals = [(t, item) for t, item in messages if item.get("phase") == "final_answer"]
        if not finals:
            finals = [(t, item) for t, item in messages if item.get("phase") is None]
        if finals:
            stamp, item = finals[-1]
            answer = out / "FINAL.txt"
            answer.write_bytes(item["text"].encode("utf8"))
            result.update(final={"item_id": item["id"], "artifact": pin(answer)}, final_ns=stamp)
        result["status"] = "pass" if result.get("final") and result["terminal"]["status"] == "completed" else "fail"
    except Exception:
        result["failure"] = traceback.format_exc()
        if result["turn_id"] and result["turn_terminal_ns"] is None:
            try:
                result["interrupt"] = app.request("turn/interrupt", {"threadId": thread, "turnId": result["turn_id"]},
                                                  timeout_s=5)
            except Exception:
                result["interrupt_failure"] = traceback.format_exc()
    finally:
        host_path = out / "HOST_METADATA.json"
        save(host_path, host_metadata.receipt())
        visible = out / "VISIBLE.json"
        save(visible, visibility)
        result.update(tools=calls, starts=list(starts.values()), errors=errors, token_usage=usage,
                      model_notifications=route_changes, visible=pin(visible), host_metadata=pin(host_path),
                      controller_end_ns=now())
        save(out / "TURN.json", result)
    return result
