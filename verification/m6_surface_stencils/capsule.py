"""Pack selected numeric originals in one XZ stream. No extraction or pickle."""
from pathlib import Path
import gzip,hashlib,io,json,lzma,sys,zlib

HERE=Path(__file__).resolve().parent
MAGIC=b"surface-ledger/1\n"
GZIP_HEADER=bytes.fromhex('1f8b080000000000020a')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(value,name):
    if not value:
        raise ValueError(name)


def compress(data):
    # Use the same deflate codec as the logged gzip outputs. Bind both
    # the decompressed content and *every* regenerated container byte.
    result=gzip.compress(data,compresslevel=9,mtime=0)
    return GZIP_HEADER+result[10:]


def selected(root):
    groups=['dev_001','transfer_sites_001','dev_read_001','transfer_read_001',
            'challenge_001','read_bench_001','read_boundary_001','read_clear_001',
            'external_read_001','contour_001','original_001','blend_001','cone_001','fold_001']
    for name in ['TRANSFER_LOCK.json','CHALLENGE_LOCK.json','SCORES_001.json',
                 'FOLLOW_SCORE.json','REUSE.json','CLEARANCE.json','NATIVE_SCORE.json',
                 'SWITCH_SCORE.json','physical_001/SAVED.json','external_physical_001/SAVED.json',
                 'ORDER.json.gz','switch_001/BRACKETS.json','photos_001/FRAMES.json',
                 'STATIC_CONTROL_FIRST.json','probe_001/SOURCE.json',
                 'transfer_001/SOURCE.json','external_001/SOURCE.json']:
        yield name
    for g in groups:
        for f in sorted((root/g).rglob('*')):
            if f.is_file() and f.suffix in ('.json','.gz','.npz') and not f.name.endswith('.receipt.json'):
                yield f.relative_to(root).as_posix()


def entry(root,name):
    raw=(root/name).read_bytes()
    b=gzip.decompress(raw)if name.endswith('.gz')else raw
    if name.endswith('.gz'):
        check(compress(b)==raw,('unmatched deflate implementation',name,zlib.ZLIB_RUNTIME_VERSION))
    check(all(k not in b.lower()for k in (b':/',b':\\\\',b'worktrees',b'administrator',b'/users/'))
          or name.endswith('.npz'),name)
    return b,[name,len(b),digest(b),len(raw),digest(raw)]


def pack(root,output):
    files=sorted(selected(root))
    check(len(files)==len(set(files)),'duplicates')
    table=[]
    for name in files:
        table.append(entry(root,name)[1])
    with lzma.open(output,'xb',preset=6)as writer:
        writer.write(MAGIC)
        writer.write(json.dumps(table,separators=(',',':')).encode('ascii')+b'\n')
        for row in table:
            b,r=entry(root,row[0])
            check(r==row,'changed during pack')
            writer.write(b)
    print(len(table),sum(e[3]for e in table),output.stat().st_size,digest(output.read_bytes()))


class Item(io.BytesIO):
    """Immutable read_bytes plus seekable stream access for np.load."""
    def __init__(self,tree,name=''):
        self.tree,self.name=tree,name
        super().__init__(tree.get(name,b''))

    def __truediv__(self,more):
        return Item(self.tree,(self.name+'/'if self.name else '')+str(more))

    def read_bytes(self):
        return self.tree[self.name]

    def __str__(self):
        return self.name


def open_ledger(path,pin):
    check(digest(path.read_bytes())==pin,'ledger hash')
    tree={}
    with lzma.open(path,'rb')as reader:
        check(reader.readline()==MAGIC,'format')
        entries=json.loads(reader.readline())
        for name,n,h,actual,d in entries:
            check(name not in tree,'duplicate')
            b=reader.read(n)
            check(len(b)==n and digest(b)==h,name)
            raw=compress(b)if name.endswith('.gz')else b
            check(len(raw)==actual and digest(raw)==d,('check codec',name,zlib.ZLIB_RUNTIME_VERSION))
            tree[name]=raw
        check(not reader.read(1),'trailing data')
    print('exact members',len(tree),'bytes',sum(map(len,tree.values())),flush=True)
    return Item(tree)


if __name__=='__main__':
    pack(Path(sys.argv[1]),Path(sys.argv[2]))
