"""Bind the exact prior reopened Blender fixture. This tool never launches Blender."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock

PRIOR='M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
PLAN='53bfc6c7a46e7e86b8d6580b740f5485126b3b7f76074b3e8d7d45549c95bec6'
ASSET='6fc3e9af6f172c266897384888760123cbce60f02bc3cbc0c3e70e50cf642958'
CUSTODY='d4f5aa796ffbbca447ecc6320a5aa0ddffc7db39b2a382cb6239d562aaa4f3ed'
OLD_GUIDE='d1587fd167aba6218081ff846505aefe7b4456b306f025e4a032d0e25190b611'
OLD_CAPTURE='1134f214dc7061e6a470dc3fa67c747af519f2886c7368a28928a31b31af6673'

def bound(row):
    snapshot=stock.pin(row['path'])
    assert snapshot['sha256']==row['sha256'] and snapshot['bytes']==row['bytes']
    return Path(snapshot['path'])


def copy(previous, output):
    with output.open('xb') as f:
        f.write(previous.read_bytes())
    if output.suffix=='.blend':
        output.chmod(0o444)
    current=stock.pin(output)
    was=stock.pin(previous)
    assert current['sha256']==was['sha256'] and current['bytes']==was['bytes']
    return current


def main(root):
    pre=root/'preflight'
    former=root.parent/PRIOR
    old=former/'preflight/fixture'
    plan=stock.pinned(root/'review/PLAN.md',PLAN)
    old_binding=stock.pinned(old/'ASSET_BINDING.json',CUSTODY)
    value=stock.read(old_binding['path'])
    assert value['asset']['sha256']==ASSET and value['reopened_source_exact'] and value['save_count']==1
    asset=bound(value['asset'])
    rail=bound(value['ordinary_rail_asset'])
    assert value['ordinary_rail_asset']['sha256']=='f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce'
    current=pre/'fixture'
    current.mkdir(exist_ok=False)
    owned=current/'stock_capture'
    owned.mkdir()
    asset_copy=copy(asset,current/'main.blend')
    copied={}
    for key in ('source','truth','pair','scopes'):
        original=bound(value[key])
        copied[key]=copy(original,current/original.name)
    index_path=bound(value['stock'])
    index=stock.read(index_path)
    input_sources={}
    copy_manifest={'main.blend':{'prior':stock.pin(asset),'current':asset_copy}}
    for key, new in copied.items():
        copy_manifest[Path(new['path']).name]={'prior':value[key],'current':new}
    assert index['default_scenario']=='RAIL'
    for label,item in index['scenarios'].items():
        shape=bound(item['raw'])
        raw=copy(shape,owned/shape.name)
        body=stock.read(raw['path'])
        assert stock.geometry_digest(body)==item['capture_geometry_sha256'] and stock.stock_order(body)==item['stock_order']
        input_sources[label]={'prior':item['raw'],'current':raw,'capture_geometry_sha256':item['capture_geometry_sha256']}
        item['raw']=raw
    new_stock=current/'STOCK_CAPTURE_INDEX.json'
    stock.save(new_stock,index)
    full=old/'REQUESTS.json'
    exact=stock.pinned(full,'320ab42b7f84993b947cd5e8118c7364bc36183c856986028c2b10c5ba7a4a23')
    request_new=copy(full,current/'REQUESTS.json')
    copy_manifest['REQUESTS.json']={'prior':exact,'current':request_new}
    former_a=former/'slots/A/RESULT.json'
    former_b=former/'slots/B/RESULT.json'
    prior_a=stock.pinned(former_a,'29c5a667cf1e4abbb2781d0301ca148ca8dd44a5333cfeab95833ad5f89b82f7')
    prior_b=stock.pinned(former_b,'301967a695ce67a672366e3ff5d22e408ea2908b0499329b77bb805f5430e576')
    assert all(stock.read(k['path'])['passed'] for k in (prior_a,prior_b))
    prior_custody=current/'PRIOR_SOURCE_CUSTODY.json'
    old_capture=stock.pinned(former/'preflight/tessellated_calibration/CAPTURE.json',OLD_CAPTURE)
    old_guide=stock.pinned(former/'preflight/tessellated_calibration/RESULT.json',OLD_GUIDE)
    calibration=pre/'aperture_calibration'
    calibration.mkdir()
    cap=copy(Path(old_capture['path']),calibration/'CAPTURE.json')
    guide=copy(Path(old_guide['path']),calibration/'RESULT.json')
    exact=stock.read(cap['path'])
    assert exact['scenarios']=={k:stock.read(v['current']['path']) for k,v in input_sources.items()}
    stock.save(prior_custody,{'passed':True,'source_authoring_saves':0,'prior_fixture_binding':old_binding,
          'prior_actual_native':{'A':prior_a,'B':prior_b},'sealed_fixture_files':copy_manifest,
          'stock_sources':input_sources,'ordinary_original_rail':stock.pin(rail),
          'original_qualified_guide':old_guide,'original_capture_mount':old_capture,
          'current_exact_guide_copy':guide,'current_capture_mount':cap})
    stock.save(current/'ASSET_BINDING.json',dict(asset=asset_copy,ordinary_rail_asset=stock.pin(rail),stock=stock.pin(new_stock),
          requests=request_new,plan=plan,prior_binding=old_binding,prior_formal_source=stock.pin(prior_custody),
          builder=stock.pin(__file__),builder_dependency=stock.pin(HERE/'capture_contract.py'),save_count=0,source_authoring_saves=0,
          rasters=0,reopened_source_exact=True,reused_exact_reopened_fixture=True,**copied))
    print(stock.pin(current/'ASSET_BINDING.json'))

if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True))

