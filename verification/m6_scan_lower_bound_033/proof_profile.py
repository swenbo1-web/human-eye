"""Separate diagnostic counts and inclusive costs. Kept outside timed sequences."""
from __future__ import annotations

from collections import OrderedDict
from contextvars import ContextVar
from functools import wraps
from time import perf_counter_ns


def attach():
    from human_eye_plugin import scene_cache, surface_proximity

    result = {}

    def add(name, began, size=0):
        row = result.setdefault(name, {"calls": 0, "wall_ns": 0, "payload_bytes": 0})
        row["wall_ns"] += perf_counter_ns() - began
        row["calls"] += 1
        row["payload_bytes"] += size

    def register(owner, attribute, label):
        if not hasattr(owner, attribute):
            return
        original = getattr(owner, attribute)

        @wraps(original)
        def observed(*args, **kwargs):
            began = perf_counter_ns()
            try:
                return original(*args, **kwargs)
            finally:
                add(label, began)

        setattr(owner, attribute, observed)

    register(scene_cache.SpatialSceneCache, "_bind_surface_scan_meshes", "source_binding")
    register(surface_proximity, "_compare_distance_keys", "exact_rank_or_proof_key_compare")
    negative = getattr(surface_proximity, "_SurfaceScanNegative", None)
    if negative is not None:
        register(negative, "_cache_payload", "negative_payload_creation")
        register(negative, "_exclusion_kind", "negative_exclusion_compare")
    collector = getattr(surface_proximity, "_ScanLowerProof", None)
    if collector is not None:
        register(collector, "_record", "lower_bound_terminal_inclusive")
        register(collector, "_compare", "lower_bound_terminal_compare")
        register(collector, "finish", "lower_bound_finalize")

    encode = scene_cache._encode

    @wraps(encode)
    def measured_encode(value):
        negative_payload = type(value) is dict and "_surface_scan_negative_v1" in value
        if not negative_payload:
            return encode(value)
        began = perf_counter_ns()
        payload = encode(value)
        add("negative_payload_encode", began, len(payload))
        return payload

    scene_cache._encode = measured_encode

    class MeasuredStore(OrderedDict):
        def __setitem__(self, key, value):
            payload = value[0]
            if b'"_surface_scan_negative_v1":' not in payload:
                return super().__setitem__(key, value)
            began = perf_counter_ns()
            super().__setitem__(key, value)
            add("negative_entry_dictionary_store", began, len(payload))

    initialize = scene_cache.SpatialSceneCache.__init__

    @wraps(initialize)
    def measured_initialize(self, *args, **kwargs):
        initialize(self, *args, **kwargs)
        self._measurements = MeasuredStore(self._measurements)

    scene_cache.SpatialSceneCache.__init__ = measured_initialize

    # Preserve the search's canonical raw row without asking publication to
    # calculate optional witness evidence or change the original Work counts.
    canonical = result["canonical_triangle_rows"] = []
    pair_state = ContextVar("scan_profile_pair", default=None)
    measure_pair = scene_cache.SpatialSceneCache.pair_measurement
    nearest = surface_proximity._nearest

    @wraps(measure_pair)
    def observed_pair(self, focal, reference, compute, **kwargs):
        state = []
        token = pair_state.set(state)
        try:
            result_value, hit = measure_pair(self, focal, reference, compute, **kwargs)
        finally:
            pair_state.reset(token)
        if not hit and isinstance(result_value, dict) and result_value.get("measurement_valid") is True:
            assert len(state) == 1 and len(state[0]) == 2
            canonical.append({"pair_ids": [focal.object_id, reference.object_id],
                              "native_rows": state[0],
                              "exact_sq": result_value.get("_exact_distance_sq")})
        return result_value, hit

    @wraps(nearest)
    def observed_nearest(prepared, work, **kwargs):
        state = pair_state.get()
        if state is None:
            return nearest(prepared, work, **kwargs)
        rows = kwargs.get("witness_pair")
        if rows is None:
            rows = kwargs["witness_pair"] = []
        outcome = nearest(prepared, work, **kwargs)
        if outcome is not None:
            state.append(list(rows))
        return outcome

    scene_cache.SpatialSceneCache.pair_measurement = observed_pair
    surface_proximity._nearest = observed_nearest
    return result
