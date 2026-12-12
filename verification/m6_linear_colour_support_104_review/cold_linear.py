"""Run the independent Blender open, switch and render checks on packed Linear sources."""
from hashlib import sha256
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent.parent / "m6_skin_appearance_layer_094_review"))
import cold


def linear(node, tmp):
    assert node.type=="TEX_IMAGE" and not node.mute
    assert node.interpolation=="Linear" and node.projection=="FLAT" and node.extension=="CLIP"
    incoming, = node.inputs["Vector"].links
    uv = incoming.from_node
    assert uv.type=="UVMAP" and not uv.from_instancer and not uv.mute and uv.uv_map=="Published colour UV"
    assert incoming.is_valid and not incoming.is_muted
    image = node.image
    assert image.colorspace_settings.name=="sRGB" and image.alpha_mode=="STRAIGHT"
    assert not image.is_dirty and len(image.packed_files)==1
    data = bytes(image.packed_file.data)
    key = sha256(data).hexdigest()
    p = tmp/(key+".png")
    if not p.exists():
        p.write_bytes(data)
    assert p.read_bytes()==data
    return key


cold.packed = linear
cold.main()
