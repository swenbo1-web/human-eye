"""106 engineering only. Each process receives one source, its registration and a new owned GUI."""
from argparse import ArgumentParser
from functools import partial
from pathlib import Path
from time import perf_counter_ns
import sys
import traceback

VERIFY=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/'m6_plugin_photo_colour_reference_105/engineering'))
import stage105
from stage105 import ensure, put, read, pin, old, host, colour, scene_read, Calls, BOXES
from ordinary105 import open_observer, gallery, actual_filter, isolate_inputs, Window
from candidate105 import candidate, gallery_reads
from ordinary104 import check_neutral, stale

ROOT=stage105.ROOT.with_name('M6-PLUGIN-COHERENT-PHOTO-COLOUR-106')
ENG=ROOT/'engineering'
PRIMARY={'artec','lee','holdout'}
PINNED={'PUBLIC_002.json':'8df4099e6899f49816ce91317bce30e75c5978196109dc9fa88a42f9987d0a0c',
        'HOLDOUT.json':'13abd3ddc69985dd05cda38cdd879f6b0423d1bc553015b06851e1cf2173c5b6',
        'CONTROLS.json':'86fbe2778c5c0414e1b0e2d15e79ef35cd23e2c127e4118bdd603f6c337553e8',
        'PUBLIC.json':'c5e5df35592e7617a6152c58477be6e03ea7ac6477a5a483f47cfbb270bed8d0'}


def setup(branch,variant):
    if branch not in ('new','additional'):
        ensure(branch in PRIMARY|{'shared','single','contradiction','light','healthy','foreground'},
               'Unknown run input')
        source,case,lane,config,box,labels=stage105.setup(branch,variant)
        ensure(pin(source)['sha256']==PINNED[source.name],'Unexpected public input')
        return source,case,lane,config,box,labels
    ensure(variant=='photo','Only a registered photo pair is permitted')
    source=ROOT/'source'/('NEW.json' if branch=='new' else 'CONTROL_EXTRA.json')
    data=read(source)
    keys=[k for k in ('cases','lee') if k in data]
    ensure(len(keys)==1,'One registered identity only')
    group=keys[0]
    stage105.PUBLIC=source    # check_registration scopes all paths to this batch.
    case='texture' if branch=='new' else 'foreground'
    entry=data[group][case]
    lane=stage105.lane(entry)
    key='box' if group=='cases' else 'lee_box'
    box=data[key]
    ensure(entry['texel_interpolation']=='Linear' and box==BOXES[key],'Unexpected view or sampler')
    ref=stage105.registered(entry)
    ensure(read(ref['registration']['path'])['input_sha256']==lane['asset']['sha256'],'Wrong registered current')
    config=colour.arm(lane,entry,ref)
    labels=dict(group=group,branch=branch,variant=variant,expected='Linear',
                runtime_pins=stage105.check_registration(entry,config))
    return source,case,lane,config,box,labels


def launch(generation,branch,variant,drive,commit,product,action):
    ensure(Path(generation).name==generation and generation.replace('_','').isalnum(),'Invalid slot')
    source,case,lane,config,box,labels=setup(branch,variant)
    labels['action']=action
    package_file=old.old.export(commit,ROOT/product/'PRODUCT.json')
    package=read(package_file)
    asset=lane['asset']
    folder=ENG/generation/case
    # Keep the validated full-reference route out of the photo-only workspace.
    if variant=='complete':
        folder=ENG/'full_reference'/generation/case
    folder.mkdir(parents=True,exist_ok=False)
    owner=None
    begin=perf_counter_ns()
    host.ROOT=ROOT if variant!='complete' else ENG/'full_reference'
    host.host.ROOT=host.ROOT
    host.host.SESSION='skin-appearance-106-'+generation+'-'+case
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

def external_material(owner,client,folder,lane,result,call,box,before,*,expired=False):
    """Independently invalidate an offered MATERIAL permission, never an exact-photo one."""
    name=lane['source']['object_name']
    original=gallery(call,folder,result)
    info=original['value']
    gallery_reads(original,folder,result)
    measured=check_neutral(owner,client,folder,result,call,info,box,'FORECAST')
    ensure(scene_read(owner,folder,name,'NATIVE_AFTER_FORECAST')==before,'Comparison changed current state')
    eligible=colour.allowed(measured)
    result.update(assessment=pin(folder/'FORECAST.json'),eligible=bool(eligible),actual_box=box,
                  detail=measured['value'].get('reason',measured['value'].get('error')))
    if not eligible:
        colour.guard(measured)
        result.update(status='control_not_eligible',native_unchanged=True)
        return
    offered=colour.action(eligible)
    ensure(offered['op']=='preview_skin_colour' and offered['protection']=='material_and_improvement',
           'This control requires a real material decision')
    result['tested_policy']=offered['protection']
    if not expired:
        return stale(owner,folder,call,name,result,before,offered,info,box)
    current=check_neutral(owner,client,folder,result,call,info,box,'FORECAST_REPEAT')
    next_one=colour.action(colour.allowed(current))
    ensure(next_one['assessment_ref']!=offered['assessment_ref'] and next_one['protection']==offered['protection'],
           'No second live ticket to distinguish the first')
    answer=call('EXPIRED_MATERIAL',values=offered)
    colour.guard(answer)
    after=call('GALLERY_AFTER_OLD',colour.ASSESS)
    ensure('expired' in answer['value'].get('error','') and after['value']['scope']['trial_unused']
           and scene_read(owner,folder,name,'NATIVE_FINAL')==before and
           not list((folder/'delivery').glob('*.blend')), 'Old ticket was not refused safely')
    result.update(status='expired_material_declined',native_unchanged=True,detail=answer['value']['error'])


if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('generation')
    parser.add_argument('branch')
    parser.add_argument('action',choices=['read','strict','stale_material','expired_material','save','revert'])
    parser.add_argument('--variant',choices=['photo','no_permission','untrusted','wrong_actor',
                                             'wrong_camera','wrong_photo','missing_view','complete'],default='photo')
    parser.add_argument('--commit',required=True)
    parser.add_argument('--product',default='product_B',choices=['product_B','product_B2'])
    args=parser.parse_args()
    if args.action in ('stale_material','expired_material'):
        drive=partial(external_material,expired=args.action=='expired_material')
    else:
        drive=partial(candidate,action=args.action)
    launch(args.generation,args.branch,args.variant,drive,args.commit,args.product,args.action)
