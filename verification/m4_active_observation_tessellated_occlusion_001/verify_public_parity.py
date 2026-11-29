"""Compare plain production and optional passive capture for exactly reopened inputs."""
from pathlib import Path
from hashlib import sha256
import base64
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as contract

TASKS=('coarse', 'within', 'over', 'v04', 'hole_open', 'hole_filled', 'hidden_panel', 'closed_self')


def unpack(path):
    doc=contract.read(path)
    c=doc['result']['content']
    return json.loads(c[0]['text']),[sha256(base64.b64decode(x['data'],validate=True)).hexdigest()
                                   for x in c if x['type']=='image']


def check(root):
    pre=root/'preflight'
    arms={}
    for arm in 'AB':
        base=pre/'production_replay_qualification_final'/arm
        independent=pre/'tessellated_controls/owned_call_replay'/arm
        profile=contract.read(base/'private_returns/PROFILE_CLOSE.json')
        assert not profile['failures'] and len(profile['events'])==len(TASKS)
        q=contract.read(base/'RESULT.json')
        assert q['passed'] and q['replay_only'] and not q['blender_started'] and q['originals_reopened']==11
        responses={k['label']:k for k in contract.read(base/'WIRE_INDEX.json')}
        by_id={k['request_id']:k for k in profile['events']}
        groups={}
        for group in TASKS:
            row=responses[group]
            req=contract.read(row['tx']['path'])['params']['arguments']
            event=by_id[row['id']]
            assert contract.digest(req)==event['canonical_arguments_sha256']
            producer=contract.read(event['private_file'])
            assert contract.pin(event['private_file'])['sha256']==event['private_sha256']
            prior=contract.read(independent/group/'PRODUCER.json')
            photo=[f['image_sha256'] for f in producer['constructed_frames']]
            assert photo==[f['image_sha256'] for f in prior['constructed_frames']]
            body,published=unpack(row['rx']['path'])
            _,images=unpack(independent/group/'RX.bin')
            assert published==images==[f['image_sha256'] for f in producer['frames']]
            f=producer['facts']['focus']
            assert f['views']==prior['facts']['focus']['views']==body['facts']['focus']['views']
            groups[group]={'request_id':row['id'],'roi_views':f['views'],'profile':event,'raw_public':row['rx'],
                          'published_images':published,'constructed_images':photo}
        directory=contract.read(base/'DISCOVERY_BINDINGS.json')
        rail=directory[0]
        assert rail['scenario']=='RAIL' and rail['role_selection']['ordinary_wall_x_gaps_m']==[.5,13.5]
        scan,shot=unpack(responses['RAIL_NEAREST']['rx']['path'])
        warm,duplicate=unpack(responses['RAIL_WARM']['rx']['path'])
        noimage,none=unpack(responses['RAIL_NO_IMAGE']['rx']['path'])
        current,_=unpack(responses['RAIL_REF_CURRENT']['rx']['path'])
        retired,stale_img=unpack(responses['RAIL_STALE_REF']['rx']['path'])
        recovered,recovery_img=unpack(responses['EASY_RECOVERY']['rx']['path'])
        assert shot==duplicate and none==stale_img==[]
        assert len(shot)==len(recovery_img)==1
        assert scan['facts']['focus']['sample']['selected_surface_pixels']==16216
        assert scan['facts']['focus']['nearest_surface']['distance_m']==.5
        assert warm['work']['raster_completed']==noimage['work']['raster_completed']==0
        assert current['status']=='complete' and retired['error']=='source_region_ref_document_epoch_changed'
        assert recovered['facts']['focus']['sample']['selected_surface_pixels']==25279
        arms[arm]={'result':contract.pin(base/'RESULT.json'),'native_replay_source':contract.pin(base/'HOST_CLOSED.json'),
                   'original_point_near_rail':{'distance_m':.5,'first_scene_pixels':16216,'directory_decision':rail},
                   'profiles':contract.pin(base/'private_returns/PROFILE_CLOSE.json'),
                   'original_png_reopens':contract.pin(base/'IMAGE_REOPEN.json'),'scenes':groups}
    contract.save(pre/'PRODUCER_CAPTURE_AB_PROOF.json',{'passed':True,'arms':arms,
        'camera_evidence_mode':'producer_absent_from_public_output_pending_private_custody',
        'zero_native_or_model':True,'ordinary_rail_chain_unprofiled':True})
    print(contract.pin(pre/'PRODUCER_CAPTURE_AB_PROOF.json'))


if __name__=='__main__':
    check(Path(sys.argv[1]).resolve(strict=True))


