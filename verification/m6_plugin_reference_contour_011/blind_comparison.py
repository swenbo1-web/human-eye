"""Prepare neutral matched front-view comparisons from already sealed renders."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from run_engineering import RAW, checked, identity, read, save


def panel(path, size, crop=None):
    with Image.open(path) as original:
        image = original.convert("RGBA")
        if crop is not None:
            image = image.crop(crop)
        image.thumbnail(size, Image.Resampling.LANCZOS)
        background = Image.new("RGBA", size, "#e3e8ee")
        offset = ((size[0] - image.width) // 2, (size[1] - image.height) // 2)
        background.alpha_composite(image, offset)
        return background.convert("RGB")


def main():
    engineering = RAW / "engineering" / "optimized_001" / "RESULT.json"
    record = read(engineering)
    reference = read(checked(read(checked(record["opening"]))["manifest"]))["reference"]
    selected = [read(checked(ref)) for ref in record["slots"]]
    selected = list(reversed([row for row in selected if row["status"] == "local_deviation"]))
    assert len(selected) == 2
    analyses = [read(checked(row["live"]["analysis"])) for row in selected]
    x0, y0, x1, y1 = analyses[0]["focus"]["window"]
    crop = (max(x0 - 75, 0), max(y0 - 25, 0), min(x1 + 54, 1000), min(y1 + 25, 1400))
    assert all(row["focus"]["window"] == [x0, y0, x1, y1] for row in analyses)
    out = RAW / "appearance"
    out.mkdir(exist_ok=False)
    text_font = Path("C:/Windows/Fonts/msyh.ttc")
    small = ImageFont.truetype(str(text_font), 22)
    regular = ImageFont.truetype(str(text_font), 29)
    title = ImageFont.truetype(str(text_font), 37)
    sheet = Image.new("RGB", (1336, 1220), "#f6f8fa")
    draw = ImageDraw.Draw(sheet)
    draw.text((32, 16), "肩袖轮廓对照", font=title, fill="#152a3a")
    draw.text((33, 69), "同一正交机位 · 局部等比例", font=small, fill="#42596a")
    x_values = (32, 462, 892)
    for x, label in zip(x_values, ("全身参照", "修改前", "保存后独立重开"), strict=True):
        draw.text((x, 111), label, font=regular, fill="#152a3a")
    rows = []
    for index, case in enumerate(selected, 1):
        images = [reference, case["before"]["front"], case["after"]["front"]]
        if index == 1:
            for x, ref in zip(x_values, images, strict=True):
                sheet.paste(panel(checked(ref), (412, 510)), (x, 156))
        y = 730 if index == 1 else 970
        draw.text((32, y - 35), f"样本 {index:02d} · 同位置放大", font=small, fill="#152a3a")
        for x, ref in zip(x_values, images, strict=True):
            sheet.paste(panel(checked(ref), (412, 208), crop), (x, y))
        rows.append({"appearance_label": f"{index:02d}", "input": case["input"],
                     "saved": case["live"]["saved"], "images_in_order": images})
    path = out / "COMPARISON.png"
    sheet.save(path, optimize=True)
    print(save(out / "PRIVATE_MAPPING.json", {"sheet": identity(path), "matched_crop_xyxy": crop, "cases": rows}))


if __name__ == "__main__":
    main()
