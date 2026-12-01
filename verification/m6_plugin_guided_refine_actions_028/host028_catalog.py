"""Admit only the qualified App metadata pairs on the owned ordinary service."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from host_metadata import HostMetadataError, HostMetadataGuard, _empty_catalog

NAMESPACE = "human_eye"
DIRECTORY = {
    "list_mcp_resources": ("resources/list", "resources"),
    "list_mcp_resource_templates": ("resources/templates/list", "resourceTemplates"),
}
RPC_METHODS = {method: key for method, key in DIRECTORY.values()}
ACTIVE_RULE = "bound_same_service_exact_metadata_with_provider_evidence"
FALLBACK_RULE = "original_027_metadata_guard"
RAW_S03 = Path("D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027/runtime/formal_001/s03")
FOREIGN = "m6_unapproved_catalog_control"


def raw_rows(path):
    offset = 0
    with path.open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                # Relay appends and flushes one frame. A concurrently appended fragment belongs
                # to a later fully received frame.
                break
            value = json.loads(line)
            yield value, {"path": str(path), "offset": offset, "bytes": len(line),
                          "sha256": sha256(line).hexdigest()}
            offset += len(line)


def rpc_pair(request, response, method):
    """Check the untouched provider envelope, not just the host text."""
    if not (request.get("method") == method and request.get("jsonrpc") == "2.0"
            and response.get("jsonrpc") == "2.0" and response.get("id") == request.get("id")):
        return None
    params = request.get("params", {})
    if not isinstance(params, dict) or set(params) - {"_meta"}:
        return None
    if "_meta" in params:
        metadata = params["_meta"]
        if (not isinstance(metadata, dict) or set(metadata) != {"progressToken"}
                or type(metadata["progressToken"]) not in (str, int)):
            return None
    if set(response) == {"jsonrpc", "id", "error"}:
        error = response["error"]
        expect = {"code": -32601, "message": f"Method not found: {method}"}
        if error == expect:
            return "method_not_found"
    if set(response) == {"jsonrpc", "id", "result"}:
        value = response["result"]
        if value in ({RPC_METHODS[method]: []}, {RPC_METHODS[method]: [], "nextCursor": None}):
            return "empty"
    return None


def provider_metadata(wire):
    records = {}
    for folder in sorted(wire.iterdir()) if wire.is_dir() else ():
        incoming, outgoing = folder/"IN.jsonl", folder/"OUT.jsonl"
        if not incoming.is_file() or not outgoing.is_file():
            continue
        found = {}
        for row, meta in raw_rows(incoming):
            if row.get("method") not in RPC_METHODS or "id" not in row:
                continue
            ident = row["id"]
            if ident in found:
                raise HostMetadataError("duplicate_provider_metadata_request")
            found[ident] = row, meta
        completed = set()
        if not found:
            continue
        for response, out_meta in raw_rows(outgoing):
            ident = response.get("id")
            if ident not in found:
                continue
            if ident in completed:
                raise HostMetadataError("duplicate_provider_metadata_response")
            completed.add(ident)
            request, in_meta = found[ident]
            method = request["method"]
            category = rpc_pair(request, response, method)
            key = (str(incoming), in_meta["offset"])
            records[key] = {"method": method, "category": category, "request": request, "reply": response,
                            "inbound": in_meta, "outbound": out_meta}
    return records


class SameServiceCatalogGuard(HostMetadataGuard):
    """Keep the inherited guard and validate narrowly scoped additional App events."""

    def __init__(self, wire):
        super().__init__()
        self._wire = wire
        self._prior = set(provider_metadata(wire))
        self._service_scope = None
        self._service_starts = {}
        self._service_used = set()
        self._service_events = []
        self._service_done = set()
        self._service_terminal = False

    def consume(self, method, params, thread_id, turn_id, at_ns=None):
        if super().consume(method, params, thread_id, turn_id, at_ns):
            return True
        if method not in ("item/started", "item/completed") or not isinstance(params, dict):
            return False
        item = params.get("item")
        if not isinstance(item, dict) or item.get("server") != NAMESPACE or item.get("tool") not in DIRECTORY:
            return False
        tool = item["tool"]
        rpc, catalog = DIRECTORY[tool]
        ident = item.get("id")
        scope = thread_id, turn_id
        if (self._service_terminal or not all(scope) or params.get("threadId") != thread_id
                or params.get("turnId") != turn_id or self._service_scope not in (None, scope)
                or not isinstance(ident, str) or not ident or type(at_ns) is not int or at_ns < 0
                or item.get("type") != "mcpToolCall" or item.get("arguments") != {"server": NAMESPACE}
                or any(k not in item or item[k] is not None for k in ("appContext", "pluginId", "readOnlyHint"))):
            raise HostMetadataError("same_service_catalog_identity_not_qualified")
        self._service_scope = scope
        event = {"method": method, "params": deepcopy(params), "at_ns": at_ns}
        if method == "item/started":
            if (ident in self._service_starts or ident in self._service_done or item.get("status") != "inProgress"
                    or any(k not in item or item[k] is not None for k in ("result", "error", "durationMs"))):
                raise HostMetadataError("same_service_catalog_start_not_qualified")
            self._service_starts[ident] = (tool, at_ns)
        else:
            if (ident not in self._service_starts or self._service_starts[ident][0] != tool
                    or at_ns < self._service_starts[ident][1] or type(item.get("durationMs")) is not int
                    or item["durationMs"] < 0):
                raise HostMetadataError("same_service_catalog_completion_not_bound")
            if item.get("status") == "completed" and "error" in item and item["error"] is None:
                _empty_catalog(item.get("result"), catalog)
                category = "empty"
            elif item.get("status") == "failed" and "result" in item and item["result"] is None:
                text = f"{rpc} failed: {rpc} failed for `{NAMESPACE}`: Mcp error: -32601: Method not found: {rpc}"
                if item.get("error") != {"message": text}:
                    raise HostMetadataError("same_service_catalog_unexpected_error")
                category = "method_not_found"
            else:
                raise HostMetadataError("same_service_catalog_result_not_qualified")
            eligible = [(key, pair) for key, pair in provider_metadata(self._wire).items()
                        if key not in self._prior and key not in self._service_used and pair["method"] == rpc
                        and pair["category"] == category]
            if len(eligible) != 1:
                raise HostMetadataError("same_service_catalog_provider_reply_not_unique")
            key, event["native_pair"] = eligible[0]
            event["category"] = category
            self._service_used.add(key)
            del self._service_starts[ident]
            self._service_done.add(ident)
        self._service_events.append(event)
        return True

    def require_complete(self):
        super().require_complete()
        if self._service_starts:
            raise HostMetadataError("same_service_catalog_pending_at_terminal")
        self._service_terminal = True

    def receipt(self):
        return {**super().receipt(), "same_service_catalog": {"rule": ACTIVE_RULE,
            "events": list(self._service_events), "pending": sorted(self._service_starts),
            "completed": len(self._service_done), "terminal_checked": self._service_terminal}}


def archived_guard_controls():
    """Replay the genuine 027 App events and their exact raw downstream frames."""
    wire = RAW_S03/"service_wire"
    rows = []
    clocks = [row for row, _ in raw_rows(RAW_S03/"app_protocol/RX_TIMES.jsonl")]
    received = [row for row, _ in raw_rows(RAW_S03/"app_protocol/RX.jsonl")]
    for row, stamp in zip(received, clocks, strict=True):
        data = row.get("params") or {}
        item = data.get("item") or {}
        if item.get("server") == NAMESPACE and item.get("tool") in DIRECTORY:
            rows.append((row["method"], data, stamp["at_ns"]))
    if len(rows) != 4:
        raise HostMetadataError("expected_two_real_027_catalog_pairs")
    # The other closed provider process served only the initial App inventory.
    prior = {key for key, pair in provider_metadata(wire).items()
             if not any(frame["request"].get("method") == "tools/call"
                        for frame in ({"request": r} for r, _ in raw_rows(Path(pair["inbound"]["path"]))))}
    scope = rows[0][1]["threadId"], rows[0][1]["turnId"]

    def fresh():
        guard = SameServiceCatalogGuard(wire)
        guard._prior = prior.copy()
        return guard

    guard = fresh()
    witnessed = [guard.consume(method, data, *scope, timestamp) for method, data, timestamp in rows]
    if not all(witnessed):
        raise HostMetadataError("archived_027_catalog_not_classified")
    guard.require_complete()
    first, second = rows[:2]
    changed = deepcopy(first[1])
    changed["item"]["server"] = FOREIGN
    changed["item"]["arguments"]["server"] = FOREIGN
    if fresh().consume(first[0], changed, *scope, first[2]):
        raise HostMetadataError("foreign_metadata_was_admitted")

    def refused(change):
        test = fresh()
        test.consume(first[0], first[1], *scope, first[2])
        payload = deepcopy(second[1])
        change(payload)
        try:
            test.consume(second[0], payload, *scope, second[2])
        except HostMetadataError as error:
            return str(error)
        raise HostMetadataError("mutated_metadata_was_admitted")

    stale = refused(lambda p: p.update(turnId="unbound-turn"))
    wrong_error = refused(lambda p: p["item"].update(error={"message": "Permission denied"}))
    wrong_target = refused(lambda p: p["item"].update(arguments={"server": FOREIGN}))
    return {"archived_actual": guard.receipt(), "foreign_not_admitted": True,
            "wrong_turn_refusal": stale, "other_error_refusal": wrong_error, "wrong_target_refusal": wrong_target}
