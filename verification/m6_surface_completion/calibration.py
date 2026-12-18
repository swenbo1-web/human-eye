"""Two-ring normalization. Inputs are the exterior and untouched donor windows only."""
from fractions import Fraction as F
from functools import lru_cache
import math
import numpy as np
import plate as p


@lru_cache(maxsize=1)
def entire():
    parts = []
    for i in range(81):
        for h in (1,9):
            if (h==1 and i%9 in (0,8)) or (h==9 and i//9 in (0,8)):
                continue
            row=np.zeros(81,dtype=int)
            row[[i-h,i,i+h]]=[1,-2,1]
            parts.append(row)
        if i%9<8 and i//9<8:
            row=np.zeros(81,dtype=int)
            row[[i,i+1,i+9,i+10]]=[1,-1,-1,1]
            parts.extend((row,row))
    k=np.array(parts,dtype=object)
    p.require(len(k)==254 and (k[:,p.IN].T@k==p.S).all())
    return k.T@k


def external(z):
    """Minimum total bending energy on 9x9 plus a quantization floor."""
    p.check_grid(z)
    val = [0 if i in p.INDEX else x for i,x in enumerate(z)]
    w = np.array(val,dtype=object)
    out = F(int(w@entire()@w))-p.rough(val)
    p.require(out>=0)
    return out+32**2


def ceil_energy(val):
    i = math.isqrt(val.numerator//val.denominator)
    return i+int(i*i<val)


def estimates(target,donors):
    p.require(len(donors)==8)
    tab = [(p.rough(z),external(z)) for z in donors]
    ea = max(x for x,y in tab)
    eb = external(target)*max(x/y for x,y in tab)
    return {'raw':ceil_energy(ea),'relative':ceil_energy(eb),
            'cautious':ceil_energy(F(9,4)*eb),'triple':ceil_energy(9*eb)}
