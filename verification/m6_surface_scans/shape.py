"""Pre-fixed world-space perturbations. All amplitudes are in laboratory mm."""
import numpy as np

from paths import need, verify

BASIC = ("current", "base", "split", "smooth")
CONTROL = ("remote", "reverse", "front", "front_base", "behind", "behind_base")


def roles(key):
    return BASIC+CONTROL if key == "pilot" or key.endswith("2") else BASIC


def parameters(vertices, faces):
    xyz = 1000.*vertices.astype(np.float64)
    distance = np.linalg.norm(xyz, axis=1)
    allowed = np.where(distance <= 12.)[0]
    far = np.where(distance > 19.)[0]
    need(len(far) >= 5 and len(allowed) >= 4)
    # Choose anchors and the isolated distant change before evaluating any estimate.
    pins = []
    for d in (xyz[:,0], -xyz[:,0], xyz[:,1], -xyz[:,1]):
        for index in far[np.argsort(d[far], kind="stable")[::-1]]:
            if int(index) not in pins:
                pins.append(int(index))
                break
    need(len(pins) == 4 and np.linalg.matrix_rank(xyz[pins]-xyz[pins[0]]) >= 2)
    away = np.where((distance>14.) & (distance<18.) & (np.abs(xyz[:,2])<10.))[0]
    need(len(away) > 0, "no remote control")
    j = int(away[abs(distance[away]-16.).argmin()])
    return allowed.tolist(), pins, j


def fields(vertices, faces, polarity):
    p = vertices.astype(float)*1e3
    x,y,z = p.T
    r = np.linalg.norm(p, axis=1)
    base = .235*np.maximum(0., 1.-((x-.15)/7.1)**2-((y+.21)/7.35)**2)**2
    base *= np.clip(1-(r-6.)/2.4, 0., 1.)
    # Same active set as base, including which subthreshold points are fixed.
    narrow = .078*np.maximum(0., 1-((x-.65)/1.89)**2-((y-3.49)/1.84)**2)**2
    broad = .059*np.maximum(0., 1-((x+.81)/3.95)**2-((y+3.75)/2.62)**2)**2
    crosses = (y[faces].min(axis=1) <= 0.) & (y[faces].max(axis=1) >= 0.)
    other = np.where(base > .04, narrow+broad, 0.)
    other[faces[crosses].ravel()] = 0.
    smooth = .090*np.sin(.62*x-.39*y+.33)*np.maximum(0., 1.-((x+.34)/6.45)**2-((y-.19)/6.65)**2)
    smooth = np.where(base > .04, np.maximum(smooth, .023-base), 0.)
    return dict(current=base*0., base=polarity*base, split=polarity*(base+other),
                smooth=polarity*(base+smooth), reverse=-polarity*base)


def generator(plan):
    spec, key = plan["specimen"], plan["key"]
    if key == "pilot":
        from host_geometry import graph
        v,t = graph(0.)
        xyz = np.asarray(v, dtype="<f4")
        faces = np.asarray(t, dtype="<i4")
        polarity = 1
    else:
        with np.load(verify(spec), allow_pickle=False) as data:
            xyz, faces = data["xyz"], data["faces"]
        need(xyz.dtype == np.float32 and faces.dtype == np.int32)
        polarity = 1 if (int(key[1])+int(key[2])) % 2 == 0 else -1
    authorized, held, j = parameters(xyz, faces)
    target = fields(xyz, faces, polarity)
    target["remote"] = target["base"].copy()
    target["remote"][j] += polarity*.15
    need(plan["shapes"] == list(roles(key)))

    def graph(which):
        name, addition = which, 0
        if which.startswith(("front","behind")):
            addition = 22 if which.startswith("front") else -22
            name = "base" if which.endswith("_base") else "current"
        new = xyz.copy()
        new[:,2] = xyz[:,2].astype(float)+target[name]*.001
        pts, cells = new.tolist(), faces.tolist()
        if addition:
            n = len(pts)
            pts.extend((x*.001,y*.001,addition*.001) for x,y in
                       ((.098,1.745),(.168,1.745),(.133,1.804)))
            cells.append((n,n+1,n+2))
        return pts, cells

    return graph, dict(licensed=authorized, held=held, remote=j, polarity=polarity)
