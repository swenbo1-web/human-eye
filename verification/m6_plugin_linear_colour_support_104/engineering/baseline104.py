"""First production refusal under A and common prepare-only driver for B."""
from argparse import ArgumentParser
from functools import partial
from pathlib import Path

from stage104 import ROOT, ENG, PUBLIC, CONTROL, CLOSEST, BOXES, A, Calls, scene_read
from stage104 import old, host, colour, ensure, read, put, pin


def gallery(calls, folder, result):
    value=calls('GALLERY',colour.ASSESS)
    result['gallery']=pin(folder/'GALLERY.json')
    return value


def request(body, box):
    return dict(picture_ref=body["photos"]["front"]["picture_ref"], box=box,
                reference_id=body["reference"]["id"], compare_surround_reference=True)


def actual_filter(native, name, expected):
    rows = native['meshes'][name]['materials']
    filters = [tex['filter'] for slot in rows if slot for tex in slot.get('texture_nodes',[])]
    ensure(filters and all(f==expected for f in filters), 'Unexpected active interpolation')
    return filters


def first(owner,client,folder,lane,result,call,box):
    old.old.catalogue(folder,client,result)
    name=lane['source']['object_name']
    before=scene_read(owner,folder,name,'NATIVE_BEFORE')
    result['interpolation']=actual_filter(before,name,'Linear')
    receipt=gallery(call,folder,result)
    if receipt['value'].get('status')=='appearance_gallery':
        receipt=call('FORECAST',colour.ASSESS,values=request(receipt['value'],box))
    else:
        colour.guard(receipt)
    report=receipt['value']
    result['first_response']=dict(op=receipt['arrived_op'],status=report.get('status'),
                                  reason=report.get('reason',report.get('error')),is_error=receipt['is_error'])
    ensure(before==scene_read(owner,folder,name,'NATIVE_AFTER_REFUSAL') and
           not list((folder/'delivery').glob('*.blend')), 'Unexpected mutation')
    result.update(status='A_offer' if colour.allowed(receipt) else 'A_stopped',
                  native_unchanged=True)


def metered(case,folder,owner,client,lane,result,*,driver,box,source,description):
    calls=Calls(client,folder)
    result.update(physical_input=pin(source),selection=box,setup=description)
    monitor=old.Window(owner.pid,client.process.pid)
    try:
        with monitor:
            driver(owner,client,folder,lane,result,calls,box)
    finally:
        result["file_events"]=calls.finish()
        result["all_memory"]=put(folder/'WINDOW_MEMORY.json',monitor.readback())


def ordinary(generation,branch,driver,commit,product,*,closest=False,action="baseline"):
    public=CLOSEST if closest else PUBLIC
    data=read(public)
    if not closest:
        ensure(all(data[k]==v for k,v in BOXES.items()),"Frozen Linear rectangles changed")
    family='lee' if branch=='lee' else 'cases'
    cases=data[family]
    source=public
    case='texture'
    if branch in ('shared','foreground'):
        case=branch
        source=CONTROL
        src=read(CONTROL)['cases'][branch]
    else:
        src=cases[case]
    expected='Closest' if closest else 'Linear'
    ensure(src['texel_interpolation']==expected==cases['healthy']['texel_interpolation'], 'Sampler mismatch')
    lane=host.lee_lane(src)
    config=colour.arm(lane,src,colour.visible_reference(cases['healthy'],'same-side-source'))
    description=dict(primary=pin(public),branch=branch,action=action,expected=expected)
    if branch in ('wrong_registration', 'wrong_reference'):
        # Same original mesh and image bytes, but an archive that was registered
        # with a different interpolation (legacy Closest registration).
        old_cases = read(CLOSEST)[family]
        target = config['skin_appearance']
        if branch == 'wrong_registration':
            target['current_native'] = colour.source_pin(old_cases['texture']['native'])
        else:
            target['reference']['native'] = colour.source_pin(old_cases['healthy']['native'])
        description['mismatched_archive'] = pin(CLOSEST)
    if branch=='reduced':
        scope=config['skin_appearance']['writable_polygons']
        ensure(73246 in scope and len(scope)==175,"Missing registered control face")
        config['skin_appearance']['writable_polygons']=[p for p in scope if p!=73246]
        description['permission_exclusion']=73246
    box=data['lee_box' if family=='lee' else 'box']
    package=old.old.export(commit,ROOT/product/'PRODUCT.json')
    host.ROOT=ROOT
    return host.run(generation,case,package,lane,
                    partial(metered,driver=driver,box=box,source=source,description=description),
                    candidate=config,product_commit=commit)


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('generation')
    cli.add_argument('branch',choices=['artec','lee'])
    args=cli.parse_args()
    record=ordinary(args.generation,args.branch,first,A,'product_A')
    print(str(record.get('first_response',record.get('exception','')))[-700:])
