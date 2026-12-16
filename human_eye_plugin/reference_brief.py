"""Read-only views of one owner review. Only the returned dicts are for an assistant.

The owner keeps the brief scoped to that review. A follow-up never reads a path,
reopens Blender, refreshes a ticket or accepts a station, target or dose.
"""
from dataclasses import dataclass, field
import json
from pathlib import Path

from ._strip_geometry import require
from .reference_owner import review_region


_TOPICS = ("stations", "reference", "limits")
_STEPS = ("station_depth_change_mm", "station_remaining_mm")


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _facts(numbers):
    """Exclude all tables and private owner fields from the common header."""
    keys = ("status", "reason", "health", "read_only", "writes", "trial_authorized",
            "geometry_edit_authorized", "view", "positive_depth", "chord_is_target")
    return dict(source=numbers["schema"], **{k: numbers[k] for k in keys if k in numbers})


@dataclass(frozen=True)
class _Brief:
    _raw: bytes = field(repr=False)

    def summary(self):
        """Return exact values. The primary never follows the comparison anchor."""
        numbers, calls = json.loads(self._raw)
        cur, ref, est = (numbers[k] for k in ("current", "reference", "estimate"))
        result = dict(_facts(numbers), calls=calls, primary=None, reference=None, estimate=None,
                      detail=list(_TOPICS), reading="本次没有复认主点。保持未知。")
        if cur is None:
            return result
        i = cur["primary_index"]
        row = cur["stations"][i]
        chord = cur["chord_check"]
        result["primary"] = dict(index=i, depth_mm=row["depth_mm"],
                                 minus_chord_mm=row["minus_chord_mm"],
                                 relative_to_chord=chord["primary_relative_to_endpoints"] if chord else None)
        reading = "本次快照，正面深度越大越远。弦差仅描述起伏。" if chord else "本次单点，无弦差。正面深度越大越远。"
        if ref is None:
            result["reading"] = reading + "缺指定参照，恢复方向与修量未知。"
            return result
        pair = ref["stations"][i] if ref["stations"] else None
        anchor = ref["anchor_index"]
        result["reference"] = dict(status=ref["status"], stage=ref["stage"], target=ref.get("target"),
                                   anchor_index=anchor,
                                   primary_reason=pair["reason"] if pair else None,
                                   primary_current_minus_target_mm=pair["current_minus_target_mm"] if pair else None,
                                   tolerance_mm=ref.get("tolerance_mm"),
                                   outside_mm2=(ref.get("projection") or {}).get("outside_mm2"))
        if est is None:
            result["reading"] = reading + "未形成可用区域试算，保留原因和已测差值。"
            return result
        result["estimate"] = dict(kind=est["kind"], outcome=est["outcome"],
                                  insufficient_limits=est["insufficient_limits"],
                                  primary_depth_change_mm=est["station_depth_change_mm"][i],
                                  primary_remaining_mm=est["station_remaining_mm"][i])
        if anchor != i:
            reading += "区域试算依据邻站，不能代替主站。"
        if est["station_depth_change_mm"][i] is None:
            reading += "主站无试算投影。"
        result["reading"] = reading + "仅试算指定旧稿，余差为当前减目标加深度变化。未授权试修。"
        return result

    def detail(self, topic):
        """Return a detached page of the original station, comparison or budget facts."""
        require(type(topic) is str and topic in _TOPICS, "unknown_brief_topic")
        numbers, _ = json.loads(self._raw)
        page = _facts(numbers)
        if topic == "stations":
            return dict(page, current=numbers["current"],
                        reading="各站仅证明本次双视采样。复量差不代表绝对精度。")
        estimate = numbers["estimate"]
        if topic == "reference":
            steps = None if estimate is None else {k: estimate[k] for k in ("kind", *_STEPS)}
            return dict(page, reference=numbers["reference"], estimate=steps,
                        reading="按原站序列出当前减目标、试算深度变化及余差。空值表示未证。")
        bounds = None if estimate is None else {k: v for k, v in estimate.items() if k not in _STEPS}
        return dict(page, estimate=bounds,
                    reading="仅限受影响面。必要下界不保证可行，区域总量和峰值均不能作为单点指令。")


def review_brief(*, owner_session, binding_pin, workspace, host_port, region_xyxy_px,
                 session_id=None, include_profile=True, paired=None):
    """Run the existing trusted review exactly once. Return a snapshot, never a permit."""
    reply = review_region(owner_session=owner_session, binding_pin=binding_pin, workspace=workspace,
                          host_port=host_port, region_xyxy_px=region_xyxy_px, session_id=session_id,
                          include_profile=include_profile, paired=paired, include_numbers=True)
    record = Path(workspace) / "REGION.json"
    expected = _encode(reply)
    require(record.resolve(strict=True) == record and record.stat().st_size == len(expected)
            and record.read_bytes() == expected, "different_owner_report")
    n = reply["numbers"]
    require(n["schema"] == "m6.surface_numbers.v1" and n["trial_authorized"] is False
            and n["health"] == "unknown" and all(d["read_only"] is True and d["writes"] == 0
            and d["geometry_edit_authorized"] is False for d in (reply, n)), "invalid_brief_source")
    return _Brief(_encode((n, reply["calls"])))
