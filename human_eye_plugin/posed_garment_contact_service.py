"""Ordinary stdio transport for read-only sampled contact and original photos."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from struct import unpack

from .local_refine_originals import _publish
from .posed_garment_contact_config import INSPECT, KEY, VIEW, request


def execute(editor, args, default_session):
    arguments = request(args, default_session, editor.session_id, repair="repair" in editor.spec[KEY])
    service = editor.service
    if service.host is None or service._read_source_identity()[0] is not None:
        raise ValueError("posed_contact_live_source_unverified")
    with service.host.transaction():
        service._check_request_budget("before_posed_contact_observation")
        return service.host.local_refine({**arguments, **editor.spec, "deadline_ns": editor._deadline()})


def image_content(editor, response, args):
    photos = response.pop("_posed_contact_images", [])
    if not photos:
        return response, []
    if (args.get("op") not in (INSPECT, VIEW)
            or args["op"] == VIEW and args.get("observation_ref") != response.get("observation_ref")
            or not response.get("scene_restoration", {}).get("exact_state_verified")):
        raise ValueError("posed_contact_observation_photo_binding_unverified")
    registered = {(row["frame"], row["role"]): row for row in editor.spec[KEY]["photos"]}
    sampled = {row["frame"]: row["pose_sha256"] for row in response["samples"]}
    root = Path(editor.spec["output_root"]) / "open_posed_contact_originals"
    root.mkdir(exist_ok=True)
    observation = sha256(response["observation_ref"].encode("ascii")).hexdigest()
    total = 0
    originals, blocks, unavailable = [], [], []
    for row in photos:
        ref = registered.get((row["frame"], row["view"]))
        if (not ref or row["pose_sha256"] != sampled.get(row["frame"]) or row["pose_sha256"] != ref["pose_sha256"]
                or row["sha256"] != ref["file"]["sha256"] or row["camera"] != ref["camera"]):
            raise ValueError("posed_contact_original_body_and_pose_mismatch")
        path = Path(ref["file"]["path"]).resolve(strict=True)
        if str(path) != row["path"]:
            raise ValueError("posed_contact_original_path_changed")
        with path.open("rb") as stream:
            raw = stream.read(4 * 1024 * 1024 + 1)
        if (len(raw) > 4 * 1024 * 1024 or total + len(raw) > 18 * 1024 * 1024):
            unavailable.append({"role": row["role"], "reason": "original_photo_payload_bound"})
            continue
        if (len(raw) != row["bytes"] or sha256(raw).hexdigest() != row["sha256"]
                or not raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
                or unpack(">II", raw[16:24]) != (row["width"], row["height"])):
            raise ValueError("posed_contact_original_bytes_unverified")
        file = _publish(root, observation, row, path, use_frame_role=True,
                        label=f"Frame {row['frame']} {row['view']} original")
        originals.append({**file, "frame": row["frame"], "view": row["view"], "content_index": len(blocks) + 1,
                          "pose_sha256": row["pose_sha256"], "camera": row["camera"]})
        blocks.append({"type": "image", "mimeType": "image/png", "data": b64encode(raw).decode("ascii")})
        total += len(raw)
    # Keep the ordinary summary, limitations and durable photo links together.
    # A client may limit text length while still receiving the original PNG blocks.
    full_samples = response.pop("samples")
    return {**response, "originals_delivery": {"status": "partial" if unavailable else "complete",
                                               "files": originals, "unavailable": unavailable},
            "samples": full_samples}, blocks
