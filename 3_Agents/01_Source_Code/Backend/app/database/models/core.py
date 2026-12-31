"""Government Core tables: grievances, people, audit, outbox, queue. No AI logic here."""
import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.base import DEFAULT_DISTRICT_ID, Base

TS = DateTime(timezone=True)


class Citizen(Base):
    """Name and mobile are stored encrypted; mobile_lookup is a keyed hash used to find a citizen."""

    __tablename__ = "citizens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name_enc: Mapped[str] = mapped_column(Text)
    mobile_enc: Mapped[str] = mapped_column(Text)
    mobile_lookup: Mapped[str] = mapped_column(String(64), unique=True)
    email_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    preferred_language: Mapped[str] = mapped_column(String(5), default="mr")
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    district_id: Mapped[str] = mapped_column(String(32), default=DEFAULT_DISTRICT_ID)
    # Citizen account (optional): set when the citizen signs up (18+ only). Gender is stored encrypted.
    age: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    gender_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    registered_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    # Sign in: username + password + the account's mobile number (no codes). Password hashed (Argon2).
    username: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    failed_logins: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class StaffUser(Base):
    __tablename__ = "staff_users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    display_name: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20))
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    totp_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # blocks code reuse
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    district_id: Mapped[str] = mapped_column(String(32), default=DEFAULT_DISTRICT_ID)


class Grievance(Base):
    """A new complaint (GRV-00801 onward). History cases live in grievance_history."""

    __tablename__ = "grievances"

    grievance_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    citizen_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("citizens.id"), nullable=True)
    channel: Mapped[str] = mapped_column(String(10))  # TEXT | VOICE | WALK_IN
    language: Mapped[str] = mapped_column(String(5))
    complaint_text: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"), index=True)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.department_id"), index=True)
    taluka: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    locality: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    priority: Mapped[str] = mapped_column(String(16))
    priority_score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    severity: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    urgency: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    people_affected: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vulnerability: Mapped[bool] = mapped_column(Boolean, default=False)
    sentiment: Mapped[str | None] = mapped_column(String(20), nullable=True)
    danger_words: Mapped[list] = mapped_column(JSONB, default=list)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    route_decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    route_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    policy_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("staff_users.id"), nullable=True)
    sla_due_at: Mapped[datetime | None] = mapped_column(TS, nullable=True, index=True)
    escalation_level: Mapped[int] = mapped_column(SmallInteger, default=0)
    citizen_confirmed_resolution: Mapped[bool] = mapped_column(Boolean, default=False)
    backup_pin_hash: Mapped[str | None] = mapped_column(Text, nullable=True)  # walk-ins without a mobile
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    # ---- agent results (advice only; OPA + Core decide) ----
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1024), nullable=True)  # bge-m3
    llm_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    rag_agreement: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    keyword_fit: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    similar_cases: Mapped[list] = mapped_column(JSONB, default=list)
    duplicate_candidates: Mapped[list] = mapped_column(JSONB, default=list)
    delay_risk: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    delay_risk_basis: Mapped[str | None] = mapped_column(Text, nullable=True)
    recurrence: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    search_tsv: Mapped[str | None] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple'::regconfig, complaint_text)", persisted=True)
    )
    version: Mapped[int] = mapped_column(Integer, default=1)  # optimistic lock
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    district_id: Mapped[str] = mapped_column(String(32), default=DEFAULT_DISTRICT_ID)
    # one complaint about problems for several departments -> main ticket + linked parts (max 2)
    parent_grievance_id: Mapped[str | None] = mapped_column(ForeignKey("grievances.grievance_id"), nullable=True,
                                                            index=True)
    # Extension 01 (live policy): answers to the intake questions of the active policy, what is still missing or
    # invalid, the version last applied, review added by a local rule, evidence mode and escalation hours
    answers: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    missing_fields: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    invalid_fields: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    policy_version_applied: Mapped[str | None] = mapped_column(String(10), nullable=True)
    review_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    review_reasons: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    evidence_mode: Mapped[str | None] = mapped_column(String(20), nullable=True)
    escalation_hours: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # Extension 07: who holds the case after an escalation, that level's deadline, and the top-level flag
    escalated_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("staff_users.id"), nullable=True)
    level_due_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    needs_human: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Extension 02: kinds of instructions found in the complaint text (treated as data, never followed)
    injection_flags: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")

    __table_args__ = (
        Index("ix_grievances_embedding", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
        Index("ix_grievances_search_tsv", "search_tsv", postgresql_using="gin"),
    )


class GrievanceStatusHistory(Base):
    """Every status change of every grievance (append-only)."""

    __tablename__ = "grievance_status_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    actor_type: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    rule_ids: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class TrackingLink(Base):
    __tablename__ = "tracking_links"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(TS)
    revoked_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class OtpChallenge(Base):
    __tablename__ = "otp_challenges"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    mobile_lookup: Mapped[str] = mapped_column(String(64), index=True)
    purpose: Mapped[str] = mapped_column(String(20))  # LOGIN | EMAIL_VERIFY
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(TS)
    consumed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    staff_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("staff_users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)  # reuse detection
    expires_at: Mapped[datetime] = mapped_column(TS)
    revoked_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class CitizenSession(Base):
    """A citizen stays logged in on one phone: rotating token, absolute end 30 days after the code was entered."""

    __tablename__ = "citizen_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    citizen_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("citizens.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)  # reuse detection
    expires_at: Mapped[datetime] = mapped_column(TS)
    revoked_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class AuditLog(Base):
    """AI_SYSTEM + human audit trail. Append-only (DB trigger) and hash-chained."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(TS)                       # 2 time
    actor_type: Mapped[str] = mapped_column(String(20))                     # 1 actor
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent: Mapped[str | None] = mapped_column(String(40), nullable=True)    # 3 model / agent
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)  # 4 confidence
    action: Mapped[str] = mapped_column(String(60))                         # 5 action / tool
    record_type: Mapped[str] = mapped_column(String(30))                    # 6 affected record
    record_id: Mapped[str] = mapped_column(String(64), index=True)
    rule_ids: Mapped[list] = mapped_column(JSONB, default=list)             # 7 policy rule
    policy_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    summary: Mapped[str] = mapped_column(Text)                              # 8 short summary
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prev_hash: Mapped[str] = mapped_column(String(64))
    row_hash: Mapped[str] = mapped_column(String(64), unique=True)


class AuditCheckpoint(Base):
    """Ed25519 signature over the chain head every few minutes (append-only)."""

    __tablename__ = "audit_checkpoints"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    last_audit_id: Mapped[int] = mapped_column(BigInteger)
    chain_hash: Mapped[str] = mapped_column(String(64))
    row_count: Mapped[int] = mapped_column(BigInteger)
    signature: Mapped[str] = mapped_column(Text)
    key_id: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(60))
    aggregate_id: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(12), default="PENDING", index=True)  # PENDING|SENT|FAILED
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_attempt_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)

    __table_args__ = (Index("ix_outbox_pick", "next_attempt_at", postgresql_where=text("status = 'PENDING'")),)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    scope: Mapped[str] = mapped_column(String(60))
    request_hash: Mapped[str] = mapped_column(String(64))
    response_status: Mapped[int] = mapped_column(Integer)
    response_body: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class Job(Base):
    """Postgres job queue (SKIP LOCKED). priority 0 = most urgent (sensitive/critical first)."""

    __tablename__ = "job_queue"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSONB)
    priority: Mapped[int] = mapped_column(SmallInteger, default=5)
    status: Mapped[str] = mapped_column(String(12), default="QUEUED", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    locked_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    timeout_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)

    __table_args__ = (
        Index("ix_job_queue_pick", "priority", "available_at", postgresql_where=text("status = 'QUEUED'")),
    )


class RateLimitCounter(Base):
    __tablename__ = "rate_limit_counters"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(TS, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class AppSetting(Base):
    """Small key/value settings, e.g. the demo clock offset."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class IncidentGroup(Base):
    """A suggested/confirmed group of complaints about the same incident. Tickets are NEVER merged."""

    __tablename__ = "incident_groups"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(12), default="SUGGESTED")  # SUGGESTED | CONFIRMED | REJECTED
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"))
    taluka: Mapped[str | None] = mapped_column(Text, nullable=True)
    top_similarity: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    suggested_by: Mapped[str] = mapped_column(String(40))  # agent name
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)  # officer id
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    district_id: Mapped[str] = mapped_column(String(32), default=DEFAULT_DISTRICT_ID)


class IncidentGroupMember(Base):
    __tablename__ = "incident_group_members"

    group_id: Mapped[int] = mapped_column(ForeignKey("incident_groups.id"), primary_key=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id"), primary_key=True, index=True)
    similarity: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    added_by: Mapped[str] = mapped_column(String(40))
    # Each member needs an officer's decision, even when added to an already-confirmed group.
    status: Mapped[str] = mapped_column(String(12), server_default="SUGGESTED")  # SUGGESTED|CONFIRMED|REJECTED
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class Alert(Base):
    """SLA alerts for officers. One row per ticket + kind + escalation level (never sent twice).
    Sensitive tickets: audience SENSITIVE_OFFICER only, and the message carries no complaint details."""

    __tablename__ = "alerts"
    __table_args__ = (UniqueConstraint("grievance_id", "kind", "level", name="uq_alert_once"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # SLA_WARNING | SLA_BREACH
    level: Mapped[int] = mapped_column(SmallInteger, default=0)  # escalation level the alert belongs to
    audience: Mapped[str] = mapped_column(String(20))  # DEPARTMENT | SENSITIVE_OFFICER
    department_id: Mapped[str | None] = mapped_column(String(10), nullable=True, index=True)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), index=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    district_id: Mapped[str] = mapped_column(String(32), default=DEFAULT_DISTRICT_ID)


class FeatureFlag(Base):
    """Judges' new features ship switched OFF; an admin turns them on/off in one click (OPA takrar.features).
    Flags can never weaken safety rules (F-NEVER-OVERRIDES-SAFETY)."""

    __tablename__ = "feature_flags"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(Text, default="")
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class DepartmentInbox(Base):
    """Mock department systems: work orders delivered by n8n to POST /webhooks/{department_id}
    (HMAC-SHA256 signed with a timestamp; fakes and replays are rejected before a row is written)."""

    __tablename__ = "department_inbox"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    department_id: Mapped[str] = mapped_column(String(10), index=True)
    event_id: Mapped[str] = mapped_column(String(80), unique=True)  # idempotency: same event stored once
    event_type: Mapped[str] = mapped_column(String(40))
    grievance_id: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class VoiceRecording(Base):
    """A citizen's spoken turn, kept ENCRYPTED so an officer can re-check the transcript.
    Deleted automatically after 30 days (privacy notice; scheduler job voice_retention)."""

    __tablename__ = "voice_recordings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    turn: Mapped[int] = mapped_column(SmallInteger)
    draft_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    grievance_id: Mapped[str | None] = mapped_column(ForeignKey("grievances.grievance_id"), nullable=True, index=True)
    language: Mapped[str] = mapped_column(String(5))
    seconds: Mapped[float] = mapped_column(Numeric(6, 2))
    audio_enc: Mapped[str] = mapped_column(Text)           # encrypted base64 PCM16 16 kHz mono
    transcript_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    stt_engine: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), index=True)



class PolicyVersion(Base):
    """Extension 01: one activated policy snapshot (V1 = original dataset). Exactly one is ACTIVE."""

    __tablename__ = "policy_versions"

    version: Mapped[str] = mapped_column(String(10), primary_key=True)
    status: Mapped[str] = mapped_column(String(12))
    digest: Mapped[str] = mapped_column(String(64))
    file_digests: Mapped[dict] = mapped_column(JSONB, default=dict)
    snapshot: Mapped[dict] = mapped_column(JSONB)
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    activated_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    activated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class PolicyImportLog(Base):
    """Extension 01: every import attempt (the version log), including rejected ones with their problems."""

    __tablename__ = "policy_import_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String(20))
    digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outcome: Mapped[str] = mapped_column(String(16))
    problems: Mapped[list] = mapped_column(JSONB, default=list)
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    actor: Mapped[str | None] = mapped_column(String(60), nullable=True)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class GrievancePolicyChange(Base):
    """Extension 01: what one policy version changed on one open case. Unique per (grievance, version)."""

    __tablename__ = "grievance_policy_changes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id", ondelete="CASCADE"), index=True)
    version: Mapped[str] = mapped_column(String(10))
    before: Mapped[dict] = mapped_column(JSONB)
    after: Mapped[dict] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.now())

    __table_args__ = (UniqueConstraint("grievance_id", "version", name="uq_grievance_policy_change"),)


class EscalationEvent(Base):
    """Extension 07: one processed escalation trigger (dispute or missed deadline). Unique per (case, trigger)."""

    __tablename__ = "escalation_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id", ondelete="CASCADE"), index=True)
    trigger_key: Mapped[str] = mapped_column(String(60))
    trigger: Mapped[str] = mapped_column(String(20))
    from_level: Mapped[int] = mapped_column(SmallInteger)
    to_level: Mapped[int] = mapped_column(SmallInteger)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("staff_users.id"), nullable=True)
    previous_due: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    new_due: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    human_intervention: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(TS)

    __table_args__ = (UniqueConstraint("grievance_id", "trigger_key", name="uq_escalation_trigger_once"),)


class CitizenReminder(Base):
    """Extension 05: one reminder sent to a silent citizen (unique per case + reminder key: never sent twice)."""

    __tablename__ = "citizen_reminders"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # CONFIRM | DETAILS
    reminder_key: Mapped[str] = mapped_column(String(80))
    number: Mapped[int] = mapped_column(SmallInteger)
    sent_at: Mapped[datetime] = mapped_column(TS)

    __table_args__ = (UniqueConstraint("grievance_id", "reminder_key", name="uq_reminder_once"),)


class GrievanceTask(Base):
    """Extension 03: one linked task under a grievance (own department, owner, deadline, status, dependencies)."""

    __tablename__ = "grievance_tasks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id", ondelete="CASCADE"), index=True)
    task_no: Mapped[int] = mapped_column(SmallInteger)
    title: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"), index=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("staff_users.id"), nullable=True)
    due_at: Mapped[datetime] = mapped_column(TS)
    status: Mapped[str] = mapped_column(String(12), default="OPEN", server_default="OPEN")
    depends_on: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    required: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    notes: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    progress_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    stopped_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    done_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    __table_args__ = (UniqueConstraint("grievance_id", "task_no", name="uq_task_number"),)


class TaskTransfer(Base):
    """Extension 03: every transfer of a task, every stopped hand-off loop and every senior assignment."""

    __tablename__ = "task_transfers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("grievance_tasks.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # TRANSFER | LOOP_STOPPED | ASSIGNED
    from_department: Mapped[str | None] = mapped_column(String(10), nullable=True)
    to_department: Mapped[str | None] = mapped_column(String(10), nullable=True)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(TS)


class HotspotReview(Base):
    """Extension 06: an officer accepted or dismissed the preventive inspection proposed for a recurring hotspot."""

    __tablename__ = "hotspot_reviews"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    hotspot_key: Mapped[str] = mapped_column(String(32), index=True)
    place: Mapped[str] = mapped_column(Text)
    problems: Mapped[str] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(String(10))  # ACCEPTED | DISMISSED
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str] = mapped_column(String(64))
    decided_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class EvidencePhoto(Base):
    """Extension 04: a repair photo. Stored re-encoded (no EXIF / GPS) and encrypted; the time and GPS read from
    the original are kept as separate fields for the checks."""

    __tablename__ = "evidence_photos"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(6))  # BEFORE | AFTER
    uploaded_by: Mapped[str] = mapped_column(String(64))
    uploaded_at: Mapped[datetime] = mapped_column(TS)
    image_enc: Mapped[str] = mapped_column(Text)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    upload_sha256: Mapped[str] = mapped_column(String(64), index=True)
    dhash: Mapped[str] = mapped_column(String(16), index=True)
    crop_hashes: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    tiny: Mapped[str] = mapped_column(String(512), default="", server_default="")
    taken_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    gps_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    had_exif: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    unclear: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")


class EvidenceCheck(Base):
    """Extension 04: one assessment of an AFTER photo and its human review."""

    __tablename__ = "evidence_checks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.grievance_id", ondelete="CASCADE"), index=True)
    after_photo_id: Mapped[int] = mapped_column(ForeignKey("evidence_photos.id", ondelete="CASCADE"))
    verdict: Mapped[str] = mapped_column(String(12))  # PLAUSIBLE | NEEDS_REVIEW
    matched: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    suspicious: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    uncertain: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    ai: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    review_status: Mapped[str] = mapped_column(String(14))
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
