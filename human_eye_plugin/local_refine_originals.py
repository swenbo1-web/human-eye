"""Publish verified saved-review PNGs into a trusted local delivery directory."""

from hashlib import file_digest
import os
from time import perf_counter_ns
from urllib.parse import quote


_VIEWS = {"target_angle": "Current oblique detail", "portrait": "Current full face"}


def _verified_file(path, frame):
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size != frame["bytes"]:
        raise ValueError("local_refine_original_delivery_file_unverified")
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != frame["sha256"]:
            raise ValueError("local_refine_original_delivery_file_unverified")


def _publish(root, draft, frame, source):
    if root.resolve(strict=True) != root:
        raise ValueError("local_refine_original_delivery_root_changed")
    if source.resolve(strict=True) != source or not source.is_file():
        raise ValueError("local_refine_original_delivery_file_unverified")
    draft_root = root / draft
    draft_root.mkdir(exist_ok=True)
    if draft_root.resolve(strict=True) != draft_root:
        raise ValueError("local_refine_original_delivery_root_changed")
    role = frame["view"]
    target = draft_root / (role.replace("_", "-") + "-" + frame["sha256"][:24] + ".png")
    linked = False
    try:
        os.link(source, target)
        linked = True
    except FileExistsError:
        pass
    try:
        _verified_file(target, frame)
    except (OSError, ValueError):
        if linked:
            target.unlink(missing_ok=True)
        raise
    return {"role": frame["role"], "state": "current", "path": target.as_posix(),
            "markdown_link": f"[{_VIEWS[role]}]({quote(target.as_posix(), safe='/:')})",
            "width": frame["width"], "height": frame["height"], "bytes": frame["bytes"],
            "sha256": frame["sha256"], "publication": "written" if linked else "reused"}


def deliver(root, saved, originals):
    """Give verified current views permanent names without rewriting PNG bytes."""
    started = perf_counter_ns()
    by_view = {frame["view"]: (frame, path) for frame, path in originals}
    files, unavailable = [], []
    for view in _VIEWS:
        if view not in by_view:
            unavailable.append({"view": view, "reason": "view_not_returned"})
            continue
        try:
            files.append(_publish(root, saved["preview_sha256"], *by_view[view]))
        except (OSError, ValueError):
            unavailable.append({"view": view, "reason": "original_file_unavailable_or_changed"})
    written = sum(row["publication"] == "written" for row in files)
    status = "complete" if not unavailable else ("partial" if files else "unavailable")
    return {"status": status, "current_file_sha256": saved["preview_sha256"],
            "comparison_file_sha256": saved["before_sha256"], "files": files, "unavailable": unavailable,
            "new_files": written, "reused_files": len(files) - written, "file_payload_bytes_written": 0,
            "scene_writes": 0, "wall_ns": perf_counter_ns() - started}
