"""Survey, neutralize, and render only the frozen archived v21 working copies."""
from __future__ import annotations

from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind")
PRIOR = HERE.parents[1] / "m6_plugin_fengchi_native_refine_016"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


fixture = load("wind_016_original_fixture_primitives", PRIOR / "fixture/native016.py")
labels = load("wind_016_original_graph_primitives", PRIOR / "fixture/labels016.py")
original_render = load("wind_016_original_registered_render", PRIOR / "render_common.py")


def verify_inputs(obj):
    if (obj.animation_data or obj.data.animation_data or obj.data.shape_keys or obj.modifiers
            or bpy.data.texts or bpy.data.scenes[0].animation_data):
        raise ValueError("Unexpected authored scene dependencies in the archived v21")
    if any(item.library for item in bpy.context.scene.objects):
        raise ValueError("An actual scene object has a linked asset")
    for library in bpy.data.libraries:
        path = Path(bpy.path.abspath(library.filepath)).resolve(strict=True)
        blender = Path(bpy.app.binary_path).resolve(strict=True).parent
        if not path.is_relative_to(blender) or path.name != "essentials_brushes-mesh_sculpt.blend":
            raise ValueError("Unproven library reference")


def neutralize(obj, dest):
    verify_inputs(obj)
    before = labels.functional_state(obj)
    scene = bpy.context.scene
    active = fixture.material_images(obj.data.materials)
    roots = {image.name for image in bpy.data.images if image.users > int(image.use_fake_user)}
    images = roots | set(active)
    changes = {"removed_archive_notes": 0, "external_fallbacks_neutralized": 0, "unused_images_removed": 0,
               "unused_external_native_brush_library_removed": len(bpy.data.libraries)}
    for item in scene.objects:
        for key in tuple(item.keys()):
            del item[key]
            changes["removed_archive_notes"] += 1
    for library in list(bpy.data.libraries):
        bpy.data.libraries.remove(library, do_unlink=True)
    for index, image in enumerate(sorted(bpy.data.images, key=lambda i: i.name), 1):
        if image.source != "FILE":
            continue
        if image.name not in images:
            bpy.data.images.remove(image)
            changes["unused_images_removed"] += 1
            continue
        if not image.packed_files:
            raise ValueError("Unexpected external image dependency in archived v21")
        hint = f"//textures/{index:02}" + Path(image.filepath).suffix.lower()
        image.filepath = hint
        for entry in image.packed_files:
            entry.filepath = hint
        image.name = f"Texture {index:02}"
        changes["external_fallbacks_neutralized"] += 1
    obj.data.name = "Character mesh"
    for i, material in enumerate(obj.data.materials, 1):
        if material:
            material.name = f"Material {i:02}"
    after = labels.functional_state(obj)
    before_semantic = labels.without_display_names(before)
    after_semantic = labels.without_display_names(after)
    # Paths and standalone image names changed, while every authored shader
    # node still addresses the same UV selector and identical packed pixels.
    before_semantic.pop("texture_datablocks")
    after_semantic.pop("texture_datablocks")
    if before_semantic != after_semantic:
        raise ValueError("Scene or shader behavior changed during neutralization")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True, relative_remap=False)
    return {"saved": fixture.file_pin(dest), "metadata_changes": changes, "functional_graph_unchanged": True}


def views(obj, output):
    frames = {}
    with original_render.studio() as (scene, cam):
        scene.collection.objects.link(obj)
        for view in ("portrait", "front", "target_angle", "reference_angle"):
            dest = output / f"{view}.png"
            body = original_render.render_view(scene, cam, view, "material", dest)
            frames[view] = {**body, "image": fixture.file_pin(dest)}
    return frames


def main(path):
    began, cpu = perf_counter_ns(), process_time_ns()
    job = Path(path).resolve(strict=True)
    output = job.parent
    requested = json.loads(job.read_bytes())
    source = fixture.file_pin(bpy.data.filepath)
    if not output.is_relative_to(ROOT.resolve()) or source != requested["input"]:
        raise ValueError("Frozen isolated v21 scope or exact input changed")
    obj = fixture.selected_mesh({})
    info = {"input": source, "pid": os.getpid(), "action": requested["action"], "blender": bpy.app.version_string}
    if requested["action"] == "neutralize":
        dest = Path(requested["destination"]).resolve()
        if dest.parent != output or dest.name != "current.blend" or dest.exists():
            raise ValueError("Only a fresh neutral copy can be created")
        info.update(neutralize(obj, dest))
    else:
        info["survey"] = fixture.survey({}, output)
        info["functional"] = labels.functional_state(obj)
        if requested["action"] == "independent_reopen":
            sys.path.insert(0, str(HERE))
            from wind_mesh import current
            from wind_native import native_packet

            evaluated = current(obj)
            data = output / "EVALUATED.npz"
            native_packet(data, evaluated)
            info.update(evaluated=fixture.file_pin(data), evaluated_geometry_sha256=evaluated.digest,
                        actual_shape_key_weights=[(key.name, key.value) for key in obj.data.shape_keys.key_blocks])
        if requested.get("views"):
            info["frames"] = views(obj, output)
    if fixture.file_pin(source["path"]) != source:
        raise ValueError("Protected archived input changed")
    info.update(wall_ns=perf_counter_ns()-began, cpu_ns=process_time_ns()-cpu)
    fixture.save(output / "RESULT.json", info)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1])
