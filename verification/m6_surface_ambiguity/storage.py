"""Integer-domain feasibility on one storage bin, one known comparison.

Input r_i is the signed depth difference in *integer coordinate steps*.
Movement is in sign(r_i), bounded by min(cap_i, |r_i|). Exact zero-line
conditions constrain the endpoints of each sign-changing edge. This reduced
problem does not include total effort, bending, pose, or visibility.
"""
from collections import deque
from fractions import Fraction as F
from math import gcd
from numbers import Integral


def natural(i):
    if isinstance(i, bool) or not isinstance(i, Integral) or i < 0:
        raise ValueError("nonnegative integer required")
    return int(i)


class Grid:
    def __init__(self, residual, edges, ceilings, *, stride=1, knots=()):
        self.stride = s = natural(stride)
        if any(type(w) is not F or not 0 < w <= 1 for w in knots):
            raise ValueError("expected rational weights")
        self.knots = tuple(sorted({F(1), *knots}, reverse=True))
        if not s or len(residual) != len(ceilings) or not len(residual):
            raise ValueError("invalid integer grid")
        if any(isinstance(n, bool) or not isinstance(n, Integral) for n in residual):
            raise ValueError("residual must be integers")
        self.n = n = [abs(int(i)) for i in residual]
        self.cap = [min(n[k], natural(q))//s*s for k, q in enumerate(ceilings)]
        self.adj = [[] for _ in n]
        self.cut = []
        for a, b in edges:
            a, b = natural(a), natural(b)
            if a == b or max(a, b) >= len(n):
                raise ValueError("invalid edge")
            if int(residual[a])*int(residual[b]) < 0:
                self.adj[a].append(b)
                self.adj[b].append(a)
                self.cut.append((a, b))

    def harm(self, m):
        if (len(m) != len(self.n)
                or any(natural(x) > c or x % self.stride for x, c in zip(m, self.cap))):
            raise ValueError("not on the permitted grid")
        n = self.n
        return max((F(abs(round(int(m[i])*w)*n[j]-round(int(m[j])*w)*n[i]), n[i]+n[j])
                    for w in self.knots for i, j in self.cut), default=F(0))

    def exact(self):
        """Greatest zero-loss integer assignment, by component gcd."""
        n, s = self.n, self.stride
        m = self.cap[:]
        seen = set()
        for root, neighbors in enumerate(self.adj):
            if not neighbors or root in seen:
                continue
            group = [root]
            seen.add(root)
            g = 0
            for i in group:
                g = gcd(g, n[i])
                for j in self.adj[i]:
                    if j not in seen:
                        seen.add(j)
                        group.append(j)
            units = min(m[i]//(s*(n[i]//g)) for i in group)
            for i in group:
                m[i] = s*units*(n[i]//g)
        return m

    def greatest(self, tolerance, floors=None, *, stop=2000000):
        """Tighten monotone upper bounds. Early infeasibility is conclusive.

        Finite termination in theory. Hit a work guard in practice and the
        result is unknown, not a proof of infeasibility.
        """
        if not isinstance(tolerance, (F, int)) or isinstance(tolerance, bool) or tolerance < 0:
            raise ValueError("supply an explicit nonnegative rational tolerance")
        n, s, cap = self.n, self.stride, self.cap
        low = [0]*len(cap) if floors is None else list(map(natural, floors))
        if len(low) != len(cap):
            raise ValueError("floor shape")
        m = self.exact() if not tolerance else cap[:]
        if any(x < y for x, y in zip(m, low)):
            return None
        if not tolerance and len(self.knots) == 1:
            return m
        num, den = tolerance.numerator, tolerance.denominator
        queue = deque(range(len(n)))
        active = set(queue)
        work = 0
        while queue:
            j = queue.popleft()
            active.remove(j)
            for i in self.adj[j]:
                work += 1
                if work > stop:
                    raise TimeoutError("integer propagation budget")
                limit = m[i]
                for w in self.knots:
                    # For an even origin and ties-to-even, round(w*x) <= u iff
                    # 2*x*wn <= (2*u+1)*wd - (u mod 2). Monotone in the neighbor.
                    u = (n[i]*round(w*m[j])*den+num*(n[i]+n[j]))//(den*n[j])
                    end = ((2*u+1)*w.denominator - (u & 1))//(2*w.numerator*s)*s
                    limit = min(end, limit)
                if limit < m[i]:
                    if limit < low[i]:
                        return None
                    m[i] = limit
                    if i not in active:
                        queue.append(i)
                        active.add(i)
        return m

    def minimum(self, floors):
        """Smallest exact maximum harm under given per-vertex floors.

        Every attainable peak is a fraction with denominator <= D. Once the
        bracketing interval is shorter than 1/D^2 it contains at most one.
        """
        m = self.greatest(F(0), floors)
        if m is not None:
            return F(0), m
        upper = self.harm(self.cap)
        m = self.greatest(upper, floors)
        if m is None:
            raise ValueError("floors incompatible with ceilings")
        d = max(self.n[i]+self.n[j] for i, j in self.cut)
        lower = F(0)
        while (upper-lower)*d*d >= 1:
            mid = (upper+lower)/2
            v = self.greatest(mid, floors)
            if v is None:
                lower = mid
            else:
                m, upper = v, self.harm(v)
        if self.harm(m) != upper or not lower < upper:
            raise ArithmeticError("integer optimum not bracketed")
        return upper, m
