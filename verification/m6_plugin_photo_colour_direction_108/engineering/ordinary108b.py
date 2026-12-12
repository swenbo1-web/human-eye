"""107's ordinary production reader, restricted to the 108 read-only comparison."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import sys
import traceback

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/'m6_plugin_photo_colour_response_107/engineering'))
import ordinary107
from ordinary107 import (stage105,ensure,put,read,pin,old,host,colour,scene_read,Calls,BOXES,
                         open_observer,actual_filter,isolate_inputs,Window,candidate)

ROOT=ordinary107.ROOT.with_name('M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108')
ENG=ROOT/'engineering'


def setup(branch,sha=None):
    if branch!='unseen':
        ensure(branch in {'artec','lee','holdout','new','fresh','additional','shared'},'Unknown source')
        ordinary107.FRESH='72fabe45aff11524ba4a997d61cc4bed899790cd58987b158de048a571db8610'
        return ordinary107.setup(branch,'photo')
    source=ROOT/'source/NEW.json'
    ensure(sha and pin(source)['sha256']==sha,'Unsigned independent test')
    data=read(source)
    group,=[key for key in ('cases','lee') if key in data]
    entry=data[group]['texture']
    lane=stage105.lane(entry)
    key='box' if group=='cases' else 'lee_box'
    box=data[key]
    ensure(set(box)=={'x1','x2','y1','y2'} and entry['texel_interpolation']=='Linear' and
           all(0<=box[axis+'1']<box[axis+'2']<=1440 and
               box[axis+'2']-box[axis+'1']==BOXES[key][axis+'2']-BOXES[key][axis+'1'] for axis in 'xy'),
           'Unexpected current view or sampler')
    ref=stage105.registered(entry)
    ensure(read(ref['registration']['path'])['input_sha256']==lane['asset']['sha256'],'Wrong registered current')
    config=colour.arm(lane,entry,ref)
    prior=stage105.PUBLIC
    try:
        stage105.PUBLIC=source
        labels=dict(group=group,branch=branch,variant='photo',expected='Linear',
                    runtime_pins=stage105.check_registration(entry,config))
    finally:
        stage105.PUBLIC=prior
    return source,'texture',lane,config,box,labels


def drive(owner,client,folder,lane,result,calls,box,before):
    candidate(owner,client,folder,lane,result,calls,box,before,action='read')
    if result['status']!='assessment_returned':
        return
    report=read(folder/'FORECAST.json')['value']
    research=report.get('photo_direction_research')
    result['research_stage']=research.get('status') if research else None
    detail=research.get('detail') if research else None
    if detail:
        path=Path(detail['path'])
        ensure(not path.is_symlink() and path.resolve(strict=True).is_relative_to(folder/'delivery')
               and pin(path)['sha256']==detail['sha256'] and path.stat().st_size==detail['bytes'],
               'Unbound read-only evidence')
        result['research_evidence']=pin(path)
    # A fresh gallery invalidates the assessment. No action uses its ticket.
    final=calls('GALLERY_AFTER_READ',colour.ASSESS)
    ensure(not final['is_error'] and final['value']['scope']['trial_unused'] and
           final['value']['image_binding']==read(folder/'GALLERY.json')['value']['image_binding']
           and scene_read(owner,folder,lane['source']['object_name'],'NATIVE_FINAL')==before
           and not list((folder/'delivery').glob('*.blend')),'Unexpected write or lost trial')
    result.update(credit_after=True,final_gallery=pin(folder/'GALLERY_AFTER_READ.json'))


def launch(generation,branch,commit,sha):
    ensure(Path(generation).name==generation and generation.replace('_','').isalnum(),'Invalid slot')
    source,case,lane,config,box,labels=setup(branch,sha)
    labels['action']='read'
    labels['driver']=pin(__file__)
    package_file=old.old.export(commit,ROOT/'product_B2/PRODUCT.json')
    package=read(package_file)
    asset=lane['asset']
    folder=ENG/generation/case
    folder.mkdir(parents=True,exist_ok=False)
    owner=None
    begin=perf_counter_ns()
    host.ROOT=ROOT
    host.host.ROOT=host.ROOT
    host.host.SESSION='skin-appearance-108-'+generation+'-'+case
    host.host.set_source(Path(package['path']))
    host.host.checked(asset)
    ensure(host.host.older.verify_product(commit)==package['product'],'Different runtime')
    result=dict(case=case,status='opening',asset=asset,product=pin(package_file),setup=labels,
                selection=box,physical_input=pin(source))
    name=lane['source']['object_name']
    try:
        launcher=host.host.base.load_owner()
        launcher.ASSET_SHAS={asset['sha256']:case}
        support=launcher.prepare()
        owner=launcher.Owned(folder/'native',asset,support,dict(cycle_id=host.ROOT.name,status='available',token=generation))
        host.host.base.gui_qa(owner,'HOST_ADMISSION',
             "import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\n"
             "print(bpy.context.scene.frame_current)\n",folder)
        result['host_ready_ns']=perf_counter_ns()-begin
        open_observer(owner,folder)
        before=scene_read(owner,folder,name,'NATIVE_BEFORE')
        result['initial_filters']=actual_filter(before,name,'Linear')
        result['independent_inputs']=isolate_inputs(config,folder)
        host.ROOT=folder
        cfg=host.configure(folder,owner,support,package,lane,host.host.SESSION,config)
        result['actual_config']=pin(cfg)
        result['status']='starting_client'
        with host.host.r1.client(folder/'production',cfg,package['product']['identity']) as client:
            result['client_ready_ns']=perf_counter_ns()-begin
            result['status']='catalogue'
            old.old.catalogue(folder,client,result)
            calls=Calls(client,folder)
            result['status']='running'
            monitor=Window(owner.pid,client.process.pid)
            try:
                with monitor:
                    drive(owner,client,folder,lane,result,calls,box,before)
            finally:
                result['file_events']=calls.finish()
                result['all_memory']=put(folder/'WINDOW_MEMORY.json',monitor.readback())
    except Exception:
        reason=traceback.format_exc()
        stderr=folder/'production/STDERR.txt'
        output=stderr.read_text('utf8',errors='replace') if stderr.exists() else ''
        if (result['status'] in ('starting_client','catalogue') and
                'local_refine_colour_' in output and not (folder/'GALLERY.json').exists()):
            result.update(status='production_registration_refused',error=reason,
                          detail=[line for line in output.splitlines() if 'local_refine_colour_' in line][-1],
                          native_unchanged=before==scene_read(owner,folder,name,'UNREGISTERED_AFTER'))
        else:
            result.update(status='driver_failure',exception=reason)
    finally:
        if owner is not None:
            result['owned_close']=host.host.r1.closed_owner(owner)
        result['source_unchanged']=pin(asset['path'])==asset and all(pin(x['path'])==x for x in labels['runtime_pins'])
        if (folder/'GUI_OPEN.jsonl').exists():
            result['gui_observer']=pin(folder/'GUI_OPEN.jsonl')
        result['wall_ns']=perf_counter_ns()-begin
        put(folder/'RESULT.json',result)
    print(generation,case,result['status'],round(result['wall_ns']/1e9,3),result.get('detail',''),flush=True)
    if 'exception' in result:
        print(result['exception'][-1050:])
        raise SystemExit(1)
    return result


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('generation')
    cli.add_argument('branch')
    cli.add_argument('--commit',required=True)
    cli.add_argument('--sha')
    arg=cli.parse_args()
    launch(arg.generation,arg.branch,arg.commit,arg.sha)
