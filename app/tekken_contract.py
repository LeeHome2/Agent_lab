from pydantic import BaseModel, ConfigDict, Field, StrictBool

TEKKEN_REPLAY = "tekken_replay"


class TekkenPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    duration_seconds: int = Field(default=180, strict=True, ge=15, le=600)
    upload: StrictBool = False
    video_title: str = Field(default="TEKKEN 8 Replay", min_length=1, max_length=100)
