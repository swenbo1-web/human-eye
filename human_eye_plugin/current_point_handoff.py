"""Consume a trusted, fresh M4 focus result through two ordinary M6 tool calls.

The owner authenticates the reader and pins both byte sequences on its private
channel. No path, arbitrary function, file token or widget ID comes from MCP.
The coordinate is the only M4 result ever submitted to M6.
"""

from base64 import b64decode
from hashlib import sha256
import json
from math import dist, isfinite

from .local_refine_current_point import OP, in_region


_TOL_MM = 0.008
_NO_AUTHORITY = dict(read_only=True, writes=0, geometry_edit_authorized=False,
                     historical_correspondence="unknown", repair_direction="unknown")


class _Reject(Exception):
    pass


def _check(condition, reason):
    if not condition:
        raise _Reject(reason)


def _finite(v):
    return type(v) in (float, int) and abs(v) < 1e12 and isfinite(v)


def _vector(v, n):
    return type(v) is list and len(v) == n and all(_finite(x) for x in v)


def _unique(items):
    mapping = dict(items)
    _check(len(mapping) == len(items), "duplicate_key")
    return mapping


def _record(raw, pinned):
    _check(type(raw) is bytes and 0 < len(raw) <= 256 * 1024
           and sha256(raw).hexdigest() == pinned, "owner_digest_mismatch")
    value = json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
    _check(type(value) is dict and value["read_only"] is True and value["geometry_edit_authorized"] is False
           and type(value["writes"]) is int and value["writes"] == 0, "invalid_read_only_receipt")
    return value


def _validate_point(point, region, *, producer):
    _check(type(point) is dict and in_region(point["pixel"], region), "point_outside_region")
    _check(not producer or point["role"] == "primary", "not_a_primary")
    for key in ("triangle", "polygon", "material_slot"):
        _check(type(point[key]) is int and point[key] >= 0, "invalid_surface_identity")
    for key in ("ordered_vertices", "loop_indices"):
        row = point[key]
        _check(type(row) is list and len(row) == 3 and all(type(i) is int and i >= 0 for i in row)
               and len(set(row)) == 3, "invalid_ordered_indices")
    bary = point["barycentric"]
    _check(_vector(point["world_m"], 3) and _vector(bary, 3)
           and min(bary) > 0 and abs(sum(bary) - 1) <= 1e-9, "invalid_surface_point")
    for role in ("front", "oblique"):
        v = point[role]
        _check(_vector(v["pixel"], 2) and (role != "front" or point["pixel"] == v["pixel"])
               and type(v["triangle"]) is int and v["triangle"] == point["triangle"]
               and _finite(v["depth_m"]) and v["depth_m"] > 0 and _vector(v["barycentric"], 3)
               and dist(bary, v["barycentric"]) <= 1e-7, "inconsistent_view")
        if producer:
            _check(v["first_layer"] is True and _finite(v["projection_error_m"])
                   and 0 <= v["projection_error_m"] <= _TOL_MM / 1000, "unverified_first_layer")
        else:
            _check(_finite(v["native_hit_error_mm"]) and 0 <= v["native_hit_error_mm"] <= _TOL_MM,
                   "unverified_native_hit")


def _read(call_tool, args, kind):
    result = call_tool("human_eye_local_refine", args)
    _check(type(result) is dict and result.get("isError") is False, "m6_read_refused")
    blocks = result["content"]
    _check(len(blocks) == (2 if kind == "photo_ready" else 1) and blocks[0]["type"] == "text",
           "unexpected_m6_delivery")
    data = json.loads(blocks[0]["text"], object_pairs_hook=_unique)
    _check(data["status"] == kind and data["read_only"] is True and data["geometry_edit_authorized"] is False
           and type(data["writes"]) is int and data["writes"] == 0, "unverified_m6_read")
    if kind == "photo_ready":
        photo = blocks[1]
        _check(photo["type"] == "image" and photo["mimeType"] == "image/png"
               and len(photo["data"]) <= 6 * 1024 * 1024, "missing_current_photo")
        body = b64decode(photo["data"], validate=True)
        _check(sha256(body).hexdigest() == data["image_sha256"], "wrong_current_photo")
    return data


def _verify_source(m6, current, live, region):
    views = current["views"]
    _check(m6["binding_sha256"] == live["binding_sha256"], "different_live_document")
    _check(m6["source_sha256"] == current["source"]["sha256"] == live["source"]["sha256"]
           and m6["geometry_sha256"] == current["geometry_sha256"]
           and m6["image_sha256"] == views["front"]["file"]["sha256"] == live["registered_photo"]["sha256"]
           and m6["oblique_sha256"] == views["oblique"]["file"]["sha256"]
           and m6["region_xyxy_px"] == region and m6["frame"] == current["frame"]
           and m6["units_m"] == current["units_m"] and m6["full_resolution"] == views["front"]["full_resolution"],
           "registration_mismatch")


def _profile(obs, live, region, args, call_tool, primary):
    """The other stations are front-only leads. Measure each one independently."""
    profile = obs["profile"]
    stations = profile["stations"]
    axis = profile["image_axis"]
    _check(axis in ("x", "y") and type(stations) is list and len(stations) == 5,
           "unsupported_profile")
    along = 0 if axis == "x" else 1
    across = 1 - along
    center = primary["pixel"]
    previous = None
    for station in stations:
        xy = station["pixel"]
        _check(in_region(xy, region) and xy[across] == center[across]
               and (previous is None or xy[along] > previous)
               and type(station["triangle"]) is int and station["triangle"] >= 0
               and _finite(station["depth_m"]) and station["depth_m"] > 0,
               "invalid_profile_station")
        previous = xy[along]
    _check(stations[2]["pixel"] == center and stations[2]["triangle"] == primary["triangle"]
           and abs(stations[2]["depth_m"] - primary["front"]["depth_m"]) * 1000 <= _TOL_MM,
           "wrong_profile_center")
    verified = []
    for index, station in enumerate(stations):
        if index == 2:
            measured = primary
        else:
            photo = _read(call_tool, args, "photo_ready")
            _verify_source(photo, obs["current"], live, region)
            selected = dict(args, photo_ref=photo["photo_ref"], pixel=list(station["pixel"]))
            measured = _read(call_tool, selected, "observed")
            _verify_source(measured, obs["current"], live, region)
            _validate_point(measured, region, producer=False)
            _check(measured["pixel"] == station["pixel"] and measured["triangle"] == station["triangle"]
                   and abs(measured["front"]["depth_m"] - station["depth_m"]) * 1000 <= _TOL_MM,
                   "profile_station_mismatch")
        verified.append(dict(origin="primary" if index == 2 else "front_station",
                             point=_measurement(measured)))
    return {"status": "five_current_points", "image_axis": axis, "stations": verified}


def _measurement(result):
    fields = ("pixel", "world_m", "triangle", "polygon", "ordered_vertices", "loop_indices",
              "material_slot", "barycentric", "front", "oblique")
    return {k: result[k] for k in fields}


def recheck_current_point(observation, live_receipt, *, observation_sha256, live_sha256,
                          host_port, region_xyxy_px, session_id, call_tool, include_profile=False):
    """Return a confirmed current point or unknown. Never substitute a new point.

    The two hashes, TCP port, region and target session are owner inputs from
    the running host. Supply a synchronous ordinary tool caller that returns
    the result object, including actual MCP image blocks. If explicitly requested,
    recheck four additional M4 front stations after confirming the primary. Any
    missing station invalidates that profile. No interpolated observations.
    """
    try:
        _check(type(include_profile) is bool, "invalid_profile_request")
        obs = _record(observation, observation_sha256)
        live = _record(live_receipt, live_sha256)
        region = region_xyxy_px
        _check(type(region) is list and len(region) == 4 and all(type(x) is int for x in region)
               and 0 <= region[0] < region[2] and 0 <= region[1] < region[3]
               and obs["request"] == {"region_xyxy_px": region}
               and obs["schema"] == "m4.current_surface_focus.v1" and obs["execution_authority"] is False
               and type(host_port) is int and 0 < host_port <= 65535
               and live["host_port"] == host_port and live["selection"] == region, "invalid_owner_context")
        if obs["status"] == "unknown" and obs["point"] is None:
            return dict(_NO_AUTHORITY, status="unknown", reason="no_current_primary", point=None)
        _check(obs["status"] == "observed" and obs["purpose"] == "reinspect_current_only"
               and live["evidence_sha256"] == observation_sha256, "invalid_observation")
        binding = live["binding"]
        raw = json.dumps(binding, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
        current = obs["current"]
        _check(binding["schema"] == "m4.live_registration.v1" and binding["read_only"] is True
               and binding["execution_authority"] is False and binding["object_name"] == current["object_name"]
               and sha256(raw).hexdigest() == live["binding_sha256"], "invalid_live_binding")
        point = obs["point"]
        _validate_point(point, region, producer=True)
        # No support-point fallback, no snap to the nearest vertex or pixel.
        args = {"op": OP, "session_id": session_id}
        photo = _read(call_tool, args, "photo_ready")
        _verify_source(photo, current, live, region)
        result = _read(call_tool, dict(args, photo_ref=photo["photo_ref"], pixel=list(point["pixel"])), "observed")
        _verify_source(result, current, live, region)
        _validate_point(result, region, producer=False)
        _check(all(point[k] == result[k] for k in ("pixel", "triangle", "polygon", "ordered_vertices",
                                                    "loop_indices", "material_slot")), "point_identity_mismatch")
        delta = dist(point["world_m"], result["world_m"]) * 1000
        _check(delta <= _TOL_MM and dist(point["barycentric"], result["barycentric"]) <= 1e-7,
               "point_position_mismatch")
        for view in ("front", "oblique"):
            a, b = point[view], result[view]
            _check(dist(a["pixel"], b["pixel"]) <= 1e-5
                   and abs(a["depth_m"] - b["depth_m"]) * 1000 <= _TOL_MM, "view_position_mismatch")
        answer = dict(_NO_AUTHORITY, status="confirmed_current_point", delta_mm=delta,
                      binding_sha256=result["binding_sha256"], point=_measurement(result))
        if include_profile:
            answer["profile"] = _profile(obs, live, region, args, call_tool, result)
        return answer
    except _Reject as exc:
        return dict(_NO_AUTHORITY, status="unknown", reason=str(exc), point=None)
    except (KeyError, ValueError, TypeError, ArithmeticError, IndexError, RecursionError):
        return dict(_NO_AUTHORITY, status="unknown", reason="invalid_current_point_receipt", point=None)
