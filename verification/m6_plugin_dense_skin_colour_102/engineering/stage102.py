"""Bind independent controls, Lee and an over-limit decoder fixture outside the production tree."""
from PIL import Image
from ordinary102 import ROOT, ENG, PUBLIC, AUX, CONTROLS, BOX
from stock102 import legacy, old, read, put, pin, ensure


def stage():
    source = read(PUBLIC)["cases"]
    source.update(read(CONTROLS)["cases"])
    ensure(len(source['texture']['writable_faces'])==175, 'Unexpected grant')
    controls = read(legacy.PUBLIC)
    lee = {k:old.old.copy_registration(controls['cases'][k], AUX.parent / 'lee' / k)
           for k in ('texture','healthy')}
    width = AUX.parent/'invalid-width.png'
    if not width.exists():
        # This synthetic negative is never a restoration reference. The actual private
        # mesh, source, permission and photograph registration are left in place.
        with width.open("xb") as stream:
            Image.new("RGBA", (4097,1),(0,0,0,255)).save(stream,format="PNG")
    with Image.open(width) as im:
        ensure(im.size==(4097,1), "Wrong decoder fixture")
    data = {'cases':source, 'lee':lee, 'box':BOX, 'lee_box':controls['boxes']['full'],
            'over_limit_negative_only':pin(width), 'inputs':[pin(PUBLIC),pin(CONTROLS),pin(legacy.PUBLIC)]}
    if not AUX.exists():
        put(AUX,data)
    ensure(data==read(AUX),"Original case registry differs")
    return pin(AUX)


if __name__=='__main__':
    print(stage())
