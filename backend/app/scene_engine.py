"""Pure scene/timeline model. No network output or hardware side effects."""
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class Scene:
    name: str
    fixtures: dict[str, dict[int, int]]

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 80:
            raise ValueError("Invalid scene name")
        if not self.fixtures or len(self.fixtures) > 8:
            raise ValueError("Expected 1 to 8 fixtures")
        clean = {}
        for fixture, channels in self.fixtures.items():
            if not isinstance(fixture, str) or not fixture or not channels:
                raise ValueError("Invalid fixture")
            for ch, value in channels.items():
                if type(ch) is not int or not 1 <= ch <= 14:
                    raise ValueError("Only channels 1–14 are permitted")
                if type(value) is not int or not 0 <= value <= 255:
                    raise ValueError("Invalid DMX value")
            for hi, lo in ((10, 11), (12, 13)):
                if (hi in channels) != (lo in channels):
                    raise ValueError("Position requires both 16-bit bytes")
            clean[fixture] = dict(channels)
        object.__setattr__(self, "fixtures", clean)

@dataclass(frozen=True)
class Cue:
    scene: Scene
    hold: float = 5
    fade: float = 1

    def __post_init__(self):
        for value in (self.hold, self.fade):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not 0 <= value <= 300:
                raise ValueError("Invalid cue duration")
        if self.hold + self.fade <= 0:
            raise ValueError("Empty cue")

def interpolate(previous, target, progress):
    """Interpolate dimmer and complete 16-bit positions; snap wheel channels."""
    if not isfinite(progress):
        raise ValueError("Invalid progress")
    p = max(0, min(1, progress))
    result = {}
    for fixture, channels in target.fixtures.items():
        old = previous.fixtures.get(fixture, {})
        values = dict(channels)
        if 3 in channels and 3 in old:
            values[3] = round(old[3] + (channels[3] - old[3]) * p)
        for hi, lo in ((10, 11), (12, 13)):
            if all(c in channels and c in old for c in (hi, lo)):
                a, b = old[hi]*256+old[lo], channels[hi]*256+channels[lo]
                v = round(a + (b-a)*p)
                values[hi], values[lo] = v >> 8, v & 255
        result[fixture] = values
    return result
