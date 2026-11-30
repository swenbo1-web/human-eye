"""Present already measured eye facts and map original image occurrences."""
from __future__ import annotations

from base64 import b64decode
from hashlib import sha256
from secrets import token_hex


def sections(body):
    if body.get("status") == "organized_observation":
        return body["sections"]
    if body.get("status") in {"observation", "snapshot_detail"}:
        return [body]
    return []


def decision_evidence(body):
    atoms = {row["evidence"]: row for row in sections(body)}
    surface, normals = atoms["surface"], atoms["normals"]
    s, n = surface["facts"], normals["facts"]
    checked = n["same_native_corner_authored_checks"]
    changed = n["pixels_with_different_authored_corner_values"]
    paired = s["paired_visible_main_surface_pixels"]
    if changed:
        authored = "independent_authored_corner_values_differ"
    elif checked:
        authored = "no_authored_difference_on_checked_corners"
    else:
        authored = "authored_corner_difference_unresolved"
    frames = {}
    withheld = []
    for kind in ("appearance", "lighting"):
        atom = atoms[kind]
        for f in atom["facts"]["frames"]:
            frames[(f["surface"], f["lighting"])] = (f["median_display_luma_0_to_1"], atom["evidence_ref"])
        if atom["facts"]["approved_reference_withheld"]:
            withheld.append(atom["evidence_ref"])
    light = []
    for surface_role in ("current", "reference"):
        before = frames.get((surface_role, "current"))
        after = frames.get((surface_role, "reference"))
        if before is not None and after is not None:
            a, b = before[0], after[0]
            light.append({"same_surface":surface_role,"current_lighting_luma":a,"reference_lighting_luma":b,
                          "reference_lighting_minus_current_lighting":None if a is None or b is None else b-a,
                          "evidence_refs":[before[1],after[1]]})
    return {
        "read_in_parallel": "Compare physical position, separate authored shading and lighting before choosing a layer. "
                            "Each is a separate observation. More than one can apply in the same region.",
        "main_skin_position": {"evidence_ref":surface["evidence_ref"],"compared":paired,
                               "registered":s["sampled_registered_pixels"],"unit":"m",
                               "positive":"current is farther from the registered camera",
                               "median":s["median_current_minus_reference_view_depth_m"],
                               "min_max":s["min_max_current_minus_reference_view_depth_m"]},
        "authoring_vs_derived_direction": {"evidence_ref":normals["evidence_ref"],"authored_status":authored,
                                          "authored_corners_checked_pixels":checked,"authored_delta_pixels":changed,
                                          "paired_pixels":paired,
                                          "median_geometric_face_delta_deg":n["median_face_orientation_angle_delta_deg"],
                                          "median_shading_delta_deg":n["median_evaluated_shading_angle_delta_deg"],
                                          "meaning":"A changed face direction can move evaluated shading without an independent authored edit. "
                                                    "Different authored values on the same native corners are separate evidence."},
        "lighting_on_fixed_surface": light,
        "unresolved": {"not_paired":s["sampled_registered_pixels"]-paired,
                       "why":s["unknown_counts_by_reason"],"withheld_reference_refs":withheld,
                       "scope":"No matched-skin conclusion outside the comparable observations."},
    }


class Presenter:
    """Track delivered content for one stdio connection and one observed state."""

    def __init__(self, summary=True, dedupe=True):
        self.summary = summary
        self.dedupe = dedupe
        self.session_nonce = token_hex(16)
        self.state_key = self.snapshot = None
        self.references = {}
        self.seen = set()
        self.epoch = 0

    def bind(self, body, state_key, camera):
        detail = body["status"] == "snapshot_detail"
        if detail:
            return self.references[body["evidence_ref"]]
        if not state_key:
            raise ValueError("fresh_observation_without_native_state")
        if self.state_key != state_key:
            self.state_key = state_key
            self.epoch += 1
            token = f"{self.session_nonce}/{self.epoch}/{state_key}".encode()
            self.snapshot = "eye-state-"+sha256(token).hexdigest()[:20]
            self.seen.clear()
        for section in sections(body):
            self.references[section["evidence_ref"]] = (self.snapshot, camera)
        return self.snapshot, camera

    def apply(self, body, images, arguments, state_key, camera):
        if not sections(body) or not (self.summary or self.dedupe):
            return body, images
        result = dict(body)
        if self.summary and body["status"] == "organized_observation":
            result["decision_evidence"] = decision_evidence(body)
        if not self.dedupe:
            return result, images
        snapshot, registered_camera = self.bind(body, state_key, camera)
        detail = body["status"] == "snapshot_detail"
        result["observation_snapshot"] = {"id":snapshot,"scope":"archived_reference_snapshot" if detail else "fresh_observation",
                                          "camera":registered_camera}
        if not images:
            return result, images
        roles = [(section["evidence_ref"],frame) for section in sections(body)
                 for frame in section["facts"].get("frames",[])]
        if len(roles) != len(images):
            raise ValueError("image_role_count_does_not_match_observation")
        explicit = detail and arguments.get("include_images") is True
        sent, mappings, in_this = [], [], {}
        for (ref,frame), block in zip(roles,images,strict=True):
            data = b64decode(block["data"],validate=True)
            if block["type"] != "image" or block["mimeType"] != "image/png" or not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("registered_eye_picture_must_be_png")
            digest = sha256(data).hexdigest()
            index = in_this.get(digest)
            if explicit or (index is None and digest not in self.seen):
                index = len(sent)
                sent.append(block)
                in_this[digest] = index
                delivery = "attached"
            else:
                delivery = "same_reply" if index is not None else "earlier_reply"
            mappings.append({"evidence_ref":ref,"surface":frame["surface"],"lighting":frame["lighting"],
                             "crop_xyxy":frame["crop_xyxy"],"png_sha256":digest,"png_bytes":len(data),
                             "delivery":delivery,"attachment_index":index})
        if snapshot == self.snapshot:
            self.seen.update(in_this)
        result["image_delivery"] = mappings
        result["image_delivery_note"] = ("Attachment indices are zero-based among this reply's PNGs. An earlier reply means "
                                         "the service already sent those bytes for this observation state. "
                                         "For pixels again, request the indicated evidence_ref with include_images true.")
        return result,sent
