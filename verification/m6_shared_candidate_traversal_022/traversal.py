"""Fair full, per-version dirty, and shared-mask fixed-tree broad phases.

All indices are caller-validated stable primitive slots. This module neither
assigns native identities nor classifies triangle intersections. Nonfinite or
exactly degenerate supplied triangles are rejected, never silently omitted.
"""

from dataclasses import dataclass
import time

import numpy as np


LEAF_SIZE=8


@dataclass(slots=True)
class Tree:
    base_vertices: np.ndarray
    faces: np.ndarray
    order: np.ndarray
    left: np.ndarray
    right: np.ndarray
    parent: np.ndarray
    start: np.ndarray
    stop: np.ndarray
    primitive_leaf: np.ndarray
    base_primitive_min: np.ndarray
    base_primitive_max: np.ndarray
    base_node_min: np.ndarray
    base_node_max: np.ndarray
    primitive_left_bits: np.ndarray
    primitive_right_bits: np.ndarray
    node_left_bits: np.ndarray
    node_right_bits: np.ndarray
    unrestricted_domain: bool
    expansions: dict
    root: int
    aabb_padding: float
    telemetry: dict


@dataclass(slots=True)
class Bounds:
    primitive_min: np.ndarray
    primitive_max: np.ndarray
    node_min: np.ndarray
    node_max: np.ndarray
    dirty_faces: np.ndarray
    dirty_nodes: np.ndarray
    primitive_dirty_bits: list
    node_dirty_bits: list
    telemetry: dict


@dataclass(slots=True)
class ValidatedInputs:
    vertices: np.ndarray
    dirty_faces: np.ndarray
    tree: Tree
    telemetry: dict


@dataclass(slots=True)
class TraversalResult:
    pairs: dict
    telemetry: dict
    status: str="enumerated"

    def __iter__(self):
        yield self.pairs
        yield self.telemetry


def public_spec():
    return dict(model="022_fixed_BVH_full_dirty_shared_v1",leaf_size=LEAF_SIZE,
        tree="deterministic stable centroid median split on longest centroid axis; fixed primitive slots and order",
        aabb="float64 closed boxes; common caller-frozen nonnegative padding; strict disjoint test",
        domain="symmetric union of supplied left/right stable primitive groups; same-group supported; each unordered pair emitted at most once",
        dirty="actual source float64 bit changes at any triangle corner; never weight support or AABB-change proxy",
        refit="shared bind_versions validates actual dirty geometry once; same dense baseline-copy representation for every route; hot refit recomputes changed leaves and true ancestors for B/C; full=True independently recomputes all boxes for A",
        A="full same-version self-tree enumeration",
        B="per-version dual-tree enumeration with dirty-leaf/ancestor pruning; only pairs incident to actual dirty primitives",
        C="same incremental bounds and leaf expansion as B; shared node-pair stack carries monotonically shrinking version bits; active conservative envelope then actual same-version box tests",
        single_version_C="direct B scheduling, honestly reported",
        exact_results="not handled here; caller may use the identical exact cache for B/C; unchanged baseline classifications are inherited and dirty baseline nonempty pairs absent from new broad phase are disjoint",
        invalid="nonfinite or zero cross-product triangles raise with slots; caller retains excluded/common unstable domain as unknown",
        telemetry="vector lanes count as separate actual box tests; envelope tests separate; no narrow-phase or Blender work included")


def _vertices(values,label):
    values=np.asarray(values)
    if values.dtype!=np.float64 or values.ndim!=2 or values.shape[1]!=3:
        raise ValueError(label+"_requires_float64_N_by_3")
    if not np.isfinite(values).all(): raise ValueError(label+"_nonfinite_coordinates_cannot_be_bounded")
    return values


def _check_triangles(vertices,faces,label):
    if not len(faces): return
    triangles=vertices[faces]
    cross=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    bad=np.flatnonzero(~np.isfinite(cross).all(axis=1)|np.all(cross==0,axis=1))
    if len(bad): raise ValueError(label+"_invalid_triangles_require_common_unknown_exclusion:"+str(bad.tolist()))


def _domain_ids(values,n):
    values=np.asarray(values)
    if not values.size: return np.empty(0,dtype=np.int64)
    if values.dtype==bool:
        if values.shape!=(n,): raise ValueError("domain_boolean_mask_shape_changed")
        return np.flatnonzero(values)
    if values.ndim!=1 or not np.issubdtype(values.dtype,np.integer): raise ValueError("domain_requires_slot_IDs_or_boolean_mask")
    values=np.unique(values.astype(np.int64,copy=False))
    if (values<0).any() or (values>=n).any(): raise ValueError("domain_primitive_slot_out_of_range")
    return values


def prepare(base_vertices,faces,*,allowed_domains=None,leaf_size=LEAF_SIZE,aabb_padding=0.0):
    """Prepare one baseline tree and all common representation opportunities.

    allowed_domains is a list of (left stable-slot IDs, right stable-slot IDs).
    None means all unordered pairs; an empty list declares an empty pair domain.
    """
    started,cpu=time.perf_counter(),time.process_time()
    V=_vertices(base_vertices,"baseline")
    F=np.asarray(faces)
    if F.ndim!=2 or F.shape[1]!=3 or not np.issubdtype(F.dtype,np.integer):
        raise ValueError("stable_faces_require_integer_M_by_3_rows")
    F=F.astype(np.int64,copy=False)
    if len(F) and ((F<0).any() or (F>=len(V)).any()): raise ValueError("stable_face_vertex_row_out_of_range")
    if not isinstance(leaf_size,(int,np.integer)) or leaf_size<1 or leaf_size>64:
        raise ValueError("leaf_size_requires_integer_1_to_64")
    padding=float(aabb_padding)
    if not np.isfinite(padding) or padding<0: raise ValueError("common_AABB_padding_requires_nonnegative_finite_scalar")
    _check_triangles(V,F,"baseline")
    n=len(F)
    if n:
        corners=V[F]; pmin=corners.min(axis=1)-padding; pmax=corners.max(axis=1)+padding
        centers=(pmin+pmax)*.5
    else:
        pmin=np.empty((0,3)); pmax=np.empty((0,3)); centers=np.empty((0,3))
    unrestricted=allowed_domains is None
    domains=[(np.arange(n),np.arange(n))] if unrestricted else list(allowed_domains)
    if len(domains)>63: raise ValueError("at_most_63_pair_domains_supported_by_common_uint64_representation")
    left_bits=np.zeros(n,dtype=np.uint64); right_bits=np.zeros(n,dtype=np.uint64)
    for k,pair in enumerate(domains):
        if len(pair)!=2: raise ValueError("each_allowed_domain_requires_left_and_right_slots")
        bit=np.uint64(1<<k)
        left_bits[_domain_ids(pair[0],n)]|=bit; right_bits[_domain_ids(pair[1],n)]|=bit
    order=[]; left=[]; right=[]; parent=[]; start=[]; stop=[]; leaf_for=np.full(n,-1,dtype=np.int64)
    nmin=[]; nmax=[]; nlbits=[]; nrbits=[]

    def build(slots,p):
        node=len(left); left.append(-1); right.append(-1); parent.append(p)
        start.append(len(order)); stop.append(-1); nmin.append(pmin[slots].min(axis=0)); nmax.append(pmax[slots].max(axis=0))
        nlbits.append(np.bitwise_or.reduce(left_bits[slots],initial=np.uint64(0)))
        nrbits.append(np.bitwise_or.reduce(right_bits[slots],initial=np.uint64(0)))
        if len(slots)<=leaf_size:
            order.extend(slots.tolist()); leaf_for[slots]=node
        else:
            axis=int(np.argmax(np.ptp(centers[slots],axis=0)))
            ranked=slots[np.argsort(centers[slots,axis],kind="stable")]; middle=len(ranked)//2
            left[node]=build(ranked[:middle],node); right[node]=build(ranked[middle:],node)
        stop[node]=len(order)
        return node

    root=build(np.arange(n,dtype=np.int64),-1) if n else -1
    expansions={}
    for a in range(1,leaf_size+1):
        expansions[(a,a,True)]=np.triu_indices(a,1)
        for b in range(1,leaf_size+1):
            expansions[(a,b,False)]=(np.repeat(np.arange(a),b),np.tile(np.arange(b),a))
    result=Tree(V.copy(),F.copy(),np.asarray(order,dtype=np.int64),np.asarray(left,dtype=np.int64),
        np.asarray(right,dtype=np.int64),np.asarray(parent,dtype=np.int64),np.asarray(start,dtype=np.int64),
        np.asarray(stop,dtype=np.int64),leaf_for,pmin,pmax,np.asarray(nmin,dtype=np.float64).reshape(-1,3),
        np.asarray(nmax,dtype=np.float64).reshape(-1,3),left_bits,right_bits,np.asarray(nlbits,dtype=np.uint64),
        np.asarray(nrbits,dtype=np.uint64),unrestricted,expansions,root,padding,{})
    result.telemetry=dict(primitive_count=n,node_count=len(left),leaf_count=int(np.count_nonzero(result.left<0)),
        allowed_domain_count=len(domains),leaf_size=int(leaf_size),wall_s=time.perf_counter()-started,
        CPU_s=time.process_time()-cpu,array_bytes=sum(v.nbytes for v in (result.base_vertices,result.faces,result.order,
            result.left,result.right,result.parent,result.start,result.stop,result.primitive_leaf,pmin,pmax,
            result.base_node_min,result.base_node_max,left_bits,right_bits,result.node_left_bits,result.node_right_bits)),
        empty_stable_domain=n==0)
    return result


def bind_versions(tree,versions_vertices,dirty_faces=None):
    """Once-per-frozen-input common validation; reusable by every hot route."""
    started,cpu=time.perf_counter(),time.process_time()
    versions=np.asarray(versions_vertices)
    if versions.dtype!=np.float64 or versions.ndim!=3 or versions.shape[1:]!=tree.base_vertices.shape:
        raise ValueError("versions_require_float64_K_by_N_by_3_same_source_rows")
    if not np.isfinite(versions).all(): raise ValueError("nonfinite_version_cannot_enter_stable_BVH")
    kcount=len(versions); n=len(tree.faces)
    provided=None if dirty_faces is None else np.asarray(dirty_faces)
    if provided is not None and (provided.dtype!=bool or provided.shape!=(kcount,n)):
        raise ValueError("actual_dirty_faces_require_boolean_K_by_M")
    actual=np.zeros((kcount,n),dtype=bool)
    for k,V in enumerate(versions):
        changed=np.any(V.view(np.uint64)!=tree.base_vertices.view(np.uint64),axis=1)
        actual[k]=changed[tree.faces].any(axis=1)
        if provided is not None and not np.array_equal(actual[k],provided[k]):
            raise ValueError("dirty_mask_not_equal_to_actual_geometry_bytes_version_"+str(k))
        _check_triangles(V,tree.faces,"version_"+str(k))
    frozen=versions.copy(); frozen.setflags(write=False); actual.setflags(write=False)
    return ValidatedInputs(frozen,actual,tree,dict(validation="actual full float64 bytes, finite coordinates, valid triangle cross products",
        wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,array_bytes=frozen.nbytes+actual.nbytes))


def refit(tree,versions_vertices,dirty_faces=None,*,full=False):
    """Common B/C hot refit; pass bind_versions result to reuse validation."""
    started,cpu=time.perf_counter(),time.process_time()
    bound=versions_vertices if isinstance(versions_vertices,ValidatedInputs) else bind_versions(tree,versions_vertices,dirty_faces)
    if bound.tree is not tree: raise ValueError("validated_inputs_belong_to_different_tree")
    if isinstance(versions_vertices,ValidatedInputs) and dirty_faces is not None:
        raise ValueError("validated_inputs_already_bind_actual_dirty_masks")
    versions=bound.vertices; actual=bound.dirty_faces; kcount=len(versions); n=len(tree.faces); nodes=len(tree.left)
    if full:
        pmin=np.empty((kcount,n,3)); pmax=np.empty((kcount,n,3))
        nmin=np.empty((kcount,nodes,3)); nmax=np.empty((kcount,nodes,3))
    else:
        pmin=np.broadcast_to(tree.base_primitive_min,(kcount,n,3)).copy()
        pmax=np.broadcast_to(tree.base_primitive_max,(kcount,n,3)).copy()
        nmin=np.broadcast_to(tree.base_node_min,(kcount,nodes,3)).copy()
        nmax=np.broadcast_to(tree.base_node_max,(kcount,nodes,3)).copy()
    dirty_nodes=np.zeros((kcount,nodes),dtype=bool); per_version=[]
    leaves_all=np.flatnonzero(tree.left<0)
    for k,V in enumerate(versions):
        dirty=np.flatnonzero(actual[k]); leaves=np.unique(tree.primitive_leaf[dirty])
        ancestors=set()
        for leaf in leaves:
            node=int(leaf)
            while node>=0 and not dirty_nodes[k,node]:
                dirty_nodes[k,node]=True
                if tree.left[node]>=0: ancestors.add(node)
                node=int(tree.parent[node])
        recompute=np.arange(n,dtype=np.int64) if full else dirty
        if len(recompute):
            corners=V[tree.faces[recompute]]
            pmin[k,recompute]=corners.min(axis=1)-tree.aabb_padding
            pmax[k,recompute]=corners.max(axis=1)+tree.aabb_padding
        update_leaves=leaves_all if full else leaves
        for node in update_leaves:
            slots=tree.order[tree.start[node]:tree.stop[node]]
            nmin[k,node]=pmin[k,slots].min(axis=0); nmax[k,node]=pmax[k,slots].max(axis=0)
        update_ancestors=np.flatnonzero(tree.left>=0)[::-1] if full else sorted(ancestors,reverse=True)
        for node in update_ancestors:
            a,b=tree.left[node],tree.right[node]
            nmin[k,node]=np.minimum(nmin[k,a],nmin[k,b]); nmax[k,node]=np.maximum(nmax[k,a],nmax[k,b])
        per_version.append(dict(version=k,actual_dirty_primitives=len(dirty),actual_dirty_leaves=len(leaves),
            actual_dirty_ancestors=len(ancestors),actual_dirty_nodes=int(dirty_nodes[k].sum()),
            recomputed_primitives=len(recompute),recomputed_leaves=len(update_leaves),
            recomputed_ancestors=len(update_ancestors),refit_updated_nodes=len(update_leaves)+len(update_ancestors)))
    byte_count=sum(array.nbytes for array in (pmin,pmax,nmin,nmax,actual,dirty_nodes))
    return Bounds(pmin,pmax,nmin,nmax,actual,dirty_nodes,[],[],
        dict(mode="full" if full else "incremental",by_version=per_version,
            copied_box_bytes=0 if full else pmin.nbytes+pmax.nbytes+nmin.nbytes+nmax.nbytes,array_bytes=byte_count,
            dirty_validation="once in common bind_versions; includes signed zero",shared_input_validation=bound.telemetry,
            validation_reused=isinstance(versions_vertices,ValidatedInputs),
            wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu))


def _versions(bounds,version_indices):
    selected=list(range(len(bounds.dirty_faces))) if version_indices is None else [int(k) for k in version_indices]
    if len(set(selected))!=len(selected) or any(k<0 or k>=len(bounds.dirty_faces) for k in selected):
        raise ValueError("version_indices_must_be_unique_in_range")
    return selected


def _allowed_node(tree,a,b):
    return tree.unrestricted_domain or bool((tree.node_left_bits[a]&tree.node_right_bits[b])|(tree.node_right_bits[a]&tree.node_left_bits[b]))


def _children(tree,a,b):
    if a==b:
        left,right=int(tree.left[a]),int(tree.right[a])
        return ((left,left),(left,right),(right,right))
    if tree.left[b]<0 or (tree.left[a]>=0 and tree.stop[a]-tree.start[a]>=tree.stop[b]-tree.start[b]):
        return ((int(tree.left[a]),b),(int(tree.right[a]),b))
    return ((a,int(tree.left[b])),(a,int(tree.right[b])))


def _leaf_pairs(tree,a,b):
    aa=tree.order[tree.start[a]:tree.stop[a]]; bb=tree.order[tree.start[b]:tree.stop[b]]
    ia,ib=tree.expansions[(len(aa),len(bb),a==b)]
    first,second=aa[ia],bb[ib]
    if not tree.unrestricted_domain:
        valid=((tree.primitive_left_bits[first]&tree.primitive_right_bits[second])
               |(tree.primitive_right_bits[first]&tree.primitive_left_bits[second]))!=0
        first,second=first[valid],second[valid]
    return first,second


def _counter():
    return dict(node_pair_visits=0,node_pair_version_visits=0,node_box_tests=0,primitive_box_tests=0,
        broad_pairs=0,envelope_tests=0,envelope_prunes=0,dirty_node_prunes=0,
        child_pairs_considered=0,domain_node_prunes=0,cleared_version_bits=0)


def _final_pairs(blocks):
    if not blocks: return np.empty((0,2),dtype=np.int64)
    pairs=np.concatenate(blocks,axis=0)
    pairs.sort(axis=1)
    return pairs[np.lexsort((pairs[:,1],pairs[:,0]))]


def _overlap_scalar(lower_a,upper_a,lower_b,upper_b):
    return not (upper_a[0]<lower_b[0] or upper_b[0]<lower_a[0]
                or upper_a[1]<lower_b[1] or upper_b[1]<lower_a[1]
                or upper_a[2]<lower_b[2] or upper_b[2]<lower_a[2])


def _single(tree,bounds,k,dirty_only):
    stats=_counter(); blocks=[]
    if tree.root<0: return np.empty((0,2),dtype=np.int64),stats
    if not _allowed_node(tree,tree.root,tree.root):
        stats["domain_node_prunes"]+=1; return np.empty((0,2),dtype=np.int64),stats
    if dirty_only and not bounds.dirty_nodes[k,tree.root]:
        stats["dirty_node_prunes"]+=1; return np.empty((0,2),dtype=np.int64),stats
    stack=[(tree.root,tree.root)]
    while stack:
        a,b=stack.pop(); stats["node_pair_visits"]+=1; stats["node_pair_version_visits"]+=1
        if a!=b:
            stats["node_box_tests"]+=1
            if not _overlap_scalar(bounds.node_min[k,a],bounds.node_max[k,a],bounds.node_min[k,b],bounds.node_max[k,b]): continue
        if tree.left[a]<0 and tree.left[b]<0:
            first,second=_leaf_pairs(tree,a,b)
            if dirty_only:
                relevant=bounds.dirty_faces[k,first]|bounds.dirty_faces[k,second]
                first,second=first[relevant],second[relevant]
            stats["primitive_box_tests"]+=len(first)
            hit=np.all(bounds.primitive_max[k,first]>=bounds.primitive_min[k,second],axis=1)&np.all(bounds.primitive_max[k,second]>=bounds.primitive_min[k,first],axis=1)
            if hit.any(): blocks.append(np.column_stack((first[hit],second[hit])))
        else:
            children=_children(tree,a,b); stats["child_pairs_considered"]+=len(children)
            for x,y in children:
                if not _allowed_node(tree,x,y): stats["domain_node_prunes"]+=1
                elif dirty_only and not (bounds.dirty_nodes[k,x] or bounds.dirty_nodes[k,y]): stats["dirty_node_prunes"]+=1
                else: stack.append((x,y))
    pairs=_final_pairs(blocks); stats["broad_pairs"]=len(pairs)
    return pairs,stats


def _aggregate(route,pairs,by_version,stats,tree,bounds,started,cpu,**extra):
    return TraversalResult(pairs,dict(route=route,totals=stats,by_version=by_version,
        refit=bounds.telemetry,tree_node_count=len(tree.left),primitive_count=len(tree.faces),
        enumeration="full" if route=="A" else "complete_dirty_delta",
        box_tests_count_scalar_version_lanes=True,wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,**extra),
        status="empty_stable_domain" if tree.root<0 else "enumerated")


def A(tree,bounds,version_indices=None):
    """Full independent same-version broad-phase enumeration."""
    started,cpu=time.perf_counter(),time.process_time(); pairs={}; by_version={}; totals=_counter()
    for k in _versions(bounds,version_indices):
        pairs[k],by_version[k]=_single(tree,bounds,k,False)
        for key,value in by_version[k].items(): totals[key]+=value
    return _aggregate("A",pairs,by_version,totals,tree,bounds,started,cpu)


def B(tree,bounds,version_indices=None):
    """Strong per-version dirty dual-tree path, with shared refit and leaf arrays."""
    started,cpu=time.perf_counter(),time.process_time(); pairs={}; by_version={}; totals=_counter()
    for k in _versions(bounds,version_indices):
        pairs[k],by_version[k]=_single(tree,bounds,k,True)
        for key,value in by_version[k].items(): totals[key]+=value
    return _aggregate("B",pairs,by_version,totals,tree,bounds,started,cpu)


def _bit_indices(mask):
    result=[]
    while mask:
        bit=mask&-mask; result.append(bit.bit_length()-1); mask^=bit
    return np.asarray(result,dtype=np.int64)


def C(tree,bounds,version_indices=None):
    """Shared node-pair scheduling; no mixed-version geometric box test."""
    started,cpu=time.perf_counter(),time.process_time(); selected=_versions(bounds,version_indices)
    if len(selected)<=1:
        result=B(tree,bounds,selected); result.telemetry["route"]="C"; result.telemetry["scheduler"]="single_version_B"
        result.telemetry["wall_s"]=time.perf_counter()-started; result.telemetry["CPU_s"]=time.process_time()-cpu
        return result
    stats=_counter(); by_version={k:_counter() for k in selected}; blocks={k:[] for k in selected}
    mask_started=time.perf_counter(); node_bits=[0]*len(tree.left); mask_rows=0
    for k in selected:
        bit=1<<k; dirty_rows=np.flatnonzero(bounds.dirty_nodes[k]); mask_rows+=len(dirty_rows)
        for node in dirty_rows: node_bits[int(node)]|=bit
    mask_wall=time.perf_counter()-mask_started
    mask=sum(1<<k for k in selected)
    relevant=0 if tree.root<0 else mask&node_bits[tree.root]
    stack=[]
    if tree.root>=0 and not _allowed_node(tree,tree.root,tree.root): stats["domain_node_prunes"]+=1
    elif relevant: stack=[(tree.root,tree.root,relevant)]
    elif tree.root>=0: stats["dirty_node_prunes"]+=1
    stats["cleared_version_bits"]+=mask.bit_count()-relevant.bit_count()
    while stack:
        a,b,current=stack.pop(); stats["node_pair_visits"]+=1
        relevant=current
        active=_bit_indices(relevant)
        stats["node_pair_version_visits"]+=len(active)
        for k in active:
            by_version[int(k)]["node_pair_version_visits"]+=1
            by_version[int(k)]["node_pair_visits"]+=1
        if a!=b:
            lower_a=bounds.node_min[active,a]; upper_a=bounds.node_max[active,a]
            lower_b=bounds.node_min[active,b]; upper_b=bounds.node_max[active,b]
            if len(active)>1:
                stats["envelope_tests"]+=1
                if np.any(upper_a.max(axis=0)<lower_b.min(axis=0)) or np.any(upper_b.max(axis=0)<lower_a.min(axis=0)):
                    stats["envelope_prunes"]+=1; stats["cleared_version_bits"]+=len(active); continue
            hit=np.all(upper_a>=lower_b,axis=1)&np.all(upper_b>=lower_a,axis=1)
            stats["node_box_tests"]+=len(active)
            for k in active: by_version[int(k)]["node_box_tests"]+=1
            for k in active[~hit]: relevant&=~(1<<int(k))
            stats["cleared_version_bits"]+=int((~hit).sum())
            active=active[hit]
            if not len(active): continue
        if tree.left[a]<0 and tree.left[b]<0:
            first,second=_leaf_pairs(tree,a,b)
            if not len(first): continue
            eligible=bounds.dirty_faces[active[:,None],first]|bounds.dirty_faces[active[:,None],second]
            version_pos,pair_pos=np.nonzero(eligible)
            actual_versions=active[version_pos]; aa,bb=first[pair_pos],second[pair_pos]
            hit=np.all(bounds.primitive_max[actual_versions,aa]>=bounds.primitive_min[actual_versions,bb],axis=1)&np.all(bounds.primitive_max[actual_versions,bb]>=bounds.primitive_min[actual_versions,aa],axis=1)
            stats["primitive_box_tests"]+=len(actual_versions)
            for k in active:
                lane=actual_versions==k; by_version[int(k)]["primitive_box_tests"]+=int(lane.sum())
                passed=lane&hit
                if passed.any(): blocks[int(k)].append(np.column_stack((aa[passed],bb[passed])))
        else:
            children=_children(tree,a,b); stats["child_pairs_considered"]+=len(children)
            for x,y in children:
                if not _allowed_node(tree,x,y): stats["domain_node_prunes"]+=1; continue
                child_mask=relevant&(node_bits[x]|node_bits[y])
                stats["cleared_version_bits"]+=relevant.bit_count()-child_mask.bit_count()
                if child_mask: stack.append((x,y,child_mask))
                else: stats["dirty_node_prunes"]+=1
    pairs={k:_final_pairs(blocks[k]) for k in selected}
    for k in selected: by_version[k]["broad_pairs"]=len(pairs[k])
    stats["broad_pairs"]=sum(len(v) for v in pairs.values())
    return _aggregate("C",pairs,by_version,stats,tree,bounds,started,cpu,scheduler="shared_monotone_version_mask",
        candidate_mask_preparation_wall_s=mask_wall,candidate_mask_preparation_dirty_nodes=mask_rows,
        candidate_mask_preparation_scope="C-only scheduler overhead, included in C wall; B does not build these masks")


def synthetic_preflight():
    """Small independent box enumeration; no archived or benchmark inputs."""
    vertices=[]; faces=[]
    for i in range(12):
        x=(i%4)*1.2; y=(i//4)*1.2; z=(i%2)*.05
        faces.append([len(vertices),len(vertices)+1,len(vertices)+2])
        vertices.extend(((x,y,z),(x+1.0,y,z),(x,y+1.0,z)))
    V=np.asarray(vertices,dtype=np.float64); F=np.asarray(faces,dtype=np.int64)
    versions=np.repeat(V[None],4,axis=0)
    versions[1,F[1],0]-=.4; versions[2,F[8],1]-=1.3
    versions[3,F[[1,2]].reshape(-1),0]-=.5
    domains=[(np.arange(6),np.arange(6,12)),(np.arange(4),np.arange(4))]
    tree=prepare(V,F,allowed_domains=domains,leaf_size=3)
    bound=bind_versions(tree,versions)
    full=refit(tree,bound,full=True); incremental=refit(tree,bound)
    a=A(tree,full); b=B(tree,incremental); c=C(tree,incremental)
    expected={}; expected_dirty={}
    for k in range(len(versions)):
        slots=versions[k,F]; lower=slots.min(axis=1); upper=slots.max(axis=1); pairs=[]
        for i in range(len(F)):
            for j in range(i+1,len(F)):
                allowed=any((i in left and j in right) or (j in left and i in right) for left,right in domains)
                if allowed and np.all(upper[i]>=lower[j]) and np.all(upper[j]>=lower[i]): pairs.append((i,j))
        expected[k]=np.asarray(pairs,dtype=np.int64).reshape(-1,2)
        expected_dirty[k]=np.asarray([pair for pair in pairs if incremental.dirty_faces[k,list(pair)].any()],dtype=np.int64).reshape(-1,2)
    checks=dict(full_equals_independent_boxes=all(np.array_equal(a.pairs[k],expected[k]) for k in expected),
        dirty_equals_independent_boxes=all(np.array_equal(b.pairs[k],expected_dirty[k]) for k in expected),
        shared_equals_strong_B=all(np.array_equal(c.pairs[k],b.pairs[k]) for k in expected),
        incremental_node_boxes_exact=np.array_equal(full.node_min,incremental.node_min) and np.array_equal(full.node_max,incremental.node_max),
        incremental_primitive_boxes_exact=np.array_equal(full.primitive_min,incremental.primitive_min) and np.array_equal(full.primitive_max,incremental.primitive_max),
        zero_change_delta_empty=len(b.pairs[0])==len(c.pairs[0])==0,
        no_duplicate_unordered_pairs=all(len(p)==len(set(map(tuple,p.tolist()))) for p in c.pairs.values()),
        single_candidate_shared_uses_B=C(tree,incremental,[1]).telemetry["scheduler"]=="single_version_B")
    empty=prepare(V,np.empty((0,3),dtype=np.int64)); empty_bounds=refit(empty,bind_versions(empty,versions))
    checks["empty_stable_domain_explicit"]=C(empty,empty_bounds).status=="empty_stable_domain"
    try:
        wrong=incremental.dirty_faces.copy(); wrong[1,1]=False; refit(tree,versions,wrong)
        checks["false_dirty_mask_rejected"]=False
    except ValueError: checks["false_dirty_mask_rejected"]=True
    # The active envelopes overlap only by mixing different versions' endpoints.
    # Each actual same-version pair is disjoint and must never be emitted.
    small=np.asarray([[0,0,0],[.4,0,0],[0,.4,0],[3,0,0],[3.4,0,0],[3,.4,0]],dtype=np.float64)
    sf=np.asarray([[0,1,2],[3,4,5]],dtype=np.int64)
    mixed=np.repeat(small[None],2,axis=0); mixed[0,:3,0]+=1; mixed[1,3:,0]-=2
    st=prepare(small,sf,leaf_size=1); sb=refit(st,bind_versions(st,mixed)); sc=C(st,sb)
    checks["mixed_version_endpoint_envelope_cannot_emit_pair"]=not any(len(v) for v in sc.pairs.values()) and sc.telemetry["totals"]["envelope_tests"]>0
    touching=small.copy(); touching[3:,0]-=2.6
    touch_versions=np.repeat(touching[None],2,axis=0); touch_versions[1,3:,0]+=2
    tt=prepare(touching,sf,allowed_domains=[([0],[1]),([0],[1])],leaf_size=1)
    tb=refit(tt,bind_versions(tt,touch_versions)); ta=A(tt,refit(tt,bind_versions(tt,touch_versions),full=True))
    tdirty=B(tt,tb); tc=C(tt,tb)
    checks["closed_boundary_box_contact_preserved"]=np.array_equal(ta.pairs[0],np.asarray([[0,1]],dtype=np.int64))
    checks["baseline_pair_can_disappear"]=len(ta.pairs[1])==len(tdirty.pairs[1])==len(tc.pairs[1])==0
    checks["overlapping_domains_do_not_duplicate_pair"]=len(ta.pairs[0])==1
    checks["version_lane_box_counters_exact"]=sum(row["node_box_tests"] for row in c.telemetry["by_version"].values())==c.telemetry["totals"]["node_box_tests"] and sum(row["primitive_box_tests"] for row in c.telemetry["by_version"].values())==c.telemetry["totals"]["primitive_box_tests"]
    try:
        bad=small.copy(); bad[2]=bad[1]; prepare(bad,sf)
        checks["degenerate_domain_not_silently_empty"]=False
    except ValueError: checks["degenerate_domain_not_silently_empty"]=True
    return dict(status="pass" if all(checks.values()) else "fail",checks=checks,
        fixture="12 independent synthetic triangles, unrelated and two-endpoint updates, disjoint and same-group domains",
        pair_counts={str(k):len(v) for k,v in a.pairs.items()},dirty_pair_counts={str(k):len(v) for k,v in b.pairs.items()},
        B=b.telemetry["totals"],C=c.telemetry["totals"])
