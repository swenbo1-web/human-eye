"""Independent exhaustive oracle. Only the three source assets, current geometry and the fixed licence are inputs."""
from fractions import Fraction as Q
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from time import perf_counter
import json
import sys

import bpy
from mathutils import Vector
import numpy as np


SIZE = 4096
FACES = 300000
EPS = Q(1, 256)
HIST = Path('D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input')
PLY = Path('D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/independent_001/artec_face.ply')
HERE = Path(__file__).resolve().parent
QUS = 'D:/CodexStorage/worktrees/1212/hefe/verification/m6_dense_skin_colour_102/QUALIFICATION.json'
JOB = Path(sys.argv[sys.argv.index('--')+1])
NOW = perf_counter


def digest(data):
    return sha256(data).hexdigest()


def exact(values):
    return tuple(Q(float(x)) for x in values)


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def raw():
    raw = PLY.read_bytes().split(b'end_header\n',1)[1]
    ix = 150002*3*4
    assign = np.ndarray((FACES,3),'int32',raw,ix+1,(13,4))
    ix += FACES*13
    texture = np.ndarray((153144,2),'float32',raw,ix+1,(9,4))
    ix += len(texture)*9
    index = np.ndarray(FACES,'uint32',raw,ix+1,(18,))
    ids = np.ndarray((FACES,3),'int32',raw,ix+6,(18,4))
    order = np.argsort(index)
    assert np.array_equal(index[order],np.arange(FACES))
    target = ids[order]
    owner = np.full(len(texture), -1)
    owner[target] = assign
    assert np.array_equal(owner[target], assign)
    mapped = texture[target]
    mapped[:,:,1] = 1-mapped[:,:,1]
    return assign,mapped


def column(data,name):
    result = np.empty(len(data)*3 if name=='vertices' else len(data)*(3 if name=='co' else 2),
                      np.int32 if name=='vertices' else np.float32)
    data.foreach_get(name,result)
    return result.reshape(len(data),-1)


def all_pairs(uv,cells):
    # Every face, even if nowhere near the edited skin. UVs are dyadic binary32.
    lower,upper = uv.min(1)-float(EPS),uv.max(1)+float(EPS)
    for x,y in cells:
        condition = (lower[:,0]<=x+1)&(lower[:,1]<=y+1)&(upper[:,0]>=x)&(upper[:,1]>=y)
        for face in np.flatnonzero(condition):
            yield int(face),y,x


def clipping(vertices,x,y):
    # Seven half-planes in barycentric coordinates. Enumerate every independent line pair.
    a = exact(vertices[:,0])
    b = exact(vertices[:,1])
    edges = ((1,0,0),(0,1,0),(0,0,1),tuple(k-x+EPS for k in a),tuple(x+1+EPS-k for k in a),
             tuple(k-y+EPS for k in b),tuple(y+1+EPS-k for k in b))
    found = set()
    for (p,q,r),(u,v,w) in combinations(edges,2):
        z = (q*w-r*v,r*u-p*w,p*v-q*u)
        if sum(z):
            bary = tuple(Q(h,sum(z)) for h in z)
            if all(dot(bary,edge)>=0 for edge in edges):
                found.add(bary)
    # Order vertices according to the source loop and the product's clip-plane order.
    polygon = list(edges[:3])
    for edge in edges[3:]:
        rebuilt = {}
        for i,z in enumerate(polygon):
            prev = polygon[i-1]
            left,right = dot(edge,prev),dot(edge,z)
            if left*right<0:
                rebuilt[tuple((b*left-a*right)/(left-right) for a,b in zip(prev,z))] = True
            if right>=0:
                rebuilt[z] = True
        polygon = list(rebuilt)
    assert found==set(polygon)
    return polygon


def evaluate(triangle,bary):
    return tuple(dot(line,bary) for line in zip(*triangle,strict=True))


def exact_face(points,matrix,indices):
    return [tuple(dot((*exact(points[i]),1),exact(row)) for row in matrix[:3]) for i in indices]


def camera_point(camera,point):
    pose = np.asarray(camera['world_camera'])
    rel = tuple(q-r for q,r in zip(point,exact(pose[:3,3])))
    step = Q(camera['scale']/camera['full_resolution'][0])
    return tuple(float(camera['full_resolution'][0]//2 + dot(rel,exact(pose[:3,i])) * sign/step)
                 for i,sign in enumerate((1,-1)))


def verify_ray(ob,graph,camera,point,face,world,uv,x,y):
    px = camera_point(camera,point)
    pose = np.asarray(camera['world_camera'])
    w = camera['full_resolution'][0]
    dx,dy = (np.asarray(px)-w/2)*(camera['scale']/w)
    origin = pose[:3,3]+dx*pose[:3,0]-dy*pose[:3,1]
    found,contact,n,index,obj,_ = bpy.context.scene.ray_cast(graph,Vector(origin),Vector(-pose[:3,2]),distance=25.)
    result=dict(pixel=px,face=int(index),owner=obj.name if obj else None,hit=bool(found))
    if not (found and ob==obj.original and index==face):
        return dict(result,reason='miss_or_other_front')
    # Independent projection of the ray result into the native triangle's tangent plane.
    a,b,c = world
    based = np.asarray(contact)-a
    axis = np.cross(b-a,c-a)
    den = np.dot(axis,axis)
    u,v = (np.dot(np.cross(based,c-a),axis)/den,np.dot(np.cross(b-a,based),axis)/den)
    closest = np.array([1-u-v,u,v])
    sample = closest @ uv
    addr = np.floor(sample).astype(int).tolist()
    err = float(np.linalg.norm(np.asarray(contact)-list(map(float,point))))
    status = ('off_address' if addr!=[x,y] else 'native_border' if min(closest)<=1e-5 else
              'other_position' if err>2e-6 else 'back' if np.dot(n,pose[:3,2])<=.1 else None)
    return dict(result,uv_bottom=sample.tolist(),texel_top=[addr[0],SIZE-1-addr[1]],delta_m=err,reason=status)


def det(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])


def frame(vec):
    # Choices of basis do not depend on the product's projection implementation.
    axis = int(np.argmax(np.abs(vec)))
    j,k = [i for i in range(3) if i!=axis]
    a,b,c=vec[j],vec[k],vec[axis]
    return lambda p: (p[j]*c-p[axis]*a,p[k]*c-p[axis]*b,p[axis]/c)


def intersection(other,poly):
    polygon = list(other)
    sign = 1 if sum(det((0,0),p,poly[i-1]) for i,p in enumerate(poly))<0 else -1
    for i,p in enumerate(poly):
        cut=[]
        for k,b in enumerate(polygon):
            a=polygon[k-1]
            g,h=det(poly[i-1],p,a)*sign,det(poly[i-1],p,b)*sign
            if g*h<0:
                cut.append(tuple((x*h-y*g)/(h-g) for x,y in zip(a,b)))
            if h>=0:
                cut.append(b)
        polygon=cut
    return set(polygon)


def continuous(camera,world,points,matrix,faces,peers):
    back = np.asarray(camera['world_camera'])[:3,2]
    project = frame(exact(back))
    fast = np.stack(project(world.T),axis=1)
    screen = fast[faces]
    lower,upper = screen.min(1)-1e-12,screen.max(1)+1e-12
    targets = {}
    contacts, tests, issues = 0,0,[]
    for cell in peers:
        i=cell['face']
        if i not in targets:
            nearby = np.flatnonzero(np.all(upper[:,:2]>=lower[i,:2],1)&np.all(lower[:,:2]<=upper[i,:2],1)
                                    &(upper[:,2]>=lower[i,2]-2.01e-6))
            targets[i]={int(k):[project(p) for p in exact_face(points,matrix,faces[k])] for k in nearby}
        p,q,r = targets[i][i]
        den = det(p,q,r)
        polygon = list(map(project,cell['xyz']))
        l = [min(a[axis] for a in polygon) for axis in (0,1)]
        h = [max(a[axis] for a in polygon) for axis in (0,1)]
        for k,other in targets[i].items():
            if k==i or any(max(a[j] for a in other)<l[j] or min(a[j] for a in other)>h[j] for j in (0,1)):
                continue
            tests+=1
            overlap = intersection(other,polygon)
            if not overlap:
                continue
            delta = [z[2]-dot([det(q,r,z),det(r,p,z),det(p,q,z)],(p[2],q[2],r[2]))/den for z in overlap]
            if max(delta)<-Q(2e-6):
                continue
            exact_joint = set(map(tuple,targets[i][i])) & set(map(tuple,other))
            seam = len(exact_joint) and all(z in exact_joint or
                any(min(a[0],b[0])<=z[0]<=max(a[0],b[0]) and min(a[1],b[1])<=z[1]<=max(a[1],b[1])
                and det(a,b,z)==0 for a,b in combinations(exact_joint,2)) for z in overlap)
            if not seam or any(delta):
                issues.append(dict(face=i,other=k,delta=max(map(float,delta)),cell=cell['texel_top']))
            else:
                contacts+=1
    return dict(faces=len(targets),bounds=len(targets)*len(faces),pairs=tests,exact_seam_contacts=contacts,issues=issues)


def main():
    budget=NOW()
    job=json.loads(JOB.read_bytes())
    info=json.loads(Path(QUS).read_bytes())
    tri,correspondence=raw()
    blend=Path(job['source'])
    bpy.ops.wm.open_mainfile(filepath=str(blend),load_ui=False)
    ob=next(o for o in bpy.context.scene.objects if o.type=='MESH' and len(o.data.polygons)==FACES)
    mesh=ob.data
    faces=column(mesh.polygons,'vertices')
    assert np.array_equal(faces,tri)
    if mesh.uv_layers:
        uvmap=mesh.uv_layers.active
        assert np.array_equal(column(uvmap.uv,'vector'),correspondence.reshape(-1,2))
    else:
        assert blend==HIST/'HISTORICAL.blend'
    uv=correspondence.astype(float)*SIZE
    matrix=np.asarray(ob.matrix_world)
    points=column(mesh.vertices,'co')
    world=points.astype(float)@matrix[:3,:3].T+matrix[:3,3]
    graph=bpy.context.evaluated_depsgraph_get()
    registered=json.loads((HIST/'INPUT.json').read_bytes())['expression_repair']['observation']['cameras']
    inputs=NOW()
    cells=[(x,SIZE-1-y) for x in range(2297,2314) for y in range(1378,1395) if (x-2305)**2+(y-1386)**2<=64]
    pairs=sorted(all_pairs(uv,cells))
    enumerated=NOW()
    raw_digest=sha256()
    clipped_digest=sha256()
    peers=[]
    failures=[]
    for face,y,x in pairs:
        line=f'{face},{y},{x}\n'.encode()
        raw_digest.update(line)
        poly=clipping(uv[face],x,y)
        if not poly:
            continue
        assert face in info['permission']
        clipped_digest.update(line)
        for row in poly:
            clipped_digest.update((','.join(map(str,row))+'\n').encode())
        verts=exact_face(points,matrix,faces[face])
        xyz=[evaluate(verts,a) for a in poly]
        centre=tuple(sum(k)/len(poly) for k in zip(*xyz))
        peers.append(dict(face=face,texel_top=[x,SIZE-1-y],barycentric=[[str(v) for v in k] for k in poly],
                          xyz=xyz,centre=centre))
    clipped=NOW()
    inset=10000
    for c in peers:
        x,v=c['texel_top']
        i=c['face']
        c['rays']={}
        for name,camera in registered.items():
            if name=='front':
                for point in c['xyz']:
                    u,w=camera_point(camera,point)
                    inset=min(inset,u-970,w-538,1032-u,601-w)
            test=verify_ray(ob,graph,camera,c['centre'],i,world[faces[i]],uv[i],x,SIZE-1-v)
            c['rays'][name]=test
            if test['reason']:
                failures.append(dict(target=c['texel_top'],face=i,view=name,**{k:test[k] for k in ('reason','texel_top','delta_m')}))
    probed=NOW()
    blockers={name:continuous(camera,world,points,matrix,faces,peers) for name,camera in registered.items()}
    done=NOW()
    for d in peers:
        d['xyz']=[list(map(float,v)) for v in d['xyz']]
        d['centre']=list(map(float,d['centre']))
    rejected=sorted({tuple(row['target']) for row in failures})
    oracle=dict(source=job,actual_blender=bpy.app.version_string,
                native_vertex_count=len(points),native_face_count=len(faces),native_corner_count=correspondence.size//2,
                candidate_sha256=raw_digest.hexdigest(),clipped_sha256=clipped_digest.hexdigest(),
                counts=dict(cells=len(cells),compared_boxes=len(cells)*len(faces),candidates=len(pairs),clipped=len(peers),
                            views=blockers,rays=len(peers)*2,rejected_rays=len(failures),kept=len(cells)-len(rejected)),
                rejected=rejected,bad_rays=failures,minimum_front_inset=inset,
                elapsed_s=dict(load=inputs-budget,all_boxes=enumerated-inputs,clip=clipped-enumerated,
                               rays=probed-clipped,visibility=done-probed),
                candidate_order_face_y_bottom_x=pairs,pieces=peers)
    with JOB.with_name('TRUTH.json').open('x') as fp:
        json.dump(oracle,fp)
    print(json.dumps(oracle['counts']))
    if job['check']:
        assert len(peers)==333 and inset>2 and not any(r['issues'] for r in blockers.values())
        assert len(failures)==14 and rejected==[(2311,1385),(2311,1386),(2312,1386)]


if __name__=='__main__':
    main()
