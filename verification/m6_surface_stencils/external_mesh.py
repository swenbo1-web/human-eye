"""The held-out core mesh. Import the restricted set of quads as data only."""
import sys
sys.dont_write_bytecode=True
import gzip,json,hashlib
from pathlib import Path
import numpy as np

HEAD='5320d336aab240cf1980d3af5d49b05d43697f49a72e415dd9b4d8fad4bdfbff'


def raw(src):
    b=src.read_bytes()
    if hashlib.sha256(b).hexdigest()!=HEAD:
        raise ValueError('input')
    return json.loads(gzip.decompress(b))


def orient(points):
    return np.ascontiguousarray((np.asarray(points) - [0.,7.25,.46])[...,[0,2,1]]*[.1,-.1,.1],dtype='<f4')


def cage(src,name):
    import bpy
    data=raw(src)
    xyz=orient(data['xyz'])
    faces=data['faces']
    mesh=bpy.data.meshes.new('Core')
    mesh.from_pydata(xyz.tolist(),[],faces)
    mesh.update()
    obj=bpy.data.objects.new('Holdout',mesh)
    return obj,{'coords':hashlib.sha256(xyz.tobytes()).hexdigest()}


if __name__=='__main__':
    import bpy
    from types import FunctionType
    here=Path(__file__).resolve().parent
    sys.path.insert(0,str(here))
    import sample
    src,out=map(Path,sys.argv[-2:])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    fn=FunctionType(sample.capture.__code__,dict(sample.capture.__globals__,read_only=cage,
                    HEADS=['head']),sample.capture.__name__,sample.capture.__defaults__)
    result=fn(src,out,'M1',4,'cc')
    print(result)
    with (out/'SOURCE.json').open('x',encoding='utf-8',newline='\n')as f:
        json.dump(dict(mesh=HEAD,blender=bpy.app.version_string,rows=[result]),f,
                  separators=(',',':'),sort_keys=True)
        f.write('\n')
