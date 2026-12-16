"""Replay the public 116 view checks, or export from fresh verified recordings.

No plugin, model or Blender is needed to check the two committed JSON files.
Run check_live.py first to audit real host and geometrical evidence.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
TOPICS = ["stations", "reference", "limits"]
COMMON = ("status", "reason", "health", "read_only", "writes", "trial_authorized",
          "geometry_edit_authorized", "view", "positive_depth", "chord_is_target")
HIDDEN = re.compile(r'(?i)([0-9a-f]{64}|[a-z]:[\\/]|/(?:users|home)/|'
                    r'"(path|session_id|[a-z_]*sha256|photo_ref|evidence_ref|'
                    r'ordered_vertices|binding|tool|arguments|command|port|workspace|object_name|'
                    r'live|scope|vertices|world_m|file|menu_id|op|capability)"\s*:)')


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("xb") as f:
        f.write((json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2,
                            allow_nan=False)+"\n").encode("utf8"))


def raw(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf8")


def fingerprint(value):
    return sha256(raw(value)).hexdigest()


def rebuild(pages):
    check(set(pages) == {"summary", *TOPICS} and not HIDDEN.search(raw(pages).decode()), "unexpected_data")
    header = pages["summary"]
    check(header["detail"] == TOPICS and header["source"] == "m6.surface_numbers.v1", "view")
    common = {k: header[k] for k in COMMON if k in header}
    for p in pages.values():
        check(p["health"] == "unknown" and p["source"] == header["source"] and p["read_only"] is True
              and p["writes"] == 0 and p["geometry_edit_authorized"] is p["trial_authorized"] is False
              and common == {k: p[k] for k in COMMON if k in p}, "changed_claim")
    part = pages["reference"]["estimate"]
    more = pages["limits"]["estimate"]
    check((part is None) == (more is None), "incomplete_estimate")
    if part is not None:
        check(part["kind"] == more["kind"] == "analytical_only"
              and set(part) & set(more) == {"kind"}, "ambiguous_estimate")
    return dict(common, schema=header["source"], current=pages["stations"]["current"],
                reference=pages["reference"]["reference"],
                estimate=None if part is None else {**part, **more})


def verify(pages, facts):
    n = rebuild(pages)
    s = pages["summary"]
    check(fingerprint(n) == facts["numbers_digest"] and fingerprint(pages) == facts["pages_digest"],
          "record_drift")
    check(s["calls"] == facts["calls"] and facts["bytes"] == {
        k: len(raw(v)) for k,v in dict(pages, numbers=n).items()}, "cost")
    cur, ref, est = n["current"], n["reference"], n["estimate"]
    for key in ("reference", "estimate"):
        check((s[key] is None) == (n[key] is None), "missing_status")
    if cur is None:
        check(s["status"] == "unknown" and s["primary"] is ref is est is None
              and facts["calls"] == dict(m4=2,m6=0), "unknown_fallback")
        return
    count = len(cur["stations"])
    i = count//2
    p, h = cur["stations"][i], s["primary"]
    check(s["positive_depth"] == "away_from_front_camera" and not s["chord_is_target"]
          and facts["calls"] == dict(m4=2,m6=count*2) and count in (1,5)
          and p["index"] == h["index"] == cur["primary_index"] == i
          and p["depth_mm"] == h["depth_mm"] and p["minus_chord_mm"] == h["minus_chord_mm"]
          and h["relative_to_chord"] == (cur["chord_check"] or {}).get("primary_relative_to_endpoints"),
          "wrong_primary")
    if ref is None:
        check(est is None and s["reason"] == "no_designated_reference", "invented_target")
        return
    q = ref["stations"][i] if ref["stations"] else {}
    r = s["reference"]
    check(all(r[k] == ref.get(k) for k in ("anchor_index","target","stage","status","tolerance_mm"))
          and r["primary_reason"] == q.get("reason")
          and r["primary_current_minus_target_mm"] == q.get("current_minus_target_mm")
          and r["outside_mm2"] == (ref.get("projection") or {}).get("outside_mm2"), "reference")
    if est is None:
        check(ref["status"] == "unknown" and s["reason"] == ref["reason"], "unconfirmed_estimate")
        return
    e = s["estimate"]
    check(ref["status"] == "bounded_estimate" and ref["stage"] == "complete" and
          all(e[k] == est[k] for k in ("outcome","kind","insufficient_limits")), "outcome")
    for k in ("depth_change_mm", "remaining_mm"):
        check(e["primary_"+k] == est["station_"+k][i], "substituted_station")
    for row, shift, remaining in zip(ref["stations"], est["station_depth_change_mm"],
                                      est["station_remaining_mm"], strict=True):
        check((shift is None and remaining is None) or
              (shift is not None and abs(row["current_minus_target_mm"]+shift-remaining) < 2e-9), "sign")
    for k in ("peak_mm","total_mm"):
        gap = est["necessary_minimum"][k]-est["limits"][k]
        check(est[k] <= est["limits"][k]+1e-9 and abs(est["shortfall"][k]-max(0.,gap)) < 2e-9,
              "budget")


def export(base, independent, output):
    cases, facts = {}, {}
    locks = read(independent/"LOCK.json")["batches"]
    check([name for name, _ in locks] == ["live_001", "live_joint_001"], "unknown_audit")
    for version, name in (("original","live_001"), ("joint","live_joint_001")):
        group, run = {}, base/name
        blob = (run/"plans"/"LOCK.json").read_bytes()
        check(sha256(blob).hexdigest() == dict(locks)[name], "changed_plan")
        lock = json.loads(blob)
        for case in lock["order"]:
            d = run/"slots"/case
            f = read(independent/name/(case+".json"))
            record = read(d/"RESULT.json")
            reply = read(d/"workspace"/"REGION.json")
            for k in ("summary_ns", "head_ns_per_call", "all_pages_ns_per_call"):
                if k in record:
                    f[k] = record[k]
            f["payload_digest"] = fingerprint({k:v for k,v in reply.items() if
                                                 k not in ("numbers","host_seconds","study_seconds","context_seconds")})
            if case != "default":
                f["numbers_digest"] = fingerprint(reply["numbers"])
            if case not in ("default","numbers"):
                pages = read(d/"PAGES.json")
                check(rebuild(pages) == reply["numbers"], "view_drift")
                f["pages_digest"] = fingerprint(pages)
                f["pages_file_sha256"] = sha256((d/"PAGES.json").read_bytes()).hexdigest()
                verify(pages,f)
                if version == "joint":
                    q = read(d/"QUESTION.json")
                    check(q["model_calls"] == 0 and q["response"] == dict(choice="skip" if case == "skip"
                            else "C5" if case == "offset" else "C3") and set(q["schema"]["properties"]) == {"choice"}
                            and q["schema"]["additionalProperties"] is False
                            and not HIDDEN.search(raw(q["prompt"]).decode()), "choice")
                    f["choice"] = q["response"]["choice"]
                if case in cases:
                    check(pages == cases[case], "different_public_pages")
                cases[case] = pages
            group[case] = f
        facts[version] = group
    confirm(facts,cases)
    output.mkdir()
    write(output/"CHECKED.json",facts)
    write(output/"EXAMPLES.json",cases)


def confirm(facts, cases):
    a, b = facts["original"], facts["joint"]
    check(len(a) == 20 and len(b) == 7 and len(cases) == 19, "denominator")
    check(a["default"]["payload_digest"] == a["numbers"]["payload_digest"] == a["toward"]["payload_digest"]
          and a["numbers"]["numbers_digest"] == a["toward"]["numbers_digest"], "legacy_drift")
    for k in a.keys() & b.keys():
        check(a[k]["pages_file_sha256"] == b[k]["pages_file_sha256"], "transport_drift")
    for label, group in facts.items():
        for k, f in group.items():
            if k in cases:
                verify(cases[k], f)
        items = [v for v in group.values() if "pages_digest" in v]
        reads = [f for f in items if f["stations"]]
        print(label, "sessions", len(group), "calls", sum(f["calls"]["m4"] for f in group.values()),
              sum(f["calls"]["m6"] for f in group.values()), "stations", sum(f["stations"] for f in group.values()),
              "elapsed_s", round(sum(f["seconds"] for f in group.values()),3))
        for label, subset in (("measured", reads), ("all briefs",items)):
            print(label,"numbers / summary / all pages bytes", *(sum(sum(f["bytes"][k] for k in keys)
                  for f in subset) for keys in (["numbers"], ["summary"], ["summary",*TOPICS])),
                  "median snapshot summary us", median(v["head_ns_per_call"] for v in subset)/1000)
    one, two = cases["toward"], cases["away"]
    check(one["stations"]["current"] == two["stations"]["current"] == cases["current"]["stations"]["current"]
          and one["summary"]["estimate"]["primary_depth_change_mm"] < 0 <
          two["summary"]["estimate"]["primary_depth_change_mm"], "opposite_targets")
    check(cases["same"]["summary"]["reference"]["primary_current_minus_target_mm"] == 0
          and cases["same"]["summary"]["estimate"] is None, "zero_vs_null")
    edge = cases["neighbour"]["summary"]
    check(edge["primary"]["index"] == 2 and edge["reference"]["anchor_index"] == 4
          and edge["estimate"]["primary_depth_change_mm"] is None, "neighbour")
    for k,why in dict(skip="no_confirmed_primary", front="front_occluded", old_front="front_occluded",
                       strict="footprint_leaves_box", wrong_current="different_current",
                       stale_scope="missing_or_changed_scope", tiny_limit="no_scale_within_limits",
                       offset="no_supported_anchor").items():
        check(cases[k]["summary"]["reason"] == why and cases[k]["summary"]["estimate"] is None, k)
    check(cases["strict"]["summary"]["reference"]["outside_mm2"] ==
          cases["material"]["summary"]["reference"]["outside_mm2"] > 0
          and cases["material"]["summary"]["estimate"] is not None, "scope")
    print("PASS")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        confirm(read(HERE/"CHECKED.json"), read(HERE/"EXAMPLES.json"))
    elif len(sys.argv) == 4:
        export(*(Path(x).resolve() for x in sys.argv[1:]))
    else:
        raise SystemExit("use no arguments for the included public replay")
