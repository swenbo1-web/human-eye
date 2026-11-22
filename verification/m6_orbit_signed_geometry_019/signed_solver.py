"""One sparse, sign-symmetric, bounded scalar depth solve for task 019.

Inputs are current public arrays and reliable fitting correspondences only.
No asset, image, historical answer, target file, or saved result is opened.
Acceptance witnesses are intentionally not an argument to this solver.
"""

from __future__ import annotations

import hashlib
import math
import time

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, minimize
from scipy.sparse import coo_matrix, csr_matrix, eye


MOTION_CAP = 0.004118374491091161
GRADIENT_LIMIT = 0.30
COMPONENT_LIMIT = GRADIENT_LIMIT/math.sqrt(2)
CONSTRAINT_MARGIN = 1e-8
GRADIENT_WEIGHT = 1.0
RIDGE_WEIGHT = 1e-10
MAX_ITER = 300
GTOL = 1e-9
XTOL = 1e-10
BARRIER_TOL = 1e-10
CHECK_TOL = 1e-9


def public_spec() -> dict:
    return dict(
        solver="019_signed_sparse_convex_depth_v1",
        coordinate_contract="world float64 vertices; faces index vertex rows; unique integer source IDs; constant unit outward front axis",
        motion_cap=MOTION_CAP, depth_bounds=[-MOTION_CAP,MOTION_CAP],
        sign="reference-current signed depth; positive and negative treated symmetrically; no one-way clamp",
        variables="x=d/motion_cap on original I minus permanent/skin/degenerate protection; all other d=0",
        observations="only supplied reliable vertex or actual triangle barycentric correspondences; no per-unobserved-vertex mirror target",
        objective="0.5*mean(((B*d-target)/uncertainty)^2)+0.5*mean_valid_affected_faces(||gradient(d)||^2/0.30^2)+0.5e-10*||x||^2",
        gradient_weight=GRADIENT_WEIGHT, numerical_ridge_weight=RIDGE_WEIGHT,
        tangent_basis="u=(v1-v0)/edge_length; n=unit(cross(v1-v0,v2-v0)); v=cross(n,u), fixed from each original actual triangle",
        gradient_constraint="each fixed tangent component in +/- (0.30/sqrt(2))*(1-1e-8), sufficient for tangent gradient norm<=0.30",
        gradient_norm_limit=GRADIENT_LIMIT, component_limit=COMPONENT_LIMIT,
        constraint_margin=CONSTRAINT_MARGIN,
        affected_triangles="every original actual triangle incident to any original I point, including cross-domain triangles",
        degeneracy="cross norm<=64*float64_eps*max_original_squared_edge_length; all associated original I points fixed to zero",
        method="scipy.optimize.minimize trust-constr; sparse exact quadratic Hessian and sparse LinearConstraint; zero initial x; symmetric keep_feasible bounds and constraints",
        deterministic_sign="internally multiply every target by sign(first nonzero target), then multiply the resulting entire field by that same sign; an equivalent centrally symmetric QP, preserving mixed relative signs",
        options=dict(gtol=GTOL,xtol=XTOL,barrier_tol=BARRIER_TOL,maxiter=MAX_ITER,
                     sparse_jacobian=True,factorization_method="AugmentedSystem",initial_tr_radius=1.0),
        independent_validation="recompute each gradient by a separate 2-by-3 least-squares tangent reconstruction; recompute actual triangle cross products, caps, and protected coordinates",
        framework="convex quadratic objective with positive numerical ridge and linear symmetric inequalities; retained stationary solution is unique when feasible",
        missing_acceptance="Numerical convergence and shape constraints do not establish held-out depth improvement or visual acceptance.",
        solves=1,
    )


def _ids(values, label):
    values=np.asarray(values)
    if values.ndim!=1 or not np.issubdtype(values.dtype,np.integer):
        raise ValueError(label+"_requires_1D_integer_source_ids")
    values=values.astype(np.int64,copy=False)
    if len(np.unique(values))!=len(values):
        raise ValueError(label+"_contains_duplicate_source_ids")
    return values


def _rows(values,lookup,label):
    try:
        return np.asarray([lookup[int(value)] for value in values],dtype=np.int64)
    except KeyError as exc:
        raise ValueError(label+"_source_id_not_in_current_geometry") from exc


def _identity(values):
    values=np.ascontiguousarray(values)
    return dict(shape=list(values.shape),dtype=str(values.dtype),bytes=values.nbytes,
                sha256=hashlib.sha256(values.tobytes()).hexdigest())


def _exact(first,second):
    return first.dtype==second.dtype and first.shape==second.shape and first.tobytes()==second.tobytes()


def _geometry(vertices_world,faces,source_ids):
    V=np.asarray(vertices_world,dtype=np.float64); F=np.asarray(faces)
    ids=_ids(source_ids,"source_ids")
    if V.shape!=(len(ids),3) or not np.isfinite(V).all():
        raise ValueError("finite_N_by_3_current_world_geometry_required")
    if F.ndim!=2 or F.shape[1]!=3 or not len(F) or not np.issubdtype(F.dtype,np.integer):
        raise ValueError("integer_actual_triangle_row_indices_required")
    F=F.astype(np.int64,copy=False)
    if (F<0).any() or (F>=len(V)).any():
        raise ValueError("actual_triangle_vertex_row_out_of_range")
    return V,F,ids,{int(value):row for row,value in enumerate(ids)}


def _face_records(V,F,affected):
    records=[]; degenerate=[]
    for face_id in affected:
        rows=F[face_id]; p=V[rows]
        e1,e2=p[1]-p[0],p[2]-p[0]
        cross=np.cross(e1,e2); area2=float(np.linalg.norm(cross))
        scale2=max(float(e1@e1),float(e2@e2),float((p[2]-p[1])@(p[2]-p[1])),np.finfo(float).tiny)
        tolerance=64*np.finfo(float).eps*scale2
        if len(np.unique(rows))<3 or area2<=tolerance:
            degenerate.append(int(face_id)); continue
        length=float(np.linalg.norm(e1)); u=e1/length; normal=cross/area2; v=np.cross(normal,u)
        px=float(e2@u); py=float(e2@v)
        coefficients=np.asarray([[-1/length,1/length,0.],
            [(-1+px/length)/py,-px/(length*py),1/py]])
        records.append(dict(face_id=int(face_id),rows=rows,coefficients=coefficients,
            original_cross=cross,original_area2=area2,area_tolerance=tolerance))
    return records,degenerate


def check_depth_candidate(vertices_world,candidate_vertices_world,faces,source_ids,*,
                          editable_source_ids,front_direction,protected_source_ids=()) -> dict:
    """Independent true triangle-gradient and actual geometry checks.

    This validator reconstructs the 3D tangent gradient using original triangle
    edges, independently of the two-component matrix used by the optimizer.
    It may also be called by the controller on a later independently read mesh.
    """
    V,F,ids,lookup=_geometry(vertices_world,faces,source_ids)
    candidate=np.asarray(candidate_vertices_world,dtype=np.float64)
    if candidate.shape!=V.shape or not np.isfinite(candidate).all():
        raise ValueError("finite_candidate_coordinates_matching_source_required")
    editable=_ids(editable_source_ids,"editable"); I=_rows(editable,lookup,"editable")
    protected=_ids(protected_source_ids,"protected") if len(protected_source_ids) else np.empty(0,dtype=np.int64)
    protected_rows=_rows(protected,lookup,"protected")
    axis=np.asarray(front_direction,dtype=np.float64)
    if axis.shape!=(3,) or not np.isfinite(axis).all() or np.linalg.norm(axis)<=0:
        raise ValueError("finite_nonzero_front_axis_required")
    axis=axis/np.linalg.norm(axis)
    delta=candidate-V; signed_depth=delta@axis
    off_axis=delta-signed_depth[:,None]*axis
    affected=np.flatnonzero(np.isin(F,I).any(axis=1))
    records,degenerate=_face_records(V,F,affected)
    degenerate_rows=np.unique(F[degenerate]) if len(degenerate) else np.empty(0,dtype=np.int64)
    protected_degenerate=np.intersect1d(I,degenerate_rows)
    face_checks=[]
    for record in records:
        rows=record["rows"]; p=V[rows]
        edges=np.stack((p[1]-p[0],p[2]-p[0]))
        differences=signed_depth[rows][1:]-signed_depth[rows][0]
        gradient=np.linalg.lstsq(edges,differences,rcond=None)[0]
        norm=float(np.linalg.norm(gradient))
        q=candidate[rows]; new_cross=np.cross(q[1]-q[0],q[2]-q[0])
        new_area=float(np.linalg.norm(new_cross))
        area_ratio=new_area/record["original_area2"]
        oriented_ratio=float(new_cross@record["original_cross"])/(record["original_area2"]**2)
        face_checks.append(dict(face_id=record["face_id"],gradient_norm=norm,
            gradient_world=gradient.tolist(),area_ratio=area_ratio,oriented_area_ratio=oriented_ratio,
            new_degenerate=new_area<=record["area_tolerance"],reversed=oriented_ratio<=0))
    outside=np.ones(len(V),dtype=bool); outside[I]=False
    maximum_gradient=max((row["gradient_norm"] for row in face_checks),default=0.)
    maximum_motion=float(np.linalg.norm(delta,axis=1).max())
    checks=dict(finite_coordinates=True,outside_I_bitwise=_exact(candidate[outside],V[outside]),
        permanent_protection_bitwise=_exact(candidate[protected_rows],V[protected_rows]),
        original_degenerate_associated_I_bitwise=_exact(candidate[protected_degenerate],V[protected_degenerate]),
        motion_cap=maximum_motion<=MOTION_CAP+CHECK_TOL*MOTION_CAP,
        true_triangle_gradient_norm=maximum_gradient<=GRADIENT_LIMIT+CHECK_TOL,
        no_new_degenerate=not any(row["new_degenerate"] for row in face_checks),
        no_reversed_affected_triangle=not any(row["reversed"] for row in face_checks))
    return dict(status="pass" if all(checks.values()) else "fail",checks=checks,
        affected_actual_triangle_count=len(affected),valid_affected_triangles=len(records),
        original_degenerate_face_ids=degenerate,
        frozen_degenerate_associated_source_ids=ids[protected_degenerate].tolist(),
        maximum_true_gradient_norm=maximum_gradient,maximum_displacement=maximum_motion,
        maximum_off_axis_motion=float(np.linalg.norm(off_axis,axis=1).max()),
        minimum_area_ratio=min((row["area_ratio"] for row in face_checks),default=None),
        minimum_oriented_area_ratio=min((row["oriented_area_ratio"] for row in face_checks),default=None),
        actual_triangle_checks=face_checks)


def solve_signed_depth(vertices_world,faces,source_ids,*,editable_source_ids,front_direction,
                       observation_source_ids,observation_barycentric_weights,target_depth_offsets,
                       observation_uncertainty,protected_source_ids=(),skin_source_ids=None,
                       motion_cap=MOTION_CAP) -> dict:
    """One convex sparse solve; caller supplies reliable fitting observations.

    Observation source IDs and weights have shape Kx3 for actual triangles, or
    Kx1 for vertex observations. No target is assigned to unobserved vertices.
    Out-of-domain observation vertices simply contribute their fixed zero depth.
    """
    started,cpu=time.perf_counter(),time.process_time()
    V,F,ids,lookup=_geometry(vertices_world,faces,source_ids)
    editable=_ids(editable_source_ids,"editable"); I=_rows(editable,lookup,"editable")
    if not len(I): raise ValueError("nonempty_editable_domain_required")
    cap=float(motion_cap)
    if cap!=MOTION_CAP: raise ValueError("task_019_motion_cap_is_frozen")
    axis=np.asarray(front_direction,dtype=np.float64)
    if axis.shape!=(3,) or not np.isfinite(axis).all() or np.linalg.norm(axis)<=0:
        raise ValueError("finite_nonzero_fixed_front_axis_required")
    axis=axis/np.linalg.norm(axis)
    protected=_ids(protected_source_ids,"protected") if len(protected_source_ids) else np.empty(0,dtype=np.int64)
    protected_rows=_rows(protected,lookup,"protected")
    skin=ids if skin_source_ids is None else _ids(skin_source_ids,"skin")
    skin_rows=_rows(skin,lookup,"skin")
    if not np.isin(I,skin_rows).all(): raise ValueError("all_editable_points_must_be_skin")
    observed=np.asarray(observation_source_ids)
    weights=np.asarray(observation_barycentric_weights,dtype=np.float64)
    target=np.asarray(target_depth_offsets,dtype=np.float64)
    uncertainty=np.asarray(observation_uncertainty,dtype=np.float64)
    if (observed.ndim!=2 or observed.shape[1] not in (1,3) or not len(observed)
            or not np.issubdtype(observed.dtype,np.integer) or weights.shape!=observed.shape
            or target.shape!=(len(observed),) or uncertainty.shape!=(len(observed),)
            or not np.isfinite(weights).all() or not np.isfinite(target).all()
            or not np.isfinite(uncertainty).all() or (uncertainty<=0).any()
            or (weights<0).any() or not np.allclose(weights.sum(axis=1),1.,atol=1e-12,rtol=0)):
        raise ValueError("finite_reliable_vertex_or_triangle_observations_with_positive_uncertainty_required")
    observed_rows=_rows(observed.reshape(-1),lookup,"observations").reshape(observed.shape)
    if not np.isin(observed_rows,skin_rows).all(): raise ValueError("fitting_observations_must_be_skin")
    if observed.shape[1]==3:
        actual_triangles={tuple(sorted(row)) for row in F.tolist()}
        if any(tuple(sorted(row)) not in actual_triangles for row in observed_rows.tolist()):
            raise ValueError("barycentric_observation_is_not_an_actual_triangle")
    affected=np.flatnonzero(np.isin(F,I).any(axis=1))
    records,degenerate=_face_records(V,F,affected)
    degenerate_rows=np.unique(F[degenerate]) if len(degenerate) else np.empty(0,dtype=np.int64)
    frozen=np.union1d(protected_rows,degenerate_rows)
    free=np.setdiff1d(I,frozen)
    free_lookup={int(row):j for j,row in enumerate(free)}
    signed_depth=np.zeros(len(V)); candidate=V.copy()
    receipt=dict(status="failed",failure_reasons=[],source_ids=editable.tolist(),
        displacements_world=np.zeros((len(I),3)).tolist(),candidate_vertices_world=V.tolist(),mode="displacements_world",
        optimizer=None,specification=public_spec(),
        input_identities=dict(vertices=_identity(V),faces=_identity(F),source_ids=_identity(ids),
            editable_ids=_identity(editable),protected_ids=_identity(protected),skin_ids=_identity(skin),
            observation_source_ids=_identity(observed),observation_barycentric_weights=_identity(weights),
            target_depth_offsets=_identity(target),observation_uncertainty=_identity(uncertainty),front_axis=_identity(axis)),
        framework_confidence=dict(classification="convex_quadratic_linear_symmetric_feasible_set",
            symmetric_cap=True,symmetric_gradient_constraints=True,zero_initial_state=True,
            only_reliable_observations_have_data_targets=True,held_out_acceptance_not_evaluated=True),
        domain=dict(original_editable_count=len(I),free_count=len(free),
            frozen_degenerate_source_ids=ids[np.intersect1d(I,degenerate_rows)].tolist(),
            permanent_protected_I_source_ids=ids[np.intersect1d(I,protected_rows)].tolist(),
            affected_actual_triangle_count=len(affected),valid_affected_triangles=len(records),
            original_degenerate_face_ids=degenerate))

    def finish():
        receipt["wall_s"]=time.perf_counter()-started; receipt["CPU_s"]=time.process_time()-cpu
        return receipt

    if not len(free) or not records:
        receipt["failure_reasons"].append("no_valid_unprotected_triangle_depth_degrees_of_freedom")
        receipt["actual_checks"]=check_depth_candidate(V,candidate,F,ids,editable_source_ids=editable,
            front_direction=axis,protected_source_ids=protected)
        return finish()
    gi,gj,gv=[],[],[]
    for j,record in enumerate(records):
        for component in range(2):
            for k,row in enumerate(record["rows"]):
                if int(row) in free_lookup:
                    gi.append(2*j+component); gj.append(free_lookup[int(row)])
                    gv.append(float(record["coefficients"][component,k])*cap)
    G=coo_matrix((gv,(gi,gj)),shape=(2*len(records),len(free))).tocsr()
    bi,bj,bv=[],[],[]
    for j,(rows,w) in enumerate(zip(observed_rows,weights,strict=True)):
        for row,value in zip(rows,w,strict=True):
            if int(row) in free_lookup and value:
                bi.append(j); bj.append(free_lookup[int(row)]); bv.append(float(value)*cap)
    B=coo_matrix((bv,(bi,bj)),shape=(len(observed),len(free))).tocsr()
    D=B.multiply((1/(uncertainty*math.sqrt(len(observed))))[:,None]).tocsr()
    y_original=target/(uncertainty*math.sqrt(len(observed)))
    nonzero_target=np.flatnonzero(target!=0)
    canonical_sign=1. if not len(nonzero_target) else float(np.sign(target[nonzero_target[0]]))
    y=canonical_sign*y_original
    R=G*(math.sqrt(GRADIENT_WEIGHT)/(GRADIENT_LIMIT*math.sqrt(len(records))))
    H=(D.T@D+R.T@R+RIDGE_WEIGHT*eye(len(free),format="csr")).tocsr()
    linear=np.asarray(D.T@y).reshape(-1)
    constant=.5*float(y@y)
    if not (np.isfinite(H.data).all() and np.isfinite(linear).all() and np.isfinite(constant)):
        receipt["failure_reasons"].append("observation_scale_overflowed_fixed_quadratic_framework")
        return finish()

    def objective(x): return .5*float(x@(H@x))-float(linear@x)+constant
    def jacobian(x): return np.asarray(H@x).reshape(-1)-linear
    def hessian(x): return H

    limit=COMPONENT_LIMIT*(1-CONSTRAINT_MARGIN)
    constraints=LinearConstraint(G,-limit,limit,keep_feasible=True)
    bounds=Bounds(-np.ones(len(free)),np.ones(len(free)),keep_feasible=True)
    try:
        result=minimize(objective,np.zeros(len(free)),method="trust-constr",jac=jacobian,hess=hessian,
            bounds=bounds,constraints=[constraints],options=dict(gtol=GTOL,xtol=XTOL,barrier_tol=BARRIER_TOL,
                maxiter=MAX_ITER,sparse_jacobian=True,factorization_method="AugmentedSystem",initial_tr_radius=1.))
    except (ValueError,RuntimeError,np.linalg.LinAlgError) as exc:
        receipt["failure_reasons"].append("sparse_constrained_solver_exception:"+str(exc))
        return finish()
    if not np.isfinite(result.x).all():
        receipt["failure_reasons"].append("nonfinite_depth_solution")
        receipt["optimizer"]=dict(success=bool(result.success),status=int(result.status),
            message=str(result.message),nit=int(result.nit))
        return finish()
    actual_x=canonical_sign*result.x
    signed_depth[free]=actual_x*cap
    nonzero=np.flatnonzero(signed_depth!=0)
    candidate[nonzero]+=signed_depth[nonzero,None]*axis
    actual=check_depth_candidate(V,candidate,F,ids,editable_source_ids=editable,
        front_direction=axis,protected_source_ids=protected)
    constraint_values=np.asarray(G@actual_x).reshape(-1)
    raw_observation_depth=np.asarray(B@actual_x).reshape(-1)
    receipt["optimizer"]=dict(success=bool(result.success),status=int(result.status),message=str(result.message),
        nit=int(result.nit),nfev=int(result.nfev),njev=int(result.njev),nhev=int(result.nhev),
        objective=float(result.fun),optimality=float(result.optimality),constraint_violation=float(result.constr_violation),
        barrier_parameter=float(result.barrier_parameter),free_variables=len(free),
        gradient_component_rows=G.shape[0],Hessian_nonzeros=int(H.nnz),constraint_nonzeros=int(G.nnz),
        equivalent_internal_global_sign=canonical_sign)
    receipt["attempted_solution"]=dict(source_ids=editable.tolist(),
        displacements_world=(signed_depth[I,None]*axis).tolist(),
        maximum_absolute_depth=float(np.max(np.abs(signed_depth))),
        maximum_fixed_basis_component=float(np.max(np.abs(constraint_values))),
        data_objective=.5*float(np.linalg.norm(D@actual_x-y_original)**2),
        gradient_objective=.5*float(np.linalg.norm(R@actual_x)**2),
        numerical_ridge_objective=.5*RIDGE_WEIGHT*float(actual_x@actual_x))
    receipt["observation_fit"]=dict(observation_source_ids=observed.tolist(),
        barycentric_weights=weights.tolist(),target_depth_offsets=target.tolist(),uncertainty=uncertainty.tolist(),
        achieved_depth_offsets=raw_observation_depth.tolist(),residual_source_units=(raw_observation_depth-target).tolist(),
        standardized_residual=((raw_observation_depth-target)/uncertainty).tolist(),
        fixed_only_observation_rows=np.flatnonzero(np.asarray(B.getnnz(axis=1))==0).tolist(),
        unobserved_editable_source_ids=ids[np.setdiff1d(I,np.unique(observed_rows))].tolist())
    receipt["actual_checks"]=actual
    if not result.success: receipt["failure_reasons"].append("constrained_solver_did_not_converge")
    if not actual["status"]=="pass": receipt["failure_reasons"].append("independent_actual_triangle_or_protection_check_failed")
    if float(np.max(np.abs(constraint_values)))>COMPONENT_LIMIT+CHECK_TOL:
        receipt["failure_reasons"].append("fixed_tangent_component_constraint_violated")
    if not np.any(np.abs(signed_depth[I])>64*np.finfo(float).eps*cap):
        receipt["failure_reasons"].append("zero_solution_is_not_a_repair")
    if not receipt["failure_reasons"]:
        receipt.update(status="candidate",displacements_world=(signed_depth[I,None]*axis).tolist(),
            candidate_vertices_world=candidate.tolist())
    receipt["framework_confidence"]["independent_actual_validation_passed"]=actual["status"]=="pass"
    receipt["framework_confidence"]["solver_converged"]=bool(result.success)
    return finish()


def synthetic_preflight() -> dict:
    """Independent +/- constraints and an original degenerate face fixture."""
    axis=np.arange(-4,5)*MOTION_CAP
    x,y=np.meshgrid(axis,axis); vertices=np.column_stack((x.ravel(),y.ravel(),np.zeros(x.size)))
    faces=[]
    for row in range(8):
        for col in range(8):
            a=row*9+col; faces.extend(((a,a+1,a+10),(a,a+10,a+9)))
    faces=np.asarray(faces,dtype=np.int64); ids=np.arange(len(vertices),dtype=np.int64)
    editable=np.asarray([row*9+col for row in range(1,8) for col in range(1,8)])
    arguments=dict(vertices_world=vertices,faces=faces,source_ids=ids,editable_source_ids=editable,
        front_direction=[0,0,1],observation_source_ids=np.asarray([[40],[30],[50]]),
        observation_barycentric_weights=np.ones((3,1)),observation_uncertainty=np.full(3,.03*MOTION_CAP))
    targets=MOTION_CAP*np.asarray([.9,.4,.4])
    positive=solve_signed_depth(**arguments,target_depth_offsets=targets)
    negative=solve_signed_depth(**arguments,target_depth_offsets=-targets)
    mixed=solve_signed_depth(**arguments,target_depth_offsets=MOTION_CAP*np.asarray([.6,-.6,0.]))
    pos=np.asarray(positive["displacements_world"]); neg=np.asarray(negative["displacements_world"])
    degenerate_faces=np.r_[faces,[[40,40,41]]]
    degenerate=solve_signed_depth(**dict(arguments,faces=degenerate_faces),target_depth_offsets=targets)
    frozen=degenerate["domain"]["frozen_degenerate_source_ids"]
    violations=np.asarray(positive["candidate_vertices_world"]).copy()
    violations[40,2]=4*MOTION_CAP
    independent=check_depth_candidate(vertices,violations,faces,ids,editable_source_ids=editable,front_direction=[0,0,1])
    checks=dict(
        positive_and_negative_converged=positive["status"]==negative["status"]=="candidate",
        sign_symmetry=bool(np.array_equal(pos,-neg)),
        both_directions_nonzero=bool(np.max(pos[:,2])>0 and np.min(neg[:,2])<0),
        mixed_targets_preserve_both_signs=mixed["status"]=="candidate"
            and float(np.asarray(mixed["displacements_world"])[:,2].min())<0
            and float(np.asarray(mixed["displacements_world"])[:,2].max())>0,
        true_triangle_gradient_norm_positive=positive["actual_checks"]["maximum_true_gradient_norm"]<=GRADIENT_LIMIT+CHECK_TOL,
        true_triangle_gradient_norm_negative=negative["actual_checks"]["maximum_true_gradient_norm"]<=GRADIENT_LIMIT+CHECK_TOL,
        cross_boundary_triangles_included=positive["actual_checks"]["affected_actual_triangle_count"]>2*36,
        cap_and_external_protection=positive["actual_checks"]["checks"]["motion_cap"] and positive["actual_checks"]["checks"]["outside_I_bitwise"],
        actual_shape_not_degenerate=positive["actual_checks"]["checks"]["no_new_degenerate"] and positive["actual_checks"]["checks"]["no_reversed_affected_triangle"],
        original_degenerate_neighbors_frozen=40 in frozen and 41 in frozen
            and degenerate["actual_checks"]["checks"]["original_degenerate_associated_I_bitwise"],
        independent_validator_detects_violation=independent["status"]=="fail"
            and not independent["checks"]["true_triangle_gradient_norm"],
        unobserved_not_given_explicit_target=bool(positive["observation_fit"]["unobserved_editable_source_ids"]),
    )
    return dict(status="pass" if all(checks.values()) else "fail",checks=checks,
        fixture="flat synthetic triangulation, opposite signed sparse depths, and a repeated-vertex original triangle; no real case",
        positive_optimizer=positive["optimizer"],negative_optimizer=negative["optimizer"],
        maximum_true_gradient=positive["actual_checks"]["maximum_true_gradient_norm"],
        maximum_motion=positive["actual_checks"]["maximum_displacement"],
        maximum_sign_symmetry_error=float(np.max(np.abs(pos+neg))))
