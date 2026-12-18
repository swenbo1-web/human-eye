"""A sharper all-reference gain check for a single displacement.

A positive test only needs the scalar multiplier and an exact congruence.
The eigensolver, bisection and Cholesky factor are untrusted search aids.
"""
from fractions import Fraction as F
import math
import numpy as np
from plate import N, TICK, d, DEN, M, Q, A, WEIGHT, TRSAFE, require
from certificate import mean_delta

GOAL = F(21,1000)


def float_parts(board,move,goal):
    s = np.array(move)/TICK
    e = board.e
    k = float(goal)
    w = 2*WEIGHT@s
    a = w@e - .5*w@s + k*k
    b = a*w - 4*k*k*WEIGHT@e
    B = np.outer(w,w) - 4*k*k*WEIGHT
    return a,b,B,a*a-4*k*k*(e@WEIGHT@e)


def stationary(board,move,goal):
    """A secular equation on the ellipsoid, including a possible hard case."""
    r = board.r
    require(r>0)
    a,b,B,c = float_parts(board,move,goal)
    eig,V = np.linalg.eigh(TRSAFE.T@B@TRSAFE)
    g = V.T@TRSAFE.T@b
    start = max(0.,-eig[0])
    lo,hi = start,start+np.linalg.norm(g)/r+1.e-15
    for _ in range(55):
        m = (lo+hi)*.5
        if (eig[0]+m<=0 or np.linalg.norm(g/(eig+m))>=r):
            lo = m
        else:
            hi = m
    m = max(hi,start+max(1.e-6,abs(start))*1.e-10)
    z = -g/(eig+m)
    bound = c - m*r*r + z@g
    if np.linalg.norm(z)<.99999999*r and start>0:
        z[0] = math.copysign(math.sqrt(max(0.,r*r-z[1:]@z[1:])),-g[0])
    return m,bound,TRSAFE@V@z


def exact_matrix(board,move,goal,m):
    """Return integers representing the symmetric block up to a positive factor."""
    # e = ep / D,  w = wt / W,  goal = k/g.
    ep = mean_delta(board)
    st = np.array(move,dtype=object)
    D = d*TICK
    W = TICK*DEN
    k,g = goal.numerator,goal.denominator
    wt = 2*M@st
    mu,md = m.numerator,m.denominator
    a = F(int(wt@ep)-d*int(st@M@st),W*D)+goal*goal
    t = 2*goal*goal
    if a<=t or ((a-t)**2<=F(board.radius**2*int(wt@A@wt),d*TICK*TICK*W*W)):
        return None
    # For every reference, old^2-new^2 > goal^2. Hence old > goal.
    aN,aD = a.numerator,a.denominator
    rr = board.radius
    v0 = a*a-4*goal*goal*F(int(ep@M@ep),D*D*DEN)-m*F(rr*rr,TICK*TICK)
    scale = math.lcm(v0.denominator,W*aD,g*g*D*DEN,W*W,g*g*DEN,md)
    C = np.empty((N+1,N+1),dtype=object)
    C[0,0] = v0.numerator*(scale//v0.denominator)
    C[1:,0] = wt*(aN*(scale//(W*aD)))-(M@ep)*(4*k*k*(scale//(g*g*D*DEN)))
    C[0,1:] = C[1:,0]
    C[1:,1:] = (np.outer(wt,wt)*(scale//(W*W))
                 - M.astype(object)*(4*k*k*(scale//(g*g*DEN)))
                 + Q.astype(object)*(mu*(scale//md)))
    return C


def positive(C):
    if C is None:
        return False
    a = np.array(C,dtype=float)
    D = np.sqrt(np.maximum(1.,np.diag(a)))
    try:
        L = np.linalg.cholesky(a/D[:,None]/D[None,:])
    except np.linalg.LinAlgError:
        return False
    Z = np.linalg.solve(L.T,np.eye(len(C)))/D[:,None]
    Y = np.rint(Z*(2**48/np.max(abs(Z)))).astype(np.int64).astype(object)
    test = Y.T@C@Y
    return bool(np.all(2*np.diag(test)>abs(test).sum(axis=0)))


def certify(board,move,rec):
    goal = F(*rec['goal'])
    m = F(*rec['multiplier'])
    return m>=0 and GOAL<=goal<1 and positive(exact_matrix(board,move,goal,m))


def prove(board,move):
    if not board.radius:
        return None
    m,bound,_ = stationary(board,move,GOAL)
    if bound<=0.:
        return None
    lo,hi = float(GOAL),.60
    for _ in range(24):
        g = (lo+hi)/2
        a,_,_,_ = float_parts(board,move,g)
        valid = a-2*g*g>2*board.r*np.linalg.norm(TRSAFE.T@WEIGHT@(np.array(move)/TICK))
        if valid and stationary(board,move,g)[1]>0:
            lo = g
        else:
            hi = g
    for g in [F(int(lo*1.e7)-1,10**7),GOAL]:
        if g<GOAL:
            continue
        m = F(float(stationary(board,move,g)[0]))
        rec = dict(goal=[g.numerator,g.denominator],multiplier=[m.numerator,m.denominator])
        if certify(board,move,rec):
            return rec
    return None
