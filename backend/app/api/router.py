"""Combines and registers API routers."""
from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    assignments,
    audit,
    auth,
    categories,
    citizen,
    demo,
    departments,
    disputes,
    duplicates,
    events,
    features,
    grievances,
    health,
    incidents,
    insights,
    public,
    search,
    staff,
    status,
    trust,
    voice,
    webhooks,
    worker,
)

api_router = APIRouter(prefix="/api/v1")
for module in (health, auth, categories, departments, search, grievances, status, assignments, disputes,
               duplicates, incidents, audit, trust, worker, alerts, features, demo, webhooks, public,
               voice, staff, insights, events, citizen):
    api_router.include_router(module.router)
