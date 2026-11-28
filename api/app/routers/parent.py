"""Guardian dashboard endpoints (RPT-01/02, SCN-PARENT-02 tap confirmation, ADR-0010).

The report comes from app.report.build, the same function the parent voice tool calls (RPT-02).
"""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app import report, schedule
from app.authz import Principal, load_parent_session, load_student, require
from app.deps import get_db, get_redis
from app.ratelimit import throttle
from app.routers.lessons import sse
from app.schedule import SubjectId

router = APIRouter(tags=["parent"], dependencies=[Depends(throttle("parent", 120))])
Guardian = Annotated[Principal, Depends(require("guardian"))]
Db = Annotated[AsyncSession, Depends(get_db)]
Rds = Annotated[Redis, Depends(get_redis)]


@router.get("/api/students/{student_id}/report")
async def child_report(
    student_id: uuid.UUID,
    principal: Guardian,
    db: Db,
    subject: SubjectId | None = None,
    start: Annotated[date | None, Query(description="Local date, inclusive")] = None,
    end: Annotated[date | None, Query(description="Local date, inclusive")] = None,
) -> report.Report:
    student = await load_student(db, principal, student_id)
    today = datetime.now(ZoneInfo(student.timezone)).date()
    try:
        return await report.build(db, student, subject, start or today.replace(day=1), end or today)
    except report.WindowError as exc:
        raise HTTPException(422, {"error": "bad_window", "message": str(exc)}) from exc


@router.get("/api/students/{student_id}/schedule-preview", response_model=None)
async def pending_preview(
    student_id: uuid.UUID, principal: Guardian, db: Db
) -> dict[str, Any] | Response:
    student = await load_student(db, principal, student_id)
    p = await schedule.pending(db, principal, student.id, datetime.now(UTC))
    return Response(status_code=204) if p is None else schedule.preview_out(p)


@router.post("/api/schedule-previews/{preview_id}/confirm")
async def confirm_preview(preview_id: uuid.UUID, principal: Guardian, db: Db) -> dict[str, Any]:
    """The guardian tapped Confirm on the dashboard card (SPEC §6.2)."""
    try:
        p = await schedule.confirm(db, principal, preview_id, "tap", None, None)
    except schedule.Denied as exc:
        if exc.reason == "not_found":
            raise HTTPException(404, "Not found") from exc
        raise HTTPException(409, {"error": exc.reason}) from exc
    return schedule.preview_out(p)


@router.get("/api/parent/voice/{session_id}/events")
async def parent_events(
    session_id: uuid.UUID, principal: Guardian, db: Db, redis: Rds
) -> StreamingResponse:
    """VOICE-07 for the parent assistant: previews, confirmations, spoken-figure flags."""
    sess = await load_parent_session(db, principal, session_id)
    return sse(redis, f"parent:{sess.id}:events")
