"""Check that the closed native capture is joined by actual object identity across different enumerations."""
from copy import deepcopy
from hashlib import sha256
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_scope import FIX, HERE, ROOT, full_capture, read
from scope_inputs import prior


def check(arm):
    captured = read(ROOT / 'slots' / arm / 'scenarios' / 'e14' / 'before.json')
    built = read(FIX / 'CURRENT_SOURCE.json')['scenarios']['e14']
    mesh_names = [m['name'] for m in captured['meshes']]
    builder_names = [o['name'] for o in built['objects']]
    perm = [builder_names.index(name) for name in mesh_names]
    assert sorted(perm) == list(range(len(builder_names)))
    original = full_capture(captured, built)
    assert original == full_capture(captured, dict(built, objects=list(reversed(built['objects']))))
    target = next(m for m in captured['meshes'] if m['name'] == 'Piece')
    oi = captured['meshes'].index(target)
    di = next(i for i, item in enumerate(captured['display_snapshot']['objects']) if item['host_id'] == target['object_id'])
    rejected = []
    edits = ('change one source vertex', 'reverse source triangle vertices', 'invert target display', 'replace target instance')
    for edit in edits:
        changed = deepcopy(captured)
        if edit == edits[0]:
            changed['meshes'][oi]['vertices'][0][0] += 0.125
        elif edit == edits[1]:
            changed['meshes'][oi]['faces'][0].reverse()
        elif edit == edits[2]:
            item = changed['display_snapshot']['objects'][di]
            item['visible_get'] = not item['visible_get']
        else:
            changed['host_identity']['object_instances'][target['object_id']] += '-other'
        try:
            full_capture(changed, built)
        except AssertionError:
            rejected.append(edit)
        else:
            raise AssertionError(edit)
    return dict(object_count=len(perm), runtime_order_equals_build=mesh_names==builder_names,
                runtime_order_sha=sha256(prior.g.canonical(mesh_names)).hexdigest(), reverse_build_order_checked=True,
                edited_capture_rejections=rejected)


if __name__ == '__main__':
    arm = sys.argv[1]
    result = check(arm)
    prior.write(HERE / (arm + '_RUNTIME_ORDER.json'),result)
    print(json.dumps(result))
