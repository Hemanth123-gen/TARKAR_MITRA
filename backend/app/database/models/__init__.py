"""Database table models. Import every model here so Alembic can see it."""
from app.database.models.base import Base
from app.database.models.core import (
    Alert,
    AppSetting,
    AuditCheckpoint,
    AuditLog,
    Citizen,
    CitizenSession,
    DepartmentInbox,
    FeatureFlag,
    Grievance,
    GrievanceStatusHistory,
    IdempotencyKey,
    IncidentGroup,
    IncidentGroupMember,
    Job,
    OtpChallenge,
    OutboxEvent,
    RateLimitCounter,
    RefreshToken,
    StaffUser,
    TrackingLink,
    VoiceRecording,
)
from app.database.models.reference import Category, DatasetLoad, Department, GrievanceHistory

__all__ = [
    "Alert", "AppSetting", "DepartmentInbox", "FeatureFlag", "AuditCheckpoint", "AuditLog", "Base", "Category",
    "Citizen", "CitizenSession", "DatasetLoad",
    "Department", "Grievance", "GrievanceHistory", "GrievanceStatusHistory", "IdempotencyKey", "IncidentGroup",
    "IncidentGroupMember", "Job",
    "OtpChallenge", "OutboxEvent", "RateLimitCounter", "RefreshToken", "StaffUser", "TrackingLink",
    "VoiceRecording",
]
