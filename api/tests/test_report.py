"""RPT-01: report math from fixture event histories (persisted rows written directly with known
timestamps), including zero denominators and Asia/Kolkata window boundaries."""

import uuid
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from sqlalchemy import func, select

from app import report
from app.deps import SessionLocal
from app.models import (
    Attempt,
    BlockView,
    ContentItem,
    LessonSession,
    ObjectiveMastery,
    RevisionItem,
    ScheduleSlot,
    Student,
)
from app.tutor import mastery
from app.tutor.mastery import BLOCK_KINDS
from tests.conftest import NewClient, add_child, csrf
from tests.roles import as_guardian

O1, O2, O3 = (
    "math.c6.fractions.o1-equivalent",
    "math.c6.fractions.o2-add-like",
    "math.c6.fractions.o3-add-unlike",
)
OBJECTIVES = (O1, O2, O3)


def utc(y: int, mo: int, d: int, h: int = 0, mi: int = 0, s: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=UTC)


async def child(new_client: NewClient) -> uuid.UUID:
    _, cid = await as_guardian(new_client)  # Class 6, mathematics, Asia/Kolkata
    return uuid.UUID(cid)


async def build(
    sid: uuid.UUID, start: date, end: date, now: datetime, subject: str | None = None
) -> dict[str, Any]:
    async with SessionLocal() as db:
        student = await db.get(Student, sid)
        assert student is not None
        r = await report.build(db, student, subject, start, end, now)
    return {f.key: f for f in r.figures} | {"_report": r}


async def questions(kind: str, objective: str = O3) -> list[str]:
    async with SessionLocal() as db:
        return list(
            await db.scalars(
                select(ContentItem.id)
                .where(ContentItem.objective_id == objective, ContentItem.kind == kind)
                .order_by(ContentItem.position)
            )
        )


async def lesson_session(sid: uuid.UUID, started: datetime, objective: str = O3) -> uuid.UUID:
    async with SessionLocal() as db:
        student = await db.get(Student, sid)
        assert student is not None
        row = LessonSession(
            student_id=sid,
            family_id=student.family_id,
            lesson_id=f"{objective}.lesson",
            mode="text",
            locale="en-IN",
            status="ended",
            state={},
            started_at=started,
        )
        db.add(row)
        await db.commit()
        return row.id


async def attempt(
    sid: uuid.UUID,
    session: uuid.UUID,
    question: str,
    at: datetime,
    verdict: str,
    purpose: str = "practice",
    tag: str | None = None,
) -> uuid.UUID:
    async with SessionLocal() as db:
        row = Attempt(
            session_id=session,
            student_id=sid,
            question_id=question,
            attempt_key=uuid.uuid4().hex,
            purpose=purpose,
            answer_source="typed",
            verdict=verdict,
            misconception_tag=tag,
            grader="deterministic",
            created_at=at,
        )
        db.add(row)
        await db.commit()
        return row.id


async def block_count() -> int:
    async with SessionLocal() as db:
        return int(
            await db.scalar(
                select(func.count())
                .select_from(ContentItem)
                .where(ContentItem.objective_id.in_(OBJECTIVES), ContentItem.kind.in_(BLOCK_KINDS))
            )
            or 0
        )


async def test_zero_denominators_are_no_data_never_zero_percent(new_client: NewClient) -> None:
    c, _ = await as_guardian(new_client)
    no_content = uuid.UUID(await add_child(c, grade=4))  # no Class 4 content is seeded
    figs = await build(no_content, date(2026, 11, 1), date(2026, 11, 28), utc(2026, 11, 28))
    for key in (
        "completion",
        "mastery",
        "score",
        "partial",
        "unchecked",
        "consistency",
        "revision_due",
    ):
        f = figs[key]
        assert (f.numerator, f.denominator, f.value, f.percent) == (0, 0, None, None), key
    fresh = await child(new_client)
    figs = await build(fresh, date(2026, 11, 1), date(2026, 11, 28), utc(2026, 11, 28))
    assert figs["completion"].denominator == await block_count() > 0
    assert figs["completion"].value == 0.0  # a real zero: there is material, none covered
    assert figs["mastery"].denominator == 3 and figs["mastery"].value == 0.0
    assert figs["score"].value is None and figs["consistency"].value is None
    # A subject the child doesn't take has no data at all.
    figs = await build(fresh, date(2026, 11, 1), date(2026, 11, 28), utc(2026, 11, 28), "science")
    assert figs["completion"].denominator == 0 and figs["mastery"].denominator == 0


async def test_window_boundaries_are_local_kolkata_days(new_client: NewClient) -> None:
    sid = await child(new_client)
    q = (await questions("practice_question"))[0]
    sess = await lesson_session(sid, utc(2026, 10, 31, 18, 0))
    last_oct = await attempt(sid, sess, q, utc(2026, 10, 31, 18, 29, 59), "correct")  # 23:59:59 IST
    first_nov = await attempt(sid, sess, q, utc(2026, 10, 31, 18, 30, 0), "incorrect")  # 00:00 IST
    now = utc(2026, 11, 28)
    october = await build(sid, date(2026, 10, 1), date(2026, 10, 31), now)
    november = await build(sid, date(2026, 11, 1), date(2026, 11, 30), now)
    w = october["_report"].window
    assert (w.start_utc, w.end_utc) == (utc(2026, 9, 30, 18, 30), utc(2026, 10, 31, 18, 30))
    assert (october["score"].numerator, october["score"].denominator) == (1, 1)
    assert [e.id for e in october["score"].evidence] == [str(last_oct)]
    assert (november["score"].numerator, november["score"].denominator) == (0, 1)
    assert [e.id for e in november["score"].evidence] == [str(first_nov)]
    assert november["_report"].window.end_utc == now  # clipped to now
    single_day = await build(sid, date(2026, 11, 1), date(2026, 11, 1), now)
    assert single_day["score"].denominator == 1


async def test_scores_partial_unchecked_and_misconceptions(new_client: NewClient) -> None:
    sid = await child(new_client)
    practice = await questions("practice_question")
    transfer = (await questions("transfer_question"))[0]
    sess = await lesson_session(sid, utc(2026, 11, 3, 10))
    at = utc(2026, 11, 3, 11)
    ok = await attempt(sid, sess, practice[0], at, "correct")
    bad = await attempt(sid, sess, practice[1], at, "incorrect", tag="added_denominators")
    await attempt(sid, sess, practice[2], at, "partial")
    await attempt(sid, sess, practice[2], at, "ungraded", purpose="reasoning")
    await attempt(sid, sess, practice[2], at, "needs_confirmation")
    await attempt(sid, sess, transfer, at, "correct", purpose="transfer")
    await attempt(sid, sess, practice[0], utc(2026, 11, 20), "correct")  # after now: excluded
    figs = await build(sid, date(2026, 11, 1), date(2026, 11, 30), utc(2026, 11, 10))
    pairs = {k: (f.numerator, f.denominator) for k, f in figs.items() if k != "_report"}
    assert pairs["score"] == (2, 4)
    assert figs["score"].percent == 50 and figs["score"].value == 0.5
    assert pairs["score:practice"] == (1, 3)
    assert pairs["score:transfer"] == (1, 1)
    assert pairs["partial"] == (1, 4)
    assert pairs["unchecked"] == (2, 6)
    tag = figs["misconception:added_denominators"]
    assert (tag.numerator, tag.denominator) == (1, 4)
    assert tag.label.startswith("Misconception: ")  # authored label, not the raw tag
    assert [e.id for e in tag.evidence] == [str(bad)]
    assert str(ok) in {e.id for e in figs["score"].evidence}


async def slot(
    sid: uuid.UUID,
    weekday: int,
    start: time,
    valid_from: datetime,
    valid_to: datetime | None = None,
    subject: str = "mathematics",
) -> None:
    async with SessionLocal() as db:
        db.add(
            ScheduleSlot(
                student_id=sid,
                weekday=weekday,
                local_start_time=start,
                duration_min=30,
                subject=subject,
                valid_from=valid_from,
                valid_to=valid_to,
            )
        )
        await db.commit()


async def test_consistency_same_day_rule_and_future_slots(new_client: NewClient) -> None:
    sid = await child(new_client)
    await slot(sid, 0, time(17, 0), utc(2026, 10, 1))  # Mondays 17:00 IST
    await slot(sid, 2, time(17, 0), utc(2026, 10, 1))  # Wednesdays 17:00 IST
    await lesson_session(sid, utc(2026, 11, 2, 14, 30))  # Mon 2 Nov 20:00 IST: late, same day
    await lesson_session(sid, utc(2026, 11, 9, 11, 30))  # Mon 9 Nov, twice:
    await lesson_session(sid, utc(2026, 11, 9, 12, 30))  # counts for one slot only
    await lesson_session(sid, utc(2026, 11, 11, 18, 20))  # Wed 11 Nov 23:50 IST
    await lesson_session(sid, utc(2026, 11, 3, 11, 30))  # Tuesday: no slot that day
    await lesson_session(sid, utc(2026, 11, 4, 19, 0))  # 00:30 IST on Thu 5 Nov: not Wed 4
    now = utc(2026, 11, 18, 6, 30)  # Wed 18 Nov 12:00 IST: today's 17:00 slot is in the future
    figs = await build(sid, date(2026, 11, 1), date(2026, 11, 30), now)
    c = figs["consistency"]
    # Scheduled before now: Mondays 2, 9, 16 and Wednesdays 4, 11.
    assert (c.numerator, c.denominator) == (3, 5)
    assert sum(e.type == "slot" for e in c.evidence) == 5
    assert sum(e.type == "session" for e in c.evidence) == 3


async def test_consistency_uses_the_schedule_valid_at_the_time(new_client: NewClient) -> None:
    sid = await child(new_client)
    await slot(sid, 0, time(17, 0), utc(2026, 10, 1), valid_to=utc(2026, 11, 10))  # old: Mondays
    await slot(sid, 4, time(17, 0), utc(2026, 11, 10))  # new: Fridays
    figs = await build(sid, date(2026, 11, 1), date(2026, 11, 30), utc(2026, 12, 1))
    # Mondays 2 and 9 under the old schedule; Fridays 13, 20 and 27 under the new one.
    assert figs["consistency"].denominator == 5


async def test_schedule_put_closes_old_rows_instead_of_deleting(new_client: NewClient) -> None:
    c, cid = await as_guardian(new_client)
    slots = [{"weekday": 0, "start": "17:00", "duration_min": 30, "subject": "mathematics"}]
    assert (
        await c.put(f"/api/students/{cid}/schedule", json=slots, headers=csrf(c))
    ).status_code == 200
    slots[0]["weekday"] = 4
    r = await c.put(f"/api/students/{cid}/schedule", json=slots, headers=csrf(c))
    assert [s["weekday"] for s in r.json()["schedule"]] == [4]
    async with SessionLocal() as db:
        rows = (
            await db.scalars(select(ScheduleSlot).where(ScheduleSlot.student_id == uuid.UUID(cid)))
        ).all()
    assert sorted((s.weekday, s.valid_to is None) for s in rows) == [(0, False), (4, True)]


async def test_mastery_by_end_and_in_window(new_client: NewClient) -> None:
    sid = await child(new_client)
    async with SessionLocal() as db:
        for oid, at in ((O1, "2026-10-15T06:00:00+00:00"), (O2, "2026-11-05T06:00:00+00:00")):
            db.add(
                ObjectiveMastery(
                    student_id=sid,
                    objective_id=oid,
                    mastered=True,
                    evidence={
                        "attempt_ids": {"practice": ["a1"], "transfer": ["a2"]},
                        "mastered_at": at,
                    },
                )
            )
        await db.commit()
    now = utc(2026, 11, 28)
    nov = await build(sid, date(2026, 11, 1), date(2026, 11, 30), now)
    oct_ = await build(sid, date(2026, 10, 1), date(2026, 10, 31), now)
    assert (nov["mastery"].numerator, nov["mastery"].denominator) == (2, 3)
    assert (nov["mastery_in_window"].numerator, nov["mastery_in_window"].denominator) == (1, 2)
    assert (oct_["mastery"].numerator, oct_["mastery"].denominator) == (1, 3)
    ids = {e.id for e in nov["mastery"].evidence}
    assert {O1, O2, "a1", "a2"} <= ids  # objective plus its ENG-04 evidence attempts


async def test_completion_from_block_views(new_client: NewClient) -> None:
    sid = await child(new_client)
    async with SessionLocal() as db:
        blocks = list(
            await db.scalars(
                select(ContentItem.id)
                .where(ContentItem.objective_id == O3, ContentItem.kind.in_(BLOCK_KINDS))
                .order_by(ContentItem.position)
            )
        )
        for i, b in enumerate(blocks[:5]):
            db.add(
                BlockView(
                    student_id=sid,
                    block_id=b,
                    objective_id=O3,
                    first_shown_at=utc(2026, 10, 20) if i < 2 else utc(2026, 11, 3),
                )
            )
        await db.commit()
    figs = await build(sid, date(2026, 11, 1), date(2026, 11, 30), utc(2026, 11, 28))
    total = await block_count()
    assert (figs["completion"].numerator, figs["completion"].denominator) == (5, total)
    assert (figs["completion_in_window"].numerator, figs["completion_in_window"].denominator) == (
        3,
        total,
    )


async def test_update_completion_records_first_shown_time_once(new_client: NewClient) -> None:
    sid = await child(new_client)
    sess = await lesson_session(sid, utc(2026, 11, 3))
    async with SessionLocal() as db:
        blocks = list(
            await db.scalars(
                select(ContentItem.id)
                .where(ContentItem.objective_id == O3, ContentItem.kind.in_(BLOCK_KINDS))
                .order_by(ContentItem.position)
            )
        )
        row = await db.get(LessonSession, sess)
        assert row is not None
        row.state = {"shown_blocks": blocks[:2]}
        await db.commit()
        await mastery.update_completion(db, sid, f"{O3}.lesson")
        await db.commit()
        first = {
            v.block_id: v.first_shown_at
            for v in await db.scalars(select(BlockView).where(BlockView.student_id == sid))
        }
        await mastery.update_completion(db, sid, f"{O3}.lesson")  # idempotent: times kept
        await db.commit()
        again = {
            v.block_id: v.first_shown_at
            for v in await db.scalars(select(BlockView).where(BlockView.student_id == sid))
        }
    assert set(first) == set(blocks[:2]) and first == again


async def test_revision_due_by_window_end(new_client: NewClient) -> None:
    sid = await child(new_client)
    async with SessionLocal() as db:
        db.add_all(
            [
                RevisionItem(student_id=sid, objective_id=O1, step=0, due_at=utc(2026, 11, 10)),
                RevisionItem(student_id=sid, objective_id=O2, step=1, due_at=utc(2026, 12, 5)),
                RevisionItem(student_id=sid, objective_id=O3, step=4, due_at=None),  # finished
            ]
        )
        await db.commit()
    figs = await build(sid, date(2026, 11, 1), date(2026, 11, 30), utc(2026, 12, 1))
    f = figs["revision_due"]
    assert (f.numerator, f.denominator) == (1, 2)
    assert [e.id for e in f.evidence] == [O1]


def test_window_validation() -> None:
    with pytest.raises(report.WindowError):
        report.window("Asia/Kolkata", date(2026, 11, 2), date(2026, 11, 1), utc(2026, 12, 1))
    with pytest.raises(report.WindowError):
        report.window(
            "Asia/Kolkata", date(2025, 1, 1), date(2026, 1, 2), utc(2026, 12, 1)
        )  # 367 days
    w = report.window("Asia/Kolkata", date(2026, 12, 5), date(2026, 12, 6), utc(2026, 12, 1))
    assert w.end_utc == w.start_utc  # a future window is empty, never negative


async def test_report_endpoint_and_cross_family_denial(new_client: NewClient) -> None:
    c, cid = await as_guardian(new_client)
    r = await c.get(
        f"/api/students/{cid}/report", params={"start": "2026-10-01", "end": "2026-10-31"}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["window"]["timezone"] == "Asia/Kolkata"
    assert all(
        {"numerator", "denominator", "window", "evidence"} <= set(f) for f in body["figures"]
    )
    bad = await c.get(
        f"/api/students/{cid}/report", params={"start": "2026-10-31", "end": "2026-10-01"}
    )
    assert bad.status_code == 422
    other, _ = await as_guardian(new_client)
    assert (await other.get(f"/api/students/{cid}/report")).status_code == 404
    assert (await other.get(f"/api/students/{cid}/schedule-preview")).status_code == 404


async def write_test_checkpoint(sid: uuid.UUID, attempt_ids: list[uuid.UUID], total: int) -> None:
    async with SessionLocal() as db:
        session = await db.get(LessonSession, sid)
        assert session is not None
        answers = list(await db.scalars(select(Attempt).where(
            Attempt.id.in_(attempt_ids)
        ).order_by(Attempt.created_at)))
        session.state = {
            "mode": "ASSESSMENT", "plan": {"test": [str(i) for i in range(total)]},
            "test_results": [{"question_id": a.question_id, "verdict": a.verdict,
                              "attempt_key": a.attempt_key} for a in answers],
        }
        await db.commit()


async def test_report_test_scores_and_subject_feedback(new_client: NewClient) -> None:
    sid = await child(new_client)
    q1 = (await questions("assessment_question", O1))[0]
    q2 = (await questions("assessment_question", O2))[0]
    session = await lesson_session(sid, utc(2026, 11, 3))
    a1 = await attempt(sid, session, q1, utc(2026, 11, 3, 10), "correct", "assessment")
    a2 = await attempt(sid, session, q2, utc(2026, 11, 3, 11), "incorrect", "assessment")
    # A transient voice confirmation is not a final test answer.
    await attempt(sid, session, q2, utc(2026, 11, 3, 10, 30), "needs_confirmation",
                  "assessment")
    await write_test_checkpoint(session, [a1, a2], total=2)
    result = (await build(sid, date(2026, 11, 1), date(2026, 11, 30),
                          utc(2026, 12, 1)))["_report"]
    score = result.tests[0]
    assert (score.correct, score.total, score.answered, score.percent) == (1, 2, 2, 50)
    assert score.completed and score.unchecked == 0 and score.subject == "mathematics"
    assert {t.objective_id for t in score.topics} == {O1, O2}
    assert next(t for t in score.topics if t.objective_id == O2).answers.incorrect == 1
    subject = result.subjects[0]
    assert subject.tests_completed == 1
    assert subject.answers.checked == 0  # tests never inflate lesson answer accuracy
    assert subject.skills_total == 3


async def test_resumed_test_counted_once_and_historical_snapshot(new_client: NewClient) -> None:
    sid = await child(new_client)
    q = await questions("assessment_question", O1)
    first = await lesson_session(sid, utc(2026, 11, 1))
    a1 = await attempt(sid, first, q[0], utc(2026, 11, 1, 10), "correct", "assessment")
    await write_test_checkpoint(first, [a1], total=2)
    resumed = await lesson_session(sid, utc(2026, 11, 5))
    a2 = await attempt(sid, resumed, q[1], utc(2026, 11, 5, 10), "incorrect", "assessment")
    await write_test_checkpoint(resumed, [a1, a2], total=2)
    final = (await build(sid, date(2026, 11, 1), date(2026, 11, 10),
                        utc(2026, 11, 11)))["_report"]
    assert len(final.tests) == 1 and final.tests[0].percent == 50
    assert final.subjects[0].tests_completed == 1
    past = (await build(sid, date(2026, 11, 1), date(2026, 11, 2),
                       utc(2026, 11, 11)))["_report"]
    assert len(past.tests) == 1 and past.tests[0].answered == 1
    assert past.tests[0].percent is None and not past.tests[0].completed
    # A test begun earlier but finished in this period is still included.
    later = (await build(sid, date(2026, 11, 5), date(2026, 11, 6),
                        utc(2026, 11, 11)))["_report"]
    assert len(later.tests) == 1 and later.tests[0].percent == 50


async def test_unchecked_test_is_not_a_zero_score(new_client: NewClient) -> None:
    sid = await child(new_client)
    q = (await questions("assessment_question", O1))[0]
    session = await lesson_session(sid, utc(2026, 11, 3))
    saved = await attempt(sid, session, q, utc(2026, 11, 3, 10), "ungraded", "assessment")
    await write_test_checkpoint(session, [saved], total=1)
    result = (await build(sid, date(2026, 11, 1), date(2026, 11, 10),
                         utc(2026, 11, 11)))["_report"]
    assert result.tests[0].completed and result.tests[0].percent is None
    assert result.tests[0].unchecked == 1
    empty = (await build(sid, date(2026, 11, 1), date(2026, 11, 10),
                        utc(2026, 11, 11), "science"))["_report"]
    assert empty.tests == [] and empty.subjects == []


async def test_subject_breakdown_respects_subject_filter(new_client: NewClient) -> None:
    c, _ = await as_guardian(new_client)
    sid = uuid.UUID(await add_child(c, subjects=["mathematics", "english"]))
    session = await lesson_session(sid, utc(2026, 11, 3))
    question = (await questions("practice_question"))[0]
    await attempt(sid, session, question, utc(2026, 11, 3, 10), "correct")
    all_subjects = (await build(sid, date(2026, 11, 1), date(2026, 11, 10),
                               utc(2026, 11, 11)))["_report"]
    subjects = {s.subject: s for s in all_subjects.subjects}
    assert subjects["mathematics"].answers.correct == 1
    assert subjects["english"].answers.correct == 0
    english = (await build(sid, date(2026, 11, 1), date(2026, 11, 10),
                          utc(2026, 11, 11), "english"))["_report"]
    assert [s.subject for s in english.subjects] == ["english"]
    assert english.subjects[0].answers.checked == 0 and english.tests == []
