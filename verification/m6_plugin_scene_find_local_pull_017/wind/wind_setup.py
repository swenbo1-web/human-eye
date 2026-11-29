"""Common private startup handles the archived viewport's initial sculpt mode."""
from __future__ import annotations

import json


CODE = """
import bpy,hashlib,json,os
import numpy as np
obj,=[o for o in bpy.context.view_layer.objects if o.type=='MESH' and len(o.data.vertices)==28318 and o.visible_get()]
def basis():
    m=obj.data
    pos=np.empty(3*len(m.vertices),np.float32)
    m.vertices.foreach_get('co',pos)
    attr=m.attributes.get('custom_normal')
    normal=b''.join(int(k).to_bytes(2,'little',signed=True) for a in attr.data for k in a.value)
    return hashlib.sha256(pos.tobytes()+normal).hexdigest()
before=obj.mode
initial=basis()
if before!='OBJECT':
    assert bpy.context.view_layer.objects.active==obj and before=='SCULPT'
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
changed=basis()
assert initial==changed and obj.mode=='OBJECT'
print('WIND_OBJECT_MODE='+json.dumps({'pid':os.getpid(),'started_in':before,'ready_mode':obj.mode,
        'source_base_and_custom_normal_sha256':initial,'changed_authored_surface':False}))
"""


def prime_object_mode(owner):
    response = owner.run(CODE, timeout_s=15)
    if response["response"]["status"] != "success":
        raise ValueError("The archived viewport could not enter native object mode without authoring changes")
    facts, = [json.loads(row.partition("=")[2]) for row in response["response"]["result"]["result"].splitlines()
              if row.startswith("WIND_OBJECT_MODE=")]
    if facts["pid"] != owner.pid or facts["ready_mode"] != "OBJECT" or facts["changed_authored_surface"]:
        raise ValueError("Unexpected owned viewport mode or source change")
    return {"facts": facts, "original_native_wire": response}
