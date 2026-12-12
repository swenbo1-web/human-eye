"""Isolated Blender module limits on authentic inputs and separate boundary fixtures.

Run externally with -B. The two private Blender processes import disjoint pinned
product archives. No tool traffic, configuration writes or file saves in Blender.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
import types
import zlib

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prepare102 import RAW, BLENDER, dump, pin, sha


def png_fixture(path, width, height, exact=None):
    """Legal RGB PNG. For exact byte boundaries, pad an uncompressed image by one text chunk."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data))

    pixels = (b"\0" + bytes([187, 151, 115])*width)*height
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(pixels, level=0 if exact else 6))
    footer = chunk(b"IEND", b"")
    if exact:
        body = b"Comment\0"
        pad = exact - len(png) - len(footer) - len(body) - 12
        assert 0 <= pad < 65536
        png += chunk(b"tEXt", body + b"x"*pad)
    with path.open("xb") as fh:
        fh.write(png + footer)
    assert exact is None or path.stat().st_size == exact
    return dict(pin(path), width=width, height=height, synthesised=True)


def read(path):
    return json.loads(path.read_bytes())


def simulated_mesh(count, uv_name):
    """Separate planar triangular mesh with a real native UV layer. No cropping of Artec."""
    import bpy
    import numpy as np
    mesh = bpy.data.meshes.new("Count control")
    row = np.arange(count)
    offsets = np.column_stack((row % 1024, row // 1024, np.zeros(count))) * .002
    verts = (offsets[:, None] + np.diag([.001, .001, 0.])).astype(np.float32).ravel()
    mesh.vertices.add(count*3)
    mesh.vertices.foreach_set("co", verts)
    mesh.loops.add(count*3)
    mesh.loops.foreach_set("vertex_index", np.arange(count*3, dtype=np.int32))
    mesh.polygons.add(count)
    mesh.polygons.foreach_set("loop_start", np.arange(0, count*3, 3, dtype=np.int32))
    mesh.update(calc_edges=True)
    layer = mesh.uv_layers.new(name=uv_name)
    layer.uv.foreach_set("vector", np.tile(np.array([.7, .1, .1, .7, .1, .1], dtype=np.float32), count))
    assert len(layer.uv) == 3*count and len(mesh.polygons) == count
    obj = bpy.data.objects.new("Boundary fixture", mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def check(arm, folder):
    import bpy
    import numpy as np
    from ctypes import byref, c_size_t, c_ulong, sizeof, Structure, windll

    class Counters(Structure):
        _fields_ = ([("cb", c_ulong), ("faults", c_ulong)] +
                    [(k, c_size_t) for k in "peak_rss rss p0 p1 q0 q1 pages peak_pages".split()])

    started = time.perf_counter_ns()
    launch = read(folder/'SPAWN.json')
    manifest = read(Path(launch['manifest']['path']))
    src = Path(manifest["path"])
    rev = manifest["product"]
    ident = rev["identity"]
    for entry in ident['source_files']:
        assert pin(src/entry["path"])['sha256'] == entry["sha256"]
    package = types.ModuleType("human_eye_plugin")
    package.__path__ = [str(src/"human_eye_plugin")]
    sys.modules["human_eye_plugin"] = package
    from human_eye_plugin import local_refine_appearance_surface as surfaces
    from human_eye_plugin import local_refine_appearance_config as config

    for module in (surfaces, config):
        assert Path(module.__file__).is_relative_to(src)
    settings = read(Path(launch['config']['path']))["local_refine"]
    original = settings['skin_appearance']
    assert settings["input_sha256"] == launch["blend"]["sha256"]
    assert pin(Path(launch["blend"]["path"])) == launch["blend"]
    results = dict(arm=arm, commit=rev['commit'], source_sha=ident['source_sha256'],
                   modules_verified=len(ident["source_files"]), blender=bpy.app.version_string, pid=os.getpid(),
                   imports=[pin(Path(m.__file__)) for m in (surfaces, config)],
                   assertions=[], scope="read-only module boundaries; no business authorization or trial")
    cases = results["assertions"]

    def sample(case, func, expected=None):
        start = time.perf_counter_ns()
        item = dict(case=case, expected_rejection=expected)
        try:
            value = func()
        except ValueError as err:
            value = None
            item.update(error=str(err), exception=type(err).__name__)
        item['call_ns'] = time.perf_counter_ns() - start
        item['pass'] = item.get('error') == expected
        if type(value) is dict and 'writable_polygons' in value:
            scope = value["writable_polygons"]
            item.update(count=len(scope), max_index=max(scope))
        elif isinstance(value, np.ndarray):
            item.update(shape=list(value.shape), rgb_top_sha=sha(value[::-1, :, :3].tobytes()))
        elif type(value) is dict:
            item.update(native_faces=len(value['faces']), corners=len(value['uv']),
                        uv_sha=sha(value['uv'].tobytes()))
        elif value is not None:
            item['value'] = value
        cases.append(item)
        with (folder/'MODULE.jsonl').open('a', encoding='utf-8') as fh:
            print(json.dumps(item, ensure_ascii=False), file=fh)
        return value

    def parse(indices):
        return config.configuration(dict(original, writable_polygons=indices), Path(settings['workspace']),
                                    Path(settings['output_root']))

    bad_scope = "local_refine_colour_trusted_scope_required"
    bad_size = "local_refine_colour_image_pixel_format_unverified"
    byte_cap = "local_refine_colour_registered_texture_too_large"
    face_cap = "local_refine_colour_active_uv_or_native_triangle_layout_unverified"
    is_a = arm == 'A'
    sample("registered_175", lambda: parse(original["writable_polygons"]), bad_scope if is_a else None)
    for count in (256, 257):
        sample("parse_scope_%s" % count, lambda: parse(list(range(count))), bad_scope if count > 256 else None)
    for face in (99999, 100000, 299999, 300000):
        sample("parse_index_%s" % face, lambda: parse([face]),
               bad_scope if face >= (100000 if is_a else 300000) else None)

    bpy.ops.wm.open_mainfile(filepath=launch['blend']['path'], load_ui=False, use_scripts=False)
    skin = bpy.context.scene.objects[original['object_name']]
    uv_name = original['uv_map']
    current = sample("surface_real_300000", lambda: surfaces.surface(skin, uv_name), face_cap if is_a else None)
    if current is not None:
        native = sample("read_state_real", lambda: surfaces.read_state(original['current_native'], current))
        results['all_native_equal'] = surfaces.exact_source(current, native)
    image = surfaces.route(skin.material_slots[original['material_slot']].material, uv_name)[1].image
    assert tuple(image.size) == (4096, 4096)
    packed = sample("packed_sha_real_4096", lambda: surfaces.packed_sha(image))
    results['packed_equals_registration'] = packed == original["current_texture_sha256"]
    sample("pixels_real_4096", lambda: surfaces.pixels(image), bad_size if is_a else None)
    sample("archived_pixels_reference_4096", lambda: surfaces.archived_pixels(original['reference']['texture']),
           byte_cap if is_a else None)
    for count in (60000, 60001, 300001):
        figure = simulated_mesh(count, uv_name)
        sample("surface_synthetic_%s" % count, lambda: surfaces.surface(figure, uv_name),
               face_cap if count > (60000 if is_a else 300000) else None)
        mesh = figure.data
        bpy.data.objects.remove(figure, do_unlink=True)
        bpy.data.meshes.remove(mesh)
    for label, fixture in launch['pngs'].items():
        path = Path(fixture['path'])
        stamp = pin(path)
        assert stamp["sha256"] == fixture['sha256']
        size_err = bad_size if max(fixture['width'], fixture['height']) > (2048 if is_a else 4096) else None
        archive_err = byte_cap if fixture['bytes'] > (16 if is_a else 32)*1024**2 else size_err
        sample("archived_pixels_" + label, lambda: surfaces.archived_pixels(stamp), archive_err)
        loaded = bpy.data.images.load(str(path), check_existing=False)
        assert tuple(loaded.size) == (fixture['width'], fixture['height'])
        loaded.pack()
        digest = sample("packed_sha_" + label, lambda: surfaces.packed_sha(loaded),
                        byte_cap if not is_a and fixture['bytes'] > 32*1024**2 else None)
        if digest is not None:
            assert digest == fixture["sha256"]
        sample("pixels_" + label, lambda: surfaces.pixels(loaded), size_err)
        bpy.data.images.remove(loaded)
    results['input_unchanged'] = pin(Path(launch['blend']['path'])) == launch['blend']
    failures = [test['case'] for test in cases if not test['pass']]
    results['pass'] = not failures and all(results[k] for k in
                                            ("input_unchanged", "packed_equals_registration"))
    if not is_a:
        results['pass'] &= results['all_native_equal']
    out = Counters()
    out.cb = sizeof(Counters)
    if windll.psapi.GetProcessMemoryInfo(windll.kernel32.GetCurrentProcess(), byref(out), out.cb):
        results['peak_working_set_bytes'] = out.peak_rss
    results.update(elapsed_ns=time.perf_counter_ns()-started, failures=failures)
    dump(folder/'BOUNDARIES.json', results)


def main(label):
    folder = RAW/label
    assert folder.parent == RAW and label.startswith('capacity_')
    folder.mkdir()
    own_script = Path(__file__).resolve()
    digest = pin(own_script)
    (folder/own_script.name).write_bytes(own_script.read_bytes())
    fixtures = {str(edge): png_fixture(folder/("%s.png" % edge), edge, edge) for edge in (2048, 4096)}
    fixtures["4097x16"] = png_fixture(folder/'4097x16.png', 4097, 16)
    for plus in (0, 1):
        name = "32MiB%s" % ("_plus1" if plus else "")
        fixtures[name] = png_fixture(folder/(name+'.png'), 4096, 2730, 32*1024**2+plus)
    dump(folder/"FIXTURES.json", fixtures)
    receipts = {}
    for arm, control in (('A', 'a_002'), ('B', 'b_save_001')):
        root = folder/arm
        root.mkdir()
        command = [str(BLENDER), '-b', '--factory-startup', '--disable-autoexec', '-t', '3',
                   '--python-exit-code', '13', '-P', str(own_script), '--', arm, str(root)]
        config = RAW.parent/'engineering'/control/'texture/ARMED.json'
        dump(root/'SPAWN.json', dict(command=command, script=digest, helpers=pin(HERE/'prepare102.py'), pngs=fixtures,
                                     manifest=pin(RAW.parent/('product_'+arm)/'PRODUCT.json'), config=pin(config),
                                     blend=pin(RAW/'primary_001/texture/INPUT.blend')))
        t0 = time.perf_counter_ns()
        with (root/'CONSOLE.log').open('xb') as log:
            p = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                 creationflags=subprocess.CREATE_NO_WINDOW, cwd=root,
                                 env=dict(os.environ, BLENDER_USER_CONFIG=str(root/'config'),
                                          TEMP=str(root), TMP=str(root)))
            try:
                p.wait(180)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        receipt = dict(pid=p.pid, exit=p.returncode, elapsed_ns=time.perf_counter_ns()-t0)
        dump(root/'EXIT.json', receipt)
        if p.returncode != 0:
            print((root/'CONSOLE.log').read_text(errors='replace')[-1300:])
        else:
            checks = read(root/'BOUNDARIES.json')
            receipt.update(failures=checks['failures'], passed=checks['pass'], n=len(checks['assertions']))
        receipts[arm] = receipt
        print(arm, receipt, flush=True)
    removed = []
    for label, stamp in fixtures.items():
        if label.startswith("32MiB"):
            path = Path(stamp["path"])
            assert path.parent == folder and not path.is_symlink() and pin(path)['sha256'] == stamp['sha256']
            path.unlink()
            removed.append(stamp)
    dump(folder/'FINAL.json', dict(receipts=receipts, removed_fixtures=removed,
                                   bytes_released=sum(x['bytes'] for x in removed)))
    if not all(r.get('passed') for r in receipts.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    if '--' in sys.argv:
        arm, leaf = sys.argv[sys.argv.index('--')+1:]
        check(arm, Path(leaf))
    else:
        main(sys.argv[1])
