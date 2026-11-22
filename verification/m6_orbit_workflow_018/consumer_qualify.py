"""Inspect the installed login-backed CLI without submitting a model prompt."""

import argparse
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import consumer


def cached_plan_claim():
    auth_root = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
    path = auth_root / "auth.json"
    try:
        auth = json.loads(path.read_bytes())
        token = auth.get("tokens", {}).get("id_token")
        if not token:
            return dict(available=False, reason="cached_id_token_unavailable")
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        plan = claims.get("https://api.openai.com/auth", {}).get("chatgpt_plan_type")
        expiration = claims.get("exp")
        return dict(available=True, cached_chatgpt_plan_type=plan,
                    cached_claim_expires_UTC=datetime.fromtimestamp(expiration, timezone.utc).isoformat() if expiration else None,
                    scope="Cached local ID-token claim. Current remote quota and model acceptance are established by formal execution.")
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        return dict(available=False, reason=type(error).__name__)


def qualify():
    began = time.perf_counter()
    root = HERE / "private/consumer_qualification"
    root.mkdir(parents=True, exist_ok=True)
    folder = root / ("attempt_" + str(len(list(root.glob("attempt_*"))) + 1).zfill(3))
    folder.mkdir(exist_ok=False)
    for name in ("consumer.py", "consumer_qualify.py"):
        (folder / ("SOURCE_" + name)).write_bytes((HERE / name).read_bytes())
    work = folder / "work"
    work.mkdir()
    receipts = []

    def call(name, arguments):
        started = time.perf_counter()
        command = [str(consumer.CLI), *arguments]
        result = subprocess.run(command, cwd=work, env=consumer.environment(), capture_output=True,
                                timeout=30, creationflags=consumer.CREATE_HIDDEN)
        stdout, stderr = folder / (name + ".stdout"), folder / (name + ".stderr")
        stdout.write_bytes(result.stdout)
        stderr.write_bytes(result.stderr)
        receipts.append(dict(name=name, argv=command, returncode=result.returncode,
                             wall_s=time.perf_counter() - started, stdout=consumer.identity(stdout), stderr=consumer.identity(stderr)))
        return result

    version = call("version", ["--version"])
    login = call("login_status", ["login", "status"])
    help_text = call("exec_help", ["exec", "--help"])
    # Retain the actual subcommand mismatch discovered during qualification.
    unsupported = call("features_exec_only_option_failure", ["features", "list", "--ignore-user-config", "--strict-config"])
    config = dict(model="gpt-6.1-sol", reasoning_effort="medium")
    if (HERE / "PLAN.json").is_file():
        config = consumer.valid_plan()["consumer"]
    settings = consumer.settings(config)
    overrides = [part for key, value in settings.items() for part in ("-c", key + "=" + consumer.toml(value))]
    features = call("features_configured", ["features", "list", *overrides])
    catalog = call("bundled_catalog_configured", ["debug", "models", "--bundled", *overrides])
    parsed = json.loads(catalog.stdout) if catalog.returncode == 0 else {}
    models = parsed.get("models", []) if isinstance(parsed, dict) else parsed
    checks = dict(CLI_version=version.returncode == 0, ChatGPT_login=login.returncode == 0 and b"ChatGPT" in login.stdout + login.stderr,
                  isolated_exec_flags=help_text.returncode == 0 and all(flag in help_text.stdout for flag in (
                      b"--ignore-user-config", b"--ignore-rules", b"--ephemeral", b"--strict-config", b"--json", b"--skip-git-repo-check")),
                  diagnosed_option_failure=unsupported.returncode != 0 and b"unexpected argument" in unsupported.stderr,
                  configured_features_parse=features.returncode == 0, configured_bundled_catalog_parse=catalog.returncode == 0)
    feature_rows = {}
    for line in features.stdout.decode("utf8", "replace").splitlines():
        parts = line.split()
        if parts and parts[-1] in ("true", "false"):
            feature_rows[parts[0]] = parts[-1] == "true"
    expected_off = [key.removeprefix("features.") for key, value in settings.items() if key.startswith("features.") and value is False]
    checks["configured_context_and_unbound_tools_disabled"] = all(feature_rows.get(key) is False for key in expected_off)
    plan_claim = cached_plan_claim()
    record = dict(cycle_id=consumer.CYCLE, status="pass" if all(checks.values()) else "fail", checks=checks,
        CLI=consumer.identity(consumer.CLI), version=version.stdout.decode().strip(), local_authentication="ChatGPT" if checks["ChatGPT_login"] else None,
        local_plan_claim=plan_claim, requested_model=config["model"], requested_reasoning_effort=config["reasoning_effort"],
        requested_model_in_bundled_catalog=any(row.get("slug") == config["model"] for row in models),
        settings=settings, receipts=receipts, model_sessions_launched=0, model_prompts_submitted=0, Bpy=0,
        source=consumer.identity(__file__), runner=consumer.identity(HERE / "consumer.py"), wall_s=time.perf_counter() - began,
        known_execution_entry="codex exec --ignore-user-config --ignore-rules --ephemeral --strict-config --json --skip-git-repo-check -C EMPTY_WORK ... -m FIXED_MODEL -o FINAL -",
        provenance=consumer.identity(HERE.parent / "m6_repair_consumption_010/consumer_runner.py"),
        qualification_limits=["features and debug subcommands reject --strict-config, so their supported config overrides are inspected without that exec flag.",
                              "The cached Pro claim is historical metadata. Login status reports current stored ChatGPT login. Remote entitlements are unmeasured."],
        availability_scope="Local CLI/config/auth qualification only. Actual strict exec validation, provider model acceptance and quota remain to be observed in the first authorized formal cell.")
    consumer.write(folder / "QUALIFICATION.json", record)
    consumer.write(root / "LATEST.json", record)
    print(json.dumps(dict(status=record["status"], checks=sum(checks.values()), total=len(checks), model_sessions=0, receipt=str(folder / "QUALIFICATION.json"))))
    return record


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    raise SystemExit(0 if qualify()["status"] == "pass" else 1)
