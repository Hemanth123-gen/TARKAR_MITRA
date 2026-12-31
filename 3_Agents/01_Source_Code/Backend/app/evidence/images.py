"""Extension 04: safe photo handling (pure functions, unit-tested).

load()      strict decode: JPEG / PNG / WebP only, size and pixel limits (decompression-bomb safe), real image check
metadata()  the time and GPS position stored inside the photo (read BEFORE they are removed)
clean()     re-encoded JPEG for display and storage: upright, max 1600 px, no EXIF / GPS / maker data
dhash()     64-bit perceptual hash: near-identical pictures have hashes a few bits apart, even after re-saving
crop_hashes() hashes of typical crops, so a cropped copy of an earlier photo can be recognised
clarity()   very dark / very bright / blurred / tiny images are "unclear" (a reason to ask for more evidence)
"""
from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

MAX_BYTES = 6 * 1024 * 1024
MAX_PIXELS = 40_000_000
MIN_SIDE, MAX_SIDE = 64, 12_000
FORMATS = {"JPEG", "PNG", "WEBP"}
SHOW_SIDE = 1600
IST = timezone(timedelta(hours=5, minutes=30))  # phone cameras store local time without a zone
CROP_SCALES = (0.9, 0.8, 0.7, 0.6)

Image.MAX_IMAGE_PIXELS = MAX_PIXELS  # Pillow raises DecompressionBombError above twice this


class BadImage(ValueError):
    """The upload is not an acceptable photo (reason in the message, safe to show)."""


@dataclass
class PhotoMeta:
    taken_at: datetime | None
    lat: float | None
    lng: float | None
    had_exif: bool


def load(data: bytes) -> Image.Image:
    if not data:
        raise BadImage("The file is empty.")
    if len(data) > MAX_BYTES:
        raise BadImage(f"The photo is larger than {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        # formats=: only these decoders ever run (no TIFF, so no mode-I images: CVE-2026-137940 is unreachable;
        # ImageMath is never used either)
        with Image.open(io.BytesIO(data), formats=sorted(FORMATS)) as probe:
            fmt = probe.format
            probe.verify()  # structure check without decoding everything
        img = Image.open(io.BytesIO(data), formats=sorted(FORMATS))
        img.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError, ValueError) as exc:
        raise BadImage("This is not a readable photo (JPEG, PNG or WebP).") from exc
    if fmt not in FORMATS:
        raise BadImage("Only JPEG, PNG or WebP photos are accepted.")
    w, h = img.size
    if min(w, h) < MIN_SIDE or max(w, h) > MAX_SIDE or w * h > MAX_PIXELS:
        raise BadImage("The photo is too small or too large.")
    return img


def _ratio(v) -> float:
    return float(v[0]) / float(v[1]) if isinstance(v, tuple) else float(v)


def _degrees(dms, ref) -> float | None:
    try:
        d, m, s = (_ratio(x) for x in dms)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    val = d + m / 60 + s / 3600
    return -val if ref in ("S", "W", b"S", b"W") else val


def metadata(img: Image.Image) -> PhotoMeta:
    exif = img.getexif()
    if not exif:
        return PhotoMeta(None, None, None, False)
    raw = exif.get_ifd(0x8769).get(36867) or exif.get(306)  # DateTimeOriginal, else DateTime
    taken = None
    if isinstance(raw, str):
        try:
            taken = datetime.strptime(raw.strip()[:19], "%Y:%m:%d %H:%M:%S").replace(tzinfo=IST)
        except ValueError:
            taken = None
    gps = exif.get_ifd(0x8825)
    lat = _degrees(gps.get(2), gps.get(1)) if gps.get(2) else None
    lng = _degrees(gps.get(4), gps.get(3)) if gps.get(4) else None
    if lat is not None and not -90 <= lat <= 90 or lng is not None and not -180 <= lng <= 180:
        lat = lng = None
    return PhotoMeta(taken, lat, lng, True)


def upright(img: Image.Image) -> Image.Image:
    return ImageOps.exif_transpose(img).convert("RGB")


def clean(img: Image.Image) -> bytes:
    """Upright RGB JPEG, longest side <= 1600 px. A new image object carries no EXIF, GPS or maker notes."""
    out = upright(img)
    out.thumbnail((SHOW_SIDE, SHOW_SIDE), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    Image.frombytes("RGB", out.size, out.tobytes()).save(buf, "JPEG", quality=85, optimize=True)
    return buf.getvalue()


def dhash(img: Image.Image) -> str:
    g = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.tobytes())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def tiny(img: Image.Image) -> str:
    """16 x 16 grey thumbnail (hex). Two photos are the same picture only if almost every cell matches."""
    return img.convert("L").resize((16, 16), Image.Resampling.LANCZOS).tobytes().hex()


def changed_cells(a: str, b: str, step: int = 30) -> int:
    """How many of the 256 cells differ clearly (a repair changes a patch; re-saving a copy changes ~none)."""
    if not a or not b or len(a) != len(b):
        return 256
    x, y = bytes.fromhex(a), bytes.fromhex(b)
    return sum(abs(p - q) > step for p, q in zip(x, y, strict=True))


def crop_hashes(img: Image.Image) -> list[str]:
    w, h = img.size
    out = []
    for s in CROP_SCALES:
        cw, ch = int(w * s), int(h * s)
        for x, y in (((w - cw) // 2, (h - ch) // 2), (0, 0), (w - cw, 0), (0, h - ch), (w - cw, h - ch)):
            out.append(dhash(img.crop((x, y, x + cw, y + ch))))
    return out


def distance(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def clarity(img: Image.Image) -> list[str]:
    """Reasons the photo is unclear ([] = clear enough)."""
    g = img.convert("L")
    g.thumbnail((512, 512))
    reasons = []
    if min(img.size) < 320:
        reasons.append("the photo is very small")
    mean = ImageStat.Stat(g).mean[0]
    if mean < 30:
        reasons.append("the photo is very dark")
    elif mean > 235:
        reasons.append("the photo is very bright / washed out")
    if ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).stddev[0] < 6:
        reasons.append("the photo looks blurred or has almost no detail")
    return reasons


def km_between(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))
