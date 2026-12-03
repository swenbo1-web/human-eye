"""Measure temporary pixel allocations independently of the field timing process."""
import argparse
import ctypes
import importlib.util
import os
from pathlib import Path
from statistics import median
import sys
import tracemalloc
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from controls import bind, geometry, pixels
from run_bvh_live_051 import check, save, sha


def allocations():
    import numpy as np
    from human_eye_plugin import _native_kernels as nk, attention_raster as raster
    ext=nk.backend()
    t=np.array([[-1.,-1.,0.,1.],[1.,-1.,0.,1.],[0.,1.,0.,1.]])
    rgb=np.array([1,2,3],dtype='uint8')
    results={}
    for size in (64,256,512):
        row={}
        for mode in ('python','cpp'):
            color=np.zeros((size,size,3),dtype='uint8')
            depth=np.full((size,size),np.inf)
            owner=np.full((size,size),-1,dtype='int32')
            patches=owner.copy()
            def draw():
                args=(t,rgb,color,depth,0,owner,1,patches,4)
                return (ext.raster_triangle(*args,size,raster.MAX_PIXEL_SAMPLES) if mode=='cpp'
                        else raster._raster_triangle(*args))
            check(draw()==size*size,'complete pixel box')
            peaks=[]
            for _ in range(9):
                depth.fill(np.inf)
                tracemalloc.start()
                previous=tracemalloc.get_traced_memory()[0]
                draw()
                peaks.append(tracemalloc.get_traced_memory()[1]-previous)
                tracemalloc.stop()
            row[mode]=dict(peak_bytes=peaks,median_bytes=median(peaks))
        results[size]=row
    return results


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--asan',action='store_true')
    args=parser.parse_args()
    bind(args.root,'cpp')
    if args.asan:
        from human_eye_plugin import _native_kernels as nk
        folder=args.root/'asan'
        # Instrumented image is loaded only by this independent diagnostic process.
        with os.add_dll_directory(str(folder)):
            runtime=ctypes.WinDLL(str(folder/'clang_rt.asan_dynamic-x86_64.dll'))
            path=folder/'_human_eye_kernels.pyd'
            spec=importlib.util.spec_from_file_location('_human_eye_kernels',path)
            ext=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(ext)
            with patch.object(nk,'backend',return_value=ext):
                result=dict(geometry=geometry(),pixels=pixels(),instrumented_image=sha(path))
            save(args.root/'ASAN.json',result)
    else:
        save(args.root/'PIXEL_MEMORY.json',allocations())
