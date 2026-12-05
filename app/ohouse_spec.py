"""Validate a synthetic, millimetre-based summer-house scene brief."""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_SPEC_BYTES = 16 * 1024
Coordinate = Annotated[int, Field(strict=True, ge=-100_000, le=100_000)]
Dimension = Annotated[int, Field(strict=True, gt=0, le=100_000)]


class BriefModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Seat(BriefModel):
    x_mm: Coordinate
    y_mm: Coordinate


class SlidingDoor(BriefModel):
    start_x_mm: Coordinate
    width_mm: Dimension
    pocket_start_x_mm: Coordinate
    pocket_width_mm: Dimension


class Camera(BriefModel):
    position_mm: tuple[Coordinate, Coordinate, Coordinate]
    target_mm: tuple[Coordinate, Coordinate, Coordinate]
    lens_mm: Annotated[int, Field(strict=True, ge=16, le=100)]


class SceneBrief(BriefModel):
    version: Annotated[int, Field(strict=True, ge=1, le=1)]
    basis: Literal["assumed", "provided"]
    room_width_mm: Dimension
    room_depth_mm: Dimension
    veranda_depth_mm: Dimension
    eave_projection_mm: Dimension
    door: SlidingDoor
    edge_seat: Seat
    inner_seat: Seat
    section_x_mm: Coordinate
    camera: Camera


def unique_fields(fields):
    result = {}
    for key, value in fields:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def verify_brief(raw: bytes) -> tuple[dict | None, str | None]:
    if len(raw) > MAX_SPEC_BYTES:
        return None, "사양 파일은 16 KiB 이하여야 합니다."
    try:
        spec = SceneBrief.model_validate(json.loads(raw, object_pairs_hook=unique_fields))
    except (ValueError, RecursionError):
        return None, "여름집 사양의 JSON 형식 또는 필드가 올바르지 않습니다."

    issues = []
    door = spec.door
    if not (
        0 <= door.start_x_mm
        and door.pocket_start_x_mm == door.start_x_mm + door.width_mm
        and door.pocket_width_mm >= door.width_mm
        and door.pocket_start_x_mm + door.pocket_width_mm <= spec.room_width_mm
    ):
        issues.append("미닫이 개구부와 수납부가 같은 벽 안에 있고 문폭을 수용해야 합니다.")

    seats = (spec.inner_seat, spec.edge_seat)
    if any(not (0 < seat.x_mm < spec.room_width_mm and 0 < seat.y_mm < spec.veranda_depth_mm) for seat in seats):
        issues.append("두 좌석의 중심이 마루 안쪽에 있어야 합니다.")
    if not (spec.inner_seat.y_mm < spec.eave_projection_mm < spec.edge_seat.y_mm):
        issues.append("처마 끝선이 안쪽 자리와 마루 끝자리 사이에 있어야 합니다.")
    if not 0 < spec.section_x_mm < spec.room_width_mm or any(seat.x_mm != spec.section_x_mm for seat in seats):
        issues.append("단면선이 마루 내부에서 두 좌석을 모두 지나야 합니다.")
    if spec.camera.position_mm == spec.camera.target_mm:
        issues.append("고정 카메라의 위치와 타깃은 서로 달라야 합니다.")

    if issues:
        return None, " ".join(issues)
    return {
        "kind": "tedoori_ohouse",
        "check": "summer-house-brief",
        "spec_version": spec.version,
        "basis": spec.basis,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "veranda_depth_mm": spec.veranda_depth_mm,
        "eave_projection_mm": spec.eave_projection_mm,
        "section_x_mm": spec.section_x_mm,
        "lens_mm": spec.camera.lens_mm,
    }, None
