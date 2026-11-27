"""Doubt resolution (SCN-SCI-01, ADR-0008): find the served lesson block that answers a child's
question, or nothing. Never improvise: no match means the authored "no reviewed lesson" reply.

- Only *served* teaching blocks (explanation steps, worked examples, misconception
  remediations, per CONTENT_SERVE_MODE) of the child's grade, subjects and locale.
- Full-text search always: candidates from an OR query over the question's lexemes; a block
  matches when it contains at least COVERAGE_MIN of them (stopwords from the language pack
  removed).
- Embeddings when a key is set and blocks have them: cosine similarity >= COSINE_MIN.
"""

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.content.serve import allowed_statuses
from app.models import Student
from app.tutor import embeddings

log = logging.getLogger("app.tutor.retrieval")
BLOCK_KINDS = ["explanation_step", "worked_example", "misconception"]
# ponytail: global constants calibrated on evals/retrieval/science.yaml (docs/metrics/phase-4.md);
# per-subject thresholds or a learned ranker if content grows and the eval drifts.
COVERAGE_MIN = 0.6
COSINE_MIN = 0.45


@dataclass(frozen=True)
class Match:
    item_id: str
    objective_id: str
    subject: str
    score: float
    method: str  # fts | embedding


def config_for(locale: str) -> str:
    return "simple" if locale == "hi-IN" else "english"


# Built once from constants only: user text is always a bound parameter (CLAUDE.md §2).
_VISIBLE = """
    JOIN content_items i ON i.id = v.item_id
    JOIN objectives o ON o.id = i.objective_id
    JOIN topics t ON t.id = o.topic_id
    JOIN chapters c ON c.id = t.chapter_id
    JOIN textbooks b ON b.id = c.textbook_id
    WHERE v.locale = :locale
      AND v.review_status = ANY(:statuses)
      AND i.kind = ANY(:kinds)
      AND b.grade_id = :grade
      AND b.subject_id = ANY(:subjects)
"""
FTS_SQL = text(
    "SELECT v.item_id, i.objective_id, b.subject_id, i.kind, o.position, "
    "tsvector_to_array(v.search) AS lx, "
    "ts_rank_cd(v.search, q) AS rank "
    "FROM content_variants v CROSS JOIN to_tsquery(CAST(:cfg AS regconfig), :tsq) q "
    + _VISIBLE
    + " AND v.search @@ q ORDER BY rank DESC LIMIT 20"
)
EMBEDDING_SQL = text("""
    SELECT v.item_id, i.objective_id, b.subject_id,
           1 - (v.embedding <=> CAST(:vec AS vector)) AS sim
    FROM content_variants v
    JOIN content_items i ON i.id = v.item_id
    JOIN objectives o ON o.id = i.objective_id
    JOIN topics t ON t.id = o.topic_id
    JOIN chapters c ON c.id = t.chapter_id
    JOIN textbooks b ON b.id = c.textbook_id
    WHERE v.locale = :locale
      AND v.review_status = ANY(:statuses)
      AND i.kind = ANY(:kinds)
      AND b.grade_id = :grade
      AND b.subject_id = ANY(:subjects)
      AND v.embedding IS NOT NULL
    ORDER BY v.embedding <=> CAST(:vec AS vector)
    LIMIT 1
""")


def _params(student: Student, locale: str) -> dict[str, Any]:
    return {
        "locale": locale,
        "statuses": allowed_statuses(),
        "kinds": BLOCK_KINDS,
        "grade": student.grade,
        "subjects": list(student.subjects),
    }


async def question_lexemes(
    db: AsyncSession, locale: str, question: str, stop: set[str]
) -> list[str]:
    rows = await db.scalars(
        text("SELECT unnest(tsvector_to_array(to_tsvector(CAST(:cfg AS regconfig), :q)))"),
        {"cfg": config_for(locale), "q": question[:300]},
    )
    stems = (
        set(
            await db.scalars(
                text("SELECT unnest(tsvector_to_array(to_tsvector(CAST(:cfg AS regconfig), :s)))"),
                {"cfg": config_for(locale), "s": " ".join(stop)},
            )
        )
        if stop
        else set()
    )
    return [lx for lx in rows if lx not in stems]


KIND_BONUS = {"explanation_step": 0.02, "worked_example": 0.01, "misconception": 0.0}
LESSON_BONUS = 0.05  # equal coverage: prefer the lesson the child is in


async def by_fts(
    db: AsyncSession,
    student: Student,
    locale: str,
    lexemes: list[str],
    prefer_objective: str | None = None,
) -> Match | None:
    if not lexemes:
        return None
    rows = await db.execute(
        FTS_SQL,
        {
            **_params(student, locale),
            "cfg": config_for(locale),
            "tsq": " | ".join("'" + lx.replace("'", "''") + "'" for lx in lexemes),
        },
    )
    best: Match | None = None
    for item_id, objective_id, subject, kind, position, lx, rank in rows:
        coverage = len(set(lexemes) & set(lx)) / len(set(lexemes))
        # Coverage decides; the rest only orders blocks with the same coverage.
        score = (
            coverage
            + (LESSON_BONUS if objective_id == prefer_objective else 0.0)
            + KIND_BONUS.get(kind, 0.0)
            + 0.005 / max(int(position), 1)  # earlier objective: where definitions live
            + min(float(rank), 1.0) / 1000
        )
        if coverage >= COVERAGE_MIN and (best is None or score > best.score):
            best = Match(item_id, objective_id, subject, round(score, 4), "fts")
    return best


async def by_embedding(
    db: AsyncSession, cfg: Settings, student: Student, locale: str, question: str
) -> Match | None:
    has_any = await db.scalar(
        text("SELECT EXISTS (SELECT 1 FROM content_variants WHERE embedding IS NOT NULL)")
    )
    if not cfg.openai_key or not has_any:
        return None
    try:
        (vector,), _ = await embeddings.embed(cfg, [question[:1000]])
    except Exception as exc:  # degrade to FTS only; never invent an answer
        log.warning("question embedding failed", extra={"error": type(exc).__name__})
        return None
    row = (
        await db.execute(
            EMBEDDING_SQL,
            {**_params(student, locale), "vec": embeddings.literal(vector)},
        )
    ).first()
    if row is None or float(row.sim) < COSINE_MIN:
        return None
    return Match(
        row.item_id, row.objective_id, row.subject_id, round(float(row.sim), 4), "embedding"
    )


async def find(
    db: AsyncSession,
    cfg: Settings,
    student: Student,
    locale: str,
    question: str,
    stopwords: set[str],
    prefer_objective: str | None = None,
) -> tuple[Match | None, float]:
    """The best served block for this question (or None) and the best score seen."""
    lexemes = await question_lexemes(db, locale, question, stopwords)
    match = await by_fts(db, student, locale, lexemes, prefer_objective)
    if match is None:
        match = await by_embedding(db, cfg, student, locale, question)
    return match, (match.score if match else 0.0)
