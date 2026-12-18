"""Check private measurements against independent reconstruction, then retain path-free records."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,save,pin,verify,loaded,read,verify_sources,ensure_isolated
import binary_owner as op
import pack
from binary_owner import ls,io

SOURCE='67b9ae8255c75411e54a6320364f71a5afa56705659a32b71cf945584a2f5724'


def consolidate(root):
    seal=pin(root/'bit_control_001/CLOSED.json')
    need(seal['sha256']==SOURCE)
    v=loaded(seal)
    first=loaded(v['prior'])
    verify_sources(first['methods'])
    records=[]
    folders=loaded(v['created'])
    fixtures=folders|{'actual':op.lamp_owner.receipt(root)}
    for spec,(label,i)in zip(v['rows'],first['runs'],strict=True):
        src=fixtures[label]
        need(spec['label']==label and spec['position']==i)
        verify(src['file'])
        checked=loaded(spec['receipt'])
        message=loaded(checked['received'])
        data=loaded(checked['start'])
        trace=loaded(spec['private'])
        host=checked['host']
        need(set(data)=={'request','reference','position','calibration'})
        need(data['reference']==src and data['position']==i and data['calibration']==v['prior'])
        need(trace['current']==src['file']['sha256']and trace['state']==src['stamps'])
        need(trace['calibration']==v['prior']['sha256']and trace['outcome']==checked['received']['sha256'])
        need(host['returncode']==0 and b'Blender quit'in verify(host['log']).read_bytes())
        records.append(dict(label=label,i=i,memo=data['request'],message=message,
                     audit=trace,decision=checked['decision'],bad=checked['rejections'],
                     bytes=checked['received']['bytes'],receipt=spec['receipt']['sha256']))
    f=root/'bit_control_001'/'bit_cases.json.gz'
    pack.export(f,dict(schema=1,units='metres',source=SOURCE,prior=first['prior'],
            items=first['items'],cases=records,registration=first['registration']['sha256'],
            host_s=v['elapsed_s']))
    return pin(f)


if __name__=='__main__':
    ensure_isolated()
    print(consolidate(Path(sys.argv[1]).resolve()))
