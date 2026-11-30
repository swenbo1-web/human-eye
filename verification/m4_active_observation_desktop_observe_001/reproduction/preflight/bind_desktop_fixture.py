"""Bind the three previously authorized Blender scopes and exact public arguments."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'native_peer'))
import capture_contract as source

BATCH = 'M4-ACTIVE-OBSERVATION-DESKTOP-OBSERVE-001'
PREVIOUS = 'M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001'
ORDER = ('RAIL_NATURAL', 'h13', 'h14')
PINS = {
    'preflight/fixture/ASSET_BINDING.json': '7b2333bcebcdaa3957b9b1c6cc9232971562e3d2198eb597976a1813ae836d8f',
    'preflight/DESKTOP_NATIVE_B.json': '2919a310ab0b5e68798b2471996bb4cf0bdf674d8830d4ad18d8236833ff4430',
    'slots/B/HOST_CLOSED.json': '3203378864fd1529f5b3ddb03d7bcb5341c57030383d2d40f044e9c9a000bc2a',
    'slots/B/RESULT.json': '55789a5d6da159943e30d195729e5af6f9a850c9a42af0d51e764df94b3c66d7',
    'slots/B/WIRE_INDEX.json': 'e98bae14faefdd37b7d4468cf9e2442bc32f88f6f7d9222f7eb3da8d0bf508d7',
    'slots/B/IMAGE_REOPEN.json': '0ce02a39875b077fc657cd1c12f702bd75a871fdc1a0f066740cdc62f526fe9a',
}


def verify(record):
    actual = source.pin(record['path'])
    source.require(actual == record, 'previous_original_changed/' + actual['path'])
    return actual


def bind(root):
    root = Path(root).resolve(strict=True)
    source.require(root.name == BATCH and root / 'preflight' == HERE, 'wrong_fixture_binding_root')
    previous = root.parent / PREVIOUS
    pins = {key: source.pinned(previous / key, value) for key, value in PINS.items()}
    asset = source.read(pins['preflight/fixture/ASSET_BINDING.json']['path'])
    installed_pin = pins['preflight/DESKTOP_NATIVE_B.json']
    installed = source.read(installed_pin['path'])
    source.require(installed['source_sha256'] == 'f21b26f6512a18460efa0a66c1b3337ac16af5fa8fe059f7673070a211b05775'
                   and installed['runtime_sources'] == len(installed['source_manifest']) == 147,
                   'wrong_reviewed_desktop_installation')
    for field in ('blender', 'official_resolver', 'launcher', 'dependency_python'):
        verify(installed[field])
    original = source.read(pins['slots/B/HOST_CLOSED.json']['path'])
    previous_result = source.read(pins['slots/B/RESULT.json']['path'])
    source.require(previous_result['passed'] is True and previous_result['blender_started'] is True and
                   original['raw_host_geometry_unchanged'] is True and original['restored_scope'] == 'RAIL',
                   'previous_native_scope_qualification_not_successful')
    original_tasks = verify(asset['requests'])
    arguments = source.read(original_tasks['path'])['arguments']
    actual_wire = source.read(pins['slots/B/WIRE_INDEX.json']['path'])
    public = {}
    for label in ORDER:
        (record,) = [item for item in actual_wire if item['label'] == label]
        tx, rx = verify(record['tx']), verify(record['rx'])
        request = source.read(tx['path'])
        expected = arguments[label]
        source.require(request['method'] == 'tools/call' and request['params'] == {
            'name': 'human_eye_scene_observe', 'arguments': expected}
            and set(expected) == {'query', 'task_instruction'}
            and expected['query'] == {'mode': 'active_observation'}
            and isinstance(expected['task_instruction'], str), 'old_actual_task_arguments_differ/' + label)
        public[label] = {'TX': tx, 'RX': rx, 'scope': record['scope']}
    source.require(arguments['h13'] == arguments['h14'] and
                   [public[label]['scope'] for label in ORDER] == ['RAIL', 'h13', 'h14'],
                   'mismatched_aperture_args_or_scope')
    old_images = source.read(pins['slots/B/IMAGE_REOPEN.json']['path'])
    images = [{'label': value['label'], 'kind': value['kind'], 'png': verify(value['png']),
               **({'arrays': verify(value['arrays'])} if 'arrays' in value else {})}
              for value in old_images if value['label'] in ORDER]
    source.require(len(images) == 4, 'retained_actual_originals_and_locator_incomplete')
    fixture = HERE / 'fixture'
    fixture.mkdir(exist_ok=False)
    tasks = fixture / 'TASK_ARGUMENTS.json'
    source.save(tasks, {'order': list(ORDER), 'tool': 'human_eye_scene_observe',
                        'arguments': {label: arguments[label] for label in ORDER},
                        'actual_previous_desktop': public})
    key_files = ('asset', 'ordinary_rail_asset', 'stock', 'scopes', 'proof')
    binding = {key: verify(asset[key]) for key in key_files}
    binding.update(passed=True, save_count=0, authoring_Blender_starts=0, reauthored=False,
                   raw_captures={key: verify(record) for key, record in asset['raw_captures'].items()},
                   prior_fixed_evidence=pins, prior_installation=installed_pin, plan=source.pin(root/'review/PLAN.md'),
                   binder=source.pin(__file__), task_arguments=source.pin(tasks), previous_actual_images=images,
                   replay_python=source.pin(sys.executable),
                   previous_error_recovery=[{'label': record['label'], 'tx': verify(record['tx']), 'rx': verify(record['rx'])}
                      for record in actual_wire if record['label'] in ('NEAREST_BAD_SELECTOR', 'NEAREST_NAME',
                                                                       'DEDICATED_REJECT_ORDINARY', 'DEDICATED_RECOVERY')])
    source.save(fixture / 'ASSET_BINDING.json', binding)


if __name__ == '__main__':
    parse = argparse.ArgumentParser(description=__doc__)
    parse.add_argument('root', type=Path)
    bind(parse.parse_args().root)
