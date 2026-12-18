"""Signed angular progress against every reference in the bounded box."""
import stroke as s
import signed_fold


def admissible(u,v,corners):
    U=s.dot(u,u)
    V=s.dot(v,v)
    C=s.dot(u,v)
    if min(u[2],v[2])<=0:
        return False
    for q in corners:
        # Arc in the open upper hemisphere. Prove the terminal increase of
        # cosine and a nonnegative initial derivative. Both tests, written
        # with the common positive lengths, are linear in the target normal.
        a,b=s.dot(u,q),s.dot(v,q)
        if b*U<a*C:
            return False
        if a>=0:
            if b<0 or b*b*U<a*a*V:
                return False
        elif b<0 and b*b*U>a*a*V:
            return False
    return True


certify=signed_fold.using(signed_fold.complete,admissible)
