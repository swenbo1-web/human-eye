"""Compare a clean M4 installation and the combined build, without a live host.

Run each installation in a fresh isolated interpreter. No JSON payload or
generated command is executed. Only caller-owned installation manifests are
accepted here, outside the public request boundary.
"""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZipFile


def require(value, reason):
    if not value:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def inspect_build(path):
    manifest = json.loads(path.read_bytes())
    site = Path(manifest["installation"]).resolve(strict=True)
    wheel = Path(manifest["wheel"]["path"]).resolve(strict=True)
    require(digest(wheel.read_bytes()) == manifest["wheel"]["sha256"], "changed_wheel")
    files = {row["path"]: row["sha256"] for row in manifest["members"]}
    require(len(files) == len(manifest["members"]) == manifest["installed"], "member_count")
    with ZipFile(wheel) as archive:
        runtime = {n for n in archive.namelist() if n.endswith(".py")}
        require(runtime == files.keys(), "module_coverage")
        assets = {n for n in archive.namelist() if n.startswith("human_eye_plugin/") and n not in runtime}
        for name in sorted(runtime | assets):
            local = (site/name).resolve(strict=True)
            require(local.is_relative_to(site), "outside_installation")
            payload = local.read_bytes()
            require(archive.read(name) == payload, "installation_changed")
            if name in files:
                require(digest(payload) == files[name], "source_pin")
            elif "package_data" in manifest:
                require(digest(payload) == manifest["package_data"][name], "data_pin")

    sys.path.insert(0, str(site))
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost
    from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer
    from human_eye_plugin.runtime_identity import runtime_identity, check_source_drift

    identity = runtime_identity()
    require(identity["source_kind"] == "installed_distribution"
            and identity["source_sha256"] == manifest["source_sha256"]
            and identity["distribution_version"] == manifest["version"]
            and check_source_drift()["compatible"], "wrong_installation")
    modes = dict(default={}, scoped=dict(source_region_measurement=True),
                 spatial=dict(spatial_task_only=True), evidence=dict(region_task_evidence=True))
    catalogs = {}
    for label, args in modes.items():
        server = LiveSpatialMCPServer(SimpleNamespace(), default_session_id="catalog-check", **args)
        result = server.handle_jsonrpc_message(
            dict(jsonrpc="2.0", id=1, method="tools/list", params={}))["result"]["tools"]
        names = [tool["name"] for tool in result]
        require("human_eye_local_refine" not in names and "human_eye_regional_modeling" not in names,
                "unexpected_default_tool")
        catalogs[label] = dict(names=names, sha256=digest(encoded(result)))
    require(len(catalogs["default"]["names"]) == 6, "ordinary_count")
    host = BlenderMCPHost(site)
    require(getattr(host, "_local_refine_bundle", None) is None, "editor_bootstrap")
    params = dict(native_frame_id="a"*32, pixel=dict(row=7, column=11), deadline_ns=123456789)
    probes = dict(capture={}, capture_evidence={},
                  apply=dict(action=dict(focal_id="example", translation=[0, 0, .0005]),
                             expected_revision="r1", expected_fingerprint="f"*64),
                  capture_registered_strip_state=dict(document_path_sha256="b"*64, deadline_ns=123456789),
                  render_native_appearance=dict(deadline_ns=123456789),
                  render_native_context=params, pick_native_appearance=params,
                  render_native_oblique=dict(**params, camera_axes=[[1, 0, 0], [0, 1, 0], [0, 0, 1]], source={}))
    bodies = {}
    for mode in ("cold", "warm"):
        # Only compare template generation. No host request is sent.
        host._resident_ready = mode == "warm"
        setup = "\n".join(host._resident_setup())
        bodies[mode] = {}
        for command, args in probes.items():
            code = host._code(command, args, "b"*32)
            require(code.count(setup) == 1, "unexpected_template_layout")
            # The installed path, host image and its digest necessarily differ.
            command_body = code.replace(setup, "<resident_setup>")
            bodies[mode][command] = digest(command_body.encode())
    return dict(source=identity["source_sha256"], files=files, assets=sorted(assets),
                catalogs=catalogs, bodies=bodies)


def compare(first, second):
    def probe(path):
        result = subprocess.check_output([sys.executable, "-IB", str(Path(__file__).resolve()),
                                          "--inspect", str(path)], timeout=60)
        return json.loads(result)

    a, b = probe(first), probe(second)
    require(a["catalogs"] == b["catalogs"], "changed_ordinary_catalog")
    require(a["bodies"] == b["bodies"], "changed_command_body")
    require(set(a["files"]) <= set(b["files"]), "missing_M4_module")
    different = sorted(k for k, v in a["files"].items() if b["files"][k] != v)
    connectors = ["blender_host", "blender_mcp_host", "live_service", "live_spatial_mcp"]
    require(different == ["human_eye_plugin/"+name+".py" for name in connectors], "unrelated_module_change")
    require(set(a["assets"]) <= set(b["assets"]) and "human_eye_plugin/local_refine_skill.md" in b["assets"],
            "incomplete_distribution")
    return dict(m4_source=a["source"], combined_source=b["source"], m4_count=len(a["files"]),
                combined_count=len(b["files"]), unchanged=len(a["files"])-len(different),
                modified=different, assets=b["assets"], catalogs=b["catalogs"],
                templates=b["bodies"], commands_dispatched=0)


if __name__ == "__main__":
    require(sys.flags.isolated and sys.dont_write_bytecode, "use_python_-IB")
    require(len(sys.argv) == 3, "expected_M4_and_combined_INSTALL")
    result = (inspect_build(Path(sys.argv[2])) if sys.argv[1] == "--inspect"
              else compare(Path(sys.argv[1]), Path(sys.argv[2])))
    print(encoded(result).decode("ascii"))
