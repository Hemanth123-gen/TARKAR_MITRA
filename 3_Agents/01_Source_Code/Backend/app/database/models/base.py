"""Declarative base shared by every table model."""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Plan: a district_id on every record, so one install can serve many districts.
DEFAULT_DISTRICT_ID = "NANDED-DEMO"
