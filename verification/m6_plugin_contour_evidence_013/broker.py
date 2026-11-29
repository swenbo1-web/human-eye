"""013 owned A/B broker with shared RGBA and distinct read or edit experiments."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
EDGE = HERE.parent / "m6_plugin_contour_edge_012"
sys.path.insert(0, str(EDGE))
from broker_route import OLD, ScopedBroker, compact_candidate, source_binding, visibility
from broker import serve

READS = frozenset({"blender_reference", "blender_scene", "blender_compute"})
WRITES = frozenset({"blender_apply", "blender_deliver"})
CONTOUR = "find_reference_contour"
MODES = ("read_only", "edit")
OLD.BACKEND = HERE / "broker_native.py"
OLD.NUMERICAL = HERE / "numeric.py"


def exposed(mode, arm):
    if mode not in MODES or arm not in ("A", "B"):
        raise ValueError("fixed_trial_mode_and_arm_required")
    return READS | (WRITES if mode == "edit" else set()) | ({CONTOUR} if arm == "B" else set())


def specs(tools, mode, arm):
    eligible = exposed(mode, arm)
    result = [deepcopy(tool) for tool in tools if tool["name"] in eligible]
    for tool in result:
        if tool["name"] == "blender_compute":
            tool["description"] = (
                "Run bounded numeric Python on one visible current Blender mesh. "
                "V and faces contain world vertices and triangle index rows; source_ids are native indices. "
                "image_cameras and read_image_pixels('reference' or 'current') expose registered RGB views. "
                "read_image_rgba adds the original alpha channel for the same views."
            )
            if mode == "edit":
                tool["description"] += (
                    " save_edit(ids, xyz, mode='positions_world' or 'displacements_world') stages "
                    "a bounded optional proposal for a separate authorized apply."
                )
        if tool["name"] == CONTOUR:
            tool["description"] = (
                "Inspect the shoulder or sleeve against the registered whole-character reference. "
                "The first read gives a current source-bound visible finding and compact contact evidence or its unknown reason. "
                "Pass the returned evidence_ref to inspect local pixels and native face witnesses. "
                "Pass include_images=true with the reference to receive local before-view crops."
            )
            if mode == "edit":
                tool["description"] += " May return a staged proposal when validated by the contact check."
    return result


def compact_contact(observed):
    source = observed.get("contact_summary") or {}
    return {key: source[key] for key in (
        "decision", "selected_fraction", "full_new_contacts", "chosen_new_contacts", "reason", "proposed_m_max"
    ) if key in source}


class EvidenceBroker(ScopedBroker):
    def __init__(self, config):
        self.mode = config["mode"]
        arm = config["arm"]
        self.scope_pin = config["input_blend"]
        allowed = exposed(self.mode, arm)
        self.configure_tools(arm)
        super().__init__(config)
        if set(self.by_name) != allowed:
            raise RuntimeError("actual_013_tool_set_mismatch")
        OLD.save(self.root / "NATIVE_SCOPE.json", {"mode": self.mode, "input_blend": self.input_ref})
        os.environ["HUMAN_EYE_CONTOUR013_OWNED_MODE"] = self.mode

    def configure_tools(self, arm):
        old_contour = OLD.CONTOUR
        common_and_candidate = specs([*OLD.TOOLS, old_contour], self.mode, arm)
        OLD.TOOLS = [tool for tool in common_and_candidate if tool["name"] != CONTOUR]
        if arm == "B":
            OLD.CONTOUR, = [tool for tool in common_and_candidate if tool["name"] == CONTOUR]

    def apply(self, token, op):
        if self.mode != "edit":
            raise PermissionError("read_only_blend_write_denied")
        return super().apply(token, op)

    def deliver(self):
        if self.mode != "edit":
            raise PermissionError("read_only_blend_write_denied")
        return super().deliver()

    def call(self, name, args):
        if self.mode == "read_only" and name in WRITES:
            raise PermissionError("read_only_blend_write_denied")
        return super().call(name, args)

    def contour_first(self):
        self.ensure_current()
        if self.contour is None:
            job, observed = self.native("contour", reference=str(self.reference))
            info = source_binding(observed)
            opaque = "contour-" + sha256(OLD.pack({
                "owner": info, "observed": OLD.identity(job / "BLENDER_RESULT.json")["sha256"]
            })).hexdigest()[:24]
            path = job / "PROPOSAL.json"
            if self.mode == "read_only" and path.exists():
                raise RuntimeError("read_only_backend_must_not_stage_an_edit_proposal")
            proposal = self.register(path, observed["mesh"]) if path.is_file() else None
            self.contour = {"token": opaque, "observed": observed, "proposal": proposal}
        item = self.contour
        observed = item["observed"]
        brief = {"status": observed["status"], "reason": observed["reason"], "source": source_binding(observed),
                 "evidence_ref": item["token"], "visibility": visibility(observed, rows=False),
                 "candidate_count": len(observed.get("top_candidates", [])),
                 "contact": compact_contact(observed)}
        if item["proposal"]:
            brief["proposal"] = item["proposal"]
        if focus := observed.get("focus"):
            witnesses = focus["witnesses"]
            brief["focus"] = {key: value for key, value in focus.items() if key in (
                "side", "direction", "window", "peak_px", "editable_vertex_count"
            )}
            brief["focus"].update(native_witness_count=len(witnesses),
                                  source_triangles_with_witnesses=len({w["source_triangle"] for w in witnesses}))
        if rows := observed.get("top_candidates"):
            brief["ranked_candidate_regions"] = [compact_candidate(row) for row in rows]
        return brief, []

    def contour_detail(self, token, with_images):
        body, images = super().contour_detail(token, with_images)
        body["contact"] = compact_contact(self.contour["observed"])
        return body, images


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    config = OLD.read(parser.parse_args().config)
    if config.get("profile", "isolated") != "isolated":
        raise ValueError("fixed_connection_scope_required")
    scope = Path(config["root"]).resolve(strict=True)
    instance = scope / "instances" / str(os.getpid())
    instance.mkdir(parents=True, exist_ok=False)
    OLD.save(instance / "INSTANCE.json", {"pid": os.getpid(), "custody": scope.name, "started_ns": perf_counter_ns()})
    engine = EvidenceBroker({**config, "root": str(instance)})
    serve(engine, instance, "isolated", OLD.pack, OLD.save, scope)


if __name__ == "__main__":
    main()
