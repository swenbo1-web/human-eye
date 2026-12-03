// Strictly improving point-face, point-edge and edge-edge features of two
// nondegenerate triangles. Contact, traversal and publication belong to Python.
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#define BOOST_MP_STANDALONE
#include <boost/multiprecision/cpp_int.hpp>
#include <algorithm>
#include <array>
#include <cstdint>
#include <stdexcept>

namespace {
namespace mp = boost::multiprecision;
using I128 = mp::checked_int128_t;
using I256 = mp::checked_int256_t;
using I512 = mp::checked_int512_t;
using I1024 = mp::checked_int1024_t;
template<class T> using Vec = std::array<T, 3>;
using Point = Vec<std::int64_t>;
constexpr std::int64_t limit = std::int64_t{1} << 60;

Point minus(const Point& a, const Point& b) {
    return {a[0]-b[0], a[1]-b[1], a[2]-b[2]};
}
template<class R, class A, class B> R dot(const Vec<A>& a, const Vec<B>& b) {
    return R(a[0])*b[0] + R(a[1])*b[1] + R(a[2])*b[2];
}
template<class R, class A, class B> Vec<R> cross(const Vec<A>& a, const Vec<B>& b) {
    return {R(a[1])*b[2]-R(a[2])*b[1], R(a[2])*b[0]-R(a[0])*b[2],
            R(a[0])*b[1]-R(a[1])*b[0]};
}

struct Triangle {
    std::array<Point,3> p, edge, lo, hi;
    std::array<I128,3> edge_sq;
    Vec<I128> normal;
    I256 normal_sq;
    Vec<I256> bary_u, bary_v;

    bool read(PyObject* points) {
        if (!PyTuple_CheckExact(points) || PyTuple_GET_SIZE(points) != 3) return false;
        for (int i=0; i<3; ++i) {
            PyObject* row = PyTuple_GET_ITEM(points,i);
            if (!PyTuple_CheckExact(row) || PyTuple_GET_SIZE(row)!=3) return false;
            for (int k=0; k<3; ++k) {
                PyObject* v = PyTuple_GET_ITEM(row,k);
                if (!PyLong_CheckExact(v)) return false;
                int overflow = 0;
                auto coord = PyLong_AsLongLongAndOverflow(v, &overflow);
                if (overflow || coord <= -limit || coord >= limit) return false;
                p[i][k] = coord;
            }
        }
        for (int i=0; i<3; ++i) {
            const auto& end = p[(i+1)%3];
            edge[i] = minus(end,p[i]);
            edge_sq[i] = dot<I128>(edge[i],edge[i]);
            for (int k=0; k<3; ++k) {
                lo[i][k] = std::min(p[i][k],end[k]);
                hi[i][k] = std::max(p[i][k],end[k]);
            }
        }
        auto diagonal = minus(p[2],p[0]);
        normal = cross<I128>(edge[0],diagonal);
        normal_sq = dot<I256>(normal,normal);
        if (!normal_sq) return false;
        bary_u = cross<I256>(diagonal,normal);
        bary_v = cross<I256>(normal,edge[0]);
        return true;
    }
};

// CPython 3.12 is the explicit binary ABI. Each bridge buffer is bounded;
// allocator-free fixed Boost backends own their limbs inline.
bool read_positive(PyObject* value, I512& out) {
    if (!PyLong_CheckExact(value)) return false;
    unsigned char buffer[64];
    if (_PyLong_AsByteArray(reinterpret_cast<PyLongObject*>(value), buffer,
                            sizeof(buffer), 1, 0) < 0) {
        if (PyErr_ExceptionMatches(PyExc_OverflowError)) PyErr_Clear();
        return false;
    }
    mp::import_bits(out, std::begin(buffer), std::end(buffer), 8, false);
    return true;
}
PyObject* to_python(const I512& value) {
    unsigned char buffer[64];
    const I512 magnitude = value < 0 ? -value : value;
    auto end = mp::export_bits(magnitude,buffer,8,false);
    PyObject* num = _PyLong_FromByteArray(buffer,static_cast<size_t>(end-buffer),1,0);
    if (num && value < 0) {
        PyObject* neg = PyNumber_Negative(num);
        Py_DECREF(num);
        return neg;
    }
    return num;
}

// |coord|<2^60 gives |delta|<2^61, squared norms <2^124, cross components
// <2^123, squared normals <2^248, |height|<2^186, height^2<2^372.
// Even a 512-bit incoming rank uses <884 bits in a comparison.
struct Winner {
    bool known = false;
    int kind = -1, reversed = 0, i = 0, j = 0;
    I512 num = 0, den = 1, first = 0, second = 0;
    I128 ceiling = 0;

    void update_bound() {
        const I512 threshold = num ? (num - 1) / den + 1 : I512(0);
        const I512 cap = I512(1) << 126;
        ceiling = I128(std::min(threshold, cap));
    }
    bool improves(const I512& n, const I512& d) const {
        return !known || I1024(n)*den < I1024(num)*d;
    }
    void set(int type, int rev, int a, int b, const I512& n, const I512& d,
             const I512& p, const I512& q=0) {
        kind=type; reversed=rev; i=a; j=b;
        num=n; den=d; first=p; second=q; known=true;
        update_bound();
    }
    bool excludes(const Point& lo1, const Point& hi1,
                  const Point& lo2, const Point& hi2) const {
        if (!known) return false;
        Point gap{};
        for (int k=0; k<3; ++k)
            gap[k] = std::max({lo1[k]-hi2[k], lo2[k]-hi1[k], std::int64_t{0}});
        return dot<I128>(gap,gap) >= ceiling;
    }
};
static_assert(2*sizeof(Triangle)+sizeof(Winner)<=4096, "bounded per-pair input and winner state");

void point_face(const Point& p, const Triangle& b, int rev, int i, Winner& best) {
    const auto q = minus(p,b.p[0]);
    const I256 h = dot<I256>(q,b.normal);
    const I512 hh = I512(h)*h;
    if (!best.improves(hh,b.normal_sq)) return;
    const I256 u = dot<I256>(b.bary_u,q), v = dot<I256>(b.bary_v,q);
    if (u>=0 && v>=0 && u+v<=b.normal_sq) best.set(0,rev,i,0,hh,b.normal_sq,h);
}
void point_edge(const Point& p, const Triangle& b, int rev, int i, int j, Winner& best) {
    if (best.excludes(p,p,b.lo[j],b.hi[j])) return;
    const auto q = minus(p,b.p[j]);
    I128 parameter = dot<I128>(q,b.edge[j]);
    I256 num;
    I128 den=1;
    if (parameter<=0) {
        parameter=0; num=dot<I128>(q,q);
    } else if (parameter>=b.edge_sq[j]) {
        parameter=b.edge_sq[j];
        auto residual=minus(p,b.p[(j+1)%3]);
        num=dot<I128>(residual,residual);
    } else {
        den=b.edge_sq[j];
        num=I256(dot<I128>(q,q))*den-I256(parameter)*parameter;
    }
    if (best.improves(num,den)) best.set(1,rev,i,j,num,den,parameter);
}
void edge_edge(const Triangle& a, const Triangle& b, int i, int j, Winner& best) {
    if (best.excludes(a.lo[i],a.hi[i],b.lo[j],b.hi[j])) return;
    const auto& u=a.edge[i]; const auto& v=b.edge[j];
    const auto n=cross<I128>(u,v);
    const I256 det=dot<I256>(n,n);
    if (!det) return;
    const auto w=minus(a.p[i],b.p[j]);
    const I256 h=dot<I256>(w,n);
    const I512 hh=I512(h)*h;
    if (!best.improves(hh,det)) return;
    const I128 ab=dot<I128>(u,v), au=dot<I128>(u,w), bv=dot<I128>(v,w);
    const I256 s=I256(ab)*bv-I256(b.edge_sq[j])*au;
    if (s<0 || s>det) return;
    const I256 t=I256(a.edge_sq[i])*bv-I256(ab)*au;
    if (t>=0 && t<=det) best.set(2,0,i,j,hh,det,s,t);
}

bool charge(PyObject* tick, PyObject* kinds, int index) {
    PyObject* result = PyObject_CallOneArg(tick,PyTuple_GET_ITEM(kinds,index));
    if (!result) return false;
    Py_DECREF(result);
    return true;
}
} // namespace

PyObject* exact_sweep(PyObject*, PyObject* const* args, Py_ssize_t count) {
    if (count!=5 || !PyCallable_Check(args[3]) || !PyTuple_CheckExact(args[4]) ||
            PyTuple_GET_SIZE(args[4])!=3) {
        PyErr_SetString(PyExc_TypeError,"expected triangles, incumbent, tick and three stage names");
        return nullptr;
    }
    try {
        std::array<Triangle,2> sides;
        Winner best;
        if (!sides[0].read(args[0]) || !sides[1].read(args[1])) Py_RETURN_NOTIMPLEMENTED;
        if (args[2]!=Py_None) {
            auto obj=args[2];
            if (!PyTuple_CheckExact(obj) || PyTuple_GET_SIZE(obj)<2 ||
                !read_positive(PyTuple_GET_ITEM(obj,0),best.num) ||
                !read_positive(PyTuple_GET_ITEM(obj,1),best.den) || !best.den) {
                if (PyErr_Occurred()) return nullptr;
                Py_RETURN_NOTIMPLEMENTED;
            }
            best.known=true;
            best.update_bound();
        }
        for (int rev=0; rev<2; ++rev) {
            const auto& a=sides[rev]; const auto& b=sides[1-rev];
            for (int i=0; i<3; ++i) {
                if (!charge(args[3],args[4],0)) return nullptr;
                point_face(a.p[i],b,rev,i,best);
                for (int j=0; j<3; ++j) {
                    if (!charge(args[3],args[4],1)) return nullptr;
                    point_edge(a.p[i],b,rev,i,j,best);
                }
            }
        }
        for (int i=0; i<3; ++i) for (int j=0; j<3; ++j) {
            if (!charge(args[3],args[4],2)) return nullptr;
            edge_edge(sides[0],sides[1],i,j,best);
        }
        if (best.kind<0) Py_RETURN_NONE;
        // N steals each new reference, including on tuple construction failure.
        return Py_BuildValue("(iiiiNNNN)",best.kind,best.reversed,best.i,best.j,
            to_python(best.num),to_python(best.den),to_python(best.first),to_python(best.second));
    } catch (const std::bad_alloc&) {
        return PyErr_NoMemory();
    } catch (const std::exception& e) {
        PyErr_SetString(PyExc_ArithmeticError,e.what());
        return nullptr;
    }
}
