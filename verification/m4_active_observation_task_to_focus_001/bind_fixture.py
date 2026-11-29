"""Bind original read-only rail and assembly assets and their sealed native stock captures."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import capture_contract as stock

PLAN = 'cfc30b2dd9f40ae347970a19e8c47c3a3e2714f4c4e1cd17219112dd53b1ac9e'
MATRIX = 'e1ba1411b0dca4b5acdb2d885d91a4b767c59970f38a97db0f3e84e3b262bea5'
BASELINE_SHA = 'd8b0ef6c9b0b9d9d4626dc0c898b5d0df1be3ced795addc67db6f2e12f965f9a'
RAIL_CAPTURE_SHA = 'b3f9815dacef0fa97d0bd6599cc98faf70e531d038d73e457be57043a438d87c'
ASSEMBLY_CAPTURE_SHA = '8924d9839352fa018ebf23a7972e4196c189a498d4e1989a05041f128fa9b816'
OLD_ASSEMBLY_PRODUCER_SHA = '2a4e15cf5b797c595cb466052e43b3b38e49e06b21c644ae43eb7c4290ab0059'


def verified(record):
    actual = stock.pin(record['path'])
    stock.require(actual == record, 'sealed_artifact_changed/'+record['path'])
    return Path(actual['path'])


def main(root):
    pre = root / 'preflight'
    plan = stock.pinned(pre / 'ADMIN_PLAN.md', PLAN)
    matrix = stock.pinned(pre / 'TASK_MATRIX.json', MATRIX)
    admission = stock.pin(pre / 'ADMIN_ADMISSION.json')
    inputs = stock.read(verified(matrix))
    admin = stock.read(verified(admission))
    stock.require(admin['frozen_plan_sha256'] == PLAN and
                  admin['public_tasks_sha256'] == MATRIX and
                  admin['assets_sha256'] == inputs['assets'], 'signed_public_input_disagrees')
    earlier = root.parent / 'M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001'
    r = earlier / 'slots/B'
    a = root.parent / 'M4-DIRECTED-FOCUS-ASSEMBLY-HOLDOUT-001/slots/ASSEMBLY_EXPLICIT'
    baseline = stock.pinned(earlier / 'preflight/INSTALL_CUSTODY.json', BASELINE_SHA)
    rail_closure = stock.pin(r / 'HOST_CLOSED.json')
    rail_close = stock.read(verified(rail_closure))
    stock.require(rail_close['raw_host_geometry_unchanged'] and rail_close['restored_scope']=='RAIL' and
                  rail_close['initial']['sha256'] == RAIL_CAPTURE_SHA, 'wrong_rail_stock_custody')
    assembly_closure = stock.pin(a / 'closed.json')
    locators = {
        'rail': (r / 'ordinary_rail.blend', r / 'initial_capture.json', RAIL_CAPTURE_SHA, rail_closure),
        'assembly': (a / 'input.blend', a / 'post_capture.json', ASSEMBLY_CAPTURE_SHA, assembly_closure),
    }
    assets, scenarios = {}, {}
    for label, (blend, archive, raw_sha, closure) in locators.items():
        asset = stock.pinned(blend, inputs['assets'][label])
        raw = stock.pinned(archive, raw_sha)
        current = stock.read(verified(raw))
        order = stock.stock_order(current)
        stock.require(current['host_identity']['capture_scope'] == 'complete_scene_meshes' and
                      current['unit'] == 'm' and current['coordinate_frame'] == 'world' and
                      current['display_snapshot']['status'] == 'captured' and
                      len(order) == len(set(tuple(x) for x in order)), 'archive_stock_binding_incomplete/'+label)
        counts = [len(order),sum(len(m['vertices']) for m in current['meshes']),
                  sum(len(m['faces']) for m in current['meshes'])]
        stock.require(counts == {'rail':[21,148,184], 'assembly':[28,416,744]}[label],
                      'unexpected_archive_stock_counts/'+label)
        scenarios[label] = {'raw': raw, 'capture_geometry_sha256': stock.geometry_digest(current),
                            'stock_order': order, 'objects_points_triangles': counts}
        assets[label] = {'asset': asset, 'original_capture': raw, 'original_closure': closure}
    archived_rail_rx = stock.pin(r / 'wire/005/RX.bin')
    rail_brief = stock.read(verified(archived_rail_rx))['result']['content'][0]
    rail_focus = json.loads(rail_brief['text'])['facts']['focus']
    assembly_private = stock.pinned(a / 'producer_03.json', OLD_ASSEMBLY_PRODUCER_SHA)
    assembly_focus = stock.read(verified(assembly_private))['facts']['focus']
    foreign = {}
    for label, proof, focal, selector in (
        ('rail', assembly_private, assembly_focus, 'assembly'),
        ('assembly', archived_rail_rx, rail_focus, 'rail'),
    ):
        ref = focal['region_ref']
        foreign_epoch = stock.read(verified(scenarios[selector]['raw']))['host_identity']['document_epoch']
        ours = stock.read(verified(scenarios[label]['raw']))['host_identity']['document_epoch']
        stock.require(ref['document_epoch'] == foreign_epoch and foreign_epoch != ours,
                      'foreign_reference_not_actually_bound/'+label)
        foreign[label] = {'from': selector, 'original': proof, 'region_ref': ref}
    folder = pre / 'fixture'
    folder.mkdir()
    stock_path = folder / 'STOCK_CAPTURE_INDEX.json'
    refs_path = folder / 'REFERENCE_CONTROL_INDEX.json'
    stock.save(stock_path, {'scenarios': scenarios})
    stock.save(refs_path, {'purpose': 'replay-only foreign stale region followed by current operation', 'controls': foreign})
    receipt = folder / 'ASSET_BINDING.json'
    stock.save(receipt, {'passed': True, 'save_count': 0, 'source_authoring_saves': 0, 'rasters': 0,
                        'assets': assets, 'plan': plan, 'matrix': matrix, 'admission': admission, 'baseline': baseline,
                        'stock': stock.pin(stock_path), 'references': stock.pin(refs_path),
                        'builder': stock.pin(__file__), 'builder_dependency': stock.pin(HERE/'capture_contract.py')})
    print(stock.pin(receipt))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
