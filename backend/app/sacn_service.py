import ipaddress
import secrets
import math
import logging
import os
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable

from .motion_engine import MotionPlanner, encode16
from .effects_engine import EffectConfig, EffectRunner

logger = logging.getLogger(__name__)

DMX_CHANNELS = 512
HUNTER_CHANNELS = 16
CHANNEL_NAMES = {
    1: "Color wheel",
    2: "Shutter",
    3: "Dimmer",
    4: "Gobo wheel",
    5: "Prisms",
    6: "Linear prism rotation",
    7: "Circular prism rotation",
    8: "Frost",
    9: "Focus",
    10: "Pan",
    11: "Pan fine",
    12: "Tilt",
    13: "Tilt fine",
    14: "Pan/tilt speed",
    15: "Reset",
    16: "Lamp control",
}
SAFE_SHUTTER_VALUES = {0, 105, 210, 255}


class OutputServiceError(RuntimeError):
    pass


class SacnSettings:
    def __init__(
        self,
        bind_address: str = "127.0.0.1",
        universe: int = 1,
        fps: int = 40,
        multicast: bool = True,
        pan_initial: int = 32768,
        tilt_initial: int = 32768,
        safe_interval: float = 0.25,
    ):
        try:
            ipaddress.ip_address(bind_address)
        except ValueError as exc:
            raise ValueError("SACN_BIND_ADDRESS must be a valid IP address") from exc
        if not 1 <= universe <= 63999:
            raise ValueError("SACN_UNIVERSE must be between 1 and 63999")
        if not 1 <= fps <= 44:
            raise ValueError("SACN_FPS must be between 1 and 44")
        if not 0 <= pan_initial <= 65535 or not 0 <= tilt_initial <= 65535:
            raise ValueError("Initial Pan and Tilt must be between 0 and 65535")
        if not 0 <= safe_interval <= 5:
            raise ValueError("SACN_SAFE_INTERVAL must be between 0 and 5 seconds")
        self.bind_address = bind_address
        self.universe = universe
        self.fps = fps
        self.multicast = multicast
        self.pan_initial = pan_initial
        self.tilt_initial = tilt_initial
        self.safe_interval = safe_interval

    @classmethod
    def from_env(cls) -> "SacnSettings":
        def integer(name: str, default: int) -> int:
            try:
                return int(os.getenv(name, str(default)))
            except ValueError as exc:
                raise ValueError(f"{name} must be an integer") from exc

        multicast_value = os.getenv("SACN_MULTICAST", "true").strip().lower()
        if multicast_value not in {"true", "false", "1", "0", "yes", "no"}:
            raise ValueError("SACN_MULTICAST must be true or false")
        safe_interval_value = os.getenv("SACN_SAFE_INTERVAL", "0.25")
        try:
            safe_interval = float(safe_interval_value)
        except ValueError as exc:
            raise ValueError("SACN_SAFE_INTERVAL must be a number") from exc

        return cls(
            bind_address=os.getenv("SACN_BIND_ADDRESS", "127.0.0.1"),
            universe=integer("SACN_UNIVERSE", 1),
            fps=integer("SACN_FPS", 40),
            multicast=multicast_value in {"true", "1", "yes"},
            pan_initial=integer("SACN_PAN_INITIAL", 32768),
            tilt_initial=integer("SACN_TILT_INITIAL", 32768),
            safe_interval=safe_interval,
        )


def validate_fixture_patches(fixtures: list[dict[str, Any]]) -> None:
    fixture_ids: set[str] = set()
    occupied: dict[int, list[tuple[int, int, str]]] = {}
    for fixture in fixtures:
        fixture_id = fixture.get("id")
        if not isinstance(fixture_id, str) or not fixture_id:
            raise ValueError("Every fixture must have a non-empty id")
        if fixture_id in fixture_ids:
            raise ValueError(f"Duplicate fixture id: {fixture_id}")
        fixture_ids.add(fixture_id)

        universe = fixture.get("universe")
        start = fixture.get("start_address")
        channels = fixture.get("mode_channels")
        if not isinstance(universe, int) or not 1 <= universe <= 63999:
            raise ValueError(f"{fixture_id}: universe must be between 1 and 63999")
        if not isinstance(start, int) or not 1 <= start <= DMX_CHANNELS:
            raise ValueError(f"{fixture_id}: start_address must be between 1 and 512")
        if not isinstance(channels, int) or channels < 1 or start + channels - 1 > DMX_CHANNELS:
            raise ValueError(f"{fixture_id}: DMX patch exceeds channel 512")

        first = start
        last = start + channels - 1
        for other_first, other_last, other_id in occupied.setdefault(universe, []):
            if first <= other_last and other_first <= last:
                raise ValueError(
                    f"Fixture patch overlap in universe {universe}: {fixture_id} "
                    f"({first}-{last}) overlaps {other_id} ({other_first}-{other_last})"
                )
        occupied[universe].append((first, last, fixture_id))


class SacnOutput:
    def __init__(
        self,
        fixtures: list[dict[str, Any]],
        settings: SacnSettings | None = None,
        sender_factory: Callable[..., Any] | None = None,
    ):
        validate_fixture_patches(fixtures)
        self.settings = settings or SacnSettings.from_env()
        self.fixtures = {fixture["id"]: dict(fixture) for fixture in fixtures}
        self._sender_factory = sender_factory
        self._sender: Any | None = None
        self._lock = threading.RLock()
        self._buffers: dict[int, list[int]] = {}
        self._active_universes: set[int] = set()
        self._enabled = False
        self._disabling = False
        self._started = False
        self._frames_submitted = 0
        self._errors: deque[dict[str, str]] = deque(maxlen=50)
        self._last_error: str | None = None
        self._created_at = datetime.now(timezone.utc)
        self._motions: dict[str, MotionPlanner] = {
            fixture["id"]: MotionPlanner(self.settings.pan_initial, self.settings.tilt_initial)
            for fixture in fixtures if self._is_controllable(fixture)
        }
        self._effects: dict[str, EffectRunner] = {
            fixture_id: EffectRunner() for fixture_id in self._motions
        }
        self._music = None
        self._motion_stop = threading.Event()
        self._motion_thread: threading.Thread | None = None
        for fixture in fixtures:
            self._buffers.setdefault(fixture["universe"], [0] * DMX_CHANNELS)

    def _record_error(self, operation: str, exc: Exception) -> None:
        message = f"{operation}: {exc}"
        self._last_error = message
        self._errors.append(
            {"timestamp": datetime.now(timezone.utc).isoformat(), "message": message}
        )
        logger.exception("sACN %s failed", operation, exc_info=exc)

    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            try:
                factory = self._sender_factory
                if factory is None:
                    import sacn

                    factory = sacn.sACNsender
                sender = factory(
                    bind_address=self.settings.bind_address,
                    source_name="AI Lighting Director",
                    fps=self.settings.fps,
                )
                sender.start()
                self._sender = sender
                self._started = True
                self._motion_stop.clear()
                self._motion_thread = threading.Thread(
                    target=self._motion_loop, name="motion-planner", daemon=True
                )
                self._motion_thread.start()
                logger.info(
                    "sACN sender started (bind=%s, fps=%s); physical output remains disabled",
                    self.settings.bind_address,
                    self.settings.fps,
                )
            except Exception as exc:
                self._record_error("start", exc)
                raise

    def _motion_loop(self) -> None:
        """Advance *commanded* positions periodically; no physical feedback is available."""
        period = 1.0 / self.settings.fps
        previous = time.monotonic()
        deadline = previous + period
        while not self._motion_stop.is_set():
            if self._motion_stop.wait(max(0.0, deadline - time.monotonic())):
                break
            now = time.monotonic()
            elapsed = min(0.1, max(0.0, now - previous))
            previous = now
            deadline += period
            if deadline <= now:
                deadline = now + period
            with self._lock:
                if not self._enabled or self._disabling:
                    continue
                if self._music and now > self._music['deadline']:
                    self._stop_music_locked()
                changed: set[int] = set()
                for fixture_id, planner in self._motions.items():
                    point = self._effects[fixture_id].next_point(now)
                    if point is not None:
                        planner.target(*point)
                    if planner.advance(elapsed, now):
                        fixture = self.fixtures[fixture_id]
                        buffer = self._buffers[fixture["universe"]]
                        offset = fixture["start_address"] - 1
                        buffer[offset + 9:offset + 13] = [
                            *encode16(planner.snapshot()["commanded_pan"]),
                            *encode16(planner.snapshot()["commanded_tilt"]),
                        ]
                        changed.add(fixture["universe"])
                for universe in changed:
                    try:
                        self._publish_locked(universe)
                    except OutputServiceError:
                        # Keep the sender's error visible; avoid killing the motion worker.
                        pass

    def _stop_music_locked(self):
        if self._music:
            for item in self._music["fixtures"]:
                self._motions[item["fixture_id"]].cancel()
            self._music = None

    def music_start(self, fixtures):
        with self._lock:
            if not self._enabled or self._disabling:
                raise OutputServiceError("Enable output first")
            ids = set()
            for item in fixtures:
                fid = item["fixture_id"]
                self._fixture(fid)
                if fid in ids:
                    raise ValueError("Duplicate fixture")
                ids.add(fid)
                values = self.fixture_values(fid)["channels"]
                if values[2] or values[3]:
                    raise ValueError("Close shutter and set dimmer to zero first")
            self.stop_group_effect()
            token = secrets.token_urlsafe(24)
            self._music = {"token": token, "fixtures": fixtures, "deadline": time.monotonic()+1.5, "phase": 0}
            return {"token": token}

    def music_beat(self, token, amplitude, mirror, amplitude_tilt=None):
        with self._lock:
            m = self._music
            if not m or m["token"] != token or time.monotonic()>m["deadline"] or not self._enabled or self._disabling:
                self._stop_music_locked()
                raise OutputServiceError("Music session expired; start again")
            m["deadline"] = time.monotonic()+1.5
            if amplitude is not None:
                m["phase"] += math.pi/2
                for i,item in enumerate(m["fixtures"]):
                    pan = item["center_pan"] + math.sin(m["phase"])*amplitude*(-1 if bool(item["invert_pan"]) != bool(mirror and i%2) else 1)
                    tilt = item["center_tilt"] + math.cos(m["phase"])*(amplitude_tilt if amplitude_tilt is not None else amplitude*.6)*(-1 if item["invert_tilt"] else 1)
                    self._motions[item["fixture_id"]].target(round(max(0,min(65535,pan))),round(max(0,min(65535,tilt))))
            return {"active": True}

    def music_stop(self):
        with self._lock:
            self._stop_music_locked()
            return {"active": False}

    def motion_status(self, fixture_id: str) -> dict[str, Any]:
        with self._lock:
            self._fixture(fixture_id)
            return dict(self._motions[fixture_id].snapshot(),
                        fixture_id=fixture_id, output_enabled=self._enabled)

    def configure_motion(self, fixture_id: str, *,
                         mode: str | None = None, speed: int | None = None,
                         acceleration: int | None = None,
                         smoothness: int | None = None) -> dict[str, Any]:
        with self._lock:
            self._fixture(fixture_id)
            if self._disabling:
                raise OutputServiceError("Output is being disabled")
            planner = self._motions[fixture_id]
            planner.configure(mode=mode, speed=speed,
                              acceleration=acceleration, smoothness=smoothness)
            return self.motion_status(fixture_id)

    def effect_status(self, fixture_id: str) -> dict[str, Any]:
        with self._lock:
            self._fixture(fixture_id)
            return dict(
                self._effects[fixture_id].status(),
                fixture_id=fixture_id,
                output_enabled=self._enabled,
            )

    def start_effect(self, fixture_id: str, kind: str, radius_pan: int,
                     radius_tilt: int, period_seconds: float) -> dict[str, Any]:
        with self._lock:
            self._stop_music_locked()
            self._fixture(fixture_id)
            if not self._enabled or self._disabling:
                raise OutputServiceError("Enable output before starting an automatic effect")
            planner = self._motions[fixture_id]
            config = EffectConfig(
                kind=kind,
                center_pan=round(planner.pan.position),
                center_tilt=round(planner.tilt.position),
                radius_pan=radius_pan,
                radius_tilt=radius_tilt,
                period_seconds=period_seconds,
            )
            # Automatic effects may not change shutter, dimmer, or optical channels.
            self._effects[fixture_id].start(config)
            return self.effect_status(fixture_id)

    def start_group_effect(self, fixtures, kind, radius_pan, radius_tilt, period_seconds):
        with self._lock:
            self._stop_music_locked()
            if not self._enabled or self._disabling:
                raise OutputServiceError("Enable output before starting an automatic effect")
            configs = {}
            for item in fixtures:
                item = dict(item)
                fixture_id = item.pop("fixture_id")
                self._fixture(fixture_id)
                if fixture_id in configs:
                    raise ValueError("Duplicate fixture")
                configs[fixture_id] = EffectConfig(kind=kind, radius_pan=radius_pan,
                    radius_tilt=radius_tilt, period_seconds=period_seconds, **item)
            started = time.monotonic()
            for fixture_id, config in configs.items():
                self._effects[fixture_id].start(config, started)
            return {"fixtures": [self.effect_status(i) for i in configs]}

    def stop_group_effect(self):
        with self._lock:
            self._stop_music_locked()
            for fixture_id in self._effects:
                self.stop_effect(fixture_id)
            return {"fixtures": [self.effect_status(i) for i in self._effects]}

    def stop_effect(self, fixture_id: str) -> dict[str, Any]:
        with self._lock:
            self._stop_music_locked()
            self._fixture(fixture_id)
            self._effects[fixture_id].stop()
            self._motions[fixture_id].cancel()
            return self.effect_status(fixture_id)

    def _require_started(self) -> Any:
        if not self._started or self._sender is None:
            raise OutputServiceError(
                "The sACN sender is not available; check SACN_BIND_ADDRESS and startup errors"
            )
        return self._sender

    def _fixture(self, fixture_id: str) -> dict[str, Any]:
        fixture = self.fixtures.get(fixture_id)
        if fixture is None:
            raise KeyError(f"Unknown fixture: {fixture_id}")
        if not self._is_controllable(fixture):
            raise ValueError(
                f"{fixture_id} is not enabled for control: only physically patched "
                "Hunter 300 fixtures with a verified 16-channel profile are supported"
            )
        return fixture

    @staticmethod
    def _is_controllable(fixture: dict[str, Any]) -> bool:
        return (
            fixture.get("profile") == "Hunter 300"
            and fixture.get("mode_channels") == HUNTER_CHANNELS
            and fixture.get("channel_map_status") == "verified"
            and fixture.get("patch_status") == "verified"
        )

    def is_controllable(self, fixture: dict[str, Any]) -> bool:
        return self._is_controllable(fixture)

    def controllable_fixtures(self) -> list[dict[str, Any]]:
        return [
            dict(fixture)
            for fixture in self.fixtures.values()
            if self._is_controllable(fixture)
        ]

    def _publish_locked(self, universe: int) -> None:
        if not self._enabled or universe not in self._active_universes:
            return
        sender = self._require_started()
        try:
            output = sender[universe]
            output.multicast = self.settings.multicast
            output.dmx_data = tuple(self._buffers[universe])
            self._frames_submitted += 1
        except Exception as exc:
            self._record_error(f"publish universe {universe}", exc)
            raise OutputServiceError(f"Could not submit sACN data: {exc}") from exc

    def enable(self) -> dict[str, Any]:
        with self._lock:
            sender = self._require_started()
            if self._disabling:
                raise OutputServiceError("Output is currently being disabled")
            if self._enabled:
                return self.status()

            fixtures = self.controllable_fixtures()
            if not fixtures:
                raise OutputServiceError("No verified, patched Hunter 300 fixtures are available")

            universes = {fixture["universe"] for fixture in fixtures}
            for fixture in fixtures:
                buffer = self._buffers[fixture["universe"]]
                start = fixture["start_address"] - 1
                buffer[start + 1] = 0
                buffer[start + 2] = 0
                buffer[start + 9] = self.settings.pan_initial >> 8
                buffer[start + 10] = self.settings.pan_initial & 255
                buffer[start + 11] = self.settings.tilt_initial >> 8
                buffer[start + 12] = self.settings.tilt_initial & 255
                self._effects[fixture["id"]].stop()
                self._motions[fixture["id"]].reset(
                    self.settings.pan_initial, self.settings.tilt_initial
                )
                buffer[start + 14] = 0
                buffer[start + 15] = 0

            attempted: list[int] = []
            try:
                for universe in sorted(universes):
                    attempted.append(universe)
                    self._active_universes.add(universe)
                    sender.activate_output(universe)
                    output = sender[universe]
                    if output is None:
                        raise OutputServiceError(
                            f"Universe {universe} was activated but has no output object"
                        )
                    output.multicast = self.settings.multicast
                self._enabled = True
                for universe in sorted(universes):
                    self._publish_locked(universe)
            except Exception as exc:
                rollback_errors = []
                for universe in reversed(attempted):
                    try:
                        sender.deactivate_output(universe)
                    except Exception as cleanup_exc:
                        self._record_error(f"deactivate universe {universe}", cleanup_exc)
                        rollback_errors.append((universe, cleanup_exc))
                    else:
                        self._active_universes.discard(universe)
                self._enabled = bool(self._active_universes)
                self._record_error("enable output", exc)
                if rollback_errors:
                    failed_universes = sorted(self._active_universes)
                    raise OutputServiceError(
                        f"Could not enable sACN output and rollback failed; "
                        f"universes may remain active: {failed_universes}"
                    ) from exc
                if isinstance(exc, OutputServiceError):
                    raise
                raise OutputServiceError(f"Could not enable sACN output: {exc}") from exc
            logger.warning("sACN output enabled; physical fixture receipt is not confirmed")
            return self.status()

    def disable(self) -> dict[str, Any]:
        with self._lock:
            self._stop_music_locked()
            if not self._enabled:
                return self.status()
            if self._disabling:
                raise OutputServiceError("Output is already being disabled")
            sender = self._require_started()
            self._disabling = True
            for effect in self._effects.values():
                effect.stop()
            for planner in self._motions.values():
                planner.cancel()
            for fixture in self.controllable_fixtures():
                start = fixture["start_address"] - 1
                buffer = self._buffers[fixture["universe"]]
                buffer[start + 1] = 0
                buffer[start + 2] = 0
            try:
                for universe in sorted(self._active_universes):
                    self._publish_locked(universe)
            except Exception:
                self._disabling = False
                raise

        try:
            if self.settings.safe_interval:
                time.sleep(self.settings.safe_interval)
        except BaseException:
            with self._lock:
                self._disabling = False
            raise

        with self._lock:
            deactivation_errors = []
            for universe in sorted(self._active_universes):
                try:
                    sender.deactivate_output(universe)
                except Exception as exc:
                    self._record_error(f"deactivate universe {universe}", exc)
                    deactivation_errors.append((universe, exc))
                else:
                    self._active_universes.discard(universe)
            self._enabled = bool(self._active_universes)
            self._disabling = False
            if deactivation_errors:
                universe, exc = deactivation_errors[0]
                raise OutputServiceError(
                    f"Could not deactivate universe {universe}: {exc}"
                ) from exc
            logger.info("sACN output disabled after transmitting a safe shutter/dimmer state")
            return self.status()

    def close(self) -> None:
        try:
            self.disable()
        finally:
            self._motion_stop.set()
            if self._motion_thread is not None:
                self._motion_thread.join(timeout=2.0)
            with self._lock:
                sender = self._sender
                self._enabled = False
                self._active_universes.clear()
                if sender is not None and self._started:
                    try:
                        sender.stop()
                    except Exception as exc:
                        self._record_error("stop sender", exc)
                        raise OutputServiceError(f"Could not stop sACN sender: {exc}") from exc
                self._started = False
                self._sender = None

    def update_channels(self, fixture_id: str, channels: dict[int, int]) -> dict[str, Any]:
        if not channels:
            raise ValueError("At least one channel update is required")
        for channel, value in channels.items():
            if not 1 <= channel <= HUNTER_CHANNELS:
                raise ValueError(f"Relative channel must be between 1 and {HUNTER_CHANNELS}")
            if not 0 <= value <= 255:
                raise ValueError(f"Channel {channel} value must be between 0 and 255")
        if 15 in channels or 16 in channels:
            raise ValueError("Reset and lamp-control channels are not exposed for ordinary operation")
        if 2 in channels and channels[2] not in SAFE_SHUTTER_VALUES:
            raise ValueError("Shutter accepts only verified values: 0, 105, 210, or 255")

        with self._lock:
            self._stop_music_locked()
            fixture = self._fixture(fixture_id)
            if self._disabling:
                raise OutputServiceError("Output is being disabled; channel changes are temporarily blocked")
            buffer = self._buffers[fixture["universe"]]
            offset = fixture["start_address"] - 1
            motion_channels = set(channels).intersection({10, 11, 12, 13})
            # Backward-compatible single-byte updates: merge with the last
            # commanded complete axis, then submit a coherent 16-bit target.
            existing_pan = self._motions[fixture_id].pan.target
            existing_tilt = self._motions[fixture_id].tilt.target
            pan = ((channels.get(10, existing_pan >> 8) << 8)
                   | channels.get(11, existing_pan & 255)) if motion_channels.intersection({10, 11}) else None
            tilt = ((channels.get(12, existing_tilt >> 8) << 8)
                    | channels.get(13, existing_tilt & 255)) if motion_channels.intersection({12, 13}) else None
            if pan is not None or tilt is not None:
                # Manual controls always preempt the running automatic effect.
                self._effects[fixture_id].stop()
                self._motions[fixture_id].target(pan, tilt)
            # Direct updates are retained while output is disabled for compatibility.
            # When enabled, the periodic planner exclusively owns four position slots.
            for channel, value in channels.items():
                if not self._enabled or channel not in motion_channels:
                    buffer[offset + channel - 1] = value
            if not self._enabled or len(channels) != len(motion_channels):
                self._publish_locked(fixture["universe"])
            return self.fixture_values(fixture_id)

    def update_position(
        self, fixture_id: str, pan: int | None, tilt: int | None
    ) -> dict[str, Any]:
        updates: dict[int, int] = {}
        for value, coarse, fine in ((pan, 10, 11), (tilt, 12, 13)):
            if value is not None:
                upper, lower = encode16(value)
                updates[coarse] = upper
                updates[fine] = lower
        if not updates:
            raise ValueError("At least one of Pan or Tilt is required")
        return self.update_channels(fixture_id, updates)

    def update_intensity(
        self, fixture_id: str, dimmer: int | None, shutter: str | None
    ) -> dict[str, Any]:
        updates: dict[int, int] = {}
        if dimmer is not None:
            if not 0 <= dimmer <= 255:
                raise ValueError("Dimmer must be between 0 and 255")
            updates[3] = dimmer
        if shutter is not None:
            if shutter not in {"open", "closed"}:
                raise ValueError("Shutter must be 'open' or 'closed'")
            updates[2] = 105 if shutter == "open" else 0
        if not updates:
            raise ValueError("At least one intensity control is required")
        return self.update_channels(fixture_id, updates)

    def blackout(self) -> dict[str, Any]:
        with self._lock:
            self._stop_music_locked()
            for effect in self._effects.values():
                effect.stop()
            for planner in self._motions.values():
                planner.cancel()
            for fixture in self.controllable_fixtures():
                start = fixture["start_address"] - 1
                buffer = self._buffers[fixture["universe"]]
                buffer[start + 1] = 0
                buffer[start + 2] = 0
            for universe in sorted(self._active_universes):
                self._publish_locked(universe)
            return self.status()

    def fixture_values(self, fixture_id: str) -> dict[str, Any]:
        with self._lock:
            fixture = self._fixture(fixture_id)
            offset = fixture["start_address"] - 1
            buffer = self._buffers[fixture["universe"]]
            channels = {
                channel: buffer[offset + channel - 1]
                for channel in range(1, HUNTER_CHANNELS + 1)
            }
            return {
                "fixture_id": fixture_id,
                "universe": fixture["universe"],
                "start_address": fixture["start_address"],
                "channels": channels,
                "pan": channels[10] * 256 + channels[11],
                "tilt": channels[12] * 256 + channels[13],
            }

    def universe_buffer(self, universe: int) -> dict[str, Any]:
        if not 1 <= universe <= 63999:
            raise ValueError("Universe must be between 1 and 63999")
        with self._lock:
            buffer = self._buffers.setdefault(universe, [0] * DMX_CHANNELS)
            return {"universe": universe, "channels": list(buffer)}

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "sender_started": self._started,
                "output_enabled": self._enabled,
                "disabling": self._disabling,
                "active_universes": sorted(self._active_universes),
                "bind_address": self.settings.bind_address,
                "default_universe": self.settings.universe,
                "fps": self.settings.fps,
                "motion_worker_running": bool(self._motion_thread and self._motion_thread.is_alive()),
                "multicast": self.settings.multicast,
                "frames_submitted": self._frames_submitted,
                "packets_sent": None,
                "packets_sent_note": (
                    "sacn 1.11.0 no expone confirmación ni contador de datagramas enviados; "
                    "frames_submitted solo cuenta actualizaciones entregadas a la librería."
                ),
                "physical_hardware_confirmed": False,
                "last_error": self._last_error,
                "started_at": self._created_at.isoformat(),
            }

    def errors(self) -> dict[str, Any]:
        with self._lock:
            return {"errors": list(self._errors), "last_error": self._last_error}
