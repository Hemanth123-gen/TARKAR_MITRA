"""Request/response shapes for login."""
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


class MobileCodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mobile: str = Field(min_length=10, max_length=16)
    code: str = Field(pattern=r"^\d{6}$")
