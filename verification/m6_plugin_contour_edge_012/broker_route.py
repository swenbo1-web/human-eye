"""Final scoped same-tool A/B broker, with the 012 reference-contour read in B."""
from __future__ import annotations

import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from broker import load_prior, serve


OLD = load_prior()
OLD.BACKEND = HERE / "broker_native.py"
CONTOUR = "find_reference_contour"
SCHEMA = OLD.schema(
    CONTOUR,
    "Inspect the shoulder or sleeve against the registered whole-character reference. The first read returns a current source-bound decision and optional staged proposal. Request its evidence_ref for local pixel-to-source witnesses. An include_images flag also returns the reference and current local crops. This tool never writes scene geometry.",
    {"evidence_ref": {"type": "string"}, "include_images": {"type": "boolean"}},
)
OLD.CONTOUR = SCHEMA


def compact_candidate(row):
    return {name: row[name] for name in ("edge", "correction_sign", "begin", "end", "kind", "area_px2", "peak_px", "window")
            if name in row}


def source_binding(body):
    return {name: body[name] for name in ("mesh", "source_uid", "source_sha256", "reference_alpha_sha256")
            if body.get(name) is not None}


def visibility(body, *, rows):
    answer = {}
    for key in ("image_left", "image_right"):
        source = body.get("metrics", {}).get(key)
        if source is None:
            continue
        missing = source.get("other_or_missing_rows", [])
        answer[key] = {"attempted_rows": source["requested"], "observed_owned_rows": source["subject_hits"],
                       "occluded_or_unbound_row_count": len(missing)}
        if rows:
            answer[key]["occluded_or_unbound_rows"] = missing
    return answer


class ScopedBroker(OLD.Broker):
    def __init__(self, config):
        super().__init__(config)
        self.contour = None

    def ensure_current(self):
        if self.pending or self.commit:
            raise ValueError("contour_reference_requires_same_unedited_scene")
        if OLD.identity(self.input) != self.input_ref:
            raise ValueError("owned_scene_snapshot_changed")

    def contour_first(self):
        self.ensure_current()
        if self.contour is None:
            job, observed = self.native("contour", reference=str(self.reference))
            owner = source_binding(observed)
            opaque = "contour-" + sha256(OLD.pack({
                "owner": owner, "observed": OLD.identity(job / "BLENDER_RESULT.json")["sha256"]
            })).hexdigest()[:24]
            proposal_path = job / "PROPOSAL.json"
            proposal = self.register(proposal_path, observed["mesh"]) if proposal_path.is_file() else None
            if (observed["status"] == "local_deviation") != bool(proposal):
                raise ValueError("localized_decision_and_optional_data_disagree")
            self.contour = {"token": opaque, "observed": observed, "proposal": proposal}
        item = self.contour
        observed = item["observed"]
        brief = {"status": observed["status"], "reason": observed["reason"], "source": source_binding(observed),
                 "evidence_ref": item["token"], "visibility": visibility(observed, rows=False),
                 "candidate_count": len(observed.get("top_candidates", [])),
                 "proposal": item["proposal"]}
        focus = observed.get("focus")
        if focus:
            witnesses = focus["witnesses"]
            brief["focus"] = {key: value for key, value in focus.items() if key != "witnesses"}
            brief["focus"]["native_witness_count"] = len(witnesses)
            brief["focus"]["source_triangles_with_witnesses"] = len({w["source_triangle"] for w in witnesses})
            # These rows preserve source alternatives without expanding the geometry or all solver constraints.
            brief["ranked_candidate_regions"] = [compact_candidate(row) for row in observed.get("top_candidates", [])]
        elif (other := observed.get("top_candidates")):
            brief["unverified_candidate_regions"] = [compact_candidate(row) for row in other]
        return brief, []

    def contour_detail(self, token, with_images):
        self.ensure_current()
        item = self.contour
        if not isinstance(token, str) or item is None or token != item["token"]:
            raise ValueError("expected_current_session_contour_reference")
        observed = item["observed"]
        body = {"status": observed["status"], "reason": observed["reason"], "evidence_ref": item["token"],
                "source": source_binding(observed), "focus": observed.get("focus"),
                "ranked_candidate_regions": [compact_candidate(row) for row in observed.get("top_candidates", [])],
                "visibility": visibility(observed, rows=True)}
        metric = observed.get("metrics", {})
        body["camera"] = metric.get("view")
        body["pixel_convention"] = "x and y in the registered image, zero at upper left"
        if not with_images:
            return body, []

        focus = observed.get("focus")
        bounds = focus["window"] if focus else (observed.get("top_candidates") or [{}])[0].get("window")
        if not bounds:
            raise ValueError("a_local_window_is_required_for_focus_images")
        from PIL import Image

        initial = self.current_render()
        images = []
        for role, src in (("reference", self.reference), ("current", initial)):
            with Image.open(src) as original:
                x0, y0, x1, y1 = bounds
                x0, y0, x1, y1 = max(0, x0), max(0, y0), min(original.width, x1), min(original.height, y1)
                if x0 >= x1 or y0 >= y1:
                    raise ValueError("local_image_window_outside_registered_canvas")
                dest = self.call_path / (role + "_crop.png")
                original.crop((x0, y0, x1, y1)).convert("RGBA").save(dest, optimize=False)
                images.append(self.image(dest))
        body["crop"] = {"order": ["reference", "current"], "registered_pixel_window": [x0, y0, x1, y1]}
        return body, images

    def call(self, name, args):
        if name != CONTOUR:
            return super().call(name, args)
        if name not in self.by_name or not isinstance(args, dict) or set(args) - {"evidence_ref", "include_images"}:
            raise ValueError("invalid_reference_contour_tool_shape")
        images = args.get("include_images", False)
        if type(images) is not bool:
            raise ValueError("include_images_flag_must_be_boolean")
        if "evidence_ref" in args:
            return self.contour_detail(args["evidence_ref"], images)
        if images:
            raise ValueError("initialize_a_current_contour_reference_before_local_images")
        return self.contour_first()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    config = OLD.read(parser.parse_args().config)
    if config.get("profile", "isolated") != "isolated" or config.get("arm") not in ("A", "B"):
        raise ValueError("fixed_012_connection_scope_required")
    scope = Path(config["root"]).resolve(strict=True)
    instance = scope / "instances" / str(os.getpid())
    instance.mkdir(parents=True, exist_ok=False)
    OLD.save(instance / "INSTANCE.json", {"pid": os.getpid(), "custody": scope.name, "started_ns": perf_counter_ns()})
    engine = ScopedBroker({**config, "root": str(instance)})
    serve(engine, instance, "isolated", OLD.pack, OLD.save, scope)


if __name__ == "__main__":
    main()
