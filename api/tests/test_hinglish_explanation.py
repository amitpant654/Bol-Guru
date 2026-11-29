"""Explicit simple Hinglish speech style preserves the lesson and assessment state."""

import uuid

from app.deps import SessionLocal, redis_client
from app.models import LessonSession, Student
from app.tutor import service
from app.tutor.engine import Next, Plan, SetHinglish, SetLocale, State, Stop, transition
from app.voice import realtime
from tests.conftest import NewClient, csrf
from tests.roles import as_student

LESSON = "math.c6.fractions.o3-add-unlike.lesson"


def test_style_repeats_the_current_question_without_advancing() -> None:
    original = State(locale="en-IN", plan=Plan(), phase="QUESTION", question_id="q",
                     block_id="q", awaiting="answer")
    changed, effects = transition(original, SetHinglish())
    assert changed.explanation_style == "hinglish"
    assert (changed.phase, changed.question_id, changed.awaiting) == ("QUESTION", "q", "answer")
    assert changed.test_results == original.test_results
    assert effects[0]["question_id"] == "q"
    reset, _ = transition(changed, SetLocale(locale="en-IN"))
    assert reset.explanation_style == "default"


def test_assessment_cannot_enable_hinglish_explanations() -> None:
    state = State(locale="en-IN", plan=Plan(), mode="ASSESSMENT")
    changed, effects = transition(state, SetHinglish())
    assert changed == state
    assert effects == [{"type": "rejected", "reason": "assessment"}]


def test_prompt_requests_everyday_hinglish_and_preserves_authored_content() -> None:
    prompt = realtime.instructions("en-IN", "TEACHING", "Stay on the lesson", "hinglish")
    assert "simple conversational Hinglish" in prompt
    assert "Avoid formal or difficult Hindi vocabulary" in prompt
    assert "Never reveal an answer" in prompt
    assert "Preserve every number" in prompt
    assert realtime.ASSESSMENT in realtime.instructions("en-IN", "ASSESSMENT", "Stay", "hinglish")


async def test_hinglish_is_explicit_and_new_sessions_restore_selected_language(
    new_client: NewClient,
) -> None:
    client, student_id = await as_student(new_client)
    other, _ = await as_student(new_client)
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(student_id))
        assert student is not None
        view = await service.start(db, redis_client, student, LESSON, "en-IN", "voice", False)
        session = await db.get(LessonSession, view.session_id)
        assert session is not None
        before = await service.apply(db, redis_client, session, Next())
    response = await client.post(f"/api/lessons/{view.session_id}/control",
                                 json={"action": "hinglish"}, headers=csrf(client))
    assert response.status_code == 200
    changed = response.json()
    assert changed["explanation_style"] == "hinglish"
    assert changed["question_id"] == before.question_id
    assert changed["locale"] == "en-IN"
    denied = await other.post(f"/api/lessons/{view.session_id}/control",
                              json={"action": "hinglish"}, headers=csrf(other))
    assert denied.status_code == 404
    async with SessionLocal() as db:
        session = await db.get(LessonSession, view.session_id)
        assert session is not None
        await service.apply(db, redis_client, session, Stop())
        student = await db.get(Student, uuid.UUID(student_id))
        assert student is not None
        restored = await service.start(db, redis_client, student, LESSON, "en-IN", "voice", True)
        assert restored.explanation_style == "default"
        assert restored.question_id == before.question_id


def test_default_voice_uses_selected_language_and_assessment_never_uses_hinglish() -> None:
    for locale, language in [("en-IN", "English (India)"), ("hi-IN", "Hindi")]:
        default = realtime.instructions(locale, "TEACHING", "Stay")
        assert f"in {language}." in default
        assert "Use the selected language consistently" in default
        assert realtime.HINGLISH not in default
        explicit = realtime.instructions(locale, "TEACHING", "Stay", "hinglish")
        assert realtime.HINGLISH in explicit
        assessment = realtime.instructions(locale, "ASSESSMENT", "Stay", "hinglish")
        assert f"in {language}." in assessment
        assert realtime.HINGLISH not in assessment
