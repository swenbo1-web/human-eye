"""A real stdio client for protocol preflights without model requests."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
DEFAULT_PYTHON = HERE.parent / "m6_shape_train_001/private/venv/Scripts/python.exe"


class Client:
    def __init__(self, case, session, audit, route="native", adapter=None, python=None,
                 max_tool_calls=24, deadline_epoch=None, python_timeout_s=45,
                 python_output_chars=8000, request_timeout_s=180):
        self.audit = Path(audit).resolve()
        self.audit.parent.mkdir(parents=True, exist_ok=True)
        self.counter = 0
        self.timeout = request_timeout_s
        self.responses = queue.Queue()
        self.stderr = self.audit.with_name(self.audit.name + ".stderr.log").open("wb")
        self.command = [str(python or DEFAULT_PYTHON), "-I", "-B", "-X", "utf8", str(HERE / "bridge.py"),
            "--case", str(Path(case).resolve()), "--session", str(Path(session).resolve()),
            "--audit", str(self.audit), "--route", route, "--adapter", str(adapter or HERE / "adapter.py"),
            "--max-tool-calls", str(max_tool_calls), "--deadline-epoch", str(deadline_epoch if deadline_epoch is not None else time.time() + 600),
            "--python-timeout-s", str(python_timeout_s), "--python-output-chars", str(python_output_chars)]
        self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.stderr, cwd=HERE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = threading.Thread(target=self.read_lines, daemon=True)
        self.reader.start()
        try:
            self.initial = self.request("initialize", dict(protocolVersion="2024-11-05"))
            self.tools = self.request("tools/list")["tools"]
        except BaseException:
            self.close()
            raise

    def read_lines(self):
        for line in self.process.stdout:
            self.responses.put(line)
        self.responses.put(None)

    def request(self, method, params=None):
        self.counter += 1
        request = dict(jsonrpc="2.0", id=self.counter, method=method)
        if params is not None:
            request["params"] = params
        self.process.stdin.write((json.dumps(request) + "\n").encode("utf8"))
        self.process.stdin.flush()
        try:
            raw = self.responses.get(timeout=self.timeout)
        except queue.Empty as exc:
            raise TimeoutError("stdio_request_deadline_exceeded") from exc
        if raw is None:
            raise RuntimeError("bridge_closed_read_private_stderr")
        response = json.loads(raw)
        if response.get("id") != self.counter or response.get("jsonrpc") != "2.0":
            raise ValueError("stdio_response_identity_mismatch")
        if "error" in response:
            raise RuntimeError(response["error"]["message"])
        return response["result"]

    def tool(self, name, **arguments):
        response = self.request("tools/call", dict(name=name, arguments=arguments))
        return json.loads(response["content"][0]["text"]), response

    def close(self):
        if self.process.stdin and not self.process.stdin.closed:
            self.process.stdin.close()
        try:
            self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"],
                    capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.process.kill()
            self.process.wait(timeout=10)
        self.reader.join(timeout=2)
        self.stderr.close()


def verify_image_response(directory):
    directory = Path(directory)
    public = json.loads((directory / "COMPLETE_RESULT.json").read_bytes())
    private = json.loads((directory / "PRIVATE_RESULT.json").read_bytes())
    response = json.loads((directory / "RESPONSE.json").read_bytes())
    blocks = response["content"]
    if json.loads(blocks[0]["text"]) != public or len(blocks) != len(public["images"]) + 1:
        raise ValueError("image_response_manifest_mismatch")
    for wanted, actual, block in zip(public["images"], private["images"], blocks[1:]):
        raw = base64.b64decode(block["data"], validate=True)
        if block["type"] != "image" or block["mimeType"] != "image/png":
            raise ValueError("native_image_content_required")
        if len(raw) != wanted["bytes"] or hashlib.sha256(raw).hexdigest() != wanted["sha256"]:
            raise ValueError("image_content_identity_mismatch")
        if raw != Path(actual["path"]).read_bytes():
            raise ValueError("image_delivery_differs_from_bound_file")
    return dict(count=len(public["images"]), version=public["version"], delivery_kind=public["delivery_kind"])


def preflight(case, session, audit, adapter=None, route="native", **options):
    """Check actual stdio initialize, parity schema, input images and saved state."""
    client = Client(case, session, audit, route=route, adapter=adapter, **options)
    try:
        images, response = client.tool("images")
        if response["isError"]:
            raise RuntimeError("image_tool_preflight_failed")
        delivery = verify_image_response(client.audit / "tool_01")
        state, response = client.tool("state")
        if response["isError"]:
            raise RuntimeError("state_tool_preflight_failed")
        return dict(status="pass", tools=client.tools, state=state, image_delivery=delivery,
                    model_requests=0, stdio_process_id=client.process.pid)
    finally:
        client.close()


def workflow_preflight(case, session, audit, adapter=None, route="native", candidate_code=None,
                       candidate_origin="python", operation_id="preflight_edit", **options):
    """Run the full common entry path on a caller-prepared disposable session."""
    if candidate_origin not in ("python", "m6") or candidate_origin == "m6" and route != "m6":
        raise ValueError("invalid_preflight_candidate_origin")
    if candidate_origin == "python" and not candidate_code:
        raise ValueError("explicit_candidate_code_required")
    client = Client(case, session, audit, route=route, adapter=adapter, **options)
    results = []

    def call(name, **arguments):
        public, response = client.tool(name, **arguments)
        results.append(dict(tool=name, public=public, isError=response["isError"]))
        if response["isError"]:
            raise RuntimeError("workflow_preflight_tool_failed_" + name)
        return public

    try:
        call("images")
        initial_delivery = verify_image_response(client.audit / "tool_01")
        initial = call("state")
        call("inspect")
        if candidate_origin == "m6":
            created = call("m6_preview", include_rows=True)
            payload = created["payload_id"]
        else:
            created = call("execute_python", code=candidate_code)
            if len(created.get("created_payloads", [])) != 1:
                raise ValueError("one_preflight_candidate_required")
            payload = created["created_payloads"][0]["payload_id"]
        call("preview", payload_id=payload)
        candidate_delivery = verify_image_response(client.audit / ("tool_" + str(len(results)).zfill(2)))
        after_preview = call("state")
        if after_preview != initial:
            raise ValueError("preflight_preview_changed_saved_state")
        saved = call("submit_edit", payload_id=payload, expected_version=initial["version"], operation_id=operation_id)
        reread = call("save_readback")
        if saved.get("independently_reopened") is not True or reread.get("independently_reopened") is not True:
            raise ValueError("preflight_actual_reopen_receipts_required")
        call("images")
        saved_delivery = verify_image_response(client.audit / ("tool_" + str(len(results)).zfill(2)))
        return dict(status="pass", candidate_origin=candidate_origin, tools=client.tools, tool_results=results,
                    initial_image_delivery=initial_delivery, candidate_image_delivery=candidate_delivery,
                    saved_image_delivery=saved_delivery, model_requests=0, stdio_process_id=client.process.pid)
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--session", required=True, type=Path)
    parser.add_argument("--audit", required=True, type=Path)
    parser.add_argument("--adapter", type=Path, default=HERE / "adapter.py")
    parser.add_argument("--route", choices=("native", "m6"), default="native")
    parser.add_argument("--workflow", action="store_true")
    parser.add_argument("--candidate-code", type=Path)
    parser.add_argument("--candidate-origin", choices=("python", "m6"), default="python")
    args = parser.parse_args()
    if args.workflow:
        code = args.candidate_code.read_text(encoding="utf8") if args.candidate_code else None
        result = workflow_preflight(args.case, args.session, args.audit, args.adapter, args.route,
                                    candidate_code=code, candidate_origin=args.candidate_origin)
    else:
        result = preflight(args.case, args.session, args.audit, args.adapter, args.route)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
