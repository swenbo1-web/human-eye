"""Read only the signed public reachable-view inputs and the verified prior rail."""
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock

PRIOR='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
CUSTODY='197bb22b627ba67a33d6cdf3b670995992cbb154cde8bbe37220d353b42857d2'
PLAN='fc414ca376aff6dc586fab868abcbd611d1a2fc2eb98b2581b11a0fcea1d5e08'
PUBLIC='ace8a1045741c043811583a7afbf7c63bdc562550870a53b952af05af407b8f9'
SOURCES={'h13':'b16d87c10a2bd88998e6c85f4493bd6907ebc51d28bd6bbd62629fbac9ead4ef',
         'h14':'282c40e5e2b909f788382a834ee16567dafae7f6ca1a1814412095e1e2fc55b0'}
GUIDES={'h13':'5503032e08bfa6da02d33b91b0e215587f17f382ae00bc8984ac391d26b98dc8',
        'h14':'e8fbd7718d134df2dd13d790afd3e00a0573734785aab16e76cd54285b404358'}


def verified(record):
    p=Path(record['path']).resolve(strict=True)
    assert stock.pin(p)==record
    return p


def admission(root):
    rev=root/'review'
    plan=stock.pinned(rev/'PLAN.md',PLAN)
    public=stock.pinned(rev/'PUBLIC_TASK.json',PUBLIC)
    admin=stock.pin(rev/'ADMISSION.json')
    ap=stock.read(verified(admin))
    contract=stock.read(verified(public))
    assert ap['plan_sha256']==PLAN and ap['public_task_sha256']==PUBLIC and ap['product']==contract['source_commit']
    prior=root.parent/PRIOR
    baseline=stock.pinned(prior/'preflight/INSTALL_CUSTODY.json',CUSTODY)
    rail=stock.pinned(prior/'slots/original_B/input.blend',
                      'f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce')
    rail_raw=stock.pinned(prior/'slots/original_B/initial_capture.json',
                          'dd7b3147227bd1e07f0d7f8fc2a06b275446da7f129859ec22f0666fd3ab7d21')
    rail_prior=prior/'slots/original_B/HOST_CLOSED.json'
    rail_close=stock.pin(rail_prior)
    assert stock.read(rail_prior)['initial']==rail_raw and stock.read(rail_prior)['raw_host_geometry_unchanged']
    rail_req=stock.pinned(prior/'preflight/fixture/REQUESTS.json',
                           '507ad25c6cc87c804499c04600587e7269f789dff072ec9364a82aeb0844de93')
    rail_args=stock.read(verified(rail_req))['arguments']['role01']
    earlier=root.parent/'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001/review/admin'
    truth=stock.pinned(earlier/'TRUTH.json','7a0f2f00b29a88a248bd79bfbb74462bf949e111496e358d2b471ffe451f7986')
    cal=stock.pinned(earlier/'CALIBRATED.json','cb2ae71cd343fd99aab8e542f1a180a29f2a6361e90ee779d38f13bac300b591')
    pins={'plan':plan,'public_task':public,'admission':admin,'baseline':baseline,'ordinary_rail_asset':rail,
          'ordinary_rail_capture':rail_raw,'ordinary_rail_closure':rail_close,'ordinary_rail_task':rail_req,
          'authored_reference_truth':truth,'previous_calibrated_source':cal}
    cases={}
    reads={}
    for k,hash in SOURCES.items():
        folder=rev/'public_task'/k
        cap=stock.pinned(folder/'CAPTURE.json',hash)
        current=stock.read(verified(cap))['scenarios']['current']
        expected=contract['cases'][k]
        assert stock.digest(current)==expected['source_capture_sha256']
        tx=stock.pinned(folder/'task/TX.bin',expected['actual_public_tx'])
        rx=stock.pinned(folder/'task/RX.bin',expected['actual_public_rx'])
        arguments=stock.read(verified(tx))['params']['arguments']
        assert arguments==contract['arguments']
        reads[k]={'source':cap,'TX':tx,'RX':rx,
                  'guide':stock.pinned(earlier/'holdout_runs/CAL'/k/'FRAME.json',GUIDES[k])}
        cases[k]=current
    assert cases['h13']['meshes']==cases['h14']['meshes'][:-1]
    assert cases['h14']['meshes'][-1]['name']=='J6'
    assert reads['h13']['TX']['sha256']==reads['h14']['TX']['sha256']
    pins['cases']=reads
    args={'RAIL_NATURAL':rail_args,'h13':contract['arguments'],'h14':contract['arguments']}
    return pins, cases, args


if __name__=='__main__':
    p, cases, args=admission(Path(sys.argv[1]).resolve(strict=True))
    print([(k,len(v['meshes'])) for k,v in cases.items()])
