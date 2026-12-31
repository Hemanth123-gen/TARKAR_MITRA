"""Request/response shapes for grievances. Strict limits on every field."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Language = Literal["mr", "hi", "en"]
# Extension 01: answers to the active policy's intake questions (checked against the ACTIVE field definitions on
# the server; an invalid or missing answer is flagged for a follow-up, it never blocks filing)
AnswerKey = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
AnswerValue = Annotated[str, Field(max_length=200)] | int | float | bool
Answers = Annotated[dict[AnswerKey, AnswerValue], Field(max_length=20)]
StatusName = Literal["SUBMITTED", "ROUTED", "HUMAN_REVIEW", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "CLOSED",
                     "REOPENED"]


class GrievanceCreate(BaseModel):
    """The confirmed draft. In Step 5 the Intake agent fills it and the citizen confirms it."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(None, min_length=2, max_length=80)
    mobile: str | None = Field(None, min_length=10, max_length=16)
    email: str = Field(max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                       description="Required: the receipt, tracking link and status updates are e-mailed here")
    channel: Literal["TEXT", "VOICE", "WALK_IN"] = "TEXT"
    language: Language = "mr"
    complaint_text: str = Field(min_length=10, max_length=2000)
    category_id: str = Field(pattern=r"^C\d{3}$")
    taluka: str | None = Field(None, max_length=60)
    locality: str | None = Field(None, max_length=120)
    summary: str | None = Field(None, max_length=500)
    severity: int | None = Field(None, ge=1, le=5)
    urgency: int | None = Field(None, ge=1, le=5)
    people_affected: int | None = Field(None, ge=1, le=1_000_000)
    vulnerability: bool = False
    sentiment: Literal["negative", "neutral", "positive", "distressed"] | None = None
    danger_words: list[str] = Field(default_factory=list, max_length=10)
    confidence: float | None = Field(None, ge=0, le=1)
    consent: bool = Field(description="Citizen agreed to the privacy notice")
    answers: Answers = Field(default_factory=dict)

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError("privacy notice must be accepted")
        return v

    @field_validator("danger_words")
    @classmethod
    def short_words(cls, v: list[str]) -> list[str]:
        return [w[:40] for w in v]


class LinkedPart(BaseModel):
    """Another problem from the same complaint, sent to its own department as a linked ticket."""
    grievance_id: str
    category: str | None
    department: str | None
    tracking_link: str | None


class GrievanceCreated(BaseModel):
    grievance_id: str
    status: str
    status_label: str
    tracking_link: str | None
    backup_pin: str | None = Field(None, description="Shown ONCE, only for walk-ins without a mobile")
    message: str
    linked_parts: list[LinkedPart] = Field(default_factory=list)


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to_status: StatusName
    reason: str = Field(min_length=3, max_length=500)
    expected_version: int | None = Field(None, ge=1)


class Assignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    staff_id: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")
    expected_version: int | None = Field(None, ge=1)


class CitizenFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tracking_token: str | None = Field(None, min_length=16, max_length=64)
    fixed: bool
    comment: str | None = Field(None, max_length=500)


class DisputeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tracking_token: str | None = Field(None, min_length=16, max_length=64)
    reason: str = Field(min_length=3, max_length=500)


class PinLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grievance_id: str = Field(pattern=r"^GRV-\d{5,}$")
    pin: str = Field(pattern=r"^\d{6}$")


class DraftIn(BaseModel):
    """What the citizen typed or said (transcript). Nothing personal is needed at this step."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=10, max_length=2000)
    language: Language = "mr"
    channel: Literal["TEXT", "VOICE"] = "TEXT"


class OtherIssueOut(BaseModel):
    category_id: str
    category: str | None
    subcategory: str | None
    department: str | None
    summary: str


class DraftOut(BaseModel):
    draft_id: str
    label: str = "AI-generated, please check"
    category_id: str
    category: str | None
    subcategory: str | None
    summary: str
    taluka: str | None
    locality: str | None
    problem_since: str | None
    missing: list[str]
    urgency: int
    sentiment: str
    danger_words: list[str]
    confidence: float
    ai_available: bool
    needs_category_choice: bool = Field(description="True when the AI could not suggest a category reliably")
    needs_detail: bool = Field(False, description="True when the text does not say WHAT is wrong"
                               " (\"I have a problem\"): ask what exactly the problem is before filing")
    similar_cases_found: int
    other_issues: list[OtherIssueOut] = Field(
        default_factory=list, description="Other problems for OTHER departments; each becomes a linked ticket")


class DraftConfirm(BaseModel):
    """Citizen confirms (and may correct) the draft, and gives name + mobile."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    category_id: str | None = Field(None, pattern=r"^C\d{3}$")
    taluka: str | None = Field(None, max_length=60)
    locality: str | None = Field(None, max_length=120)
    name: str = Field(min_length=2, max_length=80)
    mobile: str | None = Field(None, min_length=10, max_length=16, description="Ignored: the account's number is used")
    email: str = Field(max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                       description="Required: the receipt, tracking link and status updates are e-mailed here")
    consent: bool
    answers: Answers = Field(default_factory=dict)
    keep_other_issues: list[Annotated[str, Field(pattern=r"^C\d{3}$")]] | None = Field(
        None, max_length=2, description="Category IDs of the other problems to send too. Omit = all shown; [] = none")

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError("privacy notice must be accepted")
        return v
