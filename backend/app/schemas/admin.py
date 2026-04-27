import uuid
from datetime import datetime

from pydantic import BaseModel


class CreateUserRequest(BaseModel):
    email: str
    password: str
    role: str = "user"


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    created_at: datetime
    model_config = {"from_attributes": True}


class ModelPlanRequest(BaseModel):
    plan_name: str
    stage_b_primary: str | None = None
    stage_b_fallback: str | None = None
    stage_cd_primary: str | None = None
    stage_cd_fallback: str | None = None
    stage_e_primary: str | None = None
    stage_e_fallback: str | None = None


class ModelPlanResponse(BaseModel):
    id: uuid.UUID
    plan_name: str
    stage_b_primary: str | None
    stage_b_fallback: str | None
    stage_cd_primary: str | None
    stage_cd_fallback: str | None
    stage_e_primary: str | None
    stage_e_fallback: str | None
    is_active: bool
    created_at: datetime
    model_config = {"from_attributes": True}


class ModelHealthResponse(BaseModel):
    model_name: str
    checked_at: datetime
    is_ok: bool
    error_message: str | None
    latency_ms: int | None
    model_config = {"from_attributes": True}


class ApiKeyResponse(BaseModel):
    provider: str  # 'anthropic' | 'gemini' | 'moonshot'
    has_override: bool  # True iff api_credentials has a row
    masked_key: str  # never the raw key, even for admins
    effective_source: str  # 'db' | 'env' | 'none'
    updated_at: datetime | None


class ApiKeyUpdateRequest(BaseModel):
    api_key: str
