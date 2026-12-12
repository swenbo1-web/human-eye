"""Post-run comparison of the evaluated studio matrices and archived module receipts."""
import json
from pathlib import Path
import sys

import numpy as np

from prepare102 import RAW, pin, dump


def read(path):
    return json.loads(path.read_bytes())


def check(root):
    source = read(root/'SOURCE_AUDIT.json')
    old = read(root.parents[1]/'M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/engineering/inputs/PUBLIC.json')['cases']['texture']
    old_path = Path(old['native']['path'])
    assert old['native'] == pin(old_path)
    with np.load(old_path, allow_pickle=False) as archive:
        lights = archive['lighting']
    comparisons = {}
    for case, row in source["cases"].items():
        data = Path(row["actual_native"]["path"])
        assert pin(data) == row["actual_native"]
        with np.load(data, allow_pickle=False) as archive:
            assert np.array_equal(lights, archive['lighting'])
            comparisons[case] = dict(equal=True, fields=len(lights))

    folder = root/'capacity_001'
    atlas = read(root/'primary_001/ATLAS.json')
    final = read(folder/'FINAL.json')
    arms = {}
    for key, expected in [('A', 29), ('B', 30)]:
        source_root = folder/key
        outcome = read(source_root/'BOUNDARIES.json')
        rows = {row['case']: row for row in outcome['assertions']}
        wire = [json.loads(line) for line in (source_root/'MODULE.jsonl').read_bytes().splitlines()]
        assert outcome['assertions'] == wire and len(wire) == len(rows) == expected
        assert all(row['pass'] for row in wire)
        assert outcome['pass'] and not outcome['failures'] and outcome['input_unchanged']
        assert final['receipts'][key]['passed'] and final['receipts'][key]['exit'] == 0
        assert rows['packed_sha_real_4096']['value'] == atlas['current']['sha256']
        assert rows['archived_pixels_2048']['rgb_top_sha'] == rows['pixels_2048']['rgb_top_sha']
        if key == "B":
            assert rows['pixels_real_4096']['rgb_top_sha'] == atlas['current_rgb_sha']
            assert rows['archived_pixels_reference_4096']['rgb_top_sha'] == atlas['original_rgb_sha']
            assert rows['archived_pixels_4096']['rgb_top_sha'] == rows['pixels_4096']['rgb_top_sha']
            assert rows['archived_pixels_32MiB']['rgb_top_sha'] == rows['pixels_32MiB_plus1']['rgb_top_sha']
            assert outcome['all_native_equal']
        arms[key] = dict(checks=len(wire), build=outcome['commit'], raw=pin(source_root/'BOUNDARIES.json'))
    return dict(original_studio=old['native'], lighting=lights.tolist(),
                inputs=pin(root/'SOURCE_AUDIT.json'), comparisons=comparisons, arms=arms)


if __name__ == '__main__':
    verified = check(RAW)
    if sys.argv[1:] == ['--issue']:
        print(dump(RAW/'CHECKS.json', verified))
    else:
        print(verified == read(RAW/'CHECKS.json'))
        if verified != read(RAW/'CHECKS.json'):
            raise ValueError("archive comparison changed")
