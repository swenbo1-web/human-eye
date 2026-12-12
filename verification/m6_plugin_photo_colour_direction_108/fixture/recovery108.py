"""Keep complete byte inventories of both interrupted hosts. No exit-code imputation.
PID/port checks include all interrupted native hosts and their identified production peers.
"""
from pathlib import Path
import sys

sys.dont_write_bytecode=True
import cleanup108 as recovery
import keep108
from context108 import ROOT, read

STOPPED={
    ROOT/"engineering/b_new_001/texture":(24952,30312,37008,20848,2,"INTERRUPTION_108.json"),
    ROOT/"engineering/b_visibility_001/foreground":(31504,20044,53403,27848,1,"INTERRUPTION_VISIBILITY_108.json")
}


def retention(root,files):
    assert root==ROOT
    ordinary=[p for p in files if not any(p.is_relative_to(x) for x in STOPPED)]
    args=keep108.stronger(root,ordinary)
    # The registration failure has a real terminal receipt; retain it as an ordinary exit.
    first_failure=root/"engineering/b_lee_001"
    keep_more={p for p in ordinary if p.is_relative_to(first_failure)}
    for manifest in ('B_LOCK.json','TEST_LOCK.json'):
        proof=read(root/manifest)
        for entry in proof['outputs'].values():
            for row in entry.values():
                if isinstance(row,dict) and 'path' in row and 'sha256' in row:
                    path=Path(row['path']).resolve(strict=True)
                    if path.is_relative_to(root):
                        assert recovery.base.pin_is(path,row)
                        keep_more.add(path)
    args.keep=sorted(set(args.keep)|keep_more)
    for stopped,record in STOPPED.items():
        assert stopped.resolve(strict=True)==stopped
        immutable={p for p in files if p.is_relative_to(stopped)}
        assert {stopped/'native/SPAWN.json',stopped/'production/SPAWN.json',stopped/'native/CONFIG.json'}<=immutable
        args.keep=sorted(set(args.keep)|immutable|{root/"engineering"/record[-1]})
        assert all(not Path(p).is_relative_to(stopped) for p in args.result)
    return args


def involve(checks,root,files,stopped,parameters):
    expected_gui,expected_launcher,expected_port,expected_child,requests_count,record_name=parameters
    report=recovery.base.issued
    blender=stopped/"native/SPAWN.json"
    stdio=stopped/"production/SPAWN.json"
    config=stopped/"native/CONFIG.json"
    tx,rx=[stopped/"production"/(n+".jsonl") for n in ("TX","RX")]
    sent,received=[len(p.read_bytes().splitlines()) for p in (tx,rx)]
    gui,service=read(blender)["pid"],read(stdio)["pid"]
    port=read(config)["port"]
    assert (gui,service,port)==(expected_gui,expected_launcher,expected_port)
    assert (sent,received)==(4,3)
    items=sorted(p for p in files if p.is_relative_to(stopped))
    requests=[p for p in items if p.name=="RENDER_REQUEST.json"]
    unconfirmed=[p for p in requests if not p.with_name("RENDER_RESULT.json").is_file()]
    assert len(requests)==requests_count and len(unconfirmed)==1
    assert not (stopped/'production/CLOSED.json').exists()
    exception_report=ROOT/"engineering"/record_name
    peer=read(exception_report)["peer_check"]
    assert peer["service_children"]==[expected_child] and peer["native"]==gui
    assert peer["service_launcher"]==service and peer["port"]==port
    assert peer["currently_gone"] and peer["close_code"] is None
    checks['pids']=sorted({*checks['pids'],gui,service,*peer["service_children"]})
    checks['ports']=sorted({*checks['ports'],port})
    checks['incomplete_ordinary_hosts'].append({
        'gui_process_id':gui,'service_process_id':service,'port':port,
        'service_children':peer["service_children"],'exception_report':report(exception_report,root),
        'process_exit_status':'unknown; only live census available',
        'gui_and_service':[report(x,root) for x in (blender,stdio,config)],
        'ordinary_transmitted':sent,'ordinary_received':received,
        'ordinary_originals':[report(x,root) for x in (tx,rx)],
        'unacknowledged_render_request':report(unconfirmed[0],root),
        'retained_complete_tree':[report(p,root) for p in items]})


def actual_owners(records,negative,root,files):
    checks=recovery.collect(records,negative,root,files)
    checks['incomplete_ordinary_hosts']=[]
    for stopped,parameters in STOPPED.items():
        involve(checks,root,files,stopped,parameters)
    return checks


if __name__=='__main__':
    assert sys.argv[1] in ('plan','apply','verify')
    recovery.previous.source_inputs=retention
    recovery.base.ownership=actual_owners
    if sys.argv[1]!='plan':
        args=sys.argv[1:]
        receipt=args[args.index('--receipt')+1] if '--receipt' in args else "PLAN_001.json"
        root=ROOT/recovery.base.REPORT
        manifest=recovery.base.path_inside(root/receipt,root)
        plan=read(manifest)
        kept={ROOT/x["relative"] for x in plan["keep_and_reopen"]}
        for stopped in STOPPED:
            paths={p for p in stopped.rglob("*") if p.is_file()}
            assert paths and paths<=kept
            assert not any((ROOT/x["file"]["relative"]).is_relative_to(stopped) for x in plan["actions"])
    recovery.main()
