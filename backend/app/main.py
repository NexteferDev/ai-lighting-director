import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from .api_models import (
    ChannelUpdateRequest,
    IntensityUpdateRequest,
    PositionUpdateRequest,
    MotionSettingsRequest,
    EffectStartRequest,
    GroupEffectRequest,
    PreviewRequest,
    MusicStartRequest,
    MusicBeatRequest,
)
from .sacn_service import OutputServiceError, SacnOutput, SacnSettings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE = Path(__file__).resolve().parents[1]
load_dotenv(BASE / ".env", override=True)
FIXTURES_FILE = BASE / "data" / "fixtures.json"


def load_config() -> dict[str, Any]:
    return json.loads(FIXTURES_FILE.read_text(encoding="utf-8"))


config = load_config()
settings = SacnSettings.from_env()
configured_fixtures = [dict(fixture) for fixture in config["fixtures"]]
if "SACN_UNIVERSE" in os.environ:
    for fixture in configured_fixtures:
        fixture["universe"] = settings.universe
output = SacnOutput(configured_fixtures, settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await asyncio.to_thread(output.start)
    except OSError:
        logger.exception("sACN sender could not start; API remains available in degraded mode")
    try:
        yield
    finally:
        await asyncio.to_thread(output.close)


app = FastAPI(title="AI Lighting Director API", version="0.5.0-dev", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type"],
)


def invoke(call: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    try:
        return call(*args, **kwargs)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OutputServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/health")
def health() -> dict[str, Any]:
    status = output.status()
    return {
        "status": "ok" if status["last_error"] is None else "degraded",
        "physical_output": "enabled" if status["output_enabled"] else "disabled",
        "sacn": status,
    }


@app.get("/api/fixtures")
def get_fixtures() -> dict[str, Any]:
    result = load_config()
    status = output.status()
    result["physical_output_enabled"] = status["output_enabled"]
    for fixture in result["fixtures"]:
        fixture["universe"] = output.fixtures[fixture["id"]]["universe"]
        fixture["supported_for_control"] = output.is_controllable(fixture)
        if fixture["supported_for_control"]:
            fixture["current_values"] = output.fixture_values(fixture["id"])
    return result


@app.post("/api/preview")
def preview_scene(request: PreviewRequest) -> dict[str, Any]:
    fixture_config = load_config()
    return {
        "mode": "preview_only",
        "physical_output_enabled": output.status()["output_enabled"],
        "scene": {
            "description": request.description,
            "color": request.color,
            "movement": request.movement,
            "intensity_percent": request.intensity,
        },
        "fixture_count": len(fixture_config["fixtures"]),
        "unverified_profiles": [
            fixture["id"]
            for fixture in fixture_config["fixtures"]
            if fixture["channel_map_status"] != "verified"
        ],
        "message": "Vista previa generada. No se enviaron valores DMX.",
    }


@app.get("/api/output/status")
def output_status() -> dict[str, Any]:
    return output.status()


@app.get("/api/output/errors")
def output_errors() -> dict[str, Any]:
    return output.errors()


@app.post("/api/output/enable")
def enable_output() -> dict[str, Any]:
    return invoke(output.enable)


@app.post("/api/output/disable")
async def disable_output() -> dict[str, Any]:
    return await asyncio.to_thread(invoke, output.disable)


@app.post("/api/output/blackout")
def blackout() -> dict[str, Any]:
    return invoke(output.blackout)


@app.get("/api/fixtures/{fixture_id}/values")
def fixture_values(fixture_id: str) -> dict[str, Any]:
    return invoke(output.fixture_values, fixture_id)


@app.patch("/api/fixtures/{fixture_id}/channels")
def update_channels(
    fixture_id: str, request: ChannelUpdateRequest
) -> dict[str, Any]:
    return invoke(output.update_channels, fixture_id, request.channels)


@app.post("/api/fixtures/{fixture_id}/position")
def update_position(
    fixture_id: str, request: PositionUpdateRequest
) -> dict[str, Any]:
    return invoke(output.update_position, fixture_id, request.pan, request.tilt)


@app.post("/api/fixtures/{fixture_id}/intensity")
def update_intensity(
    fixture_id: str, request: IntensityUpdateRequest
) -> dict[str, Any]:
    return invoke(output.update_intensity, fixture_id, request.dimmer, request.shutter)


@app.get("/api/universes/{universe}/dmx")
def universe_buffer(universe: int) -> dict[str, Any]:
    return invoke(output.universe_buffer, universe)


@app.get("/api/fixtures/{fixture_id}/motion")
def motion_status(fixture_id: str) -> dict[str, Any]:
    return invoke(output.motion_status, fixture_id)


@app.patch("/api/fixtures/{fixture_id}/motion")
def motion_configuration(fixture_id: str, request: MotionSettingsRequest) -> dict[str, Any]:
    return invoke(output.configure_motion, fixture_id, **request.model_dump(exclude_none=True))


@app.get("/api/fixtures/{fixture_id}/effect")
def effect_status(fixture_id: str) -> dict[str, Any]:
    return invoke(output.effect_status, fixture_id)


@app.post("/api/fixtures/{fixture_id}/effect/start")
def start_effect(fixture_id: str, request: EffectStartRequest) -> dict[str, Any]:
    return invoke(output.start_effect, fixture_id, **request.model_dump())


@app.post("/api/fixtures/{fixture_id}/effect/stop")
def stop_effect(fixture_id: str) -> dict[str, Any]:
    return invoke(output.stop_effect, fixture_id)


@app.post("/api/effects/group/start")
def start_group_effect(request: GroupEffectRequest):
    return invoke(output.start_group_effect, **request.model_dump())


@app.post("/api/effects/group/stop")
def stop_group_effect():
    return invoke(output.stop_group_effect)

@app.post("/api/music/start")
def music_start(request: MusicStartRequest):
    return invoke(output.music_start, **request.model_dump())

@app.post("/api/music/beat")
def music_beat(request: MusicBeatRequest):
    return invoke(output.music_beat, **request.model_dump())

@app.post("/api/music/stop")
def music_stop():
    return invoke(output.music_stop)
