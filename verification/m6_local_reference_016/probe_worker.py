"""Render ordered finite-difference inputs from separate reopens in one Blender."""
import json
from pathlib import Path
import sys
import time

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from blender_common import assert_loaded, execution_metadata, file_identity, write_json
from blender_edit import edit
from blender_render import main as render


def main():
    started, cpu = time.perf_counter(), time.process_time()
    job = json.loads(Path(sys.argv[sys.argv.index("--") + 2]).read_bytes())
    assert_loaded(job)
    cases = job["cases"]
    if len(cases) != 6 or len(job["views"]) != 2:
        raise ValueError("expected_origin_and_five_probes_in_two_views")
    initial = file_identity(job["current_blend"])
    end = []
    for number, case in enumerate(cases):
        directory = Path(case["directory"])
        directory.mkdir(parents=True, exist_ok=False)
        model = directory / "model.blend"
        phase_start = time.perf_counter()
        bpy.ops.wm.open_mainfile(filepath=initial["path"], load_ui=False)
        written = edit(dict(current_blend=initial["path"], output_blend=str(model),
            object_name=job["object_name"], expected_input_sha256=initial["sha256"],
            edit_payload=case["payload"]["path"], allowed_ids_path=job["allowed_ids_path"]))
        write_json(directory / "edit.json", written)
        edit_s = time.perf_counter() - phase_start
        phase_start = time.perf_counter()
        bpy.ops.wm.open_mainfile(filepath=str(model), load_ui=False)
        reopen_s = time.perf_counter() - phase_start
        render_job = directory / "render_job.json"
        receipt_path = directory / "render.json"
        write_json(render_job, dict(current_blend=str(model), source_original=initial["path"],
            object_name=job["object_name"], output_dir=str(directory / "images"),
            views=job["views"], receipt_path=str(receipt_path)))
        previous = sys.argv
        try:
            sys.argv = [previous[0], "--", "--job", str(render_job)]
            phase_start = time.perf_counter()
            render()
            render_s = time.perf_counter() - phase_start
        finally:
            sys.argv = previous
        end.append(dict(index=number, payload=case["payload"], model=written["output_blend"],
            edit_receipt=file_identity(directory / "edit.json"), render_receipt=file_identity(receipt_path),
            initial_reopen_and_save_wall_s=edit_s, perturbation_reopen_wall_s=reopen_s,
            render_wall_s=render_s))
    if file_identity(job["current_blend"]) != initial:
        raise ValueError("batch_changed_initial_blend")
    write_json(job["receipt_path"], dict(status="complete", initial=initial, cases=end,
        Blender_launches=1, initial_reopens=6, candidate_reopens=6, rendered_frames=12,
        reused_rendered_frames=0, execution=execution_metadata(__file__, started, cpu)))


if __name__ == "__main__":
    main()

