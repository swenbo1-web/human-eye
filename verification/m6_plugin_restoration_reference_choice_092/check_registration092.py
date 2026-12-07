"""Check neutral lookup and the existing private manifest and source guards."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from human_eye_plugin.local_refine_guided_reference import configuration


def refuse(raw, digest, owner, expected):
    try:
        configuration(raw, digest, owner)
    except ValueError as error:
        assert str(error) == expected
    else:
        raise AssertionError("An unregistered source was accepted")


def check():
    digest = "ab" * 32
    manifest = {"cases": {"registered": {"sources": {"current": {"source": {"sha256": digest}}}}}}
    encoded = json.dumps(manifest).encode("utf-8")
    with TemporaryDirectory(prefix="he-reference-registration-") as folder:
        root = Path(folder).resolve()
        workspace = root / "private"
        workspace.mkdir()
        path = workspace / "gallery.json"
        path.write_bytes(encoded)
        raw = {"case": "registered", "allow_selection": True,
               "manifest": {"path": str(path), "sha256": sha256(encoded).hexdigest(), "bytes": len(encoded)}}
        sources, spec = configuration(raw, digest, workspace)
        assert sources == manifest["cases"]["registered"]["sources"]
        assert spec["case"] == "registered"
        refuse({**raw, "case": "unregistered"}, digest, workspace, "guided_reference_registered_case_not_found")
        refuse({**raw, "case": "../registered"}, digest, workspace, "guided_reference_private_manifest_required")
        refuse(raw, "cd" * 32, workspace, "guided_reference_current_file_changed")
        sibling = root / "outside.json"
        sibling.write_bytes(encoded)
        missing_scope = {**raw, "manifest": {**raw["manifest"], "path": str(sibling)}}
        refuse(missing_scope, digest, workspace, "guided_reference_private_manifest_required")
        path.write_bytes(encoded[:-1] + b" ")
        refuse(raw, digest, workspace, "guided_reference_source_changed")


if __name__ == "__main__":
    check()
    print("Neutral case, exact mounted source, private parent, and manifest bytes verified")
