"""Factory Blender for M. Operates only on the newly generated scratch references."""
from pathlib import Path
import os,sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,read,loaded,save
import response_host as host


def make(out,d):
    records={}
    for name,note in d['jobs'].items():
        need(Path(name).name==name and name.endswith(('-split','-smooth')))
        sub=out/name
        sub.mkdir()
        host.make(sub,dict(cases=dict(U00=note['changes']),eligible=note['ids'],
                           references=note['references']))
        records[name]=read(sub/'SOURCES.json')['U00']
    save(out/'ISSUED.json',dict(pid=os.getpid(),cases=records))


if __name__=='__main__':
    f,g=sys.argv[sys.argv.index('--')+1:]
    p=pin(f)
    root=Path(p['path']).parent
    need(p['sha256']==g and root.name=='response_museum')
    make(root,loaded(p))
