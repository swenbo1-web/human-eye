"""Freeze stock capture geometry and order independently of transient session tokens."""
from hashlib import sha256
import json


def projection(capture):
    display=capture['display_snapshot']
    return {'unit':capture['unit'],'source':capture['source'],'coordinate_frame':capture['coordinate_frame'],
            'meshes':capture['meshes'],
            'visibility':[{k:v for k,v in row.items() if k!='instance_id'} for row in display['objects']],
            'view_layer_name':display['view_layer']['name'],'display_status':display['status']}


def geometry_digest(capture):
    data=json.dumps(projection(capture),sort_keys=True,separators=(',',':'),
                    ensure_ascii=True,allow_nan=False).encode('utf-8')
    return sha256(data).hexdigest()


def stock_order(capture):
    return [[row['name'],row['object_id']] for row in capture['meshes']]


def check_source(capture, expected_digest, expected_order):
    if stock_order(capture)!=expected_order or geometry_digest(capture)!=expected_digest:
        raise ValueError('stock_capture_source_rows_or_order_changed')
