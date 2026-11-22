"""Rotate the fixed full-face renders 180 degrees for anatomically upright display."""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import PRIVATE, artifact, exact, fresh, np, read, require
from presentation import build_presentation
from PIL import Image


def orient():
    started = time.perf_counter()
    origin = PRIVATE / "shared_display"
    descriptor = read(origin / "PRESENTATION_INPUT.json")
    fixed = PRIVATE / "upright_presentation"
    before_board = PRIVATE / "review_fixed_camera" / "02.png"
    bound = {}
    size = None
    for column, views in descriptor["panels"].items():
        image = next(row for row in views if row["role"] == descriptor["full_face_role"])
        file = require(image["image"])
        path = fixed / f"{column}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(file) as original:
            if size is not None and original.size != size:
                raise ValueError("same_projection_and_dimensions_required")
            size = original.size
            rotated = original.transpose(Image.Transpose.ROTATE_180)
            rotated.info.clear()
            with path.open("xb") as out:
                rotated.save(out, "PNG")
            with Image.open(path) as saved:
                if not exact(np.asarray(saved), np.asarray(original)[::-1, ::-1]):
                    raise ValueError("orientation_transpose_changed_RGB_values")
            bound[column] = dict(before=image["image"], display=artifact(path))
            image["image"] = bound[column]["display"]
    left, top, right, bottom = descriptor["guide"]["bbox"]
    width, height = size
    descriptor["guide"]["bbox"] = [width - right, height - bottom, width - left, height - top]
    fresh(fixed / "INPUT.json", descriptor)
    panel = build_presentation(descriptor)
    if artifact(before_board)["sha256"] != artifact(PRIVATE / "review" / "02.png")["sha256"]:
        raise ValueError("upright_full_face_adjustment_changed_fitting_view_comparison")
    fresh(fixed / "ORIENTATION.json", dict(full_face_display_rotation_degrees=180,
        fixed_camera_preserved=True, same_transform_for_all_four_columns=True,
        candidate_generation_repeated=False, rendering_repeated=False, fitting_board_byte_identical=True,
        full_face_frames=bound, display=panel, elapsed_s=time.perf_counter() - started))
    print(json.dumps(dict(upright_display=True, fitting_board_unchanged=True)))


if __name__ == "__main__":
    orient()
