"""Pure, deterministic Pan/Tilt effect trajectories (not fixture feedback)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

from .motion_engine import clamp16, encode16

KINDS = frozenset({"circle", "ellipse", "figure8", "sweep", "vertical", "diagonal", "wave", "square", "spiral"})


@dataclass(frozen=True)
class EffectConfig:
    kind: str
    center_pan: int
    center_tilt: int
    radius_pan: int = 4000
    radius_tilt: int = 2500
    period_seconds: float = 8.0
    invert_pan: bool = False
    invert_tilt: bool = False
    phase_degrees: float = 0.0

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError("Unknown effect")
        for name in ("center_pan", "center_tilt"):
            encode16(getattr(self, name))
        for name in ("radius_pan", "radius_tilt"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 32767:
                raise ValueError(f"{name} must be an integer 0..32767")
        if (isinstance(self.period_seconds, bool)
                or not isinstance(self.period_seconds, (float, int))
                or not math.isfinite(self.period_seconds)
                or not 2 <= self.period_seconds <= 30):
            raise ValueError("period_seconds must be a finite number between 2 and 30")

    def point(self, elapsed: float) -> tuple[int, int]:
        """Calculate within the configured DMX window, continuously in phase."""
        if not math.isfinite(elapsed):
            raise ValueError("elapsed must be finite")
        theta = 2 * math.pi * max(0.0, elapsed) / self.period_seconds + math.radians(self.phase_degrees)
        if self.kind in {"circle", "ellipse"}:
            x, y = math.sin(theta), math.cos(theta)
        elif self.kind == "figure8":
            x, y = math.sin(theta), math.sin(2 * theta) / 2
        elif self.kind == "vertical":
            x, y = 0.0, math.sin(theta)
        elif self.kind == "diagonal":
            x = y = math.sin(theta)
        elif self.kind == "wave":
            x, y = math.sin(theta), math.sin(3 * theta)
        elif self.kind == "square":
            # Rounded square avoids instantaneous corner changes.
            x, y = math.tanh(3 * math.sin(theta)), math.tanh(3 * math.cos(theta))
        elif self.kind == "spiral":
            # Smooth periodic expanding/contracting spiral, no reset jump.
            radius = (1 - math.cos(theta)) / 2
            x, y = radius * math.sin(2 * theta), radius * math.cos(2 * theta)
        else:  # sweep: eased horizontal movement
            x = -math.cos(theta)
            y = 0.0
        return (
            clamp16(self.center_pan + self.radius_pan * x * (-1 if self.invert_pan else 1)),
            clamp16(self.center_tilt + self.radius_tilt * y * (-1 if self.invert_tilt else 1)),
        )

    def as_dict(self) -> dict:
        return {
            "kind": self.kind, "center_pan": self.center_pan,
            "center_tilt": self.center_tilt,
            "radius_pan": self.radius_pan, "radius_tilt": self.radius_tilt,
            "period_seconds": self.period_seconds,
            "invert_pan": self.invert_pan, "invert_tilt": self.invert_tilt,
            "phase_degrees": self.phase_degrees,
        }


class EffectRunner:
    """A single effect owns a target, but the MotionPlanner owns the DMX slots."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.config: EffectConfig | None = None
        self.started_at: float | None = None
        self._last_point: tuple[int, int] | None = None

    @property
    def active(self) -> bool:
        return self.config is not None

    def start(self, config: EffectConfig, started_at: float | None = None) -> None:
        self.config = config
        self.started_at = self.clock() if started_at is None else started_at
        self._last_point = None

    def stop(self) -> None:
        self.config = None
        self.started_at = None
        self._last_point = None

    def next_point(self, now: float | None = None) -> tuple[int, int] | None:
        if self.config is None or self.started_at is None:
            return None
        timestamp = self.clock() if now is None else now
        point = self.config.point(max(0.0, timestamp - self.started_at))
        if point == self._last_point:
            return None
        self._last_point = point
        return point

    def status(self) -> dict:
        return {
            "active": self.active,
            "effect": self.config.as_dict() if self.config else None,
            "source": "automatic" if self.active else "manual",
            "physical_position_measured": False,
        }
