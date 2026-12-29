"""Request/response shapes for login."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=1, max_length=128)


class LoginStep(BaseModel):
    next_step: str  # "totp" or "enroll"
    step_token: str


class CodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step_token: str = Field(max_length=2000)
    code: str = Field(pattern=r"^\d{6}$")


class StepTokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step_token: str = Field(max_length=2000)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth token type name, not a secret
    expires_in: int


class MobileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mobile: str = Field(min_length=10, max_length=16)
    language: Literal["mr", "hi", "en"] | None = None  # language of the code message for a new number


class MobileCodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mobile: str = Field(min_length=10, max_length=16)
    code: str = Field(pattern=r"^\d{6}$")


Gender = Literal["female", "male", "other", "prefer_not"]


class CitizenLoginOut(BaseModel):
    """Known number: a citizen token (+ the 30-day cookie). New number: needs_signup + a 15-minute sign-up pass."""
    access_token: str | None = None
    token_type: str = "bearer"  # noqa: S105 - OAuth token type name, not a secret
    expires_in: int = 0
    needs_signup: bool = False
    signup_token: str | None = None
    needs_details: bool = False  # filed complaints before the account existed: ask age etc. once


class CitizenDetailsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=80)
    age: int = Field(ge=0, le=150)  # 18-120 is checked with a clear message
    gender: Gender | None = None
    language: Literal["mr", "hi", "en"]


class CitizenRegisterIn(CitizenDetailsIn):
    signup_token: str = Field(min_length=20, max_length=2000)
    mobile: str = Field(min_length=10, max_length=16)


class CitizenMeOut(BaseModel):
    name: str
    mobile: str          # masked: only the last 4 digits
    age: int | None
    gender: Gender | None
    language: str
    registered: bool
    needs_details: bool
    full_mobile: str | None = None  # the citizen's own number, to fill in on a new complaint (their own token only)
