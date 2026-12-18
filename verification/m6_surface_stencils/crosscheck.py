"""Independent geometry audit. Imports no numeric decision code."""
from fractions import Fraction as R
from itertools import product,combinations
from math import sqrt, isqrt, comb, degrees, atan2, gcd,lcm
import numpy as np

MM=8000*2**64
TAU=MM*21//1000
EPS=MM//8000
ALL=list(product(range(-4,5),repeat=2))
CORE=list(product(range(-2,3),repeat=2))
OUTSIDE=[p for p in ALL if p not in CORE]


def demand(test,why='independent geometry'):
    if not test:
        raise ArithmeticError(why)


def val(x):
    z=R(float(x))*MM*1000
    demand(z.denominator==1)
    return z.numerator


def coord(row):
    return val(row[0]),val(row[2]),val(-row[1])


def sensor(points):
    # Tensor least squares on the FULL clean grid including concealed sites.
    # Each of three coordinates gets an explicit univariate projection in both axes.
    z=np.array([points[x,y]for y in range(-8,9) for x in range(-8,9)],dtype=object)
    answer=[]
    for component in range(3):
        t=z[:,component].reshape(17,17)
        diff=t*PD*PD-PROJ@t@PROJ.T
        mag=max(map(abs,diff.flat))
        answer.append([mag<=EPS*PD*PD,mag/(PD*PD*MM)])
    return answer


def proj():
    # Even and odd powers are orthogonal on the symmetric grid.
    d0=list(range(-8,9))
    B=np.array([[1,x,x*x,x**3]for x in d0],dtype=object)
    M=B.T@B
    w=np.zeros((4,4),dtype=object)
    z=1
    for j in (0,1):
        i=j+2
        a,b,c=M[i,i],-M[j,i],M[j,j]
        det=a*c-b*b
        w*=det
        w[i,i]=z*c
        w[j,j]=z*a
        w[i,j]=w[j,i]=z*b
        z*=det
    demand((M@w==np.eye(4,dtype=object)*z).all())
    return B@w@B.T,z


PROJ,PD=proj()


def dot(u,v):
    return sum(x*y for x,y in zip(u,v))


def norm(t):
    return dot(t,t)


def normal(f,z):
    uvw=[z[p]for p in f]
    def slot(r,s):
        return sum(uvw[i][r]*(uvw[(i+1)%3][s]-uvw[(i-1)%3][s])for i in range(3))
    return slot(1,2),slot(2,0),slot(0,1)


def degrees_between(v,w):
    c=dot(v,w)
    return degrees(atan2(sqrt(max(0,norm(v)*norm(w)-c*c)),c))


def angular(a,b,t):
    l=dot(a,t)
    r=dot(b,t)
    demand(l>=0 and r>=0 and norm(a)*r*r>=norm(b)*l*l,'angle')


def trig_check():
    # 8 degrees = (2/45)*pi. Bound pi by the alternating Machin series,
    # then cos(theta)<=cos(low) and sin(theta)>=sin(low) by Taylor bounds.
    def atan_inv(x,n):
        return sum(R((-1)**i,(2*i+1)*x**(2*i+1))for i in range(n))
    lower=R(2,45)*(16*atan_inv(5,16)-4*atan_inv(239,5))
    x=lower
    term=R(1)
    c=term
    for k in range(1,7):
        term=-term*x*x/R(2*k*(2*k-1))
        c+=term
    term=x
    s=x
    for k in range(1,8):
        term=-term*x*x/R(2*k*(2*k+1))
        s+=term
    demand(10**15*c<990268068741571 and 10**15*s>139173100960065)


trig_check()


def times(a,b):
    q=[0]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b):
            q[i+j]+=x*y
    return q


def product_poly(a,b):
    terms=[times(x,y)for x,y in zip(a,b)]
    return list(map(sum,zip(*terms)))


def positive(poly,depth=0):
    """An interval Taylor bound in the power basis on [-1,1]."""
    if poly[0]>=sum(map(abs,poly[1:])):
        return True
    if poly[0]<0 or depth==18:
        return False
    n=len(poly)
    for d in (-1,1):
        # t=(u+d)/2. The new integer polynomial is multiplied by 2^(n-1).
        q=[sum(poly[j]*2**(n-1-j)*d**(j-i)*comb(j,i)for j in range(i,n))
           for i in range(n)]
        if not positive(q,depth+1):
            return False
    return True


def path(u,w,v,z):
    # Independent bound based on c0, s0 and homogeneous power products.
    p=10**20
    k=dot(u,w)
    q=norm(u)*norm(w)
    demand(k>=0)
    co=isqrt(p*p*k*k//q)+1
    si=isqrt(p*p*(q-k*k)//q)
    max_cos=max(0,co*990268068741571-si*139173100960065)
    den=p*10**15
    V=[(a+b,b-a)for a,b in zip(u,v)]
    W=[(a+b,b-a)for a,b in zip(w,z)]
    P=product_poly(V,W)
    M=times(product_poly(V,V),product_poly(W,W))
    q=[den*den*a-max_cos*max_cos*b for a,b in zip(times(P,P),M)]
    demand(positive(P)and positive(q),'continuous fold bound')


def options(x,y):
    a,b,c,d=(x,y),(x+1,y),(x+1,y+1),(x,y+1)
    return (((c,a,b),(d,a,c)),((a,b,d),(d,b,c)))


# For each legal diagonal pair, neighbouring faces that share its edges.
cells={}
edgebook={}
facets=[]
for i,j in product(range(-4,4),repeat=2):
    cell=[]
    for n,group in enumerate(options(i,j)):
        ids=[]
        for f in group:
            index=len(facets)
            facets.append(f)
            ids.append(index)
            for u,v in combinations(f,2):
                edgebook.setdefault(tuple(sorted((u,v))),[]).append((index,(i,j),n))
        cell.append(ids)
    if min(i,j)>=-3 and max(i,j)<3:
        cells[i,j]=cell

edges=set()
for book in edgebook.values():
    for (u,p,k),(v,t,m)in combinations(book,2):
        if p!=t or k==m:
            edges.add((u,v))
demand(len(edges)==576 and len(cells)==36)


def rms_terms(raw,indices,start,end,truth,limits):
    weight=old=after=bound=diff=0
    for j in indices:
        f=facets[j]
        z=raw[j][2]
        weight+=12*z
        a=[start[p][2]-truth[p][2]for p in f]
        b=[end[p][2]-truth[p][2]for p in f]
        old+=z*(sum(a)**2+norm(a))
        after+=z*(sum(b)**2+norm(b))
        largest=[max(abs(start[p][2]-v)for v in limits[p])for p in f]
        bound+=z*(sum(largest)**2+norm(largest))
        # Min over every corner. The difference is affine.
        v=0
        for k,height in enumerate(product(*(limits[p]for p in f))):
            left=[start[p][2]-h for p,h in zip(f,height)]
            right=[end[p][2]-h for p,h in zip(f,height)]
            w=(norm(left)+sum(left)**2)-(norm(right)+sum(right)**2)
            if not k or w<v:
                v=w
        diff+=z*v
    return weight,old,after,bound,diff


def credit(start,end,truth,limits,initial,exclusion):
    denom=upper=minimum=0
    paths=[[0,0],[0,0]]
    for ids in cells.values():
        row=[rms_terms(initial,g,start,end,truth,limits)for g in ids]
        demand(row[0][0]==row[1][0])
        denom+=row[0][0]
        upper+=max(r[3]for r in row)
        minimum+=min(r[4]for r in row)
        for d in (0,1):
            for k in (0,1):
                paths[d][k]+=row[d][k+1]
    stop=TAU*TAU*denom
    if exclusion:
        demand(upper<=stop)
        return sqrt(upper/denom)/MM
    demand(minimum>stop and (minimum-stop)**2>4*(upper-minimum)*stop,'area')
    floor=(sqrt(upper/denom)-sqrt((upper-minimum)/denom))/MM
    value=[(sqrt(u/denom)-sqrt(v/denom))/MM for u,v in paths]
    demand(min(value)+1.e-12>=floor)
    return floor,value


def action(truth,points,limits,result):
    status=result['status']
    if status not in ('candidate','excluded_by_area'):
        demand(not result.get('changes'))
        return None
    n=[normal(q,points)for q in facets]
    demand(min(u[2]for u in n)>0)
    if status=='excluded_by_area':
        empty=credit(points,points,truth,limits,n,True)
        demand(not result.get('changes')and abs(empty-result['rms_bound_mm'])<1.e-13)
        return {'upper_mm':empty}
    shift={(x,y):v for x,y,v in result['changes']}
    demand(len(shift)==len(result['changes'])==result['sites']and len(shift)>0)
    demand(all(p in CORE and d!=0 and type(d)is int for p,d in shift.items()))
    demand(max(abs(v)for v in shift.values())*5<=3*MM and sum(abs(v)for v in shift.values())<=16*MM)
    end=points.copy()
    for p,d in shift.items():
        x,y,h=points[p]
        demand(all(d*(v-h-d)>=0 for v in limits[p]))
        demand((truth[p][2]-h)*d>=d*d,'overstep or collateral movement')
        demand(-val(np.float32(-(h+d)/(MM*1000)))==h+d)
        end[p]=(x,y,h+d)
    fold=0.
    terminal=[normal(q,end)for q in facets]
    changed=angles=0
    for i,q in enumerate(facets):
        if n[i]==terminal[i]:
            continue
        changed+=1
        angular(n[i],terminal[i],normal(q,truth))
        for corner in product(*(limits[v]for v in q)):
            goal={p:(points[p][0],points[p][1],value)for p,value in zip(q,corner)}
            angular(n[i],terminal[i],normal(q,goal))
    for a,b in edges:
        if n[a]==terminal[a]and n[b]==terminal[b]:
            continue
        path(n[a],n[b],terminal[a],terminal[b])
        angles+=1
        fold=max(fold,degrees_between(terminal[a],terminal[b])-degrees_between(n[a],n[b]))
    floor,real=credit(points,end,truth,limits,n,False)
    demand(abs(result['guaranteed_mm']-floor)<1.e-12)
    inner=max(abs(end[p][2]-truth[p][2])for p in CORE)/MM
    return dict(changed_triangles=changed,angle_paths=angles,fold_increase=fold,
                lower=floor,observed=real,remaining_mm=inner,
                held_with_defect=sum(points[p][2]!=truth[p][2]and p not in shift for p in CORE),
                touched=len(shift))
