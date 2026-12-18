"""Numerical search only. All sign claims are checked separately."""
import numpy as np


def worst2(x, y, bs=120):
    h = (x * x).sum(1) - (y * y).sum(1)
    minval = np.min(h)
    f = np.argmin(h)
    g = f
    win = 0.0
    for t in range(0, len(x), bs):
        M = x[t:t + bs] @ x.T - y[t:t + bs] @ y.T
        v = h[t:t + bs, None] + h[None, :] - 2 * M
        r = np.clip((h - M) / np.maximum(v, 1e-100), 0, 1)
        score = h + r * ((M - h) * 2 + v * r)
        if np.min(score) < minval:
            n = int(np.argmin(score))
            q, p = np.unravel_index(n, score.shape)
            minval, g, f, win = (score[q, p], p, t + q, r[q, p])
    a = np.zeros(len(x))
    a[f] += win
    a[g] += 1 - win
    return (a, minval)

def weighted_spectral(u, v, center, w):
    """Obtain a centered Gram split from a thin response matrix."""
    du = u - center @ u
    dv = v - center @ v
    sig = np.r_[np.ones(u.shape[1]), -np.ones(v.shape[1])]
    f = np.column_stack((du, dv))
    t = f.T * w @ f
    s, p = np.linalg.eigh(t)
    g = p[:, s > s[-1] * 4e-14] * np.sqrt(s[s > s[-1] * 4e-14])
    h = g.T * sig @ g
    vals, b = np.linalg.eigh(h)
    ok = np.abs(vals) > np.max(np.abs(vals)) * 1e-13
    vals = vals[ok]
    comp = f * sig @ g @ b[:, ok] / np.sqrt(np.abs(vals))
    return (comp[:, vals > 0], comp[:, vals < 0])

def optimize(u, v, w, maxloop=512):
    """Move within an active simplex face, testing its tangent inertia."""
    keep = set(np.flatnonzero(w > 0))
    evaluate = lambda p: p @ u @ (p @ u) - p @ v @ (p @ v)
    for it in range(maxloop):
        value = evaluate(w)
        g = u @ (w @ u) - v @ (w @ v)
        min_index = np.argmin(g)
        if g[min_index] < value - 2e-13:
            keep.add(min_index)
        ids = np.array(sorted(keep), dtype=int)
        if len(ids) <= 1:
            break
        lu, lv = (u[ids], v[ids])
        target = w[ids].copy()
        pivot = int(np.argmax(target))
        sub = np.delete(np.eye(len(ids)) - np.eye(len(ids))[pivot], pivot, axis=0)
        a, b = (sub @ lu, sub @ lv)
        m = a @ a.T - b @ b.T
        eig, vec = np.linalg.eigh(m)
        concave = min(eig) < -1e-14
        if concave:
            d = vec[:, 0] @ sub
            if d @ g[ids] > 0:
                d = -d
        else:
            d = -(vec @ (vec.T @ (sub @ g[ids]) / np.maximum(eig, 1e-13))) @ sub
        if max(abs(d)) < 1e-11:
            break
        r = min(target[d < 0] / -d[d < 0])
        if r < 1e-14 or d @ g[ids] >= 1e-12:
            concave = False
            new = np.zeros_like(w)
            new[min_index] = 1.0
            d = new[ids] - target
            a = d @ lu
            b = d @ lv
            if max(abs(d)) < 1e-11:
                break
            r = -d @ g[ids] / max(a @ a - b @ b, 1e-30)
            if r < 1e-16:
                break
        target += d * (r if concave else min(r, 1))
        target = np.maximum(target, 0)
        target[target < 1e-13] = 0
        target /= np.sum(target)
        w[ids] = target
        keep = set(np.flatnonzero(w > 0))
    result = evaluate(w)
    g = u @ (w @ u) - v @ (w @ v)
    return (w, result, 2 * g - result, it)

def whiten(f, mu):
    v, q = np.linalg.eigh(f.T @ f / f.shape[0])
    v = np.maximum(v, 0)
    a = q / np.sqrt(v + mu)
    return a

def tighten(f, M, mu=3e-05, eps=2e-05, steps=500, show=True):
    """Whitened L-BFGS on the positive part of the entrywise deficit."""
    C = whiten(f, mu)
    y = f @ np.linalg.inv(C.T)

    def eval(y):
        z = y @ C.T
        d = z @ z.T - M
        r = d.max()
        d += eps
        d = np.maximum(0.0, d, out=d)
        grad = d @ (z @ C)
        return (np.einsum('ij,ij->', d, d) * 0.25, grad, r)
    e, g, r = eval(y)
    hist = []
    dot = lambda p, q: np.einsum('ij,ij->', p, q)
    for idx in range(steps):
        if show and idx % 50 == 0:
            print(idx, '%.3g %.3g' % (e, r), flush=True)
        if r < -0.3 * eps:
            break
        d = -g
        ret = []
        for s, t, h in reversed(hist):
            l = h * dot(s, d)
            d = d - l * t
            ret.append(l)
        if hist:
            s, t, h = hist[-1]
            d = d / (dot(t, t) * h)
        else:
            d /= len(y) * 2
        for (s, t, h), l in zip(hist, reversed(ret)):
            b = h * dot(t, d)
            d += (l - b) * s
        quick = dot(g, d)
        a = 1.0
        for k in range(24):
            u = y + a * d
            e2, g2, r2 = eval(u)
            if e2 <= e + quick * a * 0.0001:
                break
            a *= 0.5
        if e2 >= e:
            break
        s, t = (u - y, g2 - g)
        newton = dot(t, s)
        if newton > 1e-25:
            hist.append((s, t, 1 / newton))
            if len(hist) > 9:
                hist.pop(0)
        y, e, g, r = (u, e2, g2, r2)
    return (y @ C.T, idx, r)


def witness(ray_ids,rays,weights):
    lights=[]
    for idx in ray_ids:
        x,y,z=rays[idx]
        m=round(weights[idx]*2**32)
        if m>0:
            lights.append([round(x*m/z),round(y*m/z),m])
    return lights


def fit(u,v,rays):
    # If the center is the active minimizer and C the centered K, try a
    # decomposition C=FF'-GG'. A small row norm of G suffices. Tighten F
    # directly if that diagonal estimate leaves negative entries.
    import ray_check
    import pack
    n=len(u)
    start,pair=worst2(u,v)
    w,y,d,reps=optimize(u,v,start)
    live=np.flatnonzero(w>0)
    hints=dict(start=float(pair),estimated=float(y),support=len(live),iterations=reps)
    if y<0:
        return dict(status='adverse',lights=witness(live,rays,w),diagnostic=hints)
    if np.min(d)<=0:
        return dict(status='open',diagnostic=hints)
    p=np.ones(n)/n
    for _ in range(25):
        f,g=weighted_spectral(u,v,w,p)
        ratios=np.sum(g*g,axis=1)/d
        p*=np.sqrt(ratios)
        p=np.maximum(p/p.sum(),1.e-6)
    m=u@u.T-v@v.T
    gap=np.max(f@f.T-m)
    rounds=0
    if gap>=-1.e-5:
        f,rounds,gap=tighten(f,m,show=False)
    hints.update(rounds=rounds,largest=float(gap))
    if gap>=-1.e-6:
        return dict(status='open',diagnostic=hints)
    return dict(status='covered',factor=pack.frame(np.rint(f*ray_check.S),'<i4'),diagnostic=hints)
