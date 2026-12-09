"""Native-to-world shape-key derivative for verified linear armature skinning."""

import numpy as np


def _linear(matrix):
    affine = np.asarray(matrix, dtype=np.float64)
    if (affine.shape != (4, 4) or not np.isfinite(affine).all()
            or not np.array_equal(affine[3], (0., 0., 0., 1.))):
        raise ValueError("cloth_skin_transform_not_affine")
    return affine[:3, :3]


def _skin_matrix(vertex, groups, bones, matrices):
    blend = np.zeros((3, 3), dtype=np.float64)
    total = 0.
    for row in vertex.groups:
        if row.group not in groups or not 0. <= row.weight <= 1.:
            raise ValueError("cloth_skin_group_weight_unverified")
        if row.weight == 0.:
            continue
        name = groups[row.group]
        posed = bones.get(name)
        if not posed or not posed.bone.use_deform:
            continue
        if posed.bone.bbone_segments != 1 or posed.bone.use_envelope_multiply:
            raise ValueError("cloth_skin_position_dependent_bone")
        if name not in matrices:
            # This channel is the final armature-space deformation matrix,
            # including the removal of the bone's rest transform.
            matrices[name] = _linear(posed.matrix_channel)
        blend += row.weight * matrices[name]
        total += row.weight
    if total == 0.:
        return np.eye(3)
    if total <= 0.000101:
        raise ValueError("cloth_skin_contribution_threshold_unverified")
    return blend / total


def world_maps(subject, rig, candidate_vertices, *, depsgraph=None):
    """Return the world Blender-unit derivative for selected native vertices.

    The caller evaluates the registered pose before calling. Modifiers that can
    make the deformation nonlinear or mix inputs fall outside this proof.
    """
    if depsgraph is None:
        import bpy
        depsgraph = bpy.context.evaluated_depsgraph_get()
    subject_eval = subject.evaluated_get(depsgraph)
    rig_eval = rig.evaluated_get(depsgraph)
    mods = [modifier for modifier in subject_eval.modifiers if modifier.show_viewport]
    if len(mods) != 1 or mods[0].type != "ARMATURE":
        raise ValueError("cloth_skin_modifier_stack_unverified")
    modifier = mods[0]
    if (modifier.object is None or modifier.object.original != rig.original
            or rig_eval.data.pose_position != "POSE"
            or not modifier.use_vertex_groups or modifier.use_bone_envelopes
            or modifier.use_deform_preserve_volume or modifier.use_multi_modifier or modifier.vertex_group):
        raise ValueError("cloth_skin_not_plain_linear_weights")
    native_to_world = _linear(subject_eval.matrix_world)
    armature_to_world = _linear(rig_eval.matrix_world)
    try:
        native_to_armature = np.linalg.solve(armature_to_world, native_to_world)
    except np.linalg.LinAlgError as exc:
        raise ValueError("cloth_skin_armature_transform_singular") from exc
    groups = {group.index: group.name for group in subject.vertex_groups}
    bones = rig_eval.pose.bones
    matrices = {}
    result = {}
    vertices = subject.data.vertices
    for index in candidate_vertices:
        if not 0 <= index < len(vertices):
            raise ValueError("cloth_skin_vertex_not_native")
        blend = _skin_matrix(vertices[index], groups, bones, matrices)
        result[int(index)] = armature_to_world @ blend @ native_to_armature
    return result
