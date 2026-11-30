"""Batch reads retain the mastery rule, student scope and read-only behavior."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.dialects import postgresql

from app.routers import student
from app.tutor import mastery

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("count", [1, 9, 40])
async def test_progress_batches_reads_without_changing_evidence(monkeypatch, count):
    sid = uuid.uuid4()
    cfg = {"min_correct_practice": 2, "require_reasoning": True,
           "require_transfer_without_hints": True}
    objectives = [SimpleNamespace(id=f"o{i}", titles={"en-IN": f"Skill {i}"}, mastery=cfg)
                  for i in range(count)]
    attempts = [SimpleNamespace(
        id=uuid.uuid4(), question_id=q, purpose=purpose, verdict=verdict,
        grader=grader, hints_used=hints, independent=independent,
    ) for q, purpose, verdict, grader, hints, independent in [
        ("p1", "practice", "correct", "deterministic", 0, True),
        ("p1", "practice", "correct", "deterministic", 0, True),
        ("p2", "practice", "correct", "deterministic", 1, False),
        ("r", "reasoning", "ungraded", "none", 0, False),
        ("t", "transfer", "correct", "deterministic", 1, False),
    ]]
    db = SimpleNamespace(
        execute=AsyncMock(side_effect=[
            [(obj,) for obj in objectives],
            SimpleNamespace(all=lambda: [(obj.id, 3) for obj in objectives]),
            [(a, "o0") for a in attempts],
        ]),
        scalars=AsyncMock(side_effect=[
            [SimpleNamespace(objective_id="o0", blocks_completed=2)],
            [SimpleNamespace(objective_id="o0", mastered=True)],
            [SimpleNamespace(objective_id="o0", step=1, due_at=None,
                             last_reviewed_at=datetime(2026, 11, 30, tzinfo=UTC))],
            [SimpleNamespace(lesson_id="o0.lesson", state={"test_results": [
                {"verdict": "correct"}, {"verdict": "incorrect"},
            ]})],
        ]),
    )
    principal = SimpleNamespace(student_id=sid)
    load = AsyncMock(return_value=SimpleNamespace(id=sid, grade=6, subjects=["mathematics"]))
    monkeypatch.setattr(student, "load_student", load)
    result = await student.progress(principal, db)
    load.assert_awaited_once_with(db, principal, sid)
    assert len(result) == count
    assert result[0].completion.done == 2 and result[0].completion.total == 3
    # Persisted mastery is never revoked by the current evidence summary.
    assert result[0].mastery.mastered
    reference = mastery.rule("o0", cfg, [mastery.Evidence(
        str(a.id), a.question_id, a.purpose, a.verdict, a.grader, a.hints_used, a.independent,
    ) for a in attempts])
    assert result[0].mastery.practice_correct == reference.practice_correct == 1
    assert result[0].mastery.reasoning == reference.reasoning == "not_checked"
    assert result[0].mastery.transfer == reference.transfer == "not_met"
    assert result[0].revision.last_correct == 1 and result[0].revision.last_total == 2
    if count > 1:
        assert not result[1].mastery.mastered and result[1].completion.done == 0
        assert result[1].revision is None and result[1].mastery.practice_correct == 0
    assert db.execute.await_count + db.scalars.await_count == 7
    # Every student-owned evidence query retains the authorized student's filter.
    queries = [call.args[0] for call in db.execute.await_args_list[2:]]
    queries += [call.args[0] for call in db.scalars.await_args_list]
    for query in queries:
        compiled = query.compile(dialect=postgresql.dialect())
        assert sid in compiled.params.values()
    revision_query = str(queries[-1].compile(dialect=postgresql.dialect()))
    assert "DISTINCT ON (lesson_sessions.lesson_id)" in revision_query
    assert "started_at DESC" in revision_query


async def test_empty_curriculum_skips_all_evidence_queries(monkeypatch):
    sid = uuid.uuid4()
    monkeypatch.setattr(student, "load_student", AsyncMock(return_value=SimpleNamespace(
        id=sid, grade=4, subjects=["english"],
    )))
    db = SimpleNamespace(execute=AsyncMock(return_value=[]), scalars=AsyncMock())
    assert await student.progress(SimpleNamespace(student_id=sid), db) == []
    assert db.execute.await_count == 1
    db.scalars.assert_not_awaited()
