"""Bind finite-face transition tests to the actual Blender sample records."""

from time import perf_counter_ns

import numpy as np

from . import posed_garment_contact_native as contact
from . import posed_garment_repair_conditioned as conditioned
from . import posed_garment_repair_minimum as finite
from . import posed_garment_repair_transition as transition
from .local_refine_native import guard_deadline


def acquire(spec, baseline, sample, roles, proposal, report):
    units = spec["posed_garment_contact"]["units_m"]
    reserved = spec["posed_garment_contact"]["repair"]["reserved_frames"]
    rows = {transition.tick(row["frame"]): row for row in baseline}
    tested = {}
    inspected = []
    report["finite_source_samples"] = inspected
    began = perf_counter_ns()

    def checkpoint(_stage):
        guard_deadline(spec)

    def read(index):
        if index in tested:
            return tested[index]["state"]
        row = rows.get(index)
        if row is None:
            frame = transition.frame_at(index)
            contact.require(frame not in reserved, "transition_probe_hits_reserved_pose")
            row = rows[index] = sample(frame)
        evidence = finite.classify(row, units, checkpoint=checkpoint)
        tested[index] = evidence
        inspected.append({"frame": row["frame"], "pose_sha256": row["pose_sha256"],
                          "elapsed_ns": row["elapsed_ns"], **evidence})
        contact.require(evidence["state"] != transition.REFUSAL, "transition_source_classification_unverified")
        return evidence["state"]

    bracket = transition.bracket_rows([row["frame"] for row in baseline], read)
    report["native_contact_brackets"] = bracket
    report["phase_pose_capture_ns"] = perf_counter_ns() - began
    contact.require(len(proposal["displacements"]) == 1, "transition_requires_one_supported_cloth_vertex")
    vertex, delta = next(iter(proposal["displacements"].items()))
    minima, knots, active = [], [], []
    report["finite_dose_observations"] = minima
    for index in sorted(rows):
        row = rows[index]
        evidence = tested[index]
        weight = 0.
        if evidence["state"] == transition.CONTACT:
            world_delta = row["evaluated_world_from_native"][vertex] @ np.asarray(delta, dtype=np.float64)
            transform = row["meshes"]["sleeve"]["matrix"][:3, :3]
            local_delta = np.linalg.solve(transform, world_delta)
            proof = finite.minimum_pose({**row, "finite_relation": evidence}, roles, vertex, local_delta, units,
                                        checkpoint=checkpoint)
            minima.append({"frame": row["frame"], "vertex": vertex, "pose_sha256": row["pose_sha256"], **proof})
            weight = proof.get("weight")
            contact.require(type(weight) in (float, int) and 0. < weight <= 1.,
                            "transition_minimum_dose_unverified_" + str(proof.get("reason", "no_certified_clear_pose")))
        knots.append((row["frame"], weight))
        active.append({**row, "finite_source": evidence})
    contact.require(knots[0][1] == 0. and knots[-1][1] == 0.
                    and not any(conditioned.weight_at(knots, f) for f in reserved),
                    "transition_dose_incidental_protected_pose")
    report["phase_finite_dose_ns"] = perf_counter_ns() - began - report["phase_pose_capture_ns"]
    return active, knots, bracket


def verify_relation(spec, source, observed, roles, vertex):
    expected = source["finite_source"]
    if expected["state"] != transition.CONTACT:
        return {"observed": "unchanged", "before_state": expected["state"],
                "passes": source["pose_sha256"] == observed["pose_sha256"]}
    units = spec["posed_garment_contact"]["units_m"]
    proof = finite.verify_pose_separation(observed, roles, vertex, units,
                                          checkpoint=lambda _stage: guard_deadline(spec))
    return {"before_state": expected["state"], **proof, "passes": proof["status"] == "certified_separation"}
