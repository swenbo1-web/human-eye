"""Rational recovery from floating search candidates. Strict identities at exit."""
from fractions import Fraction as F
import numpy as np
import math
from scipy import linalg
from design import inverse
from patch import must


def frac(a,d):
    return np.array([F(int(x),int(d))for x in a],dtype=object)


def numer(a):
    d=math.lcm(*(i.denominator for i in a))
    return [int(i*d) for i in a],d


def approx(vector):
    return np.array([F(float(x)) for x in vector],dtype=object)


class Slice:
    """Select a nonsingular block, returning exact projected equations and a lift."""
    def __init__(self,A):
        m,n=A.shape
        self.A=A
        if not m or not n:
            self.piv=self.rows=np.array([],dtype=int)
            self.U=np.empty((0,0),dtype=object)
            self.d=1
            return
        scales=np.abs(A).max(axis=0)
        op=np.asarray(A/np.maximum(scales,1),float)
        op/=np.maximum(np.abs(op).max(axis=1,keepdims=True),1.e-100)
        dim=np.linalg.matrix_rank(op,tol=1.e-9)
        self.rows=linalg.qr(op.T,mode='economic',pivoting=True)[2][:dim]
        self.piv=linalg.qr(op[self.rows],mode='economic',pivoting=True)[2][:dim]
        block=A[np.ix_(self.rows,self.piv)]
        self.U,self.d=inverse(block)
        must((self.project(A)==0).all(),'unverified nullspace')

    def project(self,rhs):
        return self.d*rhs-(self.A[:,self.piv]@self.U)@rhs[self.rows]

    def lift(self,rhs,seed=None):
        v=approx(seed) if seed is not None else np.zeros(self.A.shape[1],dtype=object)
        gap=rhs[self.rows]-self.A[self.rows]@v
        v[self.piv]+=self.U@gap*F(1,self.d)
        must((self.A@v==rhs).all(),'no exact lift')
        return v


def exact_nonzeros(A,x,b):
    ids=np.flatnonzero(abs(x)>1.e-8)
    mat=Slice(A[:,ids])
    out=np.zeros(len(x),dtype=object)
    out[ids]=mat.lift(b)
    must((A@out==b).all())
    return out
