"""Extension 04: compare an officer's AFTER photo with the complaint and the BEFORE photo (pure, unit-tested).

Every finding goes in one of three lists the officer sees:
  matched     what fits (time after the complaint, same place as the before photo, inside the taluka ...)
  suspicious  what looks wrong (the same photo used before, a cropped copy, a different place, an impossible time)
  uncertain   what cannot be told (no time or GPS in the photo, unclear image, AI not sure or not available).
              Missing data is a reason to ask for more evidence, never proof that someone cheated.
Verdict: PLAUSIBLE only when nothing is suspicious or uncertain; otherwise NEEDS_REVIEW (a person decides).
Even PLAUSIBLE is not proof: an AI / rule assessment alone never proves that a repair happened.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.evidence.images import changed_cells, distance, km_between

SAME_PHOTO_BITS = 6      # dHash bits apart: the same picture (re-saved, resized, recompressed) ...
SAME_PHOTO_CELLS = 3     # ... and at most this many of 256 grey cells clearly different (a repair changes more)
CROP_BITS = 6            # dHash vs a stored crop hash: a cropped copy
TALUKA_KM = 35           # further than this from the taluka centre: a different location
SAME_PLACE_KM = 0.5
CLOCK_SLACK = timedelta(minutes=15)


@dataclass
class Photo:
    id: int
    grievance_id: str
    kind: str  # BEFORE | AFTER
    dhash: str
    crop_hashes: list[str]
    taken_at: datetime | None
    lat: float | None
    lng: float | None
    uploaded_at: datetime
    unclear: list[str] = field(default_factory=list)
    tiny: str = ""


@dataclass
class Assessment:
    verdict: str
    matched: list[str]
    suspicious: list[str]
    uncertain: list[str]


def _copy_of(p: Photo, other: Photo) -> str | None:
    if distance(p.dhash, other.dhash) <= SAME_PHOTO_BITS and changed_cells(p.tiny, other.tiny) <= SAME_PHOTO_CELLS:
        return "same"
    if any(distance(p.dhash, c) <= CROP_BITS for c in other.crop_hashes) or \
            any(distance(other.dhash, c) <= CROP_BITS for c in p.crop_hashes):
        return "crop"
    return None


def _label(p: Photo) -> str:
    return f"{p.kind.lower()} photo #{p.id} of {p.grievance_id}"


def assess(after: Photo, befores: list[Photo], others: list[Photo], *, complaint_at: datetime,
           taluka_centre: tuple[float, float] | None, ai: dict | None) -> Assessment:
    matched: list[str] = []
    suspicious: list[str] = []
    uncertain: list[str] = []

    # 1. reused or cropped photograph
    for b in befores:
        kind = _copy_of(after, b)
        if kind == "same":
            suspicious.append(f"The after photo is the same picture as the before photo #{b.id}.")
        elif kind == "crop":
            suspicious.append(f"The after photo looks like a cropped copy of the before photo #{b.id}.")
    for o in others:
        kind = _copy_of(after, o)
        if kind:
            suspicious.append(("The same photo was already used as " if kind == "same" else
                               "This looks like a cropped copy of ") + f"{_label(o)}.")
    if not any("same picture" in s or "already used" in s or "cropped" in s for s in suspicious):
        matched.append("Not a copy or crop of any earlier photo in the system.")

    # 2. time
    if after.taken_at is None:
        uncertain.append("The after photo has no time stamp, so when it was taken is unknown. Ask for another "
                         "photo or a site visit (this alone does not mean cheating).")
    elif after.taken_at < complaint_at - CLOCK_SLACK:
        suspicious.append(f"The after photo was taken on {after.taken_at:%d %b %Y %H:%M}, before the complaint was "
                          f"filed ({complaint_at:%d %b %Y %H:%M}).")
    elif after.taken_at > after.uploaded_at + CLOCK_SLACK:
        suspicious.append("The after photo's time is later than its upload time (camera clock or edited data).")
    else:
        matched.append(f"Taken on {after.taken_at:%d %b %Y %H:%M}, after the complaint was filed.")
        timed = [b for b in befores if b.taken_at]
        if timed and any(after.taken_at < b.taken_at for b in timed):
            suspicious.append("The after photo was taken earlier than the before photo.")

    # 3. place
    if after.lat is None or after.lng is None:
        uncertain.append("The after photo has no GPS position, so the place cannot be checked from the photo.")
    else:
        if taluka_centre:
            km = km_between(after.lat, after.lng, *taluka_centre)
            (suspicious if km > TALUKA_KM else matched).append(
                f"Taken about {km:.0f} km from the complaint's taluka centre"
                + (" - a different location." if km > TALUKA_KM else " (inside the taluka)."))
        located = [b for b in befores if b.lat is not None and b.lng is not None]
        for b in located:
            km = km_between(after.lat, after.lng, b.lat, b.lng)
            if km <= SAME_PLACE_KM:
                matched.append(f"Same place as the before photo #{b.id} (about {km * 1000:.0f} m apart).")
            else:
                suspicious.append(f"About {km:.1f} km from where the before photo #{b.id} was taken.")
    if not befores:
        uncertain.append("There is no before photo to compare with.")

    # 4. image quality
    if after.unclear:
        uncertain.append("The after photo is unclear: " + ", ".join(after.unclear) + ".")

    # 5. small vision AI (gemma3:4b): what appears to have changed; never proof
    if ai is None:
        uncertain.append("The AI picture check was not available; a person should look at the photos.")
    else:
        change = ai.get("what_changed") or ""
        fixed, place = ai.get("problem_fixed_after"), ai.get("same_place")
        line = f"AI (please check): before - {ai.get('before_shows', '?')}; after - {ai.get('after_shows', '?')}."
        if fixed == "yes" and place != "no":
            matched.append(line + (f" {change}" if change else ""))
        elif fixed == "no" or place == "no":
            suspicious.append(line + " The AI thinks the problem is " +
                              ("still visible." if fixed == "no" else "shown in a different place."))
        else:
            uncertain.append(line + " The AI is not sure whether it was repaired.")

    verdict = "PLAUSIBLE" if not suspicious and not uncertain else "NEEDS_REVIEW"
    return Assessment(verdict, matched, suspicious, uncertain)
