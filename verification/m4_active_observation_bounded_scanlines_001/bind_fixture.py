"""Bind the reopened bounded-scanline fixture, ordinary rail, and exact public arguments."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock
from native_inputs import inputs,verified


def main(root):
    pre=root/'preflight'
    f=pre/'fixture'
    source,cases,_=inputs(root)
    author=stock.pin(f/'AUTHORING.json')
    rec=stock.read(verified(author))
    close=stock.pin(pre/'AUTHORING_CLOSED.json')
    process=stock.read(verified(close))
    assert rec['passed'] and rec['save_count']==rec['same_process_reopens']==1 and process['exit']==0
    assert rec['actual_rasters']==rec['formally_registered_slots']==rec['model']==0
    assert verified(process['log'])==pre/'AUTHORING_LOG.bin'
    exact=stock.read(verified(rec['proof']))
    assert exact['passed'] and exact['source_cases']==source['revealed']
    scenarios={}
    mounted={'RAIL':source['ordinary_rail_capture'],**exact['stock']}
    expected={'RAIL':[21,148,184],'v01':[8,78,122],'v02':[9,86,134]}
    for label,pin in mounted.items():
        body=stock.read(verified(pin))
        counts=[len(body['meshes']),sum(len(m['vertices']) for m in body['meshes']),
                 sum(len(m['faces']) for m in body['meshes'])]
        assert counts==expected[label]
        scenarios[label]={'raw':pin,'capture_geometry_sha256':stock.geometry_digest(body),
                          'stock_order':stock.stock_order(body),'objects_points_triangles':counts}
    idx=f/'STOCK_CAPTURE_INDEX.json'
    req=f/'REQUESTS.json'
    prior=f/'PRIOR_SOURCE_CUSTODY.json'
    rail_request=stock.read(verified(source['ordinary_rail_task']))['arguments']['RAIL_NATURAL']
    stock.save(idx,{'scenarios':scenarios,'default_scenario':'RAIL'})
    stock.save(req,{'arguments':{'RAIL_NATURAL':rail_request,**{k:v['arguments'] for k,v in cases.items()}},
                    'ordinary_original':source['ordinary_rail_task'],'archived_argument_sources':source['revealed']})
    stock.save(prior,{'authoring_close':close,'same_semantics_and_names_as_archived_explicit_requests':True,**source})
    binding=f/'ASSET_BINDING.json'
    stock.save(binding,{'passed':True,'save_count':1,'source_authoring_saves':1,'rasters':0,'reopened_source_exact':True,
                'asset':rec['asset'],'ordinary_rail_asset':source['ordinary_rail_asset'],'stock':stock.pin(idx),
                'requests':stock.pin(req),'scopes':rec['scopes'],'proof':rec['proof'],'authoring':author,
                'plan':source['plan'],'admission':source['admission'],'prior_formal_source':stock.pin(prior),
                'builder':stock.pin(__file__),'builder_dependency':stock.pin(HERE/'capture_contract.py')})
    print(stock.pin(binding))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
