"""Extension 04: photo limits, EXIF read + strip, reused / cropped copies, time and place checks (pure)."""
import io
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image
from tests.support.sample_photos import jpeg as sample_jpeg
from tests.support.sample_photos import road

from app.evidence import checks, images

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)
DEGLOOR = (18.55, 77.58)


def scene(seed: int, size=(800, 600)) -> Image.Image:
    return road(seed, size=size)


def jpeg(img: Image.Image, *, when: str | None = None, gps: tuple[float, float] | None = None) -> bytes:
    return sample_jpeg(img, when, gps)


def test_limits_and_non_images_are_refused():
    with pytest.raises(images.BadImage):
        images.load(b"")
    with pytest.raises(images.BadImage):
        images.load(b"%PDF-1.4 not a photo" * 10)
    with pytest.raises(images.BadImage):
        images.load(jpeg(scene(1, (40, 40))))  # too small
    with pytest.raises(images.BadImage):
        images.load(b"x" * (images.MAX_BYTES + 1))
    gif = io.BytesIO()
    scene(1).save(gif, "GIF")
    with pytest.raises(images.BadImage):
        images.load(gif.getvalue())


def test_time_and_gps_are_read_then_removed_from_the_stored_copy():
    img = images.load(jpeg(scene(2), when="2026:12:30 10:15:00", gps=(18.5512, 77.5833)))
    meta = images.metadata(img)
    assert meta.had_exif and meta.taken_at.hour == 10 and abs(meta.lat - 18.5512) < 1e-3
    cleaned = Image.open(io.BytesIO(images.clean(img)))
    assert not cleaned.getexif()  # no EXIF, no GPS in what is stored and shown


def test_same_photo_resaved_and_cropped_copy_are_recognised_different_scene_is_not():
    a = images.upright(images.load(jpeg(scene(3))))
    resaved = images.upright(images.load(jpeg(a.resize((640, 480)))))
    crop = a.crop((80, 60, 720, 540))  # 80% centre crop
    other = images.upright(images.load(jpeg(scene(4))))
    assert images.distance(images.dhash(a), images.dhash(resaved)) <= checks.SAME_PHOTO_BITS
    assert min(images.distance(images.dhash(crop), h) for h in images.crop_hashes(a)) <= checks.CROP_BITS
    assert images.distance(images.dhash(a), images.dhash(other)) > checks.SAME_PHOTO_BITS
    assert min(images.distance(images.dhash(other), h) for h in images.crop_hashes(a)) > checks.CROP_BITS


def test_unclear_photos():
    dark = Image.new("RGB", (800, 600), (5, 5, 5))
    assert "the photo is very dark" in images.clarity(dark)
    assert images.clarity(scene(5)) == []


def photo(pid, kind, img, *, gid="GRV-1", taken=None, gps=None):
    return checks.Photo(pid, gid, kind, images.dhash(img), images.crop_hashes(img), taken,
                        gps[0] if gps else None, gps[1] if gps else None, NOW, images.clarity(img), images.tiny(img))


def test_real_before_and_after_of_one_spot_are_not_called_the_same_picture():
    before, after = road(21), road(21, repaired=True)
    r = checks.assess(photo(2, "AFTER", after, taken=NOW - timedelta(hours=1), gps=(18.5512, 77.5833)),
                      [photo(1, "BEFORE", before, taken=NOW - timedelta(days=1), gps=(18.5512, 77.5833))], [],
                      complaint_at=NOW - timedelta(days=2), taluka_centre=DEGLOOR, ai=AI_OK)
    assert not r.suspicious, r.suspicious


AI_OK = {"before_shows": "a pothole", "after_shows": "smooth road", "problem_fixed_after": "yes",
         "same_place": "yes", "what_changed": "The pothole was filled."}


def test_plausible_repair():
    before = photo(1, "BEFORE", scene(6), taken=NOW - timedelta(days=2), gps=(18.5510, 77.5830))
    after = photo(2, "AFTER", scene(7), taken=NOW - timedelta(hours=1), gps=(18.5512, 77.5833))
    r = checks.assess(after, [before], [], complaint_at=NOW - timedelta(days=3), taluka_centre=DEGLOOR, ai=AI_OK)
    assert r.verdict == "PLAUSIBLE" and not r.suspicious and not r.uncertain
    assert any("Same place" in m for m in r.matched) and any("AI" in m for m in r.matched)


def test_reused_photo_from_another_case_needs_review():
    old = photo(9, "AFTER", scene(8), gid="GRV-9")
    before = photo(1, "BEFORE", scene(6), taken=NOW - timedelta(days=2), gps=(18.5510, 77.5830))
    after = photo(2, "AFTER", scene(8), taken=NOW - timedelta(hours=1), gps=(18.5512, 77.5833))
    r = checks.assess(after, [before], [old], complaint_at=NOW - timedelta(days=3), taluka_centre=DEGLOOR, ai=AI_OK)
    assert r.verdict == "NEEDS_REVIEW" and any("already used" in s and "GRV-9" in s for s in r.suspicious)


def test_after_equal_to_before_old_time_and_far_place_are_suspicious():
    img = scene(10)
    before = photo(1, "BEFORE", img, gps=DEGLOOR)
    after = photo(2, "AFTER", img, taken=NOW - timedelta(days=10), gps=(19.85, 77.92))  # Mahur, ~150 km
    r = checks.assess(after, [before], [], complaint_at=NOW - timedelta(days=3), taluka_centre=DEGLOOR, ai=None)
    text = " ".join(r.suspicious)
    assert "same picture as the before photo" in text and "before the complaint" in text
    assert "different location" in text and r.verdict == "NEEDS_REVIEW"


def test_missing_time_and_gps_is_uncertain_not_cheating():
    before = photo(1, "BEFORE", scene(11))
    after = photo(2, "AFTER", scene(12))
    r = checks.assess(after, [before], [], complaint_at=NOW - timedelta(days=1), taluka_centre=DEGLOOR, ai=None)
    assert r.verdict == "NEEDS_REVIEW" and not r.suspicious
    assert any("no time stamp" in u for u in r.uncertain) and any("no GPS" in u for u in r.uncertain)
    assert any("does not mean cheating" in u for u in r.uncertain)
