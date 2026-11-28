"""Check actual app-server transport, feature isolation, login, and model availability."""
from pathlib import Path
import re
import subprocess
import traceback

from app import App, CLI, DENY_FEATURES, EFFORT, HERE, MODEL, NOW, RAW, TOOL_CAP, TURN_SECONDS, env, need, pin, save


def account_summary(body):
    account = body.get("account") or {}
    return {key: account.get(key) for key in ("type", "planType")}


def qualify(folder):
    folder = Path(folder)
    work = folder / "work"
    work.mkdir(exist_ok=False)
    features = subprocess.run([str(CLI), "features", "list"], cwd=work, env=env(),
                              capture_output=True, check=True, timeout=25,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    supported = {row.split()[0] for row in features.stdout.decode().splitlines() if row.split()}
    need(set(DENY_FEATURES) <= supported, "configured hard isolation feature missing")
    app = App(folder, work)
    result = {"status": "fail", "model_requests": 0, "turns": 0}
    try:
        result["hello"] = app.launch()
        current = app.request("config/read", {"cwd": str(work), "includeLayers": False})
        config = current["config"]
        result["effective"] = {key: config.get(key) for key in
                               ["model", "model_provider", "approval_policy", "sandbox_mode", "web_search",
                                "project_doc_max_bytes", "notify", "model_reasoning_effort", "features"]}
        result["mcp"] = app.request("mcpServerStatus/list", {"detail": "toolsAndAuthOnly"})
        result["account"] = account_summary(app.request("account/read", {"refreshToken": False}))
        catalog = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
        result["available_models"] = [row["id"] for row in catalog["data"]]
        result["chosen"] = [row for row in catalog["data"] if row["id"] == MODEL or row["model"] == MODEL]
        try:
            result["quota"] = app.request("account/rateLimits/read", {}, timeout_s=15)
        except (RuntimeError, TimeoutError, EOFError) as error:
            result["quota_unavailable"] = type(error).__name__
        need(config["model"] == MODEL and config["model_reasoning_effort"] == EFFORT, "model settings drift")
        need(all(config["features"].get(key) is False for key in DENY_FEATURES), "effective feature mismatch")
        need(all(row.get("enabled") is False for row in config.get("mcp_servers", {}).values())
             and all(not any(row.get(k) for k in ("tools", "resources", "resourceTemplates"))
                     for row in result["mcp"]["data"]), "untied MCP server available")
        need(result["account"]["type"] == "chatgpt" and str(result["account"]["planType"]).lower() == "pro",
             "actual Pro login unavailable")
        need(len(result["chosen"]) == 1 and any(row.get("reasoningEffort") == EFFORT
             for row in result["chosen"][0]["supportedReasoningEfforts"]), "chosen model or effort not advertised")
        result["status"] = "pass"
    except BaseException:
        result["failure"] = traceback.format_exc()
    finally:
        result["cleanup"] = app.close()
    result.update(cli=pin(CLI), requested_model=MODEL, effort=EFFORT, tool_limit_per_session=TOOL_CAP,
                  session_budget_seconds=TURN_SECONDS, app_source=pin(HERE / "app.py"), source=pin(__file__),
                  no_resets_or_extra_credits=True)
    save(folder / "RESULT.json", result)
    print({k: result.get(k) for k in ["status", "requested_model", "effort", "account", "available_models",
                                    "quota_unavailable", "failure", "cleanup"]})
    return result


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    folder = p.parse_args().folder.resolve()
    need(folder.is_relative_to(RAW.resolve()), "qualification path outside study")
    folder.mkdir(exist_ok=False)
    raise SystemExit(0 if qualify(folder)["status"] == "pass" else 1)

