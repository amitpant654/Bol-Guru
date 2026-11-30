from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import yaml
from fastapi import HTTPException

from app.content.serve import ServedItem
from app.routers import student
from app.tutor.service import Item


@pytest.mark.asyncio
async def test_reader_serves_explanations_and_pictures_not_question_keys(monkeypatch):
    db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(first=lambda: ("obj",))))
    monkeypatch.setattr(
        student,
        "load_student",
        AsyncMock(return_value=SimpleNamespace(grade=6, subjects=["mathematics"])),
    )
    monkeypatch.setattr(student, "supported_locales", AsyncMock(return_value=["en-IN"]))
    items = [
        ServedItem(id=key, kind=kind, position=i, body={}, review_status="approved", is_draft=False)
        for i, (key, kind) in enumerate(
            [
                ("step", "explanation_step"),
                ("example", "worked_example"),
                ("test", "assessment_question"),
            ]
        )
    ]
    monkeypatch.setattr(student, "served_items", AsyncMock(return_value=items))
    loaded = {
        key: Item(
            key,
            kind,
            "math.obj",
            1,
            {"illustration": {"file": "bars.svg"}},
            {"text": "One half", "caption": "Half the bar is shaded."},
            False,
        )
        for key, kind in [("step", "explanation_step"), ("example", "worked_example")]
    }
    loader = AsyncMock(return_value=loaded)
    monkeypatch.setattr(student.service, "load_items", loader)
    result = await student.material("math.obj", "en-IN", SimpleNamespace(student_id="student"), db)
    assert [block.kind for block in result.blocks] == ["explanation_step", "worked_example"]
    assert all(
        block.illustration_url == "/api/student/illustrations/bars.svg" for block in result.blocks
    )
    assert all(block.caption for block in result.blocks)
    loader.assert_awaited_once_with(db, ["step", "example"], "en-IN")


@pytest.mark.asyncio
async def test_reader_retains_grade_and_subject_access_check(monkeypatch):
    db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(first=lambda: None)))
    monkeypatch.setattr(
        student,
        "load_student",
        AsyncMock(return_value=SimpleNamespace(grade=4, subjects=["english"])),
    )
    monkeypatch.setattr(student, "supported_locales", AsyncMock(return_value=["en-IN"]))
    with pytest.raises(HTTPException) as error:
        await student.material("math.obj", "en-IN", SimpleNamespace(student_id="student"), db)
    assert error.value.status_code == 404


def test_all_pilot_objectives_have_bilingual_illustrated_teaching():
    root = Path(__file__).resolve().parents[2] / "content"
    # Standalone test execution can supply the source root without a database fixture.
    if not root.exists():
        root = Path("content")
    paths = list(root.glob("*/class-6/*/*/objectives/*.yaml"))
    assert len(paths) == 9
    for path in paths:
        objective = yaml.safe_load(path.read_text())
        teaching = [
            item
            for item in objective["items"]
            if item["kind"] in {"explanation_step", "worked_example"}
        ]
        assert teaching, objective["id"]
        illustrated = [item for item in teaching if item.get("structure", {}).get("illustration")]
        assert illustrated, objective["id"]
        for item in illustrated:
            assert (
                path.parent.parent / "illustrations" / item["structure"]["illustration"]["file"]
            ).is_file()
            for locale in ("en-IN", "hi-IN"):
                assert item["locales"][locale].get("caption"), (item["id"], locale)
