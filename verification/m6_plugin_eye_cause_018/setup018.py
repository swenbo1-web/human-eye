"""Pinned local sources and the common read-only application route for 018."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent
PRIOR = VERIFY / "m6_plugin_scene_find_local_pull_017"
sys.path.insert(0, str(PRIOR))
import runtime017 as previous
from budget import CAP, DURATION_NS, new

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018")
RUNTIME = RAW / "runtime"
CYCLE = RAW.name
PARENT = "a3a0e94bee6dd532105198c088ea4419791b708c"
CONTRACT = "31c4804f833c107f0be186e3e7f9d11771e93cc9:docs/M6_PLUGIN_EYE_CAUSE_018_TASK.md"
ACTIVATED = RAW.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer/OFFICIAL_INSTALL.json"
EDITION = "9.7.2+k049ne002mm006"
SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
SERVICE = HERE / "observe/service.py"
EYE_SERVER, MEASURE_SERVER = "eye_observation", "human_eye"
EYE_TOOL, NEAREST, HEALTH = "observe_eye_region", "human_eye_surface_nearest", "human_eye_connection_status"
MEASURE_TOOLS = (HEALTH, NEAREST)
MODEL, EFFORT = previous.MODEL, previous.EFFORT
ctl, old = previous.ctl, previous.old
need, now, read, save, pin, check = previous.need, previous.now, previous.read, previous.save, previous.pin, previous.check


def production():
    activation = read(ACTIVATED)
    arm = activation["arm"]
    binding = read(check(arm["binding"]))
    check(activation["tested_wheel"])
    identity = binding["identity"]
    need((arm["version"], arm["source_sha256"], arm["source_file_count"]) == (EDITION, SOURCE, 145)
         and identity["distribution_version"] == EDITION and identity["source_sha256"] == SOURCE,
         "Expected 006 installed source")
    site = Path(arm["site_packages"])
    prefix = arm["command_prefix"]
    need(len(binding["source_files"]) == 145 and len(prefix) == 4
         and Path(prefix[-1]).name == "target_runtime_entry.py"
         and pin(prefix[-1])["sha256"] == binding["launcher_sha256"]
         and pin(Path(prefix[-1]).with_name("installed_release.py"))["sha256"] == binding["admin_sha256"],
         "006 installed launcher or package identity differs")
    for row in binding["source_files"]:
        need(pin(site / row["path"])["sha256"] == row["sha256"], "006 installed source drift")
    return {"activation": pin(ACTIVATED), "binding": arm["binding"], "source_sha256": SOURCE,
            "version": EDITION, "entry": pin(prefix[-1]), "python": pin(prefix[0]), "command_prefix": prefix,
            "site_packages": str(site)}


def prepare_gui(assets):
    gui = ctl.load("eye_cause_018_owned_gui", ctl.GUI_SOURCE)
    gui.PRIVATE, gui.CYCLE = RUNTIME, CYCLE
    gui.ASSET_SHAS = {asset["sha256"]: "current" for asset in assets}
    return gui, gui.prepare()


def common_observation_spec(catalogs):
    a, b = (read(check(catalogs[arm])) for arm in "AB")
    for catalog in (a, b):
        need(set(catalog) == {EYE_SERVER, MEASURE_SERVER} and set(catalog[EYE_SERVER]) == {EYE_TOOL}
             and set(catalog[MEASURE_SERVER]) == set(MEASURE_TOOLS), "Unexpected visible read-only tool inventory")
    need(a[MEASURE_SERVER] == b[MEASURE_SERVER], "Released nearest route is not identical")
    first, richer = a[EYE_SERVER][EYE_TOOL], deepcopy(b[EYE_SERVER][EYE_TOOL])
    schema = richer["inputSchema"]
    intent = schema["properties"].pop("intent", None)
    need(intent and set(intent["enum"]) == {"skin_surface", "final_appearance"}
         and "intent" not in schema.get("required", []), "B intent flag missing or required")
    # The B declaration may extend the description and add an intent branch; its
    # existing parameters and name must remain byte-equivalent through the App.
    need(richer["name"] == first["name"] and schema["properties"] == first["inputSchema"]["properties"]
         and schema.get("additionalProperties") == first["inputSchema"].get("additionalProperties")
         and richer["description"].startswith(first["description"]),
         "Common observation declaration drifted")
    return {"same_read_tools": True, "same_ordinary_request_properties": True, "added_only": "intent"}


def configure(leaf, work, owner, row, official, service):
    bound = leaf / "LAUNCH_BINDING.json"
    ledger = new(leaf / "BUDGET.sqlite", row["id"], CAP)
    routes = {}

    def add(name, tools, argv, env):
        wire = leaf / (name + "_wire")
        wire.mkdir()
        config = leaf / (name + "_relay.json")
        save(config, {"server": name, "root": str(wire), "ledger": str(ledger), "cwd": str(work),
                      "downstream": argv, "environment": env})
        routes[name] = previous.command(work, config, tools)

    directory = leaf / "ordinary"
    directory.mkdir()
    target_config = directory / "CONFIG.json"
    save(target_config, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
                         "project_root": official["site_packages"], "state_file": str(directory / "STATE.json"),
                         "audit_file": str(directory / "AUDIT.jsonl"), "quad_size": 128, "max_sessions": 4,
                         "request_budget_s": 30.0, "expected_identity": {"source_sha256": SOURCE},
                         "blender": {"host": owner.host, "port": owner.port, "timeout_s": 30.0}})
    add(MEASURE_SERVER, MEASURE_TOOLS, [*official["command_prefix"], "serve", "--config", str(target_config)],
        {key: "1" for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS")})
    if service:
        evidence = leaf / "evidence"
        evidence.mkdir()
        local = evidence / "CONFIG.json"
        case = row["public"]
        registration = {key: case[key] for key in ("subject_name", "reference_subject_name", "camera", "pixels")}
        registration.update({key: case[key] for key in ("views", "cameras", "crop_xyxy", "principal_anchor") if key in case})
        check(case["reference_blend"])
        save(local, {"root": str(evidence), "input_blend": str(owner.workspace / "input.blend"),
                     "reference_blend": str(check(case["reference_blend"])), "registration": registration,
                     "host": owner.host, "port": owner.port, "blender_pid": owner.pid, "variant": row["arm"]})
        add(EYE_SERVER, [EYE_TOOL], [str(ctl.OFFICIAL_PYTHON), "-I", "-B", "-X", "utf8", str(check(service)),
                                   "--config", str(local)], {})
    save(bound, {"routes": routes, "ordinary": official, "scope": str(owner.workspace)})
    return bound, ledger
