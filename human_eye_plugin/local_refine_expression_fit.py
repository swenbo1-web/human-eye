"""Read-only estimates of one registered skin basin, in world millimetres."""
from time import perf_counter_ns

import numpy as np


PATCH_LIMIT = 6_000
DONOR_LIMIT = 12
MIN_DONORS = 4
MIN_RING = 24
MIN_SECTOR = 5
MAX_RING_ERROR_MM = .45
MAX_DONOR_ERROR_MM = .55
MOTION_FLOOR_MM = .015
DENT_FLOOR_MM = .075
RING_RIDGE_MM = .15
MAX_GRADIENT = .55


def _quadratic(xy):
    x,y = xy.T
    return np.column_stack((np.ones(len(x)),x,y,x*x,x*y,y*y))


def _fit_shoulder(design,depth,sectors):
    counts = np.bincount(sectors,minlength=4)
    balanced = 1. / counts[sectors]
    weights = balanced
    for _ in range(4):
        root = np.sqrt(weights)
        fit,_,rank,singular = np.linalg.lstsq(design*root[:,None],depth*root,rcond=None)
        if rank != 6 or singular[-1] < singular[0]/100.:
            return None
        residual = depth-design@fit
        weights = balanced*np.minimum(1.,.20/np.maximum(np.abs(residual),1e-12))
    return fit


def _sector_indices(xy):
    return (xy[:,0]>=0).astype(np.intp) + 2*(xy[:,1]>=0)


def _shoulder(depth,design,ring):
    residual = np.empty(ring.sum())
    sectors = _sector_indices(design[ring,1:3])
    if np.min(np.bincount(sectors,minlength=4)) < MIN_SECTOR:
        return None
    d,h = design[ring],depth[ring]
    full = _fit_shoulder(d,h,sectors)
    if full is None:
        return None
    for sector in range(4):
        held = sectors==sector
        fit = _fit_shoulder(d[~held],h[~held],sectors[~held])
        if fit is None:
            return None
        residual[held] = h[held]-d[held]@fit
    return design@full,float(np.quantile(np.abs(residual),.90)),float(full[0])


def _edges(triangles):
    return np.unique(np.sort(np.vstack((triangles[:,[0,1]],triangles[:,[1,2]],triangles[:,[2,0]])),axis=1),axis=0)


def _component(candidate,edges,radial):
    live = np.flatnonzero(candidate)
    if not len(live):
        return candidate
    anchor = int(live[np.argmin(radial[live])])
    adjacency = {int(idx):[] for idx in live}
    for a,b in edges[candidate[edges].all(axis=1)]:
        adjacency[int(a)].append(int(b))
        adjacency[int(b)].append(int(a))
    selected = np.zeros_like(candidate)
    todo = [anchor]
    selected[anchor] = True
    while todo:
        for item in adjacency[todo.pop()]:
            if not selected[item]:
                selected[item] = True
                todo.append(item)
    return selected


def _aligned(reference,current,train):
    first,second = reference[train].mean(axis=0),current[train].mean(axis=0)
    u,_,vh = np.linalg.svd((reference[train]-first).T@(current[train]-second))
    # Rotation cannot swap sides; scale remains exactly the registered source unit.
    return (reference-first)@(u@np.diag([1.,1.,np.sign(np.linalg.det(u@vh))])@vh)+second


def _mode_fit(aligned,current_depth,train):
    midpoint = aligned.mean(axis=0)
    _,singular,vh = np.linalg.svd((aligned-midpoint)/np.sqrt(len(aligned)-1),full_matrices=False)
    rank = min(2,int((singular>1e-8).sum()))
    if rank == 0:
        return midpoint,np.zeros(0),0
    basis = vh[:rank].T*singular[:rank]
    design = basis[train]
    lhs = design.T@design + len(design)*RING_RIDGE_MM**2*np.eye(rank)
    fit = np.linalg.solve(lhs,design.T@(current_depth[train]-midpoint[train]))
    coefficient = np.clip(fit,-2.,2.)
    return midpoint+basis@coefficient,coefficient,midpoint.nbytes+basis.nbytes+coefficient.nbytes


def _reference_fit(references,points,triangles,domain,ring,xy,axis):
    names,qualified,records = [],[],[]
    rows = np.flatnonzero(domain)
    held_sectors = _sector_indices(xy[rows])
    in_ring = ring[rows]
    current = points[rows]
    current_depth = current@axis
    touched = domain[triangles].any(axis=1)
    for entry in references:
        name = entry["name"]
        source = np.asarray(entry["points_mm"],dtype=np.float64)
        topology = np.asarray(entry["triangles"])
        if (source.shape!=points.shape or topology.shape!=triangles.shape or topology.dtype.kind not in "iu"
                or np.any(topology<0) or np.any(topology>=len(points)) or not np.isfinite(source[rows]).all()
                or not np.array_equal(domain[topology].any(axis=1),touched)
                or not np.array_equal(topology[touched],triangles[touched])):
            records.append({"source":name,"status":"directed_local_correspondence_unverified"})
            continue
        source = source[rows]
        errors = []
        for sector in range(4):
            held = in_ring & (held_sectors == sector)
            pose = _aligned(source,current,in_ring & ~held)
            errors.extend(np.abs((pose[held]-current[held])@axis))
        error = float(np.quantile(errors,.90))
        qualifies = error <= MAX_DONOR_ERROR_MM
        records.append({"source":name,"status":"qualified" if qualifies else "local_pose_disagrees_on_withheld_ring",
                        "withheld_sector_p90_mm":error,"verified_incident_triangle_rows":int(touched.sum())})
        if qualifies:
            names.append(name)
            qualified.append(source)
    diagnostics = {"sources":records,"qualified_sources":len(qualified)}
    running = sorted((row for row in records if row["status"]=="qualified"),
                     key=lambda row:row["withheld_sector_p90_mm"])
    single = None
    aligned = None
    if running:
        single = np.zeros(len(points))
        nearest = int(np.argmin(np.linalg.norm(xy[rows],axis=1)))
        aligned = np.stack([_aligned(p,current,in_ring)@axis for p in qualified])
        leader = running[0]["source"]
        single[rows] = aligned[names.index(leader)]-current_depth
        deviations = aligned[:,nearest]-current_depth[nearest]
        diagnostics.update(closest_single_source=leader,closest_single_center_shift_mm=float(single[rows[nearest]]),
                           donor_center_shift_range_mm=[float(deviations.min()),float(deviations.max())])
    if len(qualified)<MIN_DONORS:
        return None,single,{**diagnostics,"status":"not_enough_qualified_nonheld_sources"}

    errors = []
    for sector in range(4):
        held = in_ring & (held_sectors==sector)
        train = in_ring & ~held
        aligned = np.stack([_aligned(p,current,train)@axis for p in qualified])
        inferred,_,_ = _mode_fit(aligned,current_depth,train)
        errors.extend(np.abs(inferred[held]-current_depth[held]))
    error = float(np.quantile(errors,.90))
    if error>MAX_RING_ERROR_MM:
        return None,single,{**diagnostics,"status":"expression_fit_ring_holdout_exceeds_error_gate",
                            "expression_withheld_sector_p90_mm":error}
    inferred,coefficients,fit_bytes = _mode_fit(aligned,current_depth,in_ring)
    diagnostics.update(status="supported_on_current_expression_ring",expression_withheld_sector_p90_mm=error,
                       mode_coefficients=coefficients.tolist(),coefficient_and_local_basis_bytes=int(fit_bytes))
    predicted = np.zeros(len(points))
    predicted[rows] = inferred-current_depth
    return predicted,single,diagnostics


def _allocate(weight,ceiling,amount):
    positive = weight>0
    cap = np.where(positive,ceiling,0.)
    amount = min(amount,float(cap.sum()))
    if amount==0.:
        return cap*0.
    upper = float(np.max(cap[positive]/weight[positive]))
    lower = 0.
    for _ in range(58):
        trial = (lower+upper)*.5
        if np.minimum(cap,weight*trial).sum()<amount:
            lower = trial
        else:
            upper = trial
    return np.minimum(cap,weight*upper)


def _gradient_limit(field,edges,lengths):
    gradient = float(np.max(np.abs(field[edges[:,0]]-field[edges[:,1]])/lengths,initial=0.))
    return field*min(1.,.98*MAX_GRADIENT/max(gradient,1e-10))


def _local_smoothing(local,interior,edges,lengths,radial,amount,peak):
    """Legacy one-ring means gated by surrounded native local depression evidence."""
    adjacent = {int(idx):[] for idx in np.flatnonzero(interior)}
    for a,b in edges[interior[edges].all(axis=1)]:
        adjacent[int(a)].append(int(b))
        adjacent[int(b)].append(int(a))
    demand = np.zeros(len(local))
    backed = np.zeros(len(local),dtype=bool)
    for idx,neighbors in adjacent.items():
        if len(neighbors)<5:
            continue
        samples = local[neighbors]-local[idx]
        angle = np.sort(np.arctan2(samples[:,1],samples[:,0]))
        if np.diff(np.r_[angle,angle[0]+2*np.pi]).max()>=.75*np.pi:
            continue
        design = np.column_stack((np.ones(len(samples)),samples[:,:2]))
        plane,_,rank,singular = np.linalg.lstsq(design,samples[:,2],rcond=None)
        if rank!=3 or singular[-1]<singular[0]/25.:
            continue
        noise = max(DENT_FLOOR_MM,float(np.abs(design@plane-samples[:,2]).max()))
        average = float(samples[:,2].mean())
        if plane[0]>2.*noise and average>noise:
            backed[idx] = True
            # One deterministic conservative pass. The affine test limits the
            # use of a mean on unevenly spaced native vertices.
            demand[idx] = min(plane[0],average)-noise
    component = _component(backed,edges,radial)
    support = int(component.sum())
    central = int(np.count_nonzero(component & (radial<.55)))
    evidence = {"local_smoothing_proven_vertices":support,"local_smoothing_central_vertices":central,
                "ideal_central_curve_known":False}
    if support<4 or central<3:
        return None,evidence
    taper = np.square(np.maximum(0.,1.-radial**2))*component
    cap = np.minimum(.98*peak,demand*taper)
    field = _gradient_limit(_allocate(demand*taper,cap,.98*amount),edges,lengths)
    if np.count_nonzero(field>MOTION_FLOOR_MM)<4:
        return None,evidence
    return field,{**evidence,"A_standalone_total_mm":float(field.sum()),"A_standalone_peak_mm":float(field.max())}


def expression_repair(current_mm,faces,anchor_mm,frame,editable,support,references,*,
                      aperture_mm,ring_mm,amount_mm,peak_mm,fit_options=None):
    """Return two outward-only displacement fields, matched in actual integrated dose.

    Native callers prove source identity, units, visibility and permissions before
    supplying the masks. This estimate does not confer edit authority. References
    contain only other poses of the same registered subject and directed triangles.
    The held pose and scoring truth must be excluded by their source registrations.
    """
    start = perf_counter_ns()
    points,triangles = np.asarray(current_mm,dtype=np.float64),np.asarray(faces)
    basis,anchor = np.asarray(frame,dtype=np.float64),np.asarray(anchor_mm,dtype=np.float64)
    allowed,seen = np.asarray(editable),np.asarray(support)
    zero = np.zeros(len(points))
    meta = {}

    def outcome(status,reason,A=None,B=None,single=None):
        return {"status":status,"reason":reason,"A_mm":zero if A is None else A,"B_mm":B,
                "single_mm":single,"meta":{**meta,"wall_ns":perf_counter_ns()-start}}

    if (points.ndim!=2 or points.shape[1]!=3 or triangles.ndim!=2 or triangles.shape[1]!=3
            or triangles.dtype.kind not in "iu" or np.any(triangles<0) or np.any(triangles>=len(points))
            or not np.isfinite(points).all() or anchor.shape!=(3,) or not np.isfinite(anchor).all()
            or basis.shape!=(3,3) or not np.isfinite(basis).all()
            or not np.allclose(basis.T@basis,np.eye(3),atol=2e-5) or np.linalg.det(basis)<0.
            or allowed.shape!=(len(points),) or seen.shape!=allowed.shape or allowed.dtype!=bool or seen.dtype!=bool
            or len(references)>DONOR_LIMIT or len({entry["name"] for entry in references})!=len(references)
            or fit_options or len(ring_mm)!=2 or not np.isfinite([aperture_mm,*ring_mm,amount_mm,peak_mm]).all()
            or not 0<aperture_mm<ring_mm[0]<ring_mm[1] or not 0<peak_mm<=amount_mm):
        return outcome("insufficient_evidence","invalid_fixed_surface_scope_or_amount")
    local = (points-anchor)@basis
    norm = np.linalg.norm(local[:,:2],axis=1)
    radial = norm/aperture_mm
    interior = allowed & (radial<1.)
    ring = seen & (norm>=ring_mm[0]) & (norm<=ring_mm[1])
    domain = ring|interior
    meta.update(ring_points=int(ring.sum()),licensed_aperture_points=int(interior.sum()),
                total_limit_mm=amount_mm,peak_limit_mm=peak_mm,radial_ranges_mm=[aperture_mm,*ring_mm])
    if ring.sum()<MIN_RING or domain.sum()>PATCH_LIMIT or interior.sum()<4:
        return outcome("insufficient_evidence","same_skin_ring_or_authorized_aperture_undercovered")

    edges = _edges(triangles[interior[triangles].any(axis=1)])
    distance = np.maximum(np.linalg.norm(points[edges[:,0]]-points[edges[:,1]],axis=1),1e-9)
    design = _quadratic(local[:,:2]/ring_mm[1])
    try:
        shape = _shoulder(local[:,2],design,ring)
    except np.linalg.LinAlgError:
        shape = None
    if shape is None or shape[1]>MAX_RING_ERROR_MM:
        if shape is not None:
            meta["shape_withheld_sector_p90_mm"] = shape[1]
        try:
            _,single,receipt = _reference_fit(references,points,triangles,domain,ring,local[:,:2],basis[:,2])
            field,evidence = _local_smoothing(local,interior,edges,distance,radial,amount_mm,peak_mm)
        except np.linalg.LinAlgError:
            return outcome("insufficient_evidence","local_surface_evidence_not_numerically_resolved")
        meta.update(expression_reference=receipt,**evidence)
        if field is None:
            return outcome("insufficient_evidence","whole_shoulder_unknown_and_no_coherent_local_basin",single=single)
        return outcome("proposed_geometry_only","bounded_local_smoothing_whole_shoulder_unknown",field,single=single)
    target,cv,anchor_depth = shape
    floor = max(DENT_FLOOR_MM,cv)
    inward = target-local[:,2]
    connected = _component(interior & (inward>floor),edges,radial)
    core = connected & (radial<.55)
    meta.update(shape_withheld_sector_p90_mm=cv,shape_center_outward_mm=anchor_depth,
                support_floor_mm=floor,coherent_basin_points=int(connected.sum()),
                supported_central_points=int(np.count_nonzero(core&(inward>2.*floor))))
    if anchor_depth<=2.*floor or meta["supported_central_points"]<3 or connected.sum()<4:
        return outcome("unchanged","current_geometry_does_not_confirm_a_coherent_dent")
    taper = np.square(np.maximum(0.,1.-radial**2))*connected
    available = np.maximum(0.,inward-floor)
    ceiling = np.minimum(.98*peak_mm,taper*available)
    geometric = taper*available**2/(available+floor)
    A = _gradient_limit(_allocate(geometric,ceiling,.98*amount_mm),edges,distance)
    if np.count_nonzero(A>MOTION_FLOOR_MM)<4:
        return outcome("unchanged","current_shape_bounded_stroke_below_motion_floor")

    try:
        inferred,single,receipt = _reference_fit(references,points,triangles,domain,ring,local[:,:2],basis[:,2])
    except np.linalg.LinAlgError:
        inferred,single,receipt = None,None,{"status":"local_expression_modes_not_numerically_resolved"}
    meta.update(expression_reference=receipt,A_standalone_total_mm=float(A.sum()),A_standalone_peak_mm=float(A.max()))
    if inferred is None:
        return outcome("proposed_geometry_only",receipt["status"],A,single=single)
    confidence = max(.05,.7*receipt["expression_withheld_sector_p90_mm"])
    expression = taper*np.maximum(0.,inferred-confidence)
    B = _gradient_limit(_allocate(expression,ceiling,.98*amount_mm),edges,distance)
    meta.update(B_standalone_total_mm=float(B.sum()),B_standalone_peak_mm=float(B.max()))
    total = min(A.sum(),B.sum())
    if total<=0. or np.count_nonzero(B>MOTION_FLOOR_MM)<4:
        return outcome("proposed_geometry_only","expression_target_does_not_support_outward_repair",A,single=single)
    # A global scale preserves all point and edge ceilings and makes the native
    # A/B integrated amounts identical without artificial fills at weak sites.
    A,B = A*(total/A.sum()),B*(total/B.sum())
    if min(np.count_nonzero(A>MOTION_FLOOR_MM),np.count_nonzero(B>MOTION_FLOOR_MM))<4:
        return outcome("proposed_geometry_only","safe_equal_expression_dose_below_motion_floor",
                       _gradient_limit(_allocate(geometric,ceiling,.98*amount_mm),edges,distance),single=single)
    meta.update(equal_total_mm=float(total),A_peak_mm=float(A.max()),B_peak_mm=float(B.max()),
                common_point_cap_mm=.98*peak_mm, common_gradient_cap=.98*MAX_GRADIENT)
    return outcome("proposed_equal_dose","current_basin_and_expression_ring_supported",A,B,single)
