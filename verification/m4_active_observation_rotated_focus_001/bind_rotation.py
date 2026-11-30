"""Bind the one reopened rotated Blender fixture and its exact public arguments."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock
from rotated_inputs import inputs,verified


def main(root):
    pre=root/'preflight/rotation'
    f=pre/'fixture'
    args,old,_=inputs(root)
    a=stock.pin(f/'AUTHORING.json')
    author=stock.read(verified(a))
    assert author['passed'] and author['save_count']==author['same_process_reopens']==1
    assert author['actual_rasters']==author['formally_registered_slots']==author['model']==0
    outer=stock.pin(pre/'AUTHORING_CLOSED.json')
    closed=stock.read(verified(outer))
    assert closed['exit']==0 and verified(closed['log'])==pre/'AUTHORING_LOG.bin'
    projection=stock.read(verified(author['proof']))
    assert projection['passed'] and projection['source_cases']==args['revealed']
    scenarios={}
    for key,pin in projection['stock'].items():
        body=stock.read(verified(pin))
        counts=[len(body['meshes']),sum(len(m['vertices']) for m in body['meshes']),
                sum(len(m['faces']) for m in body['meshes'])]
        assert counts=={'r02':[8,78,122],'r04':[9,86,134]}[key]
        scenarios[key]={'raw':pin,'capture_geometry_sha256':stock.geometry_digest(body),
                        'stock_order':stock.stock_order(body),'objects_points_triangles':counts}
    stock_index=f/'STOCK_CAPTURE_INDEX.json'
    req=f/'REQUESTS.json'
    custody=f/'PRIOR_SOURCE_CUSTODY.json'
    stock.save(stock_index,{'scenarios':scenarios,'default_scenario':'r02'})
    stock.save(req,{'arguments':{label:doc['arguments'] for label,doc in old.items()},
                    'archived_argument_sources':args['revealed']})
    stock.save(custody,{'same_semantics_and_names_as_archived_explicit_requests':True,'authoring_close':outer,**args})
    out=f/'ASSET_BINDING.json'
    stock.save(out,{'passed':True,'save_count':1,'source_authoring_saves':1,'rasters':0,'reopened_source_exact':True,
                    'asset':author['asset'],'stock':stock.pin(stock_index),'requests':stock.pin(req),
                    'scopes':author['scopes'],'proof':author['proof'],'authoring':a,'plan':args['plan'],
                    'admission':args['admission'],'prior_formal_source':stock.pin(custody),
                    'builder':stock.pin(__file__),'builder_dependency':stock.pin(HERE/'capture_contract.py')})
    print(stock.pin(out))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
