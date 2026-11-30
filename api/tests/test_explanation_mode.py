from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.tutor.engine import (
    ContentStep,
    Doubt,
    Graded,
    Next,
    Pause,
    Plan,
    Repeat,
    Resume,
    Start,
    StartTest,
    State,
    transition,
)
from app.voice.sideband import OPENING, CallRunner


def initial():
    return State(
        locale="en-IN",
        explanation_only=True,
        plan=Plan(
            steps=["step1", "step2"],
            examples=["example"],
            diagnostic=["diagnostic"],
            practice=["practice"],
            test=["test"],
            steps_count={"example": 2},
        ),
    )


def test_explains_all_teaching_blocks_before_ending_without_questions():
    state, effects = transition(initial(), Start())
    assert state.phase == "EXPLAIN" and state.block_id == "step1"
    assert effects == [{"type": "show", "block_id": "step1"}]
    for block in ("step2", "example"):
        state, effects = transition(state, Next())
        assert state.block_id == block and state.question_id is None
        assert all(effect["type"] != "ask" for effect in effects)
    state, _ = transition(state, ContentStep(block_id="example", step_index=1))
    assert state.content_step == 1
    state, effects = transition(state, Next())
    assert state.phase == "ENDED" and state.question_id is None
    assert state.independent_correct == 0 and state.test_results == []
    assert {effect["type"] for effect in effects} == {"end", "checkpoint"}


def test_explanation_rejects_tests_grading_and_question_routing():
    state, _ = transition(initial(), Start())
    for event in (
        StartTest(),
        Graded(question_id="diagnostic", verdict="correct"),
        Doubt(block_id="step2"),
    ):
        updated, effects = transition(state, event)
        assert updated == state
        assert effects == [{"type": "rejected", "reason": "explanation_only"}]


def test_pause_and_resume_keep_explanation_place():
    state, _ = transition(initial(), Start())
    state, _ = transition(state, Next())
    state, _ = transition(state, Pause())
    state, _ = transition(state, Resume())
    _, effects = transition(state, Repeat())
    assert state.block_id == "step2" and state.phase == "EXPLAIN"
    assert effects[0]["block_id"] == "step2"


@pytest.mark.asyncio
async def test_voice_opening_reads_first_explanation_without_skipping_to_diagnostic(monkeypatch):
    state, _ = transition(initial(), Start())
    db = SimpleNamespace(get=AsyncMock(return_value=SimpleNamespace(state=state.model_dump())))

    @asynccontextmanager
    async def sessions():
        yield db

    runner = object.__new__(CallRunner)
    runner.sessions = sessions
    runner.session_id = "test"
    runner.mode = "TEACHING"
    monkeypatch.setattr("app.voice.sideband.service.packs", AsyncMock(return_value={}))
    monkeypatch.setattr("app.voice.sideband.service.ui_text", lambda *args: "Stay on this lesson.")
    instructions = await runner._instructions(OPENING)
    assert "explanation-only session" in instructions
    assert "Do not advance until the student asks for next" in instructions
    assert '"diagnostic" and ask what it returns' not in instructions
