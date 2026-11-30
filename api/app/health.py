import asyncio
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import DEFAULT_DEMO_PASSWORD, Settings, settings
from app.demo import DEMO_DOMAIN
from app.deps import get_engine, get_redis

# Written by the worker (worker/worker/main.py); keep the key name in sync.
WORKER_HEARTBEAT_KEY = "worker:heartbeat"
CHECK_TIMEOUT_S = 2.0

VOICE_KEY_MISSING = "OPENAI_API_KEY is not set on the server"
VOICE_MODEL_MISSING = "OPENAI_REALTIME_MODEL is not set on the server"


class ComponentStatus(BaseModel):
    ok: bool
    error: str | None = None


class WorkerStatus(BaseModel):
    ok: bool
    last_heartbeat: datetime | None = None
    error: str | None = None


class VoiceStatus(BaseModel):
    configured: bool
    reason: str | None = None


class DemoAccount(BaseModel):
    role: Literal["guardian", "child", "reviewer", "admin"]
    email: str  # for a child: the username (children sign in with a username, ADR-0012)


class DemoAccounts(BaseModel):
    accounts: list[DemoAccount]
    password: str | None  # only the documented default; an override is never echoed
    public_access: bool = False


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    phase: int
    db: ComponentStatus
    redis: ComponentStatus
    worker: WorkerStatus
    voice: VoiceStatus
    demo: DemoAccounts | None = None  # AUTH-07: only when demo accounts are seeded


def demo_accounts(cfg: Settings) -> DemoAccounts | None:
    """Offer seeded synthetic logins; production requires explicit public-demo opt-in."""
    if (cfg.is_production and not cfg.public_demo_access) or not cfg.seed_demo_data:
        return None
    default = cfg.demo_password.get_secret_value() == DEFAULT_DEMO_PASSWORD
    return DemoAccounts(
        accounts=[
            DemoAccount(role="guardian", email=f"guardian@{DEMO_DOMAIN}"),
            DemoAccount(role="child", email="asha-demo"),
            DemoAccount(role="child", email="kabir-demo"),
            DemoAccount(role="reviewer", email=f"reviewer@{DEMO_DOMAIN}"),
            DemoAccount(role="admin", email=f"admin@{DEMO_DOMAIN}"),
        ],
        password=DEFAULT_DEMO_PASSWORD if default else None,
        public_access=cfg.public_demo_access,
    )


def voice_status(api_key: str, realtime_model: str) -> VoiceStatus:
    """Configuration check only: never calls the provider and never echoes the key."""
    if not api_key.strip():
        return VoiceStatus(configured=False, reason=VOICE_KEY_MISSING)
    if not realtime_model.strip():
        return VoiceStatus(configured=False, reason=VOICE_MODEL_MISSING)
    return VoiceStatus(configured=True)


def _error(exc: BaseException) -> str:
    # Exception class name only: messages can carry hosts or credentials.
    return "timeout" if isinstance(exc, TimeoutError) else type(exc).__name__


async def check_db(engine: AsyncEngine) -> ComponentStatus:
    async def ping() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(ping(), CHECK_TIMEOUT_S)
        return ComponentStatus(ok=True)
    except Exception as exc:
        return ComponentStatus(ok=False, error=_error(exc))


async def check_redis(redis: Redis) -> ComponentStatus:
    try:
        await asyncio.wait_for(redis.ping(), CHECK_TIMEOUT_S)
        return ComponentStatus(ok=True)
    except Exception as exc:
        return ComponentStatus(ok=False, error=_error(exc))


async def check_worker(redis: Redis) -> WorkerStatus:
    try:
        raw = await asyncio.wait_for(redis.get(WORKER_HEARTBEAT_KEY), CHECK_TIMEOUT_S)
    except Exception as exc:
        return WorkerStatus(ok=False, error=_error(exc))
    if raw is None:
        return WorkerStatus(ok=False, error="no recent heartbeat")
    value = raw.decode() if isinstance(raw, bytes) else raw
    return WorkerStatus(ok=True, last_heartbeat=datetime.fromisoformat(value))


router = APIRouter()


@router.get("/api/auth/demo-accounts", response_model=DemoAccounts | None)
async def demo_signins(response: Response) -> DemoAccounts | None:
    """Sign-in metadata must not depend on database, Redis or worker readiness."""
    response.headers["Cache-Control"] = "no-store"
    return demo_accounts(settings)


@router.get("/api/health", response_model=Health)
async def health(
    engine: Annotated[AsyncEngine, Depends(get_engine)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> JSONResponse:
    db, rds, worker = await asyncio.gather(
        check_db(engine), check_redis(redis), check_worker(redis)
    )
    body = Health(
        status="ok" if db.ok and rds.ok and worker.ok else "degraded",
        phase=7,
        db=db,
        redis=rds,
        worker=worker,
        voice=voice_status(
            settings.openai_api_key.get_secret_value(), settings.openai_realtime_model
        ),
        demo=demo_accounts(settings),
    )
    # 503 only when a hard dependency is down; a missing worker or key is reported, not fatal.
    code = 200 if db.ok and rds.ok else 503
    return JSONResponse(status_code=code, content=body.model_dump(mode="json"))
