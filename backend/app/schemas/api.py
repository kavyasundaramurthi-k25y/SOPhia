from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

DepartmentScope = Literal["All", "HR & Benefits", "IT Security", "Finance", "Operations"]
Department = Literal["HR & Benefits", "IT Security", "Finance", "Operations"]
Role = Literal["employee", "admin", "developer", "demo"]
Email = Annotated[str, AfterValidator(lambda v: v.strip().lower()),
                  Field(max_length=254, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")]
Password = Annotated[str, Field(min_length=12, max_length=256)]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=254, description="User name or email address")
    password: str | None = Field(default=None, max_length=256)


class UserOut(BaseModel):
    username: str
    display_name: str
    role: str
    department: str
    departments: list[str]
    uid: str | None = None
    email: str | None = None
    must_change_password: bool = False


class AccountCreate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._@+-]+$",
                                 description="Permanent; defaults to the email address")
    email: Email
    display_name: str = Field(min_length=1, max_length=128)
    role: Role = "employee"
    department: Department
    departments: list[Department] = Field(default_factory=list, description="Departments whose restricted documents may be read")
    password: Password
    must_change_password: bool = Field(default=True, description="Ask for a new password at the first sign-in")


class AccountPatch(BaseModel):
    active: bool | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=128)
    email: Email | None = None
    role: Role | None = None
    department: Department | None = None
    departments: list[Department] | None = None
    password: Password | None = Field(default=None, description="Temporary password; the user must replace it")


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uid: str | None
    username: str
    display_name: str
    email: str | None
    role: str
    department: str
    departments: list[str]
    active: bool
    must_change_password: bool | None
    locked_until: datetime | None
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime | None


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: Password


class ForgotPassword(BaseModel):
    email: Email


class ResetPassword(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: Password


class AuthSettingsPatch(BaseModel):
    demo_access: bool | None = None
    demo_department: Department | None = None
    session_days: int | None = Field(default=None, ge=1, le=90)
    lockout_attempts: int | None = Field(default=None, ge=3, le=50)
    disclose_restricted_matches: bool | None = None


class LoginResponse(BaseModel):
    token: str
    expires_in: int = Field(description="Seconds until the access token expires")
    user: UserOut


class ChatQuery(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    department: DepartmentScope | None = None
    version_scope: Literal["auto", "active", "all", "historical"] = "auto"

    @field_validator("question")
    @classmethod
    def strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("Question is too short")
        return v


class FeedbackIn(BaseModel):
    query_id: str = Field(min_length=8, max_length=64)
    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=2000)


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    mode: Literal["dense", "sparse", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    department: DepartmentScope | None = None
    version_scope: Literal["auto", "active", "all", "historical"] = "auto"
    dense_k: int = Field(default=30, ge=1, le=100)
    sparse_k: int = Field(default=30, ge=1, le=100)
    rrf_k: int = Field(default=60, ge=1, le=500)
    fused_limit: int = Field(default=20, ge=1, le=100)
    rerank_top_n: int = Field(default=5, ge=1, le=50)


class EvaluateRequest(BaseModel):
    split: Literal["golden", "holdout"] = "golden"  # v2 and v3 are frozen: reference results only
    with_answers: bool = True


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    policy_id: str
    version: str
    effective_date: str | None
    department: str
    category: str
    owner: str | None
    status: str
    visibility: str
    supersedes: str | None
    filename: str
    file_type: str
    page_count: int
    chunk_count: int
    processing_status: str
    processing_error: str | None
    processing_log: list
    extraction_stats: dict
    uploaded_by: str | None
    created_at: datetime
    indexed_at: datetime | None


class DocumentPatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    department: Department | None = None
    category: str | None = Field(default=None, max_length=64)
    owner: str | None = Field(default=None, max_length=128)
    effective_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    visibility: Literal["public", "restricted"] | None = None
