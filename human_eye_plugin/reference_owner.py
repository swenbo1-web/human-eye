"""Optional owner entry for a fresh R3-style session and snapshot-only studies.

The trusted owner supplies a verified kit, paths, pins, ports and any pair.
Only a half-open image box is a user input. No new scene tool or file-reading
RPC is registered. Never bind these keyword arguments to a public request.
"""
import json
from hashlib import sha256
from pathlib import Path
import time

from ._strip_geometry import require
from .reference_neighbourhood import analyse_current, review_summary
from .reference_surface_plan import MAX_BEND_DEG, study_registered_surface, compact_study
from .registered_strip import _read
from .runtime_identity import runtime_identity


def _save_once(path, body):
    with path.open("xb") as stream:
        stream.write(json.dumps(body, allow_nan=False, sort_keys=True,
                                separators=(",", ":")).encode("ascii"))


def review_region(*, owner_session, binding_pin, workspace, host_port, region_xyxy_px,
                  include_profile=False, paired=None, session_id=None, include_numbers=False):
    """Call the ordinary R3 workflow once. Optional history is downstream of current lock.

    paired is a private dict with registration, intent, scope and scope_sha256.
    Set include_numbers on the trusted owner only. Return just 'numbers' to
    the agent for a ticket-free snapshot, never the private input parameters.
    The caller owns the Blender process and must close its own private session.
    """
    require(type(include_numbers) is bool, "invalid_numbers_option")
    root = Path(workspace)
    require(type(include_profile) is bool and root.is_absolute()
            and root.resolve(strict=True) == root, "private_workspace")
    for child in ("CONTEXT.json", "STUDY.json", "REGION.json"):
        require(not (root/child).exists() and not (root/child).is_symlink(), "fresh_workspace_required")
    method = json.loads(_read(binding_pin))
    installation = json.loads(_read(method["installation"]))
    identity = runtime_identity()
    require(identity["source_kind"] == "installed_distribution"
            and identity["distribution_version"] == installation["version"]
            and identity["source_sha256"] == installation["source_sha256"]
            and Path(__file__).resolve().parents[1] == Path(installation["installation"]).resolve(strict=True),
            "wrong_runtime")
    current = json.loads(_read(method["registration"]))["current"]
    started = time.perf_counter()
    measured = owner_session.review(binding_pin=binding_pin, workspace=root, host_port=host_port,
                                   region_xyxy_px=region_xyxy_px, include_profile=include_profile,
                                   session_id=session_id)
    observed = time.perf_counter()
    raw = (root/"PROFILE.json").read_bytes()
    require(json.loads(raw) == measured, "profile_changed")
    m4 = root/"m4_actual"
    stdout = json.loads((m4/"OWNER_STDOUT.json").read_bytes())
    records = {}
    for kind in ("observation", "live", "seal"):
        require(Path(stdout[kind]["path"]) == m4/(kind.upper()+".json"), "unexpected_receipt")
        records[kind] = _read(stdout[kind])
    seal = json.loads(records["seal"])
    live = json.loads(records["live"])
    obs = json.loads(records["observation"])
    require(seal["method"] == binding_pin and seal["registration"] == method["registration"]
            and all(seal[k] == stdout[k] for k in ("observation", "live"))
            and live["host_port"] == host_port and obs["current"] == current
            and live["selection"] == obs["request"]["region_xyxy_px"] == region_xyxy_px,
            "different_receipt")
    calls = json.loads((root/"M6.json").read_bytes())["calls"]
    confirmed = measured["status"] == "confirmed_current_point"
    if confirmed:
        require(calls == (10 if include_profile else 2)
                and ("profile" in measured) == include_profile, "incomplete_measurement")
    if obs["status"] == "unknown":
        require(not confirmed and calls == 0, "unexpected_fallback")
    snapshot = dict(profile=raw, profile_sha256=sha256(raw).hexdigest(),
                    observation=records["observation"], live=records["live"],
                    live_sha256=stdout["live"]["sha256"], region_xyxy_px=region_xyxy_px,
                    binding_sha256=live["binding_sha256"],
                    native=_read(current["native"], 8_000_000) if confirmed else None)
    context = analyse_current(**snapshot)
    _save_once(root/"CONTEXT.json", context)
    measured_context = time.perf_counter()
    reply = dict(schema="m6.review_region.v1", read_only=True, geometry_edit_authorized=False,
                 writes=0, current=review_summary(context), reference=None,
                 calls={"m4": live["tool_calls"], "m6": calls},
                 host_seconds=observed-started, context_seconds=measured_context-observed)
    study = None
    if paired is not None and context["stations"]:
        require(type(paired) is dict and
                set(paired) == {"registration", "intent", "scope", "scope_sha256"}, "bad_pair")
        study = study_registered_surface(snapshot=snapshot, deadline=time.perf_counter()+25.,
                                         include_numbers=include_numbers, **paired)
        _save_once(root/"STUDY.json", study)
        reply.update(reference=compact_study(study), study_seconds=time.perf_counter()-measured_context)
    if include_numbers:
        from .reference_numbers import _surface_numbers
        reply["numbers"] = _surface_numbers(json.loads(raw), obs, context, study, MAX_BEND_DEG)
    require(not (root/"STATE.json").exists() and not any((root/"delivery").iterdir()), "unexpected_write")
    _save_once(root/"REGION.json", reply)
    return reply
