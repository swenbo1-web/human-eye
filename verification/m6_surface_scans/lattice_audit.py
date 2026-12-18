"""Check necessary upper limits by interval elimination, with no binade enumeration.

No NumPy operations or calls to the optimizer. Integers in minimum binary32
units, absolute coordinates below 10 m, finite values and nearest rounding.
"""


def require(yes):
    if not yes:
        raise ArithmeticError("inconsistent evidence")


def representable(x):
    q=abs(x)
    return q==0 or (q//(q & -q)).bit_length()<=24


def scan(values,upper,ranges=None):
    """Return max x such that every z+x is exactly representable, plus search cost."""
    require(upper>=0 and all(representable(x)for x in values))
    used=0
    pairs=[]
    for i,a in enumerate(values):
        for b in values[:i]:
            if a!=b:
                gap=abs(a-b)
                pairs.append((a,b,(gap & -gap)<<24))
    def visit(a,b):
        nonlocal used
        if b<a:
            return None
        used+=1
        if all(representable(v+b)for v in values):
            return b
        # If both translated magnitudes are >= 2**24 times the last
        # nonzero bit of their difference, neither mantissa can carry it.
        for x,y,breakpoint in pairs:
            if ((b+x<=-breakpoint or a+x>=breakpoint) and
                (b+y<=-breakpoint or a+y>=breakpoint)):
                return None
        # Any solution must be representable even at the coarsest lower spacing.
        magnitude,v=max((max(a+t,-t-b,0),t)for t in values)
        stride=1<<max(0,magnitude.bit_length()-24)
        last=b-(v+b)%stride
        if last<a:
            return None
        if all(representable(z+last)for z in values):
            return last
        if a==b:
            return None
        split=(a+b)//2
        best=visit(split+1,b)
        return best if best is not None else visit(a,split)
    answer=visit(0,upper)
    require(answer is not None)
    return answer,used


def check(values,cap,endpoint,delta):
    a,c=scan(list(values),cap)
    b,d=scan(list(values)+[0],cap)
    require(a==endpoint and b==delta and a>=b)
    return c+d
