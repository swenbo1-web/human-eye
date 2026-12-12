"""105 isolated native Blender GUI + the production module using its regular stdio."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import traceback
import shutil
import json
import sys
from stage105 import ROOT, ENG, A, setup, ensure, put, read, pin, old, host, colour, scene_read, Calls
from baseline104 import gallery, request, actual_filter
from memory104 import Window
from stage105 import source_pins


def isolate_inputs(config,folder):
    """Give the ordinary editor a slot-local workspace containing only its registration."""
    local=folder/'registered'
    local.mkdir()
    mappings=[]
    for index,item in enumerate(source_pins(config)):
        exact=pin(item['path'])
        origin=Path(item['path'])
        path=local/f"{index:02d}{origin.suffix}"
        shutil.copyfile(origin,path)
        record=pin(path)
        ensure(record['sha256']==item['sha256']==exact['sha256'] and
               not origin.samefile(path) and path.stat().st_nlink==1,'Non-independent input')
        mappings.append(dict(source=exact,private_copy=record))
        item['path']=str(path)
    return put(folder/'INDEPENDENT_INPUTS.json',mappings)


# Python open events in the GUI begin after the isolated host loads its single current
# character. This observer cannot cover C-library reads, stdio or subprocess-internal I/O.
def open_observer(owner,folder):
    code = f"""
import bpy, sys
def install_open_observer(target):
    import os, json, time
    fd=os.open(target, os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_BINARY)
    def track(event, data):
        if event!='open': return
        path, mode, flags=data
        if not isinstance(path,str): return
        if not path.replace(chr(92),'/').lower().startswith('d:/humaneye/runs/'): return
        payload=dict(ns=time.perf_counter_ns(),path=path,mode=mode,flags=flags)
        os.write(fd,(json.dumps(payload,ensure_ascii=True)+'\\n').encode())
    sys.addaudithook(track)
install_open_observer({str(folder/'GUI_OPEN.jsonl')!r})
print(bpy.data.filepath)
"""
    return host.host.base.gui_qa(owner,'OPEN_OBSERVER',code,folder)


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
    host.host.SESSION='skin-appearance-105-'+generation+'-'+case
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


def baseline(owner,client,folder,lane,result,call,box,before):
    opened=gallery(call,folder,result)
    body=opened['value']
    result['missing_reference']=body.get('reference') is None
    if body.get('status')=='appearance_gallery':
        ensure(len(opened['images'])==2 and body['reference'] is None,'Missing no-reference gallery')
        original=body['photos']['front']['picture_ref']
        inputs=dict(picture_ref=original,box=box)
        direct=call('BOX_ONLY',colour.ASSESS,values=inputs)
        inputs.update(reference_id=lane['source']['colour_source']['reference']['id'],compare_surround_reference=True)
        explicit=call('EXPLICIT_REFERENCE',colour.ASSESS,values=inputs)
        result['declined']=[]
        for item in (direct,explicit):
            colour.guard(item)
            result['declined'].append(item['value'].get('reason',item['value'].get('error')))
        result['detail']=','.join(map(str,result['declined']))
    else:
        result['detail']=body.get('reason',body.get('error'))
        colour.guard(opened)
    ensure(scene_read(owner,folder,lane['source']['object_name'],'AFTER_BASELINE')==before
           and not list((folder/'delivery').glob('*.blend')), 'Unexpected write')
    result.update(status='A_no_edit',native_unchanged=True)


if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('generation')
    parser.add_argument('branch')
    parser.add_argument('variant',choices=['none','photo'])
    args=parser.parse_args()
    launch(args.generation,args.branch,args.variant,baseline,A,'product_A','baseline')
