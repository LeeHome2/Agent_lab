from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    worker_id: str = Field(min_length=1, max_length=160)


class ClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: UUID
    run_id: UUID
    payload: dict


class FinishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: UUID
    result: dict | None = None
    error: str | None = None

    @model_validator(mode="after")
    def check_outcome(self):
        if (self.result is None) == (self.error is None):
            raise ValueError("Provide exactly one of result or error.")
        return self
