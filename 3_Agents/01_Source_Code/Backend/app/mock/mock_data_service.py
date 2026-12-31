"""Demo-only data: staff accounts and labelled demo tickets (dataset history is never touched).

Run inside the API container:
    python -m app.mock.mock_data_service staff      -> prints new staff credentials ONCE (redirect to a file)
    python -m app.mock.mock_data_service tickets    -> creates demo tickets through the normal Core path
"""
from __future__ import annotations

import asyncio
import secrets
import string
import sys
from datetime import timedelta

from sqlalchemy import func, select

from app.config import get_settings
from app.core.unit_of_work import UnitOfWork
from app.database.connection import dispose_engine, get_sessionmaker
from app.database.models import Department, Grievance, StaffUser
from app.graph import checkpoints
from app.security import passwords
from app.services import confirmation_service as confirmation
from app.services import grievance_service as svc

STAFF = [
    ("officer.water", "Water Supply Duty Officer (Demo)", "OFFICER", "D002"),
    ("officer.sanitation", "Sanitation Duty Officer (Demo)", "OFFICER", "D003"),
    ("officer.pwd", "Public Works Duty Officer (Demo)", "OFFICER", "D001"),
    ("officer.health", "Public Health Duty Officer (Demo)", "OFFICER", "D004"),
    ("officer.electricity", "Electricity Duty Officer (Demo)", "OFFICER", "D005"),
    ("officer.revenue", "Revenue Duty Officer (Demo)", "OFFICER", "D006"),
    ("officer.rural", "Rural Development Duty Officer (Demo)", "OFFICER", "D007"),
    ("officer.municipal", "Municipal Administration Duty Officer (Demo)", "OFFICER", "D008"),
    ("officer.wcd", "Women and Child Development Duty Officer (Demo)", "OFFICER", "D009"),
    ("officer.social", "Social Justice Duty Officer (Demo)", "OFFICER", "D010"),
    ("officer.education", "Education Duty Officer (Demo)", "OFFICER", "D011"),
    ("officer.transport", "Transport Duty Officer (Demo)", "OFFICER", "D012"),
    ("officer.agriculture", "Agriculture Duty Officer (Demo)", "OFFICER", "D013"),
    ("officer.animal", "Animal Husbandry Duty Officer (Demo)", "OFFICER", "D014"),
    ("officer.food", "Food and Civil Supplies Duty Officer (Demo)", "OFFICER", "D015"),
    ("officer.disaster", "Disaster Management Duty Officer (Demo)", "OFFICER", "D019"),
    ("officer.coordination", "District Grievance Coordination Officer (Demo)", "OFFICER", "D020"),
    # Extension 01: the eight specialist cells added by policy update V2 (D021-D028). Created only once an update
    # has added the department (seed_staff skips an account whose department does not exist yet).
    ("officer.roadinspection", "Road Inspection Cell Duty Officer (Demo)", "OFFICER", "D021"),
    ("officer.waterops", "Water Operations Cell Duty Officer (Demo)", "OFFICER", "D022"),
    ("officer.sewer", "Sewer Maintenance Cell Duty Officer (Demo)", "OFFICER", "D023"),
    ("officer.forestry", "Urban Forestry Cell Duty Officer (Demo)", "OFFICER", "D024"),
    ("officer.accessibility", "Accessibility Cell Duty Officer (Demo)", "OFFICER", "D025"),
    ("officer.healthinspection", "Health Inspection Cell Duty Officer (Demo)", "OFFICER", "D026"),
    ("officer.digital", "Digital Services Cell Duty Officer (Demo)", "OFFICER", "D027"),
    ("officer.traffic", "Traffic Engineering Cell Duty Officer (Demo)", "OFFICER", "D028"),
    # D016 police, D017 women support cell, D018 child protection: every category there is sensitive, and only the
    # sensitive-case officer may open those (OPA A-SENSITIVE-OFFICER-ONLY), so this one account covers all three.
    ("officer.sensitive", "Sensitive-Case Officer (Demo)", "SENSITIVE_OFFICER", None),
    ("supervisor", "District Supervisor (Demo)", "SUPERVISOR", None),
    # Extension 07: the level above the supervisor (Collector's office). District-wide view like the supervisor;
    # escalated cases are assigned to this account by escalation.service.LEVEL_OWNER
    ("senior.officer", "Senior Officer, Collector's office (Demo)", "SUPERVISOR", None),
    ("admin", "System Admin (Demo)", "ADMIN", None),
    ("judge.demo", "Judge Demo Account", "SUPERVISOR", None),
]

# Synthetic citizens (fake 99999-xxxxx numbers) and complaints for the 3 demo scenarios.
DEMO_TICKETS = [
    dict(name="Demo Citizen One", mobile="9999900001", language="mr", category_id="C001", taluka="Nanded",
         locality="Vazirabad", complaint_text="Amchya gallit mothe khadde aahet, roj apghat hotat.",
         summary="Large potholes in lane causing daily accidents", severity=3, urgency=3, people_affected=40,
         confidence=0.92, sentiment="negative", age_hours=2),
    dict(name="Demo Citizen Two", mobile="9999900002", language="hi", category_id="C010", taluka="Ardhapur",
         locality="Ardhapur Town", complaint_text="Bijli ka nanga taar school ke paas latak raha hai.",
         summary="Exposed live wire hanging near school", severity=5, urgency=5, people_affected=1,
         vulnerability=True, danger_words=["live wire"], confidence=0.95, sentiment="distressed", age_hours=1),
    dict(name="Demo Citizen Three", mobile="9999900003", language="en", category_id="C004", taluka="Mudkhed",
         locality="Mudkhed Town", complaint_text="No water supply in our ward for the last three days.",
         summary="No water for three days in ward", severity=3, urgency=4, people_affected=200,
         confidence=0.88, sentiment="negative", age_hours=60),
    dict(name="Demo Citizen Four", mobile="9999900004", language="mr", category_id="C008", taluka="Loha",
         locality="Loha Town", complaint_text="Gataar band aahe, rastyavar ghaan pani vahat aahe.",
         summary="Blocked drain overflowing on road", severity=3, urgency=3, people_affected=30,
         confidence=0.62, sentiment="negative", age_hours=5),
]


def _password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(20))


async def seed_staff() -> list[tuple[str, str, str]]:
    created = []
    async with get_sessionmaker()() as db, UnitOfWork(db) as uow:
        for username, display, role, dept in STAFF:
            if await db.scalar(select(StaffUser).where(StaffUser.username == username)):
                continue
            if dept and not await db.get(Department, dept):
                continue  # a specialist cell that no policy update has created yet
            pw = _password()
            user = StaffUser(username=username, display_name=display, role=role, department_id=dept,
                             password_hash=passwords.hash_secret(pw), is_active=True, totp_enabled=False,
                             failed_logins=0)
            db.add(user)
            await db.flush()
            await uow.audit(actor_type="SYSTEM", action="STAFF_CREATED", record_type="staff_user",
                            record_id=str(user.id), summary=f"Demo account {username} ({role}) created")
            created.append((username, role, pw))
    return created


async def seed_tickets() -> list[str]:
    async with get_sessionmaker()() as db:
        if await db.scalar(select(func.count()).select_from(Grievance).where(Grievance.is_demo.is_(True))):
            return []
        await db.rollback()
        ids = []
        for t in DEMO_TICKETS:
            t = dict(t)
            age = timedelta(hours=t.pop("age_hours"))
            result, _ = await confirmation.submit_direct(db, svc.SubmitInput(channel="TEXT", is_demo=True, **t))
            g = result.grievance
            # Labelled demo backdating (relative to "now"), so SLA alerts can be shown live.
            async with UnitOfWork(db) as uow:
                row = await db.get(Grievance, g.grievance_id, populate_existing=True)
                row.created_at, row.sla_due_at = row.created_at - age, row.sla_due_at - age
                await uow.audit(actor_type="SYSTEM", action="DEMO_SEED_BACKDATED", record_type="grievance",
                                record_id=g.grievance_id, summary=f"Demo ticket dated {age} earlier for the SLA demo")
            ids.append(f"{g.grievance_id} {g.status}")
    return ids


async def _main(what: str) -> int:
    if not get_settings().demo_mode:
        print("DEMO_MODE is false; refusing to create demo data", file=sys.stderr)
        return 1
    try:
        if what == "staff":
            for username, role, pw in await seed_staff():
                print(f"{username}\t{role}\t{pw}")
        elif what == "tickets":
            for line in await seed_tickets():
                print(line)
        else:
            print("usage: staff | tickets", file=sys.stderr)
            return 2
    finally:
        await checkpoints.close_saver()
        await dispose_engine()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1] if len(sys.argv) > 1 else "")))
