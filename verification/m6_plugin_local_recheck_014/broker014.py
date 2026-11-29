"""014 plugin arm, over the unchanged 013 tools and edit/delivery flow."""
from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import sys
from time import perf_counter_ns

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from recheck import SIDES, alpha, clip_window, normal_window, region

PRIOR = HERE.parent / "m6_plugin_contour_evidence_013"
spec = spec_from_file_location("evidence_broker_013", PRIOR / "broker.py")
prior = module_from_spec(spec)
spec.loader.exec_module(prior)
OLD = prior.OLD
OLD.BACKEND = HERE / "native014.py"


def version_id(value):
    return sha256(OLD.pack(value)).hexdigest()[:24]


def unknown(reason):
    return {"status": "unknown", "reason": reason}, []


class RecheckBroker(prior.EvidenceBroker):
    def __init__(self, config):
        if (config.get("mode"), config.get("arm")) != ("edit", "B"):
            raise ValueError("fixed_014_plugin_edit_configuration_required")
        super().__init__(config)
        self.initial_frame = None
        self.initial_stamp = None
        self.initial_version = None
        self.normal_trace = None
        self.post = None

    def contour_first(self):
        if self.pending:
            return unknown("live_change_pending_an_independently_reopened_result")
        if self.commit:
            return self.current_recheck()
        if OLD.identity(self.reference) != self.ref_identity:
            return unknown("registered_reference_image_changed")
        if self.initial_stamp is not None and self.live_stamp() != self.initial_stamp:
            return unknown("live_scene_changed_from_the_initial_contour_reference")
        return super().contour_first()  # Keep the original first brief, staging and proposal.

    def native(self, label, **parameters):
        if (label == "edit" and self.initial_frame is not None and self.initial_stamp is not None
                and self.initial_frame["stamp"] != self.initial_stamp
                and self.contour["observed"].get("focus")):
            # Keep the original authorized write and its common delivery path. Capture
            # a matching historical image while there is still a real pre-edit scene.
            try:
                self.initial_image_pin(before_confirmed_write=True)
            except (ValueError, RuntimeError, OSError, TimeoutError) as error:
                OLD.save(self.call_path / "LOCAL_BEFORE_CAPTURE_UNAVAILABLE.json", {
                    "error": type(error).__name__, "reason": str(error)})
        job, body = super().native(label, **parameters)
        if label == "contour":
            self.initial_stamp = OLD.read(job / "LOCAL_STATE.json")
            self.initial_version = {
                "scope": "initial_scene_snapshot", "scene_version": version_id(self.initial_stamp),
                "input_blend_sha256": self.input_ref["sha256"],
                "reference_sha256": self.ref_identity["sha256"],
            }
            if (job / "LOCAL_NORMAL.json").exists():
                self.normal_trace = OLD.read(job / "LOCAL_NORMAL.json")
        elif label in ("render", "local_render"):
            self.initial_frame = {"image": OLD.identity(job / "CURRENT.png"),
                                  "stamp": OLD.read(job / "LOCAL_STATE.json")}
        return job, body

    def live_stamp(self):
        _, body = self.native("local_state")
        return body["stamp"]

    def initial_image_pin(self, *, before_confirmed_write=False):
        if self.initial_frame is not None and self.initial_frame["stamp"] == self.initial_stamp:
            return self.initial_frame["image"]
        if not self.commit and (not self.pending or before_confirmed_write):
            if self.live_stamp() != self.initial_stamp:
                return None
            if self.initial_image is None:
                self.current_render()
            else:
                # Keep the ordinary frame cache and the local historical pin separate.
                self.native("local_render")
        if self.initial_frame is None or self.initial_frame["stamp"] != self.initial_stamp:
            return None
        return self.initial_frame["image"]

    @staticmethod
    def size(view):
        return (view["width"], view["height"])

    def encoded_crops(self, windows, frames):
        began = perf_counter_ns()
        images, index = [], []
        for side, bounds in windows:
            for role, ref in frames.items():
                source = OLD.checked(ref)
                dest = self.call_path / f"{side}_{role}_crop.png"
                with Image.open(source) as frame:
                    if clip_window(bounds, frame.size) != bounds:
                        raise ValueError("registered_crop_changed_at_image_boundary")
                    frame.crop(bounds).convert("RGBA").save(dest, optimize=False)
                index.append({"side": side, "role": role, "registered_pixel_window": bounds,
                              "source_image_sha256": ref["sha256"]})
                images.append(self.image(dest))
        OLD.save(self.call_path / "CROP_WORK.json", {"count": len(images),
            "encoding_and_original_identity_ns": perf_counter_ns() - began})
        return index, images

    def contour_detail(self, token, with_images):
        if self.post is not None and token == self.post["brief"]["evidence_ref"]:
            body = {**self.post["brief"], "status": "local_recheck_evidence",
                    "evidence_context": "snapshot_at_the_recorded_version", "camera": self.post["camera"],
                    "local_regions": [self.post["region"]]}
            if not with_images:
                return body, []
            summary = self.post["region"]["summary"]
            body["crops"], images = self.encoded_crops(
                [(summary["side"], summary["window"])], self.post["frames"])
            return body, images
        if not isinstance(token, str) or self.contour is None or token != self.contour["token"]:
            raise ValueError("expected_current_session_contour_reference")
        observed = self.contour["observed"]
        if self.pending:
            return unknown("live_change_pending_an_independently_reopened_result")
        body = {"status": observed["status"], "reason": observed["reason"], "evidence_ref": token,
                "evidence_context": "snapshot_at_the_recorded_version",
                "source": prior.source_binding(observed), "version": self.initial_version,
                "focus": observed.get("focus"), "contact": prior.compact_contact(observed),
                "ranked_candidate_regions": [prior.compact_candidate(row) for row in observed.get("top_candidates", [])],
                "visibility": prior.visibility(observed, rows=True),
                "camera": observed["metrics"]["view"],
                "pixel_convention": "x and y in the registered image, zero at upper left"}
        if not with_images:
            return body, []
        focus = observed.get("focus")
        if self.normal_trace is None and not focus:
            return unknown("no_verified_local_region_to_crop")
        current = self.initial_image_pin()
        if current is None:
            return unknown("initial_render_does_not_belong_to_this_evidence_version")
        frames = {"reference": self.ref_identity, "current": current}
        size = self.size(body["camera"])
        if self.normal_trace is not None:
            began = perf_counter_ns()
            if self.normal_trace["source_sha256"] != observed["source_sha256"]:
                return unknown("normal_visibility_rows_do_not_match_the_initial_source")
            decoded = {role: alpha(OLD.checked(ref), size) for role, ref in frames.items()}
            regions = []
            for side in SIDES:
                facts = self.normal_trace["sides"][side]
                window = normal_window(side, facts, decoded["reference"], size)
                if window is None:
                    return unknown("normal_outline_has_no_source_bound_local_window")
                regions.append(region(side, window, facts["requested_rows"], facts["rows"], decoded))
            body["local_regions"] = regions
            windows = [(row["summary"]["side"], row["summary"]["window"]) for row in regions]
            OLD.save(self.call_path / "PIXEL_WORK.json", {"elapsed_ns": perf_counter_ns() - began,
                "decoded_frames": len(decoded), "comparison": "alpha_threshold_128"})
        else:
            windows = [(focus["side"], clip_window(focus["window"], size))]
        body["crops"], images = self.encoded_crops(windows, frames)
        return body, images

    def current_recheck(self):
        if self.contour is None or not (focus := self.contour["observed"].get("focus")):
            return unknown("no_prior_source_bound_local_edit_region_to_recheck")
        commit = self.commit
        commit_stamp = OLD.read(Path(commit["job"]) / "LOCAL_STATE.json")
        if OLD.identity(self.input) != self.input_ref:
            return unknown("current_open_input_file_changed")
        if self.post:
            if self.live_stamp() != commit_stamp:
                return unknown("live_scene_has_changed_since_independent_save")
            return self.post["brief"], []
        reopened = commit["readback"]
        saved = OLD.checked(commit["saved"])
        before = self.initial_image_pin()
        if before is None:
            return unknown("initial_render_does_not_belong_to_this_evidence_version")
        observed = self.contour["observed"]
        if (observed["mesh"] != commit["mesh"] or observed["source_sha256"] != commit["public"]["before_sha256"]
                or reopened["exact_digest"] != commit["public"]["after_sha256"]
                or reopened["input"]["sha256"] != commit["saved"]["sha256"]
                or Path(reopened["input"]["path"]).resolve() != saved):
            return unknown("saved_edit_source_or_reopen_receipt_does_not_match")
        metadata = OLD.read(OLD.checked(reopened["source_metadata"]))
        if metadata["camera"] != self.initial_stamp["camera"]:
            return unknown("reopened_camera_changed_from_registered_initial_view")
        size = self.size(observed["metrics"]["view"])
        window = clip_window(focus["window"], size)
        side = focus["side"]
        _, current = self.native("local_recheck", commit_stamp=commit_stamp, mesh=observed["mesh"],
            source_uid=observed["source_uid"], saved_source_sha256=reopened["exact_digest"],
            saved_camera=metadata["camera"], saved_scene=metadata["scene"], side=side, window=window)
        if current["status"] != "observed":
            return unknown(current["reason"])
        if current["view"] != observed["metrics"]["view"]:
            return unknown("live_view_does_not_match_registered_pixel_frame")
        began = perf_counter_ns()
        frames = {"reference": self.ref_identity, "before": before, "after": reopened["front"]}
        decoded = {role: alpha(OLD.checked(pin), size) for role, pin in frames.items()}
        proof = region(side, window, list(range(window[1], window[3])), current["rows"], decoded)
        if proof["summary"]["finding"] == "insufficient_local_visibility":
            OLD.save(self.call_path / "UNRESOLVED_LOCAL_ROWS.json", proof)
            return unknown("current_local_visibility_or_registered_edge_insufficient")
        version = {"scope": "confirmed_live_local_and_independent_saved_copy",
                   "live_scene": {"input_blend_sha256": self.input_ref["sha256"],
                                  "scene_version": version_id(current["stamp"]),
                                  "source_uid": observed["source_uid"],
                                  "source_sha256": current["source_sha256"]},
                   "saved_copy": {"blend_sha256": commit["saved"]["sha256"],
                                  "source_sha256": reopened["exact_digest"],
                                  "front_sha256": reopened["front"]["sha256"]},
                   "reference_sha256": self.ref_identity["sha256"],
                   "before_evidence_ref": self.contour["token"]}
        token = "contour-" + version_id({"version": version, "window": window, "scope": str(self.root)})
        brief = {"status": "current_recheck", "evidence_ref": token, "version": version, "recheck": proof["summary"]}
        self.post = {"brief": brief, "region": proof, "camera": current["view"], "frames": frames}
        OLD.save(self.call_path / "LOCAL_RECHECK.json", {**self.post, "live_extra_source_expansions":
            current["source_expansions"], "extra_render": False, "decoded_frames": len(decoded),
            "pixels_and_bindings_ns": perf_counter_ns() - began})
        return brief, []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    config = OLD.read(parser.parse_args().config)
    if config.get("profile", "isolated") != "isolated":
        raise ValueError("fixed_connection_scope_required")
    scope = Path(config["root"]).resolve(strict=True)
    instance = scope / "instances" / str(os.getpid())
    instance.mkdir(parents=True, exist_ok=False)
    OLD.save(instance / "INSTANCE.json", {"pid": os.getpid(), "custody": scope.name,
                                         "started_ns": perf_counter_ns()})
    engine = RecheckBroker({**config, "root": str(instance)})
    prior.serve(engine, instance, "isolated", OLD.pack, OLD.save, scope)


if __name__ == "__main__":
    main()
