"""Experiment-only exposure of the installed 049 nearest surface alias."""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "m6_r3_nearest_answer_002" / "consumer" / "relay.py"
_spec = importlib.util.spec_from_file_location("_fixed_002_scene_relay", BASE)
upstream = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(upstream)

SOURCE_SHA = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
ALIAS = "human_eye_surface_nearest"
OBSERVE = upstream.OBSERVE
TOOLS = upstream.TOOLS
CELL_SESSION = "current-scene"


def installed_schema(arm):
    upstream.need(arm["source_sha256"] == SOURCE_SHA, "both variants require the official 049")
    binding = upstream.read(upstream.check(arm["binding"]))
    files = {row["path"]: row["sha256"] for row in binding["source_files"]}
    site = Path(arm["site_packages"]).resolve()
    sys.path.insert(0, str(site))
    import human_eye_plugin.live_spatial_mcp as product

    definitions = (product, sys.modules[product.validate_query.__module__])
    sources = {}
    for module in definitions:
        path = Path(module.__file__).resolve()
        relative = path.relative_to(site).as_posix()
        identity = upstream.pin(path)
        upstream.need(files.get(relative) == identity["sha256"], "installed alias source file changed")
        sources[relative] = identity
    definition, = [tool for tool in product.SPATIAL_TASK_TOOLS_SCHEMA if tool["name"] == ALIAS]
    upstream.need(definition["annotations"] == {
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False,
    }, "alias scope changed")
    return product, deepcopy(definition), sources


class VariantRelay(upstream.Relay):
    def __init__(self, config):
        super().__init__(config)
        self.variant = config["variant"]
        upstream.need(self.variant in {"A", "B"}, "unknown experiment variant")
        upstream.need(config["installed"]["source_sha256"] == SOURCE_SHA, "official 049 required")
        # Each relay has a separate private production receiver and state files.
        # Use the same logical session throughout that receiver for either arm.
        self.mcp049, self.definition, self.definition_sources = installed_schema(config["installed"])

    def ordinary(self, request, folder):
        if request.get("method") == "tools/call":
            params = request.get("params", {})
            if params.get("name") == OBSERVE:
                arguments = params.get("arguments", {})
                try:
                    self.mcp049._validate_arguments(OBSERVE, arguments)
                except (TypeError, ValueError):
                    # Let the ordinary receiver reject the original malformed
                    # arguments. The relay does not repair them.
                    return super().ordinary(request, folder)
                upstream.save(folder / "SESSION_BINDING.json", {
                    "model_or_mapped_session": arguments.get("session_id"),
                    "bound_production_session": CELL_SESSION,
                })
                bound = {**arguments, "session_id": CELL_SESSION}
                request = {**request, "params": {**params, "arguments": bound}}
        return super().ordinary(request, folder)

    def handle(self, request, folder):
        method = request.get("method")
        if method == "tools/list" and self.variant == "B":
            listed, timing = super().handle(request, folder)
            tools = [*listed["tools"], deepcopy(self.definition)]
            if not (self.folder / "ALIAS_DEFINITION.json").exists():
                upstream.save(self.folder / "ALIAS_DEFINITION.json", {
                    "descriptor": self.definition, "source_files": self.definition_sources,
                })
            return {"tools": tools}, timing
        if method == "tools/call" and self.variant == "B":
            params = request.get("params", {})
            if params.get("name") == ALIAS:
                return self.alias(request, params.get("arguments", {}), folder)
        return super().handle(request, folder)

    def alias(self, request, arguments, folder):
        begin = self.base / "FIRST_PROMPT_MARK.json"
        if not begin.is_file() or not upstream.spend(self.base, upstream.read(begin)["deadline_ns"], self.config["tool_cap"]):
            return upstream.public_failure("That current-scene read is unavailable in this session."), None
        try:
            self.mcp049._validate_arguments(ALIAS, arguments)
        except (TypeError, ValueError) as exc:
            upstream.save(folder / "ALIAS_VALIDATION.json", {
                "valid": False, "error_type": type(exc).__name__, "error": str(exc),
                "downstream_called": False,
            })
            return upstream.public_failure("The current scene could not supply that read. Check the query and object names."), None
        query = self.mcp049._surface_nearest_task_query(arguments)
        # The installed dedicated dispatch supplies its default session after
        # validating the alias. The ordinary public endpoint requires it up front.
        mapped = {**request, "params": {"name": OBSERVE, "arguments": {
            "query": query, "include_image": False, "session_id": CELL_SESSION,
        }}}
        upstream.save(folder / "ALIAS_VALIDATION.json", {
            "valid": True, "query": query, "ordinary_tool": OBSERVE,
        })
        reply, timing = self.ordinary(mapped, folder)
        return upstream.tool_result(reply.get("result", {"isError": True})), timing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    relay = VariantRelay(upstream.read(parser.parse_args().config))
    try:
        relay.run()
    finally:
        relay.close()


if __name__ == "__main__":
    main()

