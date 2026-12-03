#define PY_SSIZE_T_CLEAN
#include <Python.h>

PyObject* exact_sweep(PyObject*,PyObject* const*,Py_ssize_t);
PyObject* raster_triangle(PyObject*,PyObject* const*,Py_ssize_t);

static PyMethodDef methods[] = {
    {"exact_sweep", _PyCFunction_CAST(exact_sweep), METH_FASTCALL, "Ordered, bounded 032 triangle features."},
    {"raster_triangle", _PyCFunction_CAST(raster_triangle), METH_FASTCALL, "Rasterize one clipped triangle into caller-owned arrays."},
    {nullptr,nullptr,0,nullptr}
};
static PyModuleDef module = {PyModuleDef_HEAD_INIT, "_human_eye_kernels", nullptr, 0, methods};
PyMODINIT_FUNC PyInit__human_eye_kernels() { return PyModule_Create(&module); }
