"""SAFE-02 retention: the child's own words are kept for TRANSCRIPT_RETENTION_DAYS, then purged.

- attempts.answer_text (typed text or the provider transcript) is set to NULL, and the rubric
  grader's quote (`evidence.model_evidence`) is removed. Verdicts, tags and ids stay, so mastery
  evidence (ENG-04) and reports (RPT-01) remain valid: they never read the words.
- doubt_gaps rows (the child's unanswered question, ADR-0008) are deleted.
- Raw audio is never stored (STORE_RAW_AUDIO=true is refused at start, app.config).

Run by the worker under a Redis lock (app.worker.retention_loop); idempotent.
"""

from datetime import datetime, timedelta

from sqlalchemy import delete, literal, or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Attempt, AuditLog, DoubtGap


async def purge(db: AsyncSession, days: int, now: datetime) -> dict[str, int]:
    cutoff = now - timedelta(days=days)
    words = await db.execute(
        update(Attempt)
        .where(
            Attempt.created_at < cutoff,
            or_(Attempt.answer_text.is_not(None), Attempt.evidence.has_key("model_evidence")),
        )
        .values(answer_text=None, evidence=Attempt.evidence.op("-")(literal("model_evidence")))
    )
    gaps = await db.execute(delete(DoubtGap).where(DoubtGap.created_at < cutoff))
    counts = {"attempts_purged": words.rowcount or 0, "gaps_deleted": gaps.rowcount or 0}  # type: ignore[attr-defined]
    if any(counts.values()):  # counts only: never what was said
        db.add(
            AuditLog(
                actor_user_id=None,
                actor_role="system",
                action="retention.purged",
                entity_type="system",
                entity_id="transcripts",
                details={**counts, "retention_days": days},
            )
        )
    await db.commit()
    return counts
