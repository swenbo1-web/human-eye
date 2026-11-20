"""Measure the fixed S/U crossing using only captured images and readbacks."""

import hashlib
from pathlib import Path

import numpy as np

from fast_png import read_png_rgb


HERE = Path(__file__).resolve().parent
STATES = ("AA", "AB", "BA", "BB")


def image_bytes(ref):
    path = (HERE / ref["path"]).resolve()
    raw = path.read_bytes()
    if len(raw) != ref["bytes"] or hashlib.sha256(raw).hexdigest() != ref["sha256"]:
        raise ValueError(f"sealed_image_identity_mismatch: {path}")
    return raw


def views_by_role(rows):
    views = {row["role"]: row for row in rows}
    if len(rows) != 2 or len(views) != 2:
        raise ValueError("two_distinct_fitting_views_required")
    return views


def exact_rgb(row):
    rgb = read_png_rgb(image_bytes(row["image"]))
    width, height = row["camera"]["specification"]["resolution"]
    if row["role"] != row["camera"]["specification"]["name"] or rgb.shape != (height, width, 3):
        raise ValueError(f"ranked_raster_does_not_match_its_frozen_camera: {row['role']}")
    digest = hashlib.sha256(rgb.tobytes()).hexdigest()
    if row.get("rgb_SHA256", digest) != digest:
        raise ValueError(f"ranked_raster_does_not_match_declared_RGB_hash: {row['role']}")
    if row.get("samples", rgb.size) != rgb.size:
        raise ValueError(f"ranked_raster_does_not_match_declared_sample_count: {row['role']}")
    return rgb.astype(np.int16), digest


def score_table(sums, samples):
    aa, ab, ba, bb = (sums[state] for state in STATES)
    by_s = {"S_A": ab - aa, "S_B": bb - ba}
    by_u = {"U_A": ba - aa, "U_B": bb - ab}
    return dict(samples=samples, absolute_sums=sums, U_B_minus_U_A_by_S=by_s,
                S_B_minus_S_A_by_U=by_u, interaction=by_s["S_B"] - by_s["S_A"])


def compare_endpoint(original, restored, original_digest, restored_digest, reference, restored_sad):
    difference = np.abs(restored - original)
    original_sad = int(np.abs(original - reference).sum(dtype=np.int64))
    return dict(
        exact_RGB_bytes=bool(np.array_equal(original, restored)),
        original_RGB_sha256=original_digest, reproduced_RGB_sha256=restored_digest,
        changed_pixels=int(np.count_nonzero(np.any(difference != 0, axis=2))),
        changed_scalar_samples=int(np.count_nonzero(difference)),
        maximum_channel_absolute_difference=int(difference.max()),
        summed_absolute_RGB_difference=int(difference.sum(dtype=np.int64)),
        original_absolute_sum_vs_reference=original_sad, reproduced_absolute_sum_vs_reference=restored_sad,
        reproduced_minus_original_absolute_sum=restored_sad - original_sad,
    )


def score(rendered, references, endpoint_images):
    """Compute integer whole-raster numbers with fixed S as rows and fixed U as columns."""
    if set(rendered) != set(STATES):
        raise ValueError("cross_requires_AA_AB_BA_BB")
    if set(endpoint_images) == {"A", "B"}:
        endpoint_images = {"AA": endpoint_images["A"], "BB": endpoint_images["B"]}
    if set(endpoint_images) != {"AA", "BB"}:
        raise ValueError("reproduction_requires_original_A_and_B")
    reference_views = views_by_role(references)
    candidate_views = {state: views_by_role(rendered[state]) for state in STATES}
    original_views = {state: views_by_role(rows) for state, rows in endpoint_images.items()}
    all_views = [*candidate_views.values(), *original_views.values()]
    if any(views.keys() != reference_views.keys() for views in all_views):
        raise ValueError("ranked_and_original_rasters_must_use_the_two_frozen_roles")

    per_view = {}
    endpoints = {state: {} for state in original_views}
    for role, reference_row in reference_views.items():
        if any(views[role]["camera"] != reference_row["camera"] for views in all_views):
            raise ValueError(f"ranked_or_original_camera_changed: {role}")
        reference, _ = exact_rgb(reference_row)
        sums = {}
        for state, views in candidate_views.items():
            restored, restored_digest = exact_rgb(views[role])
            sums[state] = int(np.abs(restored - reference).sum(dtype=np.int64))
            if state in original_views:
                original, original_digest = exact_rgb(original_views[state][role])
                endpoints[state][role] = compare_endpoint(
                    original, restored, original_digest, restored_digest, reference, sums[state])
        per_view[role] = score_table(sums, int(reference.size))

    endpoint_check = {}
    for state, rows in endpoints.items():
        endpoint_check[state] = dict(
            views=rows, exact_RGB_bytes=all(row["exact_RGB_bytes"] for row in rows.values()),
            original_absolute_sum_vs_reference=sum(row["original_absolute_sum_vs_reference"] for row in rows.values()),
            reproduced_absolute_sum_vs_reference=sum(row["reproduced_absolute_sum_vs_reference"] for row in rows.values()),
            reproduced_minus_original_absolute_sum=sum(row["reproduced_minus_original_absolute_sum"] for row in rows.values()),
        )
    endpoint_check["pass"] = all(endpoint_check[state]["exact_RGB_bytes"] for state in endpoints)
    totals = {state: sum(row["absolute_sums"][state] for row in per_view.values()) for state in STATES}
    return dict(
        per_view=per_view, combined=score_table(totals, sum(row["samples"] for row in per_view.values())),
        endpoint_reproduction=endpoint_check,
        signs=dict(positive="Absolute reference error increases when taking B for the switched block.",
                   zero="The switched block produces no difference in this score.",
                   negative="Absolute reference error decreases when taking B for the switched block.",
                   interaction="U_B minus U_A at S_B, minus U_B minus U_A at S_A."),
    )


def vector_summary(values):
    finite = values[np.isfinite(values)]
    return dict(samples=int(values.size), finite_samples=int(finite.size),
                p95=float(np.quantile(finite, 0.95)) if finite.size else None,
                maximum=float(finite.max()) if finite.size else None)


def angles(first, second):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(first, second), axis=1),
                                 np.einsum("ij,ij->i", first, second)))


def measures(vertices, edges, faces):
    edge_lengths = np.linalg.norm(vertices[edges[:, 1]] - vertices[edges[:, 0]], axis=1)
    cross = np.cross(vertices[faces[:, 1]] - vertices[faces[:, 0]],
                     vertices[faces[:, 2]] - vertices[faces[:, 0]])
    norms = np.linalg.norm(cross, axis=1)
    normals = np.divide(cross, norms[:, None], out=np.full_like(cross, np.nan), where=norms[:, None] > 0)
    return edge_lengths, normals


def seam_metrics(initial, A, B, AB, BA, S, U):
    """Summarize seam geometry on the unchanged actual triangulation, without a new gate."""
    states = {"initial": initial, "AA": A, "AB": AB, "BA": BA, "BB": B}
    faces = initial["faces"]
    source_ids = initial["source_ids"]
    count = len(source_ids)
    if not np.array_equal(source_ids, np.arange(count)) or not len(faces):
        raise ValueError("seam_metrics_require_nonempty_faces_and_contiguous_source_rows")
    for record in states.values():
        vertices = record["vertices_world"]
        if (vertices.shape != (count, 3) or not np.isfinite(vertices).all()
                or not np.array_equal(record["faces"], faces)
                or not np.array_equal(record["source_ids"], source_ids)):
            raise ValueError("seam_states_must_share_finite_world_coordinates_and_fixed_topology")
    S, U = np.asarray(S), np.asarray(U)
    joined = np.concatenate((S, U))
    if (joined.ndim != 1 or not np.issubdtype(joined.dtype, np.integer)
            or not len(S) or not len(U) or len(np.unique(joined)) != len(joined)
            or not np.isin(joined, source_ids).all()):
        raise ValueError("seam_requires_two_nonempty_disjoint_source_sets")
    partition = np.zeros(count, dtype=np.uint8)
    partition[S], partition[U] = 1, 2
    oriented_edges = np.stack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]), axis=1).reshape(-1, 2)
    edges, inverse, incident_counts = np.unique(np.sort(oriented_edges, axis=1), axis=0,
                                                return_inverse=True, return_counts=True)
    face_ids = np.repeat(np.arange(len(faces)), 3)
    incident_faces = face_ids[np.argsort(inverse, kind="stable")]
    edge_face_offsets = np.cumsum(incident_counts) - incident_counts
    sides = partition[edges]
    selected = {
        "S_U": (sides.min(axis=1) == 1) & (sides.max(axis=1) == 2),
        "I_outside": (sides == 0).sum(axis=1) == 1,
        "S_incident": (sides == 1).any(axis=1),
    }
    metrics = {state: measures(record["vertices_world"], edges, faces) for state, record in states.items()}
    groups = {}
    for name, mask in selected.items():
        face_scope = np.unique(face_ids[mask[inverse]])
        pair_offsets = edge_face_offsets[mask & (incident_counts == 2)]
        left, right = incident_faces[pair_offsets], incident_faces[pair_offsets + 1]
        by_state = {}
        computed = {}
        for state, (lengths, normals) in metrics.items():
            dihedral = angles(normals[left], normals[right])
            computed[state] = (lengths[mask], normals[face_scope], dihedral)
        for state, (lengths, normals, dihedral) in computed.items():
            entry = dict(edge_length_world=vector_summary(lengths),
                         incident_edge_dihedral_degrees=vector_summary(dihedral))
            if state != "initial":
                comparators = ("initial", "AA", "BB") if state in ("AB", "BA") else ("initial",)
                comparisons = {}
                for ref in comparators:
                    base_lengths, base_normals, base_dihedral = computed[ref]
                    length_difference = np.abs(lengths - base_lengths)
                    relative_difference = np.divide(length_difference, base_lengths,
                        out=np.full_like(length_difference, np.nan), where=base_lengths > 0)
                    comparisons[ref] = dict(
                        absolute_edge_length_change_world=vector_summary(length_difference),
                        absolute_relative_edge_length_change=vector_summary(relative_difference),
                        incident_face_normal_rotation_degrees=vector_summary(angles(base_normals, normals)),
                        absolute_dihedral_change_degrees=vector_summary(np.abs(dihedral - base_dihedral)),
                    )
                entry["compared_with"] = comparisons
            by_state[state] = entry
        groups[name] = dict(edges=int(mask.sum()), incident_faces=int(face_scope.size),
                            one_face_edges=int((mask & (incident_counts == 1)).sum()),
                            two_face_edges=int(pair_offsets.size),
                            more_than_two_face_edges=int((mask & (incident_counts > 2)).sum()), states=by_state)
    return dict(groups=groups, scope=dict(
        S_U="Edges joining a damaged S row and a previously normal editable U row.",
        I_outside="Edges crossing from S or U into the fixed outside domain.",
        S_incident="Every edge touching S. This scope overlaps the boundary groups.",
        dihedral="Angle between triangle normals for edges with exactly two incident faces. Undefined values are excluded.",
        comparison="Hybrid comparisons use the damaged input and both original saved endpoints.",
        interpretation="Descriptive only. Technical preservation, reversals, degeneracy and contact are evaluated separately.",
    ))
