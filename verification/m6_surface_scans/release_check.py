"""Local study-only asset validator after cleanup. No live session."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,ensure_isolated,pin,verify,save,loaded,hashed
import lab
from PIL import Image

PLATES='6596def5bc9efd06ca22426b22f2b08e60fb431a8b35a303bead71be69bf318a'


def run(root,label):
    out=root/label
    need(label.startswith('release_validation_')and out.resolve().parent==root)
    out.mkdir()
    source=pin(root/'PLATES.json')
    need(source['sha256']==PLATES)
    gallery=loaded(source)
    for k in ('view','template','script','proof','previews'):
        verify(gallery[k])
    for stem,f in gallery['files'].items():
        need(verify(f).relative_to(root).as_posix()==stem)
    records={}
    for group,glob in [('study','Study-*.blend'),('area','*-half-area-research.blend')]:
        for p in sorted(root.rglob(glob)):
            need(not p.is_symlink()and p.resolve()==p)
            name=p.relative_to(root).as_posix()
            lock=pin(p.parent/('COLD.json'if group=='study'else'cold.json'))
            proof=loaded(lock)
            binding=pin(p)
            need(binding==proof['file'if group=='area'else'model'])
            records[name]=dict(kind=group,file=binding,cold=lock)
    need(len(records)==69 and all(t in records for t in gallery['files']if t.endswith('.blend')))
    plan=save(out/'selection.json',dict(gallery=source,records=records,host=pin(HERE/'release_host.py')))
    binary=read(root/'runtime/DEPLOY.json')['blender']
    host=lab.batch(out,'open',binary,HERE/'release_host.py',verify(plan),plan['sha256'])
    actual=pin(out/'OPEN.json')
    rows=loaded(actual)
    need(rows['pid']==host['pid']and rows['input']==plan)
    for k,v in rows['files'].items():
        need(v['tested']==17 and v['file']==records[k]['file']['sha256'])
    need(rows['files'].keys()==records.keys())
    print('cold',len(records),rows['seconds'],flush=True)
    stamps={}
    start=time.perf_counter()
    for p in sorted(root.rglob('*.png')):
        need(not p.is_symlink()and p.resolve()==p)
        name=p.relative_to(root).as_posix()
        with Image.open(p) as img:
            need(img.format=='PNG')
            img.load()
            stamps[name]=[img.width,img.height,pin(p)['sha256']]
    pictures=save(out/'DECODE.json',stamps)
    print('PNG',len(stamps),flush=True)
    print(save(out/'CHECKED.json',dict(cold=actual,frames=pictures,host=host,
              pictures=len(stamps),decode_s=time.perf_counter()-start,models=len(records),
              states=sum(v['tested']for v in rows['files'].values()),links=len(gallery['files']))))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])
