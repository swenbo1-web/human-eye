"""Accessors for this experiment's pinned private sources and fully evaluated steps."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import loaded,verify,pin,read,need
import scope_shift as shift
import cross_measure
import intake
import stroke_run
import bench


def index(root):
    base=read(root/'face01/MEASURED.json')['sites']
    test=read(root/'challenge/recovery01/results/PREDICTIONS.json')['sites']
    return {**base,**{k:v for k,v in test.items() if loaded(v)['status']=='checked'}}


def indices(root):
    sources=[pin(root/'face01/MEASURED.json'),pin(root/'challenge/recovery01/results/PREDICTIONS.json'),
        pin(root/'shift01/SUPPLEMENT.json')]
    fresh=[pin(root/'crossover'/('numerical_'+tag)/'REPORT.json') for tag in ('01_01','02_14','15_31')]
    return dict(original=sources,crossed=fresh)


def new_rows(root):
    after={}
    for d in indices(root)['crossed']:
        piece=loaded(d)
        need(loaded(piece['inputs'])['source']==pin(root/'crossover/LOCK.json'))
        for k,v in piece['cases'].items():
            need(k not in after)
            after[k]=v
    need(len(after)==len(index(root))==31 and set(after)==set(index(root)))
    return after


def source(root,k):
    if k[0]=='J':
        raw=loaded(read(root/'challenge/recovery01/results/PREDICTIONS.json')['sites'][k])
        return raw['prior'],raw['post'],raw['source']
    _,panel,entry,base=shift.study_rows(root,k)
    return panel["plans"]["base"],base,entry['measurement']


def on_file(root,k,arm='base'):
    if arm=='base':
        prior,post,_=source(root,k)
    else:
        if arm in ('split','smooth'):
            _,panel,entry,base=shift.study_rows(root,k)
            prior=panel["plans"][arm]
            post=loaded(read(root/'shift01/SUPPLEMENT.json')['cases'][k])[arm]
        else:
            item=loaded(new_rows(root)[k])
            prior=item['alternates'][arm]
            need(prior['status']=='checked')
            post=prior['post']
    return prior,post


def retrieve(root,k,arm='base'):
    prior,post=on_file(root,k,arm)
    old=cross_measure.measured(k,root)
    at=cross_measure.active_points(old)[2]
    j=stroke_run.load_problem(loaded(prior['request']),loaded(prior['input']),at)
    need(post['collision']['ok'])
    return j,shift.read_keys(post,j),post['D']


def current(root,k):
    from human_eye_plugin.reference_snapshot import open_snapshot
    _,_,receipt=source(root,k)
    slot=loaded(receipt)
    info,snap=intake.inspect(cross_measure.measured(k,root),slot["receipts"]["base"])
    surf,points=open_snapshot(**snap)
    return surf


def targets(root,k):
    fresh=loaded(new_rows(root)[k])
    need(fresh['profiles_equal'] and fresh['cameras_equal'] and fresh['current_native_equal'] and fresh['pixels_equal'])
    initial=fresh['prior']
    report={initial:'base'}
    for code,status in fresh['alternates'].items():
        if status["status"]=='checked':
            report[code]=code
    return report
