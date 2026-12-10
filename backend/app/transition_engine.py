"""Offline transition sampling; does not transmit DMX."""
from math import isfinite
from .scene_engine import Scene, Cue, interpolate

CURVES = ("direct", "linear", "smooth", "cinematic")

def curve(progress: float, mode: str = "smooth") -> float:
    if mode not in CURVES or not isfinite(progress):
        raise ValueError("Invalid transition")
    t = max(0.0, min(1.0, progress))
    if mode == "direct":
        return 1.0
    if mode == "linear":
        return t
    if mode == "smooth":
        return t*t*(3-2*t)
    return t*t*t*(t*(6*t-15)+10)

def sample(previous: Scene, cue: Cue, elapsed: float, mode: str = "smooth"):
    """Fade first, then hold. Caller owns clock and output safety."""
    if not isfinite(elapsed) or elapsed < 0:
        raise ValueError("Invalid elapsed time")
    progress = curve(elapsed / cue.fade if cue.fade else 1.0, mode)
    values = interpolate(previous, cue.scene, progress)
    # Discrete channels switch at midpoint; shutter closes immediately,
    # and opens only when the transition completes.
    for fixture, channels in values.items():
        old = previous.fixtures.get(fixture, {})
        for ch in channels:
            if ch in (3,10,11,12,13) or ch not in old:
                continue
            if ch == 2:
                if channels[ch] != 0 and progress < 1:
                    channels[ch] = 0
            elif progress < .5:
                channels[ch] = old[ch]
    return {"fixtures": values, "progress": progress,
            "complete": elapsed >= cue.fade + cue.hold}
