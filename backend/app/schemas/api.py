from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

DepartmentScope = Literal["All", "HR & Benefits", "IT Security", "Finance", "Operations"]
Department = Literal["HR & Benefits", "IT Security", "Finance", "Operations"]
Role = Literal["employee", "admin", "developer"]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str | None = Field(default=None, max_length=256)


class UserOut(BaseModel):
    username: str
    display_name: str
    role: str
    department: str
    departments: list[str]


class AccountCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._@-]+$")
    display_name: str = Field(min_length=1, max_length=128)
    role: Role = "employee"
    department: Department
    departments: list[Department] = Field(default_factory=list, description="Departments whose restricted documents may be read")
    password: str = Field(min_length=12, max_length=256)


class AccountPatch(BaseModel):
    active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=256)


class LoginResponse(BaseModel):
    token: str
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
