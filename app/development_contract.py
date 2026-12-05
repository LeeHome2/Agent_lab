from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from app.provider_contract import verified_usage

DEVELOPMENT = "development"


class DevelopmentPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    plan: str = Field(min_length=15, max_length=6000)
    checks: Literal["tekken_offline"] = "tekken_offline"


class DevelopmentReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approved", "changes_requested"]
    note: str = Field(default="", max_length=1000)


class DevelopmentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["development"] = DEVELOPMENT
    base_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    summary: str = Field(max_length=4000)
    files: list[str] = Field(max_length=40)
    patch: str = Field(max_length=180_000)
    check_output: str = Field(max_length=8000)
    checks_passed: bool
    executor: Literal["codex_subscription"]
    token_usage: dict[str, int] | None = None

    def receipt(self) -> dict:
        values = self.model_dump()
        values["token_usage"] = verified_usage(self.token_usage)
        return values
