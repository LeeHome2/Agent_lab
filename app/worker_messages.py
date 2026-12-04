from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    worker_id: str = Field(min_length=1, max_length=160)
    renewable_lease: bool = False


class ClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: UUID
    run_id: UUID
    payload: dict
    lease_token: UUID | None = None


class HeartbeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID
    lease_token: UUID


class HeartbeatResponse(BaseModel):
    lease_expires_at: datetime


class FinishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID
    lease_token: UUID | None = None
    result: dict | None = None
    error: str | None = None

    @model_validator(mode="after")
    def check_outcome(self):
        if (self.result is None) == (self.error is None):
            raise ValueError("Provide exactly one of result or error.")
        return self


class DistributedClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instance_id: UUID
    request_id: UUID


class DistributedRunRequest(HeartbeatRequest):
    instance_id: UUID


class DistributedFinishRequest(FinishRequest, DistributedRunRequest):
    lease_token: UUID
