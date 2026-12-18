"""Final core exporter. Keep the acquisition-time exporter intact.

For adaptive subdivisions the original exporter lacked the secondary
relative-key lattice bound. Re-fetch those certificates from the original
queries, with no change to the solved motions or their labels.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import ensure_isolated,need,read,loaded,pin
import pack


def assemble(root,dest):
    worlds,jobs=pack.single(root)
    pairs=pack.combine(root,worlds,jobs)
    for t,raw in read(root/'bracket01/RESULTS.json')['cases'].items():
        for key,p in loaded(raw)['queries'].items():
            d=loaded(p)
            if d['status']=='excluded' and 'relative'in d:
                pairs[t]["grid"][key]["relative"]=pack.subset(d['relative'],'prices','upper')
    pack.export(dest,dict(schema=1,worlds=worlds,pairs=pairs,units='metres'))
    need(pin(dest)['sha256']=='70e69c2fb8adffa6e8fad2183e0360997249e7fb44697e298d1f5aeffcbb8683')


if __name__=='__main__':
    ensure_isolated()
    assemble(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve())
