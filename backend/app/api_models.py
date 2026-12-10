from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=5, max_length=1000)
    color: str = Field(default="blue", max_length=100)
    movement: str = Field(default="static", max_length=100)
    intensity: int = Field(default=30, ge=0, le=100)


class ChannelUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channels: dict[int, Annotated[int, Field(ge=0, le=255, strict=True)]]

    @field_validator("channels")
    @classmethod
    def validate_channel_numbers(cls, channels: dict[int, int]) -> dict[int, int]:
        if not channels:
            raise ValueError("At least one channel update is required")
        invalid = [channel for channel in channels if not 1 <= channel <= 16]
        if invalid:
            raise ValueError("Channel numbers must be relative channels 1 through 16")
        return channels


class PositionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pan: int | None = Field(default=None, ge=0, le=65535)
    tilt: int | None = Field(default=None, ge=0, le=65535)


class IntensityUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimmer: int | None = Field(default=None, ge=0, le=255)
    shutter: Literal["open", "closed"] | None = None


class MotionSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["direct", "smooth", "cinematic"] | None = None
    speed: int | None = Field(default=None, ge=0, le=100)
    acceleration: int | None = Field(default=None, ge=0, le=100)
    smoothness: int | None = Field(default=None, ge=0, le=100)


class EffectStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["circle", "ellipse", "figure8", "sweep", "vertical", "diagonal", "wave", "square", "spiral"]
    radius_pan: int = Field(default=4000, ge=0, le=32767, strict=True)
    radius_tilt: int = Field(default=2500, ge=0, le=32767, strict=True)
    period_seconds: float = Field(default=8.0, ge=2, le=30)


class GroupEffectFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixture_id: str
    center_pan: int = Field(ge=0, le=65535)
    center_tilt: int = Field(ge=0, le=65535)
    invert_pan: bool = False
    invert_tilt: bool = False
    phase_degrees: float = Field(default=0, ge=0, le=360)


class GroupEffectRequest(EffectStartRequest):
    fixtures: list[GroupEffectFixture] = Field(min_length=1, max_length=8)


class MusicStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixtures: list[GroupEffectFixture] = Field(min_length=1, max_length=2)

class MusicBeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=100)
    amplitude: int | None = Field(default=None, ge=0, le=32767, strict=True)
    amplitude_tilt: int | None = Field(default=None, ge=0, le=32767, strict=True)
    mirror: bool = False
