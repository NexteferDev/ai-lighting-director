"""Deterministic, hardware-independent 16-bit Pan/Tilt motion planner.

Positions are commanded DMX values, not measured fixture positions.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

MAX_DMX = 65535
MODES = {"direct", "smooth", "cinematic"}


def clamp16(value: float) -> int:
    return max(0, min(MAX_DMX, int(round(value))))


def encode16(value: int) -> tuple[int, int]:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= MAX_DMX:
        raise ValueError("16-bit position must be an integer from 0 to 65535")
    return (value >> 8, value & 0xFF)


@dataclass
class Axis:
    position: float = 32768.0
    target: int = 32768
    velocity: float = 0.0

    def reset(self, position: int) -> None:
        self.position = float(position)
        self.target = position
        self.velocity = 0.0

    def advance(self, dt: float, max_speed: float, max_accel: float, direct: bool) -> bool:
        previous = clamp16(self.position)
        if direct:
            self.position = float(self.target)
            self.velocity = 0.0
            return previous != self.target
        delta = self.target - self.position
        if abs(delta) < 0.5 and abs(self.velocity) < 1.0:
            self.position = float(self.target)
            self.velocity = 0.0
            return previous != self.target
        direction = 1.0 if delta > 0 else -1.0
        braking_velocity = direction * min(max_speed, math.sqrt(2.0 * max_accel * abs(delta)))
        max_change = max_accel * dt
        change = max(-max_change, min(max_change, braking_velocity - self.velocity))
        self.velocity += change
        travel = self.velocity * dt
        if abs(travel) >= abs(delta) and (travel == 0 or travel * delta >= 0):
            self.position = float(self.target)
            self.velocity = 0.0
        else:
            self.position = max(0.0, min(float(MAX_DMX), self.position + travel))
        return previous != clamp16(self.position)


class MotionPlanner:
    def __init__(self, pan: int = 32768, tilt: int = 32768, clock=time.monotonic):
        self.pan = Axis()
        self.tilt = Axis()
        self.clock = clock
        self.mode = "smooth"
        self.speed = 75
        self.acceleration = 70
        self.smoothness = 45
        self.target_updated_at: float | None = None
        self.last_applied_latency_ms: float | None = None
        self.ticks = 0
        self.measured_hz = 0.0
        self._last_tick: float | None = None
        self.reset(pan, tilt)

    def reset(self, pan: int, tilt: int) -> None:
        self.pan.reset(pan)
        self.tilt.reset(tilt)
        self.target_updated_at = None
        self.last_applied_latency_ms = None
        self._last_tick = None

    def cancel(self) -> None:
        self.pan.reset(clamp16(self.pan.position))
        self.tilt.reset(clamp16(self.tilt.position))
        self.target_updated_at = None

    def target(self, pan: int | None = None, tilt: int | None = None) -> None:
        if pan is None and tilt is None:
            raise ValueError("Pan or Tilt target is required")
        for name, value in (("pan", pan), ("tilt", tilt)):
            if value is not None:
                encode16(value)
                getattr(self, name).target = value
        self.target_updated_at = self.clock()

    def configure(self, *, mode: str | None = None, speed: int | None = None,
                  acceleration: int | None = None, smoothness: int | None = None) -> None:
        if mode is not None and mode not in MODES:
            raise ValueError("Mode must be direct, smooth or cinematic")
        for name, value in (("speed", speed), ("acceleration", acceleration), ("smoothness", smoothness)):
            if value is not None and (not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100):
                raise ValueError(f"{name} must be an integer between 0 and 100")
        if mode is not None:
            if mode == "direct" and self.mode != "direct":
                self.pan.velocity = self.tilt.velocity = 0.0
            self.mode = mode
        if speed is not None:
            self.speed = speed
        if acceleration is not None:
            self.acceleration = acceleration
        if smoothness is not None:
            self.smoothness = smoothness

    def advance(self, dt: float, now: float | None = None) -> bool:
        if not math.isfinite(dt) or dt < 0:
            raise ValueError("dt must be finite and nonnegative")
        dt = min(dt, 0.10)
        if now is None:
            now = self.clock()
        if self._last_tick is not None and now > self._last_tick:
            frequency = 1.0 / (now - self._last_tick)
            self.measured_hz = frequency if self.measured_hz == 0 else .85 * self.measured_hz + .15 * frequency
        self._last_tick = now
        self.ticks += 1
        if self.mode == "cinematic":
            base_speed, base_acceleration = 9000.0, 24000.0
        else:
            base_speed, base_acceleration = 42000.0, 160000.0
        max_speed = max(1.0, base_speed * max(self.speed, 1) / 100)
        max_acceleration = max(1.0, base_acceleration * max(self.acceleration, 1) / 100)
        max_acceleration *= (1.5 - 1.3 * self.smoothness / 100.0)
        is_direct = self.mode == "direct"
        changed = self.pan.advance(dt, max_speed, max_acceleration, is_direct)
        changed = self.tilt.advance(dt, max_speed, max_acceleration, is_direct) or changed
        if changed and self.target_updated_at is not None:
            self.last_applied_latency_ms = max(0.0, (now - self.target_updated_at) * 1000.0)
            self.target_updated_at = None
        return changed

    def snapshot(self) -> dict:
        return {
            "mode": self.mode, "speed": self.speed,
            "acceleration": self.acceleration, "smoothness": self.smoothness,
            "target_pan": self.pan.target, "target_tilt": self.tilt.target,
            "commanded_pan": clamp16(self.pan.position), "commanded_tilt": clamp16(self.tilt.position),
            "velocity_pan": round(self.pan.velocity, 2), "velocity_tilt": round(self.tilt.velocity, 2),
            "tick_hz_estimate": round(self.measured_hz, 2),
            "internal_target_to_first_step_ms": None if self.last_applied_latency_ms is None else round(self.last_applied_latency_ms, 2),
            "ticks": self.ticks, "position_is_measured": False,
        }
