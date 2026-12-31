"""Sample repair photos for Extension 04 tests and the demo (drawn, not real people or places).

road(seed, repaired)  a road scene from the same spot: a water-filled pothole, or the same road with a fresh patch
jpeg(img, when, gps)  JPEG bytes with a camera time (local) and GPS position written into the EXIF, like a phone
"""
from __future__ import annotations

import io
import random

from PIL import Image, ImageDraw, ImageFilter
from PIL.TiffImagePlugin import IFDRational

DEGLOOR = (18.5512, 77.5833)
MAHUR = (19.8500, 77.9200)  # another taluka, about 150 km away


def road(seed: int, repaired: bool = False, size: tuple[int, int] = (1024, 768)) -> Image.Image:
    w, h = size
    rnd = random.Random(seed)  # noqa: S311 - drawing only
    img = Image.new("RGB", size, (150, 190, 230))  # sky
    d = ImageDraw.Draw(img)
    d.rectangle((0, int(h * 0.30), w, int(h * 0.42)), fill=(70, 130, 60))  # trees / field
    for _ in range(25):
        x = rnd.randrange(w)
        d.ellipse((x - 30, int(h * 0.26), x + 30, int(h * 0.38)), fill=(40 + rnd.randrange(40), 100, 40))
    d.polygon([(0, h), (w, h), (int(w * 0.62), int(h * 0.42)), (int(w * 0.38), int(h * 0.42))], fill=(95, 95, 98))
    noise = Image.effect_noise(size, 18).convert("RGB")
    img = Image.blend(img, noise, 0.12)
    d = ImageDraw.Draw(img)
    for i in range(6):  # dashed centre line
        y0 = int(h * 0.45) + i * int(h * 0.09)
        d.polygon([(w // 2 - 4 - i, y0), (w // 2 + 4 + i, y0), (w // 2 + 6 + i, y0 + 30), (w // 2 - 6 - i, y0 + 30)],
                  fill=(235, 225, 120))
    cx, cy = int(w * 0.36), int(h * 0.78)
    if repaired:
        d.rectangle((cx - 130, cy - 55, cx + 130, cy + 55), fill=(45, 45, 48))  # fresh asphalt patch
        d.rectangle((cx - 130, cy - 55, cx + 130, cy + 55), outline=(70, 70, 70), width=4)
    else:
        pts = [(cx + int(110 * rnd.uniform(0.7, 1.1) * c), cy + int(45 * rnd.uniform(0.7, 1.1) * s))
               for c, s in ((1, 0), (0.7, 0.7), (0, 1), (-0.7, 0.7), (-1, 0), (-0.7, -0.7), (0, -1), (0.7, -0.7))]
        d.polygon(pts, fill=(60, 50, 40))
        d.ellipse((cx - 70, cy - 22, cx + 60, cy + 25), fill=(110, 95, 70))  # muddy water
    return img.filter(ImageFilter.SMOOTH)


def _dms(v: float) -> tuple:
    deg = int(v)
    minutes = int((v - deg) * 60)
    sec = round(((v - deg) * 60 - minutes) * 60 * 100)
    return (IFDRational(deg, 1), IFDRational(minutes, 1), IFDRational(sec, 100))


def jpeg(img: Image.Image, when: str | None = None, gps: tuple[float, float] | None = None) -> bytes:
    """when: camera local time "YYYY:MM:DD HH:MM:SS" (India time)."""
    exif = Image.Exif()
    if when:
        exif.get_ifd(0x8769)[36867] = when
    if gps:
        exif.get_ifd(0x8825).update({1: "N", 2: _dms(gps[0]), 3: "E", 4: _dms(gps[1])})
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90, exif=exif.tobytes() if (when or gps) else b"")
    return buf.getvalue()
