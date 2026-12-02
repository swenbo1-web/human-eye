"""Show the source and both actual reopened 041 drafts at native size, on the same camera."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import struct

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
RAW = ROOT / "independent/visual_001"
OUT = ROOT.with_name(ROOT.name + "-REVIEW") / "看稿"
SAMPLES = ("before", "candidate_subtle", "candidate_light")
VIEWS = {"closeup": "眼下高清", "target_angle": "眼周斜侧", "portrait": "全脸"}


def colour_chunks(payload):
    offset = 8
    chunks = {}
    while offset < len(payload):
        size = struct.unpack_from(">I", payload, offset)[0]
        name = payload[offset+4:offset+8]
        if name in (b"sRGB", b"gAMA", b"cHRM", b"iCCP"):
            chunks[name] = payload[offset+8:offset+8+size]
        offset += 12+size
    return chunks


def compose():
    OUT.mkdir(parents=True, exist_ok=True)
    deliveries = json.loads((ROOT / "deliverables/DELIVERABLES.json").read_bytes())["samples"]
    meta = []
    for stage in SAMPLES:
        record = json.loads((RAW / stage / "RENDER.json").read_bytes())
        actual_source = Path(record["source"]["path"])
        assert sha256(actual_source.read_bytes()).hexdigest() == record["source"]["sha256"]
        if stage.startswith("candidate_"):
            dose = stage.split("_")[1]
            assert record["source"]["sha256"] == deliveries[dose]["blend"]["sha256"]
            assert actual_source.read_bytes() == Path(deliveries[dose]["blend"]["path"]).read_bytes()
        meta.append(record)
    receipts = {}
    for role, name in VIEWS.items():
        imgs, source_digests, color, first_camera = [], [], None, None
        for stage, record in zip(SAMPLES, meta, strict=True):
            im = record["images"][role]
            src = Path(im["path"])
            assert src == RAW / stage / (role + ".png")
            data = src.read_bytes()
            source_digests.append(sha256(data).hexdigest())
            assert im["sha256"] == source_digests[-1]
            if color is None:
                color, first_camera = colour_chunks(data), im["camera"]
            assert colour_chunks(data) == color and first_camera == im["camera"]
            with Image.open(BytesIO(data)) as photo:
                assert photo.mode == "RGB"
                imgs.append(photo.copy())
        w, h = imgs[0].size
        assert all(p.size == (w, h) for p in imgs)
        header = 78
        board = Image.new("RGB", (w*3, h+header), "#f1f3f4")
        pen = ImageDraw.Draw(board)
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 36)
        for i, (photo, caption) in enumerate(zip(imgs, ("修前", "轻微档", "轻档"), strict=True)):
            pen.text((i*w+24, 13), caption, font=font, fill="#1d2b32")
            board.paste(photo, (i*w, header))
        info = PngImagePlugin.PngInfo()
        for k, v in color.items():
            info.add(k, v)
        buffer = BytesIO()
        board.save(buffer, format="PNG", pnginfo=info)
        payload = buffer.getvalue()
        file = OUT / (name + ".png")
        if file.exists():
            assert file.read_bytes() == payload
        else:
            with file.open("xb") as f:
                f.write(payload)
        assert colour_chunks(payload) == color
        with Image.open(file) as joined:
            for i, photo in enumerate(imgs):
                assert joined.crop((i*w, header, (i+1)*w, h+header)).tobytes() == photo.tobytes()
        receipts[role] = {"path": file.as_posix(), "sha256": sha256(payload).hexdigest(),
                          "sources": source_digests, "native_panel_dimensions": [w,h],
                          "source_sha256_and_decoded_pixels_verified": True}
    return receipts


if __name__ == "__main__":
    for entry in compose().values():
        print(entry["path"])
