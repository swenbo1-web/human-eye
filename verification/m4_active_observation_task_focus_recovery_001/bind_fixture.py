"""Bind original and reopened derived Blender assets and their closed source captures."""
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock
from exact_tessellation import expected, verified, PRIOR


def main(root):
    p=root/'preflight'
    f=p/'fixture'
    pins,original,combined,args,witness=expected(root)
    author=stock.pin(f/'AUTHORING.json')
    authored=stock.read(verified(author))
    assert authored['passed'] and authored['authoring_saves']==authored['same_process_reopens']==1
    ready=stock.pin(f/'DENSE_REOPENED.json')
    dense=stock.read(verified(ready))
    assert stock.projection(dense)==stock.projection(combined)
    exact=stock.pin(f/'EXACT_TESSELLATION.json')
    derivation=stock.read(verified(exact))
    assert derivation['passed'] and derivation['proof']==witness and derivation['reopened_capture']==ready
    author_close=stock.pin(p/'AUTHORING_CLOSED.json')
    closed=stock.read(verified(author_close))
    assert closed['returncode']==0 and verified(closed['log'])==p/'AUTHORING_LOG.bin'
    paths={'original':{'asset':pins['asset'], 'original_capture':pins['original_capture'],
                       'original_closure':pins['original_closure']},
           'dense':{'asset':authored['asset_derived'], 'original_capture':ready,
                    'original_closure':author_close}}
    scenarios={}
    for label,current in (('original',original),('dense',dense)):
        for pin in paths[label].values():
            verified(pin)
        counts=[len(current['meshes']),sum(len(m['vertices']) for m in current['meshes']),
                sum(len(m['faces']) for m in current['meshes'])]
        assert counts=={'original':[21,148,184],'dense':[21,575,940]}[label]
        scenarios[label]={'raw':paths[label]['original_capture'],'capture_geometry_sha256':stock.geometry_digest(current),
                          'stock_order':stock.stock_order(current),'objects_points_triangles':counts}
    # A genuine prior foreign scene reference tests stale-generation rejection
    # after a valid current reference in the offline itinerary.
    archived=root.parent/PRIOR/'slots/assembly_B'
    prior_reply=stock.pin(archived/'wire/003/RX.bin')
    prior_capture=stock.pin(archived/'initial_capture.json')
    result=stock.read(verified(prior_reply))['result']
    foreign_ref=json.loads(result['content'][0]['text'])['facts']['focus']['region_ref']
    assert foreign_ref['document_epoch']==stock.read(verified(prior_capture))['host_identity']['document_epoch']
    assert all(foreign_ref['document_epoch']!=scenario['host_identity']['document_epoch']
               for scenario in (original,dense))
    index=f/'STOCK_CAPTURE_INDEX.json'
    refs=f/'REFERENCE_CONTROL_INDEX.json'
    requests=f/'REQUESTS.json'
    stock.save(index,{'scenarios':scenarios})
    stock.save(refs,{'controls':{scope:{'original':prior_reply,'source':prior_capture,
                                       'region_ref':foreign_ref} for scope in scenarios}})
    stock.save(requests,{'arguments':{'role01':args['original'],'dense_floor':args['dense']},
                         'source':pins['disclosed']})
    asset=f/'ASSET_BINDING.json'
    stock.save(asset,{'passed':True,'save_count':1,'source_authoring_saves':1,'rasters':0,'assets':paths,
                     'plan':pins['plan'],'matrix':stock.pin(requests),'admission':pins['admission'],
                     'baseline':pins['baseline'],'stock':stock.pin(index),'references':stock.pin(refs),
                     'authoring':author,'proof':exact,'builder':stock.pin(__file__),
                     'builder_dependency':stock.pin(HERE/'capture_contract.py')})
    print(stock.pin(asset))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
