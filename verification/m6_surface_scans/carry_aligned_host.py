"""Use the *original* scene and its cameras. Load one study mesh only into RAM."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,loaded,pin,verify
import mixed_host as h


def main(src,digest):
    import bpy
    p=pin(src)
    need(p['sha256']==digest and not bpy.data.filepath and bpy.app.background)
    spec=loaded(p)
    roles=iter(spec['files'].items())
    start=h.probe.start
    def load(asset):
        role,expected=next(roles)
        need(asset==expected and role in ('before','after','goal','repeat'))
        parent=spec['original'][role]
        obj=start(parent)
        old=h.probe.stamps(h.probe.info(obj))
        need(old==spec['initial'][role])
        with bpy.data.libraries.load(str(verify(asset)),link=False)as(first,second):
            need(first.meshes==['Subdivided chart'])
            second.meshes=first.meshes
        mesh=second.meshes[0]
        need(mesh is not None and not mesh.materials and not mesh.has_custom_normals)
        keys=mesh.shape_keys.key_blocks
        need(len(keys)==2 and keys[1].value==1. and keys[1].name.startswith('Research / '))
        if role in ('before','repeat'):
            keys[1].value=0.
        oldmat=obj.data.materials[0]
        obj.data=mesh
        mesh.materials.append(oldmat)
        need(h.probe.stamps(h.probe.info(obj))==spec['stamps'][role])
        need(bpy.data.filepath==parent['path'])
        for name,matrix in spec['cameras'].items():
            camera=bpy.context.scene.objects[name]
            need([list(row)for row in camera.matrix_world]==matrix)
            need(camera.data.type=='ORTHO'and abs(camera.data.ortho_scale-.1)<1e-7)
        return obj
    h.probe.start=load
    h.emit(src,digest)
    for asset in spec['original'].values():
        verify(asset)
    need(next(roles,None)is None)


if __name__=='__main__':
    p,d=sys.argv[sys.argv.index('--')+1:]
    main(Path(p).resolve(strict=True),d)
