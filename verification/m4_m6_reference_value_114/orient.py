"""Register a clean, upright face. Only the clean simplified surfaces enter here."""
from collections import OrderedDict
import json
from pathlib import Path
import sys
import numpy as np

TILE = 320
AXES = OrderedDict([('Z', (0, 1)), ('-Z', (-1, 1)), ('Y', (-1, 2)), ('-Y', (0, 2)),
                    ('X', (1, 2)), ('-X', (-2, 2))])


def basis(code):
    x, y = AXES[code]
    u = np.eye(3)[x] if x >= 0 else -np.eye(3)[-x-1]
    v = np.eye(3)[y]
    return np.stack([u, v, np.cross(u, v)])


def xyz_screen(v, code, zoom):
    rot = basis(code)
    local = v @ rot.T
    ctr = (local.max(axis=0) + local.min(axis=0))/2.
    span = np.ptp(local[:, :2], axis=0).max()*1.04
    ox, oy, ratio, *turn = zoom
    centre = np.array([ox, oy, 0.])
    out = ((local-ctr)*np.array([1., -1., 1.])*TILE/span+
            np.array([TILE/2,TILE/2,0])-centre)*ratio
    for _ in range(turn[0] if turn else 0):
        out[:,0], out[:,1] = -out[:,1].copy(), out[:,0].copy()
    return out + np.array([TILE/2,TILE/2,0])


def bary(p, x, y):
    a, b, c = p[:, 0], p[:, 1], p[:, 2]
    u, v = b-a, c-a
    det = u[:,0]*v[:,1]-u[:,1]*v[:,0]
    with np.errstate(divide="ignore", invalid="ignore"):
        s = ((x-a[:,0])*v[:,1]-(y-a[:,1])*v[:,0])/det
        t = (u[:,0]*(y-a[:,1])-u[:,1]*(x-a[:,0]))/det
        return np.stack((1.-s-t, s, t), axis=1)


def first(verts, triangles, coords, x, y):
    p = coords[triangles]
    w = bary(p, x, y)
    ids = np.flatnonzero((w >= 0.).all(1) & np.isfinite(w).all(1))
    if not len(ids):
        raise ValueError("background_landmark")
    i = ids[np.argmax(np.sum(w[ids]*p[ids,:,2], axis=1))]
    return w[i]@verts[triangles[i]]


def overview(verts, faces, code, zoom):
    # The chart is computed from numeric vertices, before making any change.
    from PIL import Image as Raster, ImageDraw
    coords = xyz_screen(verts, code, zoom)
    p = coords[faces]
    normal = np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    normal /= np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-16)
    normal *= np.where(normal[:,2:]<0.,-1.,1.)
    light = np.maximum(0.,normal@np.array([-.35,-.55,.75]))
    shade = (45+light*190).astype('uint8')
    image = np.full(TILE*TILE, 15, np.uint8)
    depth = np.full(TILE*TILE, -np.inf)
    lo = np.maximum(np.floor(p.min(axis=1)[:,:2]).astype(int),0)
    hi = np.minimum(np.ceil(p.max(axis=1)[:,:2]).astype(int), TILE-1)
    dx,dy = np.maximum(0,hi-lo+1).T
    counts = dx*dy
    for i in range(0,len(faces),1024):
        idx = np.arange(i,min(i+1024,len(faces)))
        seq = np.repeat(idx,counts[idx])
        k = np.arange(len(seq))-np.repeat(np.cumsum(counts[idx])-counts[idx],counts[idx])
        x,y = lo[seq,0]+k%dx[seq], lo[seq,1]+k//dx[seq]
        w = bary(p[seq],x+.5,y+.5)
        ok = np.isfinite(w).all(1) & (w>=0.).all(1)
        index = (y*TILE+x)[ok]
        z = (w[ok]*p[seq[ok],:,2]).sum(1)
        np.maximum.at(depth,index,z)
        visible = z == depth[index]
        image[index[visible]] = shade[seq[ok][visible]]
    chart = Raster.fromarray(image.reshape(TILE,TILE)).convert('RGB')
    g = ImageDraw.Draw(chart)
    for pos in range(0,TILE,40):
        g.text((pos+1,1),str(pos),fill="#8cc9ef")
        g.text((1,pos+1),str(pos),fill="#8cc9ef")
        for yy in range(40,TILE,40):
            g.point((pos, yy),fill="#91c7ec")
    g.text((TILE-30, TILE-20),code,fill="#e8bc83")
    return chart


def read(base, tag, size=28000):
    with np.load(base/'raw'/tag/(str(size)+'.npz'), allow_pickle=False) as data:
        return data['vertices'].astype(float),data['triangles'].astype(int)


def frame(base, tag, landmarks):
    vertices, faces = read(base, tag)
    axes, zoom, marks = landmarks
    c = xyz_screen(vertices, axes, zoom)
    l, r, mouth = [first(vertices,faces,c,x,y) for x,y in marks]
    centre = (l+r)*.5
    dist = np.linalg.norm(r-l)
    right = (r-l)/dist
    normal = np.cross(right,centre-mouth)
    normal /= np.linalg.norm(normal)
    up = np.cross(normal,right)
    rot = np.stack((right,up,normal))
    if not (normal@basis(axes)[2]>.35 and np.linalg.det(rot)>.999):
        raise ValueError("check_face_orientation")
    # Normalize eye separation and register the same cheek ROI in every case.
    scale = .064/dist
    origin = centre + np.array([.031,-.029,0.])@rot/scale
    q = (vertices-origin)@rot.T*scale
    origin += first(q,faces,q,0.,0.)[2]*normal/scale
    return rot, scale, origin


def chart(root, tag, codes, zoom, dest):
    from PIL import Image
    verts,faces=read(root, tag)
    count = min(3,len(codes))
    result = Image.new('RGB',(count*TILE,((len(codes)+count-1)//count)*TILE))
    for i,code in enumerate(codes):
        im = overview(verts,faces,code,zoom)
        result.paste(im,((i%count)*TILE,(i//count)*TILE))
    result.save(dest)


if __name__ == "__main__":
    r=Path(sys.argv[1])
    for t in sys.argv[2:]:
        chart(r,t,list(AXES),[160,160,1],r/'raw'/t/'PROJECTION.png')
        print(t,flush=True)
