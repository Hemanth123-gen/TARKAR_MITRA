"""Extension 06: recurring hotspots and possible root causes. Plain rules, every claim cites case IDs and dates.

Area = same taluka + same locality (as written in the complaint; compared without case / extra spaces).

Step 1, several reports of ONE incident: reports of the same problem in the same area filed within DUPLICATE_HOURS
        (72 h, the duplicate window) of the incident's first report are one incident, however many people reported it.
Step 2, a RECURRING problem: a NEW incident of the same problem in the same area that starts at least MIN_GAP_DAYS
        after an earlier incident AND after that earlier incident was repaired (resolved / closed). Only then does
        the problem "come back after a repair". Many reports of one incident are never called recurring.
Step 3, possible root cause: related problems in the same area (e.g. pipeline leaks + road damage) are linked with a
        hint ("a damaged pipe under the road"). It is a hypothesis for an officer, never a finding.

Each hotspot proposes a PREVENTIVE INSPECTION that an officer must accept or dismiss (nothing is done automatically).
Sensitive categories are never analysed here. Sources: live complaints and the 800 official history cases.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

DUPLICATE_HOURS = 72
MIN_GAP_DAYS = 30
LOOKBACK_DAYS = 730

# related problems that often share one physical cause (category IDs from the official Category Master)
FAMILIES: list[tuple[set[str], str, str]] = [
    ({"C003", "C001"}, "Pipeline leaks and road damage in the same place: a damaged water pipe under the road may be "
                       "washing out the road surface.", "Inspect the water pipe under the road (pressure / leak test) "
                       "before the next road repair"),
    ({"C003", "C004", "C005"}, "Leaks, irregular supply and water-quality complaints together may point to one damaged "
                               "section of the water network.", "Inspect the local water network section (leak, "
                               "pressure and contamination check)"),
    ({"C008", "C001", "C027"}, "Blocked drains, road damage and local flooding together may mean the drain cannot "
                               "carry the water and it damages the road.",
     "Inspect the drain line and its outlet before the monsoon"),
    ({"C009", "C010"}, "Repeated streetlight faults and exposed wires may point to a faulty cable or feeder.",
     "Inspect the street-lighting cable and feeder"),
]
SINGLE_ACTION = "Preventive inspection of the {problem} in {place} to find why it keeps coming back"
REPAIRED = {"RESOLVED", "CLOSED", "Resolved", "Closed"}


@dataclass
class Case:
    case_id: str
    category_id: str
    problem: str
    taluka: str
    locality: str
    reported: datetime
    repaired: datetime | None
    status: str
    source: str  # "live" | "history"


@dataclass
class Incident:
    category_id: str
    problem: str
    cases: list[Case] = field(default_factory=list)

    @property
    def start(self) -> datetime:
        return self.cases[0].reported

    @property
    def repaired(self) -> datetime | None:
        done = [c.repaired for c in self.cases if c.repaired]
        return max(done) if done else None

    def out(self) -> dict:
        return {"category_id": self.category_id, "problem": self.problem, "reports": len(self.cases),
                "first_reported": self.start.date().isoformat(),
                "repaired": self.repaired.date().isoformat() if self.repaired else None,
                "case_ids": [c.case_id for c in self.cases]}


def area_key(taluka: str, locality: str) -> tuple[str, str]:
    return taluka.strip(), re.sub(r"\s+", " ", (locality or "").strip().lower())


def incidents(cases: list[Case]) -> list[Incident]:
    """Step 1 (pure): reports of one problem in one area within DUPLICATE_HOURS of the first report = one incident."""
    out: list[Incident] = []
    by_problem: dict[str, list[Case]] = defaultdict(list)
    for c in cases:
        by_problem[c.category_id].append(c)
    for cat, rows in by_problem.items():
        current: Incident | None = None
        for c in sorted(rows, key=lambda r: r.reported):
            if current and c.reported - current.start <= timedelta(hours=DUPLICATE_HOURS):
                current.cases.append(c)
            else:
                current = Incident(cat, c.problem, [c])
                out.append(current)
    return sorted(out, key=lambda i: i.start)


def recurrences(found: list[Incident]) -> list[tuple[Incident, Incident]]:
    """Step 2 (pure): (earlier, later) pairs where the same problem came back after the earlier one was repaired."""
    pairs = []
    by_problem: dict[str, list[Incident]] = defaultdict(list)
    for i in found:
        by_problem[i.category_id].append(i)
    for rows in by_problem.values():
        for earlier, later in zip(rows, rows[1:], strict=False):
            fixed = earlier.repaired
            if fixed and later.start > fixed and later.start - earlier.start >= timedelta(days=MIN_GAP_DAYS):
                pairs.append((earlier, later))
    return pairs


def _groups(recurring_categories: set[str]) -> list[set[str]]:
    """Recurring problems of one area: related ones (same family) form one hotspot, unrelated ones stay separate."""
    groups: list[set[str]] = [{c} for c in sorted(recurring_categories)]
    merged = True
    while merged:
        merged = False
        for a in range(len(groups)):
            for b in range(a + 1, len(groups)):
                if any(fam & groups[a] and fam & groups[b] for fam, _, _ in FAMILIES):
                    groups[a] |= groups.pop(b)
                    merged = True
                    break
            if merged:
                break
    return groups


def _hotspot(taluka: str, place: str, found: list[Incident], pairs: list[tuple[Incident, Incident]],
             problems: set[str]) -> dict:
    mine = [(b, later) for b, later in pairs if b.category_id in problems]
    involved = {i.category_id for i in found}
    links = [(hint, action) for fam, hint, action in FAMILIES if fam & problems and len(fam & involved) >= 2]
    family = set().union(*[fam for fam, _, _ in FAMILIES if fam & problems]) if links else set()
    chain = sorted({id(i): i for pair in mine for i in pair}.values(), key=lambda i: i.start)
    related = [i.out() for i in found if i.category_id in family - problems]
    n_back = len(mine)
    name = chain[0].problem.lower()
    return {
        "key": hashlib.sha256(f"{taluka}|{place.lower()}|{','.join(sorted(problems))}".encode()).hexdigest()[:16],
        "place": place, "taluka": taluka, "problems": sorted(problems),
        "came_back": n_back, "strength": "stronger" if n_back >= 2 else "weak",
        "incidents": [i.out() for i in chain], "related_incidents": related,
        "evidence": [f"{b.problem} came back on {later.start:%d %b %Y} ({', '.join(c.case_id for c in later.cases)}) "
                     f"after the repair on {b.repaired:%d %b %Y} of the incident first reported on "
                     f"{b.start:%d %b %Y} ({', '.join(c.case_id for c in b.cases)})" for b, later in mine],
        "possible_cause": links[0][0] if links else (
            f"The same {name} returned after a repair; the repair may not have fixed the cause."),
        "uncertainty": [
            f"Based on {len(chain)} incidents and {sum(len(i.cases) for i in chain)} reports only"
            + (" (two incidents can still be chance)." if n_back < 2 else "."),
            "The locality is as written by citizens; one name can cover a large area, so these may be different "
            "spots.",
            "A recorded repair date says the case was closed, not what was repaired or how well.",
            "No field inspection has confirmed a cause yet.",
        ],
        "proposed_action": links[0][1] if links else SINGLE_ACTION.format(problem=name, place=place),
    }


def analyse(cases: list[Case], now: datetime) -> dict:
    """Group by area, then incidents, recurrences and possible links. Returns recurring hotspots and, for contrast,
    areas where many reports were only ONE incident."""
    since = now - timedelta(days=LOOKBACK_DAYS)
    areas: dict[tuple[str, str], list[Case]] = defaultdict(list)
    for c in cases:
        if c.reported >= since and c.locality.strip():
            areas[area_key(c.taluka, c.locality)].append(c)
    recurring, single = [], []
    for (taluka, _), rows in areas.items():
        place = f"{rows[0].locality.strip()}, {taluka}"
        found = incidents(rows)
        pairs = recurrences(found)
        again = {b.category_id for b, _ in pairs}
        for i in found:
            if len(i.cases) >= 2 and i.category_id not in again:
                single.append({"place": place, "taluka": taluka, "incident": i.out(),
                               "why_not_recurring": f"{len(i.cases)} reports within {DUPLICATE_HOURS} hours of the "
                                                    "first one describe one incident, not a problem that came back "
                                                    "after a repair."})
        recurring += [_hotspot(taluka, place, found, pairs, group) for group in _groups(again)]
    recurring.sort(key=lambda r: (-r["came_back"], -len(r["incidents"]), r["place"]))
    single.sort(key=lambda s: (-s["incident"]["reports"], s["place"]))
    return {"as_of": now, "rules": {"one_incident_within_hours": DUPLICATE_HOURS, "min_gap_days": MIN_GAP_DAYS,
                                    "lookback_days": LOOKBACK_DAYS},
            "recurring": recurring, "one_incident_many_reports": single[:20]}
