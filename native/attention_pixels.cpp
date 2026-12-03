#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>

namespace {
// Pin each Python exporter until the sweep returns, including error exits.
// Only ordinary, aligned C-contiguous arrays take this path.
struct View {
    Py_buffer data{};
    View() = default;
    View(const View&) = delete;
    ~View() { if (data.obj) PyBuffer_Release(&data); }
    bool get(PyObject* obj, char format, Py_ssize_t width,
             std::initializer_list<Py_ssize_t> dims, bool write=false) {
        if (PyObject_GetBuffer(obj,&data,PyBUF_FORMAT|PyBUF_C_CONTIGUOUS|
                                       (write ? PyBUF_WRITABLE : 0))<0) return false;
        if (!data.format || data.format[1]!='\0' || (data.format[0]!=format &&
            !(format=='i' && data.format[0]=='l')) || data.itemsize!=width ||
            data.ndim!=static_cast<int>(dims.size()) || !data.shape ||
            reinterpret_cast<std::uintptr_t>(data.buf)%width!=0) return false;
        Py_ssize_t length=width;
        int axis=0;
        for (auto dim:dims) {
            if (data.shape[axis++]!=dim) return false;
            length*=dim;
        }
        return data.buf && data.len==length;
    }
};
bool index(PyObject* value, int& out) {
    if (!PyLong_CheckExact(value)) return false;
    int overflow=0;
    long v=PyLong_AsLongAndOverflow(value,&overflow);
    if (overflow || v<std::numeric_limits<int>::min() || v>std::numeric_limits<int>::max()) return false;
    out=static_cast<int>(v);
    return true;
}
}

PyObject* raster_triangle(PyObject*, PyObject* const* a, Py_ssize_t count) {
    // triangle, rgb, color, depth, count, owner, object, patch, patch id, size, budget
    int used,object=0,patch=0,size,budget;
    if (count!=11) {
        PyErr_SetString(PyExc_TypeError,"expected eleven raster arguments");
        return nullptr;
    }
    if (!index(a[4],used) || !index(a[9],size) || !index(a[10],budget) ||
        size<64 || size>512 || used<0 || budget<used ||
        (a[5]!=Py_None && !index(a[6],object)) ||
        (a[7]!=Py_None && !index(a[8],patch))) Py_RETURN_NOTIMPLEMENTED;
    View tri,rgb,color,depth,owner,patches;
    if (!tri.get(a[0],'d',8,{3,4}) || !rgb.get(a[1],'B',1,{3}) ||
        !color.get(a[2],'B',1,{size,size,3},true) || !depth.get(a[3],'d',8,{size,size},true) ||
        (a[5]!=Py_None && !owner.get(a[5],'i',4,{size,size},true)) ||
        (a[7]!=Py_None && !patches.get(a[7],'i',4,{size,size},true))) {
        if (PyErr_Occurred()) {
            if (!PyErr_ExceptionMatches(PyExc_BufferError) && !PyErr_ExceptionMatches(PyExc_TypeError))
                return nullptr;
            PyErr_Clear();
        }
        Py_RETURN_NOTIMPLEMENTED;
    }
    auto* point=static_cast<const double*>(tri.data.buf);
    std::array<double,3> x,y,z;
    for (int i=0;i<3;++i) {
        const auto* p=point+4*i;
        if (!(std::abs(p[0])<=2 && std::abs(p[1])<=2 && std::abs(p[3])<=0x1p500))
            Py_RETURN_NOTIMPLEMENTED;
        x[i]=(p[0]+1)*(size-1)/2;
        y[i]=(1-p[1])*(size-1)/2;
        z[i]=p[3];
    }
    auto bound=[size](double v){return std::clamp(static_cast<int>(v),0,size-1);};
    int xmin=bound(std::floor(*std::min_element(x.begin(),x.end())));
    int xmax=bound(std::ceil(*std::max_element(x.begin(),x.end())));
    int ymin=bound(std::floor(*std::min_element(y.begin(),y.end())));
    int ymax=bound(std::ceil(*std::max_element(y.begin(),y.end())));
    double area=(x[1]-x[0])*(y[2]-y[0])-(y[1]-y[0])*(x[2]-x[0]);
    if (std::abs(area)<=std::numeric_limits<double>::epsilon()*size*size*8)
        return PyLong_FromLong(used);
    int samples=(xmax-xmin+1)*(ymax-ymin+1);
    if (samples>budget-used) {
        PyErr_SetString(PyExc_ValueError,"Attention raster pixel work budget exceeded");
        return nullptr;
    }
    auto* distances=static_cast<double*>(depth.data.buf);
    auto* colors=static_cast<unsigned char*>(color.data.buf);
    auto* owners=static_cast<std::int32_t*>(owner.data.buf);
    auto* ids=static_cast<std::int32_t*>(patches.data.buf);
    for (int row=ymin;row<=ymax;++row) {
        double py=row+.5;
        for (int col=xmin;col<=xmax;++col) {
            double px=col+.5;
            double w0=((x[1]-px)*(y[2]-py)-(y[1]-py)*(x[2]-px))/area;
            double w1=((x[2]-px)*(y[0]-py)-(y[2]-py)*(x[0]-px))/area;
            double w2=1-w0-w1;
            if (w0 < -1e-10 || w1 < -1e-10 || w2 < -1e-10) continue;
            double value=w0*z[0]+w1*z[1]+w2*z[2];
            int offset=row*size+col;
            if (value>0 && value<distances[offset]) {
                distances[offset]=value;
                std::memcpy(colors+3*offset,rgb.data.buf,3);
                if (owners) owners[offset]=object;
                if (ids) ids[offset]=patch;
            }
        }
    }
    return PyLong_FromLong(used+samples);
}
