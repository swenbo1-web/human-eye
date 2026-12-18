"""Finite material chart in scene mm. Untrusted central 5x5 in a 9x9 grid."""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
import hashlib, json, math
from pathlib import Path
import numpy as np

TICK = 1 << 18
DELTA = .021
SIDE = 9
IN = np.array([9*j+i for j in range(2,7) for i in range(2,7)])
FIX = np.setdiff1d(np.arange(81),IN)
INDEX = {i:k for k,i in enumerate(map(int,IN))}
XY = np.array([(i-4,j-4) for j in range(9) for i in range(9)])
TRI = []
for j in range(8):
    for i in range(8):
        a = i+9*j
        TRI.extend(((a,a+1,a+10),(a,a+10,a+9)))
TRI = np.array(TRI)
AREA = [2*(8*j+i)+v for j in range(1,7) for i in range(1,7) for v in (0,1)]
N = len(IN)
DEN = len(AREA)*12

def require(ok, reason="invalid"):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(',',':'),
                      allow_nan=False).encode('ascii')


def save(path, data):
    content = encode(data)+b'\n'
    with Path(path).open('xb') as f:
        f.write(content)
    return digest(content)


def read(path, sha=None):
    data = Path(path).read_bytes()
    if sha is not None:
        require(digest(data) == sha,"changed bytes")
    return json.loads(data)


def check_grid(z):
    require(len(z)==81 and all(type(x) is int and abs(x)<(1<<24) for x in z),'expected signed ticks')


def exact_inverse(q):
    n = len(q)
    aug = [[F(int(x)) for x in row]+[F(i==k) for k in range(n)] for i,row in enumerate(q)]
    for i in range(n):
        pivot = aug[i][i]
        require(pivot>0, 'not positive definite')
        aug[i] = [v/pivot for v in aug[i]]
        for k in range(n):
            if k!=i and aug[k][i]:
                s = aug[k][i]
                aug[k] = [x-s*y for x,y in zip(aug[k],aug[i])]
    inv = [r[n:] for r in aug]
    den = math.lcm(*(x.denominator for row in inv for x in row))
    adj = np.array([[int(x*den) for x in row] for row in inv],dtype=object)
    require((adj@q==den*np.eye(n,dtype=object)).all())
    return adj,den


def hessian():
    rows = []
    for h in (1,9):
        for i in range(81):
            if (h==1 and i%9 in (0,8)) or (h==9 and not 9<=i<72):
                continue
            row = np.zeros(81,dtype=np.int64)
            row[[i-h,i,i+h]] = [1,-2,1]
            rows.append(row)
    for a,b,c in TRI[::2]:
        row = np.zeros(81,dtype=np.int64)
        row[[a,b,a+9,c]] = [1,-1,-1,1]
        rows.extend((row,row))
    return np.array([r for r in rows if np.any(r[IN])])


def face_arrays():
    grad = np.zeros((len(TRI),2,81),dtype=np.int64)
    adjacent = []
    edges = {}
    M = np.zeros((81,81),dtype=np.int64)
    for f,t in enumerate(TRI):
        for a,b in zip(t,np.roll(t,-1)):
            edge = tuple(sorted((int(a),int(b))))
            if edge in edges:
                adjacent.append((edges[edge],f))
            else:
                edges[edge] = f
            v = XY[b]-XY[a]
            if abs(v).sum()==1:
                k = int(np.flatnonzero(v)[0])
                grad[f,k,[a,b]] = [-v[k],v[k]]
        if f in AREA:
            M[np.ix_(t,t)] += np.eye(3,dtype=np.int64)+1
    require(M.sum()==DEN and (grad@XY==np.eye(2)).all())
    return grad,adjacent,M[np.ix_(IN,IN)]


K = hessian()
Q = K[:,IN].T@K[:,IN]
S = K[:,IN].T@K
A,d = exact_inverse(Q)
BASE = -A@S
BASE[:,IN] = 0
G,ADJ,M = face_arrays()
H = G[:,:,IN]
ACTIVE = np.flatnonzero(np.any(H,axis=(1,2))).tolist()
COV = {f:H[f]@A@H[f].T for f in ACTIVE}
INV = A.astype(float)/d
WEIGHT = M/DEN
TRSAFE = np.linalg.cholesky(INV)
PTS = np.sqrt(np.diag(INV))
FACE_FACTOR = {}
for f in ACTIVE:
    e,v = np.linalg.eigh(COV[f].astype(float)/d)
    FACE_FACTOR[f] = np.diag(np.sqrt(np.maximum(e,0)))@v.T


def norm_upper():
    """Guaranteed upper bound on largest eigenvalue of Q^-1 times M/DEN."""
    b = np.abs(A@M)
    x = np.ones(N,dtype=object)
    # With positive weights x, a weighted infinity norm bounds the eigenvalues.
    for _ in range(8):
        y = b@x
        x = np.array([1+int(z)*10**8//int(max(y)) for z in y],dtype=object)
    return max(F(int(a),int(b)*d*DEN) for a,b in zip(b@x,x))


R2 = norm_upper()


def mean_num(z):
    return BASE@np.array(z,dtype=object)


def rough(z):
    """Excess discrete energy in squared height ticks (exact)."""
    check_grid(z)
    a = np.array(z,dtype=object)
    g = S@a
    return F(int(g@A@g),d)


def max_radius(neighbours, floor_tick=0):
    require(len(neighbours)>0)
    best = max(rough(z) for z in neighbours)
    val = math.isqrt(best.numerator//best.denominator)
    return max(floor_tick, val+int(val*val<best))


def unit(v):
    return v/np.linalg.norm(v,axis=-1,keepdims=True)


def normals(z,h):
    return np.column_stack((-(G@z),np.full(len(TRI),h)))


def changes(z,after,h):
    a,b = unit(normals(z,h)),unit(normals(after,h))
    i,j = np.array(ADJ).T
    def fold(t):
        return np.degrees(np.arctan2(np.linalg.norm(np.cross(t[i],t[j]),axis=1),
                                     np.sum(t[i]*t[j],axis=1)))
    return fold(b)-fold(a)


def rms(e):
    return float(math.sqrt(float(e@WEIGHT@e)))


@dataclass
class Problem:
    z:list
    pitch:int
    radius:int

    def __post_init__(self):
        check_grid(self.z)
        require(type(self.pitch) is int and 1<=self.pitch<=16)
        require(type(self.radius) is int and 0<=self.radius<2**31)
        self.r = self.radius/TICK
        self.now = np.array(self.z,dtype=float)/TICK
        self.target = self.now.copy()
        self.pnum = mean_num(self.z)
        self.target[IN] = np.array(self.pnum,dtype=float)/(TICK*d)
        self.e = self.target[IN]-self.now[IN]
        self.v = normals(self.now,self.pitch)
        self.w = normals(self.target,self.pitch)
        self.u = unit(self.v)
        self.widths = PTS*self.r

    def after(self,s):
        require(len(s)==N and all(type(x) is int for x in s))
        arr = self.now.copy()
        arr[IN] += np.array(s)/TICK
        return arr
