"""Research-only 035 scoring on original PNG pixels and separately traced native faces."""
from __future__ import annotations

from hashlib import file_digest
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image


THRESHOLDS = (1, 2, 4, 8)
CLUSTER_THRESHOLD = 4
CONFIRMING_SAMPLES = 5
CONDITIONS = {"matched", "normal_only", "lighting_only", "occluded", "same_state"}
HOW_MANY_REPRESENTATIVES = 12


def _png(path):
    file = Path(path).resolve(strict=True)
    with file.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        with Image.open(stream) as source:
            if source.format != "PNG":
                raise ValueError("The comparison requires original PNG bytes")
            pixels = np.asarray(source.convert("RGBA"))
    return pixels, {"path": str(file), "sha256": digest, "encoded_bytes": file.stat().st_size,
                    "native_size": list(pixels.shape[:2][::-1])}


def _difference(a, b):
    return np.max(np.abs(a[:, :, :3].astype(np.int16) - b[:, :, :3]), axis=2).astype(np.uint8)


def _counts(delta, covered=None):
    values = delta if covered is None else delta[covered]
    return {str(step): int(np.count_nonzero(values >= step)) for step in THRESHOLDS}


def _boolean_mask(value, size, label):
    data = np.asarray(value)
    if data.dtype != np.dtype(bool) or data.shape != size:
        raise ValueError(label + " mask has the wrong native shape or dtype")
    return data


def _coordinate_maps(correspondence, shape, count):
    if isinstance(correspondence, (str, Path)):
        with np.load(correspondence, allow_pickle=False) as packet:
            return _coordinate_maps(packet, shape, count)
    pixels = np.asarray(correspondence["xy"])
    a, b = (np.asarray(correspondence[key]) for key in ("before_hits", "after_hits"))
    h, w = shape
    if (pixels.ndim != 2 or pixels.shape[-1] != 2 or pixels.dtype.kind not in "iu"
            or a.shape != (len(pixels), CONFIRMING_SAMPLES) or b.shape != a.shape
            or a.dtype.kind not in "iu" or b.dtype.kind not in "iu"
            or np.any(a < -1) or np.any(a >= count) or np.any(b < -1) or np.any(b >= count)):
        raise ValueError("Invalid native pixel address or first-hit samples")
    xx, yy = pixels.T
    if (np.any(xx < 0) or np.any(xx >= w) or np.any(yy < 0) or np.any(yy >= h)
            or len(np.unique(yy.astype(np.int64) * w + xx)) != len(xx)):
        raise ValueError("Pixel addresses repeat or fall outside the original image")
    traced = np.zeros(shape, dtype=bool)
    traced[yy, xx] = True
    clean_a = (a[:, 0] >= 0) & np.all(a == a[:, :1], axis=1)
    clean_b = (b[:, 0] >= 0) & np.all(b == b[:, :1], axis=1)
    stable = clean_a & clean_b & (a[:, 0] == b[:, 0])
    faces = np.full(shape, -1, dtype=np.int32)
    faces[yy[stable], xx[stable]] = a[stable, 0]
    detail = {
        "traced": int(traced.sum()), "stable_in_both": int(stable.sum()),
        "different_first_hit_face": int((clean_a & clean_b & ~stable).sum()),
        "split_edge_or_missing_source_sample": int((~(clean_a & clean_b)).sum()),
    }
    return traced, faces, detail


def _shared_edges(triangles):
    """Only an oppositely oriented native edge with exactly two incident triangles can join."""
    by_edge = {}
    shared = set()
    for face, (a, b, c) in enumerate(triangles.tolist()):
        for i, j in ((a,b),(b,c),(c,a)):
            edge = min(i,j),max(i,j)
            by_edge.setdefault(edge, []).append((face,i,j))
    for touches in by_edge.values():
        if len(touches) == 2:
            (left,a,b),(right,c,d) = touches
            if left != right and a==d and b==c and a!=b:
                shared.add((min(left,right),max(left,right)))
    return shared


def _linked(a, b, shared):
    return a==b or (min(a,b),max(a,b)) in shared


def _components(mask, source=None, shared=None):
    """Report eight-neighbor native pixel groups, optionally guarded by source edges."""
    height, width = mask.shape
    unseen = set(map(int, np.flatnonzero(mask)))
    groups = []
    for start in sorted(unseen):
        if start not in unseen:
            continue
        queue = [start]
        unseen.remove(start)
        for position in queue:
            y, x = divmod(position,width)
            for row in range(max(0,y-1), min(height,y+2)):
                for col in range(max(0,x-1), min(width,x+2)):
                    next_pixel = row*width+col
                    if next_pixel in unseen and (source is None or _linked(
                            int(source[y,x]), int(source[row,col]), shared)):
                        unseen.remove(next_pixel)
                        queue.append(next_pixel)
        groups.append(queue)
    return groups


def _windows(mask, faces, shared):
    """Every pixel must qualify. A face crossing requires verified shared-edge connectivity."""
    h, w = mask.shape
    if h < 3 or w < 3:
        return []
    all_nine = mask[:h-2,:w-2].copy()
    for y in range(3):
        for x in range(3):
            all_nine &= mask[y:h-2+y,x:w-2+x]
    result = []
    for y, x in zip(*np.nonzero(all_nine),strict=True):
        patch = faces[y:y+3,x:x+3]
        same = {int(i) for i in patch.flat}
        if len(same) > 1 and not all(_linked(int(a),int(b),shared) for left,right in
                ((patch[:2,:],patch[1:,:]),(patch[:,:2],patch[:,1:])) for a,b in zip(
                    left.flat,right.flat,strict=True)):
            continue
        result.append((int(x),int(y),sorted(same)))
    return result


def _noise(a, b, originals, repeats):
    available = [None, None]
    repeats_info = [None, None]
    for i, (endpoint, repeat) in enumerate(zip((a,b),repeats,strict=True)):
        if repeat is None:
            continue
        image, info = _png(repeat)
        if image.shape != endpoint.shape:
            raise ValueError("Same-state retry does not have the original native image size")
        old = originals[i]
        same_path = info["path"] == old["path"]
        diff = _difference(endpoint, image)
        repeats_info[i] = {"repeat": info, "zero_new_render_same_path": same_path,
                           "same_png_bytes": info["sha256"]==old["sha256"],
                           "full_frame_counts": _counts(diff), "alpha_mismatch_pixels": int(
                               (image[:,:,3]!=endpoint[:,:,3]).sum())}
        if not same_path:
            available[i] = diff, image[:,:,3] == 255
    if not all(item is not None for item in available):
        return None, None, repeats_info
    return np.maximum(available[0][0], available[1][0]), available[0][1] & available[1][1], repeats_info


def score_view(before_png, after_png, correspondence_npz, *, triangles, moved, writable, protected,
               roi_faces=None, roi_mask=None, before_repeat_png=None, after_repeat_png=None, condition="matched"):
    """Classify fixed-skin pixel changes without moving, enlarging or re-registering the images."""
    started = perf_counter_ns()
    if condition not in CONDITIONS:
        raise ValueError("Unknown frozen render condition")
    before, before_pin = _png(before_png)
    after, after_pin = _png(after_png)
    if before.shape != after.shape:
        raise ValueError("Comparison images differ in native resolution")
    image_decode_ns = perf_counter_ns()-started
    delta = _difference(before, after)
    opaque = (before[:,:,3]==255) & (after[:,:,3]==255)
    triangles = np.asarray(triangles)
    if (triangles.ndim!=2 or triangles.shape[-1]!=3 or not len(triangles)
            or triangles.dtype.kind not in "iu" or np.any(triangles<0)):
        raise ValueError("Unverified native triangle array")
    moved = np.asarray(moved)
    if moved.ndim!=1 or len(moved) <= triangles.max():
        raise ValueError("Vertex proof masks do not cover the source indices")
    moved, writable, protected = (_boolean_mask(mask,moved.shape,name)
        for mask,name in ((moved,"Moved"),(writable,"Writable"),(protected,"Protected")))
    if (writable & protected).any() or (moved & (~writable | protected)).any():
        raise ValueError("Native metadata does not establish the permission and protection boundary")
    began_mapping = perf_counter_ns()
    trace, face_grid, coverage = _coordinate_maps(correspondence_npz, delta.shape, len(triangles))
    native_face = face_grid >= 0
    certified = opaque & native_face
    in_face_roi = certified.copy()
    if roi_faces is not None:
        face_allowed = _boolean_mask(roi_faces,(len(triangles),),"ROI face")
        in_face_roi[certified] &= face_allowed[face_grid[certified]]
    roi = _boolean_mask(roi_mask,delta.shape,"Image ROI") if roi_mask is not None else in_face_roi.copy()
    # A complete projected denominator is available only for a supplied source-derived native-pixel mask.
    source_roi = roi & in_face_roi
    coverage.update(
        full_pixels=int(delta.size), full_untraced=int((~trace).sum()),
        full_untraced_at_or_above_4=int(((delta>=4) & ~trace).sum()),
        full_untraced_below_4=int(((delta<4) & ~trace).sum()),
        full_opaque_same_triangle=int(certified.sum()),
        full_traced_unattributed=int((trace & ~certified).sum()),
        roi_pixels=int(roi.sum()) if roi_mask is not None else None,
        roi_traced_pixels=int((roi & trace).sum()),
        roi_attributed_native_skin=int(source_roi.sum()),
        roi_unrelated_same_owner_other_faces=int((roi & certified & ~in_face_roi).sum()),
        roi_unresolved=int((roi & ~certified).sum()) if roi_mask is not None else None,
        roi_coverage_basis="explicit_native_pixel_mask" if roi_mask is not None else
                           "only_visible_mapped_registered_faces_full_window_unknown")
    by_face_moved = moved[triangles].any(axis=1)
    by_face_protected = protected[triangles]
    any_hard = by_face_protected.any(axis=1)
    all_hard = by_face_protected.all(axis=1)
    any_allowed = writable[triangles].any(axis=1)
    categories = {
        "face_with_moving_vertex": by_face_moved,
        "fixed_face_all_vertices_hard_protected": ~by_face_moved & all_hard,
        "fixed_face_on_protection_boundary": ~by_face_moved & any_hard & ~all_hard,
        "fixed_face_all_vertices_outside_permitted_stroke": ~by_face_moved & ~any_hard & ~any_allowed,
        "fixed_face_touching_permitted_stroke": ~by_face_moved & ~any_hard & any_allowed,
    }
    by_class = {}
    all_pixels = {}
    for name, faces in categories.items():
        selected = certified.copy()
        selected[certified] = faces[face_grid[certified]]
        all_pixels[name] = selected
        by_class[name] = {"full_frame_counts": _counts(delta,selected),
                          "inspection_counts": _counts(delta,selected & source_roi)}
    outside = all_pixels["fixed_face_all_vertices_outside_permitted_stroke"] & (delta>=CLUSTER_THRESHOLD)
    legacy_clusters = _components(outside)
    by_class["edge_mixed_or_unresolved"] = {"full_frame_counts": _counts(delta,~certified),
                                           "inspection_counts": _counts(delta,roi & ~certified)}
    fixed = certified & ~all_pixels["face_with_moving_vertex"]
    mapping_wall_ns = perf_counter_ns()-began_mapping

    began_repeat = perf_counter_ns()
    envelope, repeat_opaque, repeat = _noise(before,after,(before_pin,after_pin),(before_repeat_png,after_repeat_png))
    repeat_verification_wall_ns = perf_counter_ns()-began_repeat
    input_comparable = condition in ("matched","normal_only")
    declared = roi_mask is not None or roi_faces is not None
    qualified = np.zeros_like(roi)
    windows = []
    reviewed = np.zeros_like(roi)
    clusters = []
    if envelope is not None and declared and input_comparable:
        potential = fixed & source_roi & repeat_opaque
        qualified = potential & (delta>=CLUSTER_THRESHOLD) & (delta>envelope)
        shared = _shared_edges(triangles)
        windows = _windows(qualified,face_grid,shared)
        for x,y,_ in windows:
            reviewed[y:y+3,x:x+3] = True
        clusters = _components(reviewed,face_grid,shared)
    coverage.update(roi_fixed_skin_comparable=int((fixed & source_roi).sum()),
                    roi_with_repeat_evidence=int((source_roi & repeat_opaque).sum()) if repeat_opaque is not None else 0,
                    above_repeat_envelope_and_threshold=int(qualified.sum()))
    if not input_comparable:
        status = "render_condition_control_no_reminder"
    elif not declared:
        status = "inspection_scope_unavailable"
    elif envelope is None:
        status = "same_state_noise_unavailable"
    elif not (fixed & source_roi & repeat_opaque).any():
        status = "fixed_skin_evidence_unavailable"
    else:
        status = "worth_a_local_visual_recheck" if windows else "no_qualified_window_in_observed_scope"

    found = [{"top_left_xy":[x,y],"extent_xyxy":[x,y,x+3,y+3],"source_triangles":faces,
              "minimum_rgb_delta":int(delta[y:y+3,x:x+3].min()),
              "maximum_same_state_delta":int(envelope[y:y+3,x:x+3].max())}
             for x,y,faces in windows[:HOW_MANY_REPRESENTATIVES]]
    legacy_examples = []
    width = delta.shape[1]
    for group in sorted(legacy_clusters,key=lambda pixels:(-len(pixels),pixels[0]))[:HOW_MANY_REPRESENTATIVES]:
        yx = [divmod(i,width) for i in group]
        legacy_examples.append({"size":len(yx),"pixels_xy":[[x,y] for y,x in yx],
                                "source_triangles":sorted({int(face_grid[y,x]) for y,x in yx})})
    return {
        "status":status,"condition":condition,"read_only":True,"writes":0,
        "before_png":before_pin,"after_png":after_pin,
        "color_metric":"max absolute difference across original 8-bit RGB channels; strict shared opaque source attribution",
        "full_frame_rgb_delta_counts":_counts(delta),"max_rgb_delta":int(delta.max(initial=0)),
        "self_compare_rgb_delta_counts":_counts(_difference(before,before)),
        "same_state_repeats":repeat,"reliable_same_state_pair":envelope is not None,
        "scope_and_coverage":coverage,"by_attribution":by_class,
        "fixed_outside_replication":{"threshold":CLUSTER_THRESHOLD,"pixel_count":int(outside.sum()),
            "largest_8_connected_group":max(map(len,legacy_clusters),default=0),"representatives":legacy_examples},
        "local_rule":{"threshold":CLUSTER_THRESHOLD,"window_size_px":[3,3],"requires_difference_strictly_above_same_state":True,
            "qualifying_windows":len(windows),"qualifying_pixels":int(reviewed.sum()),
            "connected_groups_with_shared_edge_proof":len(clusters),"native_window_representatives":found},
        "interpretation":("A reminder describes a comparable image difference on fixed registered skin. "
                           "Residual depth, artistic judgment and write permission come from other evidence."),
        "work":{"png_load_and_decode_ns":image_decode_ns,"source_map_verification_ns":mapping_wall_ns,
                "repeat_load_and_verification_ns":repeat_verification_wall_ns,
                "score_wall_ns":perf_counter_ns()-started},
    }
