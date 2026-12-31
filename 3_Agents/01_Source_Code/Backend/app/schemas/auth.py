"""Request/response shapes for login."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=1, max_length=128)
    portal: Literal["officer", "admin"] | None = None  # the login page used (/officer or /admin)


class LoginStep(BaseModel):
    next_step: str  # "totp" or "enroll", or "done" (2-step code switched off: signed in, tokens below)
    step_token: str = ""
    access_token: str | None = None
    token_type: str = "bearer"  # noqa: S105 - OAuth token type name, not a secret
    expires_in: int = 0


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


class CitizenSignupIn(BaseModel):
    """New citizen account: username, mobile, e-mail, password typed twice. No codes."""
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=30)
    mobile: str = Field(min_length=10, max_length=16)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=1, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)
    language: Literal["mr", "hi", "en"] = "mr"


class CitizenPasswordLoginIn(BaseModel):
    """Log in: username + password + the account's mobile number (all three must match)."""
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=1, max_length=128)
    mobile: str = Field(min_length=10, max_length=16)


Gender = Literal["female", "male", "other", "prefer_not"]


class CitizenLoginOut(BaseModel):
    """A citizen token (+ the 30-day 'stay logged in' cookie)."""
    access_token: str | None = None
    token_type: str = "bearer"  # noqa: S105 - OAuth token type name, not a secret
    expires_in: int = 0
    needs_details: bool = False


class CitizenDetailsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=80)
    age: int | None = Field(None, ge=0, le=150)  # optional; 18-120 is checked with a clear message
    gender: Gender | None = None
    language: Literal["mr", "hi", "en"]
    email: str | None = Field(None, max_length=120)


class CitizenMeOut(BaseModel):
    username: str | None = None
    email: str | None = None
    name: str
    mobile: str          # masked: only the last 4 digits
    age: int | None
    gender: Gender | None
    language: str
    registered: bool
    needs_details: bool
    full_mobile: str | None = None  # the citizen's own number, to fill in on a new complaint (their own token only)
