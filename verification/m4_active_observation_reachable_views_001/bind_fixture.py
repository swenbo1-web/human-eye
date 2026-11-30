"""Bind signed inputs, reopened geometric sources, and the immutable ordinary rail."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock
from native_inputs import admission,verified


def main(root):
    p=root/'preflight'
    f=p/'fixture'
    pins,cases,args=admission(root)
    author=stock.pin(f/'AUTHORING.json')
    result=stock.read(verified(author))
    closed=stock.pin(p/'AUTHORING_CLOSED.json')
    process=stock.read(verified(closed))
    assert process['returncode']==0 and verified(process['log'])==p/'AUTHORING_LOG.bin'
    assert result['passed'] and result['authoring_saves']==result['same_process_reopens']==1
    assert result['actual_rasters']==result['native_slots']==result['model']==0
    assert verified(result['asset'])==f/'main.blend'
    proof=stock.read(verified(result['proof']))
    assert proof['source_cases']==pins['cases']
    scenarios={}
    raw={'RAIL':pins['ordinary_rail_capture'],**proof['reopened_stock']}
    for name,entry in raw.items():
        body=stock.read(verified(entry))
        sizes=[len(body['meshes']),sum(len(m['vertices']) for m in body['meshes']),
               sum(len(m['faces']) for m in body['meshes'])]
        assert sizes=={'RAIL':[21,148,184],'h13':[7,46,62],'h14':[8,54,74]}[name]
        scenarios[name]={'raw':entry,'capture_geometry_sha256':stock.geometry_digest(body),
                        'stock_order':stock.stock_order(body),'objects_points_triangles':sizes}
    index=f/'STOCK_CAPTURE_INDEX.json'
    requests=f/'REQUESTS.json'
    archive=f/'PRIOR_SOURCE_CUSTODY.json'
    stock.save(index,{'scenarios':scenarios,'default_scenario':'RAIL'})
    stock.save(requests,{'arguments':args,'ordinary_original':pins['ordinary_rail_task'],
                         'original_same_public_task':pins['public_task']})
    stock.save(archive,{'passed':True,'authoring_close':closed,**pins})
    out=f/'ASSET_BINDING.json'
    stock.save(out,{'passed':True,'save_count':1,'source_authoring_saves':1,'rasters':0,'reopened_source_exact':True,
                    'asset':result['asset'],'ordinary_rail_asset':pins['ordinary_rail_asset'],
                    'stock':stock.pin(index),'requests':stock.pin(requests),'scopes':result['scopes'],
                    'proof':result['proof'],'authoring':author,'plan':pins['plan'],'prior_formal_source':stock.pin(archive),
                    'builder':stock.pin(__file__),'builder_dependency':stock.pin(HERE/'capture_contract.py')})
    print(stock.pin(out))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
