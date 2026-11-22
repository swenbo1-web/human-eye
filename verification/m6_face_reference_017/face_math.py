"""Array-only exact c06 geometry fit and one 016-style pixel response update.

The controller supplies only the current public geometry, its two authorized
cameras/images, and five fresh rendered responses. No files are opened here.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
import time

import numpy as np
import scipy
from scipy.optimize import least_squares, lsq_linear


PARAMETER_NAMES = ("center_x", "center_y", "width_x", "width_y", "amplitude")
POWERS = tuple((first, second) for first in range(4) for second in range(4 - first))
LOWER = np.asarray([-.1, -.1, .04, .04, 0.], dtype=np.float64)
UPPER = np.asarray([.1, .1, .25, .25, .04], dtype=np.float64)
STEP_SCALES = np.asarray([.005, .005, .005, .005, .001], dtype=np.float64)
for _fixed in (LOWER, UPPER, STEP_SCALES):
    _fixed.setflags(write=False)
ANCHOR_PIXEL = (317, 319)
MOTION_THRESHOLD = .0001
MAX_STEP_UNITS = 2.0
IMAGE_WEIGHT = 1.0
LINEAR_TOLERANCE = 1e-10
LINEAR_MAX_ITER = 100
HISTORICAL_CODE_SHA256 = "7ef451eaf017a60b06953c7080b9708f2c3629e1774d5087207a9992fc0f101c"


def public_spec() -> dict:
    """Return all fixed rules without consulting any case input."""
    return dict(
        model="017_exact_c06_geometry_plus_one_local_response_v1",
        historical_code_sha256=HISTORICAL_CODE_SHA256,
        baseline="Original c06 operation order, raw source units, unmodified SVD sign, ten total-degree<=3 powers and scipy.optimize.least_squares(error,initial,bounds=...) with all other arguments omitted",
        camera_role="current_view1", anchor_pixel=list(ANCHOR_PIXEL),
        PCA_near_radius=.65, fit_radius=.6, fit_absolute_height=.1, outer_radius=.30,
        polynomial_powers=[list(row) for row in POWERS], parameters=list(PARAMETER_NAMES),
        initial_Gaussian=[0., 0., .12, .12, .018],
        parameter_lower=LOWER.tolist(), parameter_upper=UPPER.tolist(),
        height_model="D*c + a*exp(-0.5*(((x-cx)/sx)^2+((y-cy)/sy)^2))",
        shared_field="-Gaussian(q,I_ids)[:,None]*basis[2]; set whole vector to exactly zero when its norm<0.0001; no additional taper or normalization",
        motion_threshold_source_units=MOTION_THRESHOLD,
        response_polynomial="c(q)=lstsq(D_fit,z_fit-G(q,fit_ids),rcond=None)",
        response_geometry_residual="(D_fit*c(q)+G(q,fit_ids)-z_fit)/(current_local_ell*sqrt(N_fit))",
        angular_residual=None,
        step_scales=STEP_SCALES.tolist(), source_unit_conversion_from_016=.1,
        one_sided_rule="try +h; otherwise -h; if neither full h fits use the larger feasible remaining distance, positive on exact tie",
        maximum_update_step_units=MAX_STEP_UNITS,
        image_weight=IMAGE_WEIGHT,
        image_residual="two fixed bands concatenated in view and row-major HWC order: RGB(candidate-reference)/(255*sqrt(2*N_view_scalar_RGB_samples))",
        response="scaled s=dq/h; J[:,i]=(r_probe_i-r_base)/(actual_probe_delta_i/h_i); joint r=[geometry,sqrt(image_weight)*image]",
        objective="one min ||r_base+J*s||^2 bounded by [-2,2]^5 intersected with original c06 q bounds",
        rank="joint response SVD; threshold=max(J.shape)*float64_epsilon*smax; rank<5 returns unchanged q0; image-only and geometry-only rank are diagnostics",
        linear_solver=dict(method="trf", tol=LINEAR_TOLERANCE, lsq_solver="exact", max_iter=LINEAR_MAX_ITER),
        outer_updates=1, probes=5, probe_views=2, no_second_update=True,
        frozen_state="numeric arrays only; independent NPZ storage by controller; per-array and aggregate SHA256 identities",
    )


def _ids(values, label):
    values = np.asarray(values)
    if values.ndim != 1 or not np.issubdtype(values.dtype, np.integer):
        raise ValueError(label + "_requires_1D_integer_ids")
    if len(np.unique(values)) != len(values):
        raise ValueError(label + "_contains_duplicate_ids")
    return values


def _exact(first, second):
    return first.dtype == second.dtype and first.shape == second.shape and first.tobytes() == second.tobytes()


def _identity(values):
    values = np.asarray(values)
    return dict(shape=list(values.shape), dtype=str(values.dtype), bytes=values.nbytes,
                sha256=hashlib.sha256(values.tobytes()).hexdigest())


def state_identity(state) -> dict:
    arrays = {key: _identity(state[key]) for key in sorted(state)}
    encoded = json.dumps(arrays, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")
    return dict(schema="017_frozen_geometry_state_v1", arrays=arrays,
                sha256=hashlib.sha256(encoded).hexdigest())


def freeze_state(state) -> dict:
    """Copy and make a numerical state read-only; caller owns NPZ persistence."""
    frozen = {}
    for key, values in state.items():
        array = np.array(values, copy=True)
        if not np.issubdtype(array.dtype, np.number) or array.dtype.hasobject:
            raise ValueError("frozen_state_requires_numeric_arrays_" + key)
        array.setflags(write=False)
        frozen[key] = array
    return frozen


def _q(parameters):
    q = np.asarray(parameters, dtype=np.float64)
    if q.shape != (5,) or not np.isfinite(q).all():
        raise ValueError("five_finite_source_unit_Gaussian_parameters_required")
    if (q < LOWER).any() or (q > UPPER).any():
        raise ValueError("Gaussian_parameters_outside_original_c06_bounds")
    return q


def _bump(parameters, coords, ids):
    # Preserve the exact expression and evaluation order in c06 CODE.py.
    return parameters[-1]*np.exp(-0.5*(((coords[ids,0]-parameters[-5])/parameters[-3])**2
                                      +((coords[ids,1]-parameters[-4])/parameters[-2])**2))


def _field(state, parameters):
    displacement=-_bump(parameters,state["coords"],state["I_ids"])[:,None]*state["basis"][2]
    displacement[np.linalg.norm(displacement,axis=1)<0.0001]=0
    return displacement


def fit_baseline(vertices_world, I_ids, camera, *, local_scale, source_ids=None):
    """Rerun c06 on this route's current arrays; return (frozen_state, receipt).

    The same source IDs are also row indices, as required by the historical
    script. ``camera`` is the public current_view1 affine camera dictionary.
    """
    started, cpu = time.perf_counter(), time.process_time()
    V = np.asarray(vertices_world)
    if V.dtype != np.float64 or V.ndim != 2 or V.shape[1] != 3 or not np.isfinite(V).all():
        raise ValueError("historical_fit_requires_finite_float64_world_N_by_3")
    I_ids = _ids(I_ids, "I_ids")
    if not len(I_ids) or (I_ids < 0).any() or (I_ids >= len(V)).any():
        raise ValueError("nonempty_in_range_historical_editable_rows_required")
    source_ids = np.arange(len(V), dtype=np.int64) if source_ids is None else _ids(source_ids, "source_ids")
    if not np.array_equal(source_ids, np.arange(len(V))):
        raise ValueError("c06_source_ID_must_equal_current_vertex_row")
    scale = float(local_scale)
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("positive_current_public_local_scale_required")
    projection = np.asarray(camera["world_to_image_affine_2_by_3"])
    offset = np.asarray(camera["world_to_image_offset"])
    if (projection.shape != (2,3) or offset.shape != (2,)
            or not np.isfinite(projection).all() or not np.isfinite(offset).all()):
        raise ValueError("finite_public_affine_current_view1_camera_required")
    # These operations deliberately retain the exact archived c06 expressions.
    pixels=V@np.asarray(camera['world_to_image_affine_2_by_3']).T+np.asarray(camera['world_to_image_offset'])
    center=V[np.argmin(np.sum((pixels-np.array([317,319]))**2,axis=1))]
    near_ids=np.where(np.linalg.norm(V-center,axis=1)<0.65)[0]
    left,singular,basis=np.linalg.svd(V[near_ids]-np.mean(V[near_ids],axis=0),full_matrices=False)
    coords=(V-center)@basis.T; radius=np.linalg.norm(coords[:,:2],axis=1)
    fit_ids=np.where((radius<0.6)&(np.abs(coords[:,2])<0.1))[0]
    powers=[(first,second) for first in range(4) for second in range(4-first)]
    design=np.column_stack([coords[:,0]**first*coords[:,1]**second for first,second in powers])
    outer=fit_ids[radius[fit_ids]>.30]; coeff=np.linalg.lstsq(design[outer],coords[outer,2],rcond=None)[0]
    residual_calls = 0

    def bump(parameters, ids):
        return parameters[-1]*np.exp(-0.5*(((coords[ids,0]-parameters[-5])/parameters[-3])**2
                                          +((coords[ids,1]-parameters[-4])/parameters[-2])**2))

    def error(parameters):
        nonlocal residual_calls
        residual_calls += 1
        return design[fit_ids]@parameters[:-5]+bump(parameters,fit_ids)-coords[fit_ids,2]

    initial=np.r_[coeff,0.,0.,.12,.12,.018]
    lower=np.r_[np.full(len(coeff),-np.inf),-.1,-.1,.04,.04,0.]
    upper=np.r_[np.full(len(coeff),np.inf),.1,.1,.25,.25,.04]
    result=least_squares(error,initial,bounds=(lower,upper))
    displacement=-bump(result.x,I_ids)[:,None]*basis[2]
    displacement[np.linalg.norm(displacement,axis=1)<0.0001]=0
    state = freeze_state(dict(schema_version=np.asarray(1,dtype=np.int64), vertices_world=V,
        source_ids=source_ids, I_ids=I_ids, camera_affine=projection, camera_offset=offset,
        anchor_pixel=np.asarray(ANCHOR_PIXEL,dtype=np.int64), center=center,
        center_source_id=np.asarray(int(np.argmin(np.sum((pixels-np.array([317,319]))**2,axis=1))),dtype=np.int64),
        near_ids=near_ids, PCA_singular_values=singular, basis=basis, coords=coords, radius=radius,
        fit_ids=fit_ids, design=design, outer_ids=outer, initial_parameters=initial,
        baseline_parameters=result.x, q0=result.x[-5:], local_scale=np.asarray(scale,dtype=np.float64),
        baseline_displacements_world=displacement))
    if not _exact(_field(state,state["q0"]), displacement):
        raise ValueError("frozen_shared_field_does_not_match_new_baseline_bitwise")
    receipt = dict(status="fitted" if result.success else "optimizer_not_converged",
        source_ids=I_ids.tolist(), displacements_world=displacement.tolist(), mode="displacements_world",
        parameters=result.x.tolist(), Gaussian_parameters=result.x[-5:].tolist(),
        initial_parameters=initial.tolist(), source_point_count=len(V), editable_point_count=len(I_ids),
        center_source_id=int(state["center_source_id"]), fit_count=len(fit_ids), outer_count=len(outer),
        fit_RMS_source_units=float(np.sqrt(np.mean(result.fun**2))),
        moved_source_id_count=int(np.count_nonzero(np.linalg.norm(displacement,axis=1)>0)),
        maximum_displacement_source_units=float(np.linalg.norm(displacement,axis=1).max()),
        optimizer=dict(success=bool(result.success), status=int(result.status), message=str(result.message),
            nfev=int(result.nfev), njev=None if result.njev is None else int(result.njev),
            cost=float(result.cost), optimality=float(result.optimality), actual_residual_calls=residual_calls,
            keyword_arguments="error, initial, bounds only; all remaining SciPy defaults"),
        environment=dict(python=sys.version, numpy=np.__version__, scipy=scipy.__version__),
        frozen_state=state_identity(state), specification=public_spec(),
        wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu)
    return state, receipt


def restore_state(arrays, *, expected_identity=None) -> dict:
    """Validate a controller-reloaded frozen NPZ without rerunning the fit."""
    state = freeze_state(arrays)
    if expected_identity is not None and state_identity(state) != expected_identity:
        raise ValueError("frozen_state_identity_differs_from_sealed_receipt")
    if int(state["schema_version"]) != 1:
        raise ValueError("unsupported_geometry_state_schema")
    V, ids, selected = state["vertices_world"], state["source_ids"], state["I_ids"]
    if (V.dtype != np.float64 or V.shape != (len(ids),3) or not np.isfinite(V).all()
            or not np.array_equal(ids,np.arange(len(ids)))
            or selected.ndim != 1 or not np.issubdtype(selected.dtype,np.integer)
            or len(np.unique(selected)) != len(selected) or not len(selected)
            or (selected<0).any() or (selected>=len(ids)).any()):
        raise ValueError("frozen_geometry_source_mapping_changed")
    q0 = _q(state["q0"])
    if not _exact(q0,state["baseline_parameters"][-5:]):
        raise ValueError("frozen_baseline_parameter_binding_changed")
    coordinates = (V-state["center"])@state["basis"].T
    if not _exact(coordinates,state["coords"]):
        raise ValueError("frozen_coordinate_frame_changed")
    design=np.column_stack([coordinates[:,0]**first*coordinates[:,1]**second for first,second in POWERS])
    if not _exact(design,state["design"]):
        raise ValueError("frozen_cubic_design_changed")
    radius=np.linalg.norm(coordinates[:,:2],axis=1)
    fit_ids=np.where((radius<0.6)&(np.abs(coordinates[:,2])<0.1))[0]
    if not _exact(radius,state["radius"]) or not _exact(fit_ids,state["fit_ids"]):
        raise ValueError("frozen_fit_support_changed")
    if not _exact(_field(state,q0),state["baseline_displacements_world"]):
        raise ValueError("frozen_baseline_payload_changed")
    if not np.isfinite(float(state["local_scale"])) or float(state["local_scale"])<=0:
        raise ValueError("frozen_local_scale_invalid")
    return state


def evaluate_parameters(state, parameters) -> dict:
    """Profile out the cubic, keeping c06 field sign and clipping unchanged."""
    q = _q(parameters)
    fit_ids, coords = state["fit_ids"], state["coords"]
    design = state["design"][fit_ids]
    gaussian = _bump(q,coords,fit_ids)
    coefficients, _, rank, singular = np.linalg.lstsq(design,coords[fit_ids,2]-gaussian,rcond=None)
    residual = (design@coefficients+gaussian-coords[fit_ids,2])/(float(state["local_scale"])*math.sqrt(len(fit_ids)))
    displacement = _field(state,q)
    candidate = state["vertices_world"].copy()
    candidate[state["I_ids"]] += displacement
    return dict(parameters=q.copy(), full_parameters=np.r_[coefficients,q], background_coefficients=coefficients,
        source_ids=state["I_ids"].copy(), displacements_world=displacement, mode="displacements_world",
        candidate_vertices_world=candidate, residual_geometry=residual,
        cubic_rank=int(rank), cubic_singular_values=singular,
        maximum_displacement_source_units=float(np.linalg.norm(displacement,axis=1).max()),
        moved_source_id_count=int(np.count_nonzero(np.linalg.norm(displacement,axis=1)>0)))


def probe_plan(state) -> dict:
    """Five feasible single-coordinate perturbations with original c06 bounds."""
    q0 = _q(state["q0"])
    probes = np.tile(q0,(5,1))
    for i,h in enumerate(STEP_SCALES):
        plus,minus=UPPER[i]-q0[i],q0[i]-LOWER[i]
        change=h if plus>=h else -h if minus>=h else plus if plus>=minus else -minus
        probes[i,i]=np.clip(q0[i]+change,LOWER[i],UPPER[i])
    differences=probes-q0
    diagonal=np.diag(differences)
    if np.any(diagonal==0) or not np.isfinite(diagonal).all():
        raise ValueError("registered_probe_has_no_feasible_motion")
    return dict(q0=q0.tolist(),step_scales=STEP_SCALES.tolist(),probe_parameters=probes.tolist(),
        probe_deltas=differences.tolist(),signs=np.sign(diagonal).astype(int).tolist(),
        parameter_lower=LOWER.tolist(),parameter_upper=UPPER.tolist(),
        step_lower=np.maximum(-MAX_STEP_UNITS,(LOWER-q0)/STEP_SCALES).tolist(),
        step_upper=np.minimum(MAX_STEP_UNITS,(UPPER-q0)/STEP_SCALES).tolist())


def local_image_residual(reference_views,candidate_views,band_masks) -> np.ndarray:
    """Preserve the frozen two-view spatial RGB order and signed differences."""
    if len(reference_views)!=2 or len(candidate_views)!=2 or len(band_masks)!=2:
        raise ValueError("exactly_two_reference_candidate_and_mask_views_required")
    result=[]
    for reference,candidate,mask in zip(reference_views,candidate_views,band_masks,strict=True):
        a,b=np.asarray(reference),np.asarray(candidate); keep=np.asarray(mask)
        if (a.dtype!=np.uint8 or b.dtype!=np.uint8 or a.shape!=b.shape or a.ndim!=3 or a.shape[2]!=3
                or keep.dtype!=np.bool_ or keep.shape!=a.shape[:2]):
            raise ValueError("fixed_uint8_HWC_RGB_and_bool_H_by_W_band_required")
        count=int(np.count_nonzero(keep))*3
        if not count:
            raise ValueError("each_frozen_band_must_have_RGB_samples")
        result.append(((b[keep].astype(np.float64)-a[keep].astype(np.float64))
                       /(255.0*math.sqrt(2*count))).reshape(-1))
    return np.concatenate(result)


def _rank(response):
    singular=np.linalg.svd(response,compute_uv=False)
    tolerance=max(response.shape)*np.finfo(np.float64).eps*singular[0]
    return int(np.count_nonzero(singular>tolerance)),float(tolerance),singular


def _json_evaluation(evaluated):
    return {key:value.tolist() if isinstance(value,np.ndarray) else value for key,value in evaluated.items()}


def solve_response_update(state,base_image_residual,probe_image_residuals) -> dict:
    """One joint bounded 016 response step, now in c06 source units."""
    started,cpu=time.perf_counter(),time.process_time()
    plan=probe_plan(state); q0=np.asarray(plan["q0"]); probes=np.asarray(plan["probe_parameters"])
    image0=np.asarray(base_image_residual,dtype=np.float64)
    images=np.asarray(probe_image_residuals,dtype=np.float64)
    if (image0.ndim!=1 or not len(image0) or images.shape!=(5,len(image0))
            or not np.isfinite(image0).all() or not np.isfinite(images).all()):
        raise ValueError("finite_base_image_vector_and_five_same_shape_probe_vectors_required")
    baseline=evaluate_parameters(state,q0)
    probe_geometry=[evaluate_parameters(state,q) for q in probes]
    geometry0=baseline["residual_geometry"]
    geometry_probes=np.asarray([row["residual_geometry"] for row in probe_geometry])
    residual0=np.r_[geometry0,math.sqrt(IMAGE_WEIGHT)*image0]
    probe_residuals=np.concatenate((geometry_probes,math.sqrt(IMAGE_WEIGHT)*images),axis=1)
    scales=np.diag(np.asarray(plan["probe_deltas"]))/STEP_SCALES
    response=((probe_residuals-residual0)/scales[:,None]).T
    rank,tolerance,singular=_rank(response)
    image_rank,image_tolerance,image_singular=_rank(response[len(geometry0):])
    geometry_rank,geometry_tolerance,geometry_singular=_rank(response[:len(geometry0)])
    step=np.zeros(5); optimizer=None
    status="insufficient_response_rank" if rank<5 else "updated"
    if rank==5:
        solved=lsq_linear(response,-residual0,bounds=(plan["step_lower"],plan["step_upper"]),
                          method="trf",tol=LINEAR_TOLERANCE,lsq_solver="exact",max_iter=LINEAR_MAX_ITER)
        optimizer=dict(success=bool(solved.success),status=int(solved.status),message=str(solved.message),
            nit=int(solved.nit),cost=float(solved.cost),optimality=float(solved.optimality),active_mask=solved.active_mask.tolist())
        if solved.success and np.isfinite(solved.x).all():
            step=solved.x
        else:
            status="bounded_update_failed"
    raw_final=q0.copy() if not np.any(step) else q0+STEP_SCALES*step
    final_q=np.clip(raw_final,LOWER,UPPER)
    effective=(final_q-q0)/STEP_SCALES
    if np.any(np.abs(effective)>MAX_STEP_UNITS+1e-12):
        raise ValueError("registered_response_update_cap_exceeded")
    final=evaluate_parameters(state,final_q)
    predicted=residual0+response@effective
    n_geometry=len(geometry0)
    return dict(status=status,specification=public_spec(),probe_plan=plan,
        parameters_initial=q0.tolist(),parameters_final=final_q.tolist(),raw_parameters_final=raw_final.tolist(),
        step_scaled=effective.tolist(),rank=rank,required_rank=5,rank_tolerance=tolerance,singular_values=singular.tolist(),
        image_response_rank=image_rank,image_rank_tolerance=image_tolerance,image_response_singular_values=image_singular.tolist(),
        geometry_response_rank=geometry_rank,geometry_rank_tolerance=geometry_tolerance,geometry_response_singular_values=geometry_singular.tolist(),
        rank_failure_rule_applied=rank<5,optimizer=optimizer,
        source_ids=final["source_ids"].tolist(),displacements_world=final["displacements_world"].tolist(),mode="displacements_world",
        objective_before=float(np.dot(residual0,residual0)),objective_linear_prediction=float(np.dot(predicted,predicted)),
        geometry_objective_before=float(np.dot(geometry0,geometry0)),
        geometry_objective_after=float(np.dot(final["residual_geometry"],final["residual_geometry"])),
        image_objective_before=float(np.dot(image0,image0)),
        image_objective_linear_prediction=float(np.dot(predicted[n_geometry:],predicted[n_geometry:])),
        image_objective_after=None,image_after_reason="Requires final saved renders; no second update.",
        baseline=_json_evaluation(baseline),final=_json_evaluation(final),frozen_state=state_identity(state),
        response_identities=dict(base_image_residual=_identity(image0),probe_image_residuals=_identity(images),
            base_geometry_residual=_identity(geometry0),probe_geometry_residuals=_identity(geometry_probes),
            response_matrix=_identity(response),joint_initial_residual=_identity(residual0)),
        bound_diagnostics=dict(original_lower_active=np.isclose(final_q,LOWER,atol=1e-12,rtol=0).tolist(),
            original_upper_active=np.isclose(final_q,UPPER,atol=1e-12,rtol=0).tolist(),
            trust_region_active=np.isclose(np.abs(effective),MAX_STEP_UNITS,atol=1e-12,rtol=0).tolist()),
        counts=dict(outer_response_updates=1,bounded_linear_solves=int(rank==5),Gaussian_probe_parameters=5,
                    geometry_residual_evaluations=7,analytic_cubic_eliminations=7),
        count_scope="Inside solve_response_update only; excludes baseline fit and caller field evaluations.",
        wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu)


def synthetic_smoke() -> dict:
    """Exercise only an analytic synthetic face-like patch and fake responses."""
    axis=np.linspace(-.55,.55,23); x,y=np.meshgrid(axis,axis)
    z=.006*x+.004*y**2+.018*np.exp(-.5*(((x-.01)/.12)**2+((y+.02)/.13)**2))
    vertices=np.column_stack((x.ravel(),y.ravel(),z.ravel()))
    ids=np.arange(len(vertices),dtype=np.int64)
    camera=dict(world_to_image_affine_2_by_3=[[100.,0.,0.],[0.,100.,0.]],world_to_image_offset=[317.,319.])
    state,receipt=fit_baseline(vertices,ids,camera,local_scale=.05)
    reloaded=restore_state(state)
    baseline=evaluate_parameters(state,state["q0"])
    plan=probe_plan(state)
    desired=np.diag(np.asarray(plan["probe_deltas"]))*0.25
    matrix=np.r_[np.diag([50.,50.,50.,50.,250.]),np.ones((1,5))]
    image0=-matrix@desired
    images=np.asarray([image0+matrix@(np.asarray(q)-state["q0"]) for q in plan["probe_parameters"]])
    updated=solve_response_update(state,image0,images)
    invariant={key:np.array(value,copy=True) for key,value in state.items()}
    invariant["q0"]=np.asarray([0.,0.,.12,.12,0.])
    invariant["baseline_parameters"][-5:]=invariant["q0"]
    invariant["baseline_displacements_world"]=_field(invariant,invariant["q0"])
    invariant=restore_state(invariant)
    deficient=solve_response_update(invariant,np.zeros(2),np.zeros((5,2)))
    corner=probe_plan(dict(state,q0=UPPER.copy()))
    reference=[np.zeros((2,2,3),dtype=np.uint8)]*2
    candidates=[np.full((2,2,3),255,dtype=np.uint8)]*2
    image=local_image_residual(reference,candidates,[np.ones((2,2),dtype=bool)]*2)
    checks=dict(
        baseline_converged=receipt["optimizer"]["success"],
        state_reload_exact=state_identity(state)==state_identity(reloaded),
        shared_clipped_baseline_exact=_exact(baseline["displacements_world"],state["baseline_displacements_world"]),
        full_rank_update=updated["status"]=="updated" and updated["rank"]==5,
        predicted_objective_reduced=updated["objective_linear_prediction"]<updated["objective_before"],
        source_unit_cap_respected=bool(np.max(np.abs(updated["step_scaled"]))<=2+1e-12),
        upper_probes_all_negative=all(sign==-1 for sign in corner["signs"]),
        rank_deficient_zero_update=deficient["status"]=="insufficient_response_rank"
            and deficient["parameters_initial"]==deficient["parameters_final"],
        two_view_MSE_normalization=bool(np.isclose(np.dot(image,image),1.,atol=1e-15,rtol=0)),
        image_sign_preserved=bool(np.all(image>0)),
    )
    return dict(status="pass" if all(checks.values()) else "fail",checks=checks,
        fixture="analytic synthetic patch and fixed signed linear image response; no actual case arrays or images",
        response_rank=updated["rank"],deficient_rank=deficient["rank"],
        baseline_optimizer=receipt["optimizer"],objective_before=updated["objective_before"],
        objective_linear_prediction=updated["objective_linear_prediction"])
