"""The homepage's resumable onboarding contract, including transactional completion."""

import asyncio
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.deps import SessionLocal
from app.models import OnboardingDraft, Student
from app.routers import onboarding
from app.schedule import ScheduleError
from tests.conftest import PASSWORD, NewClient, csrf
from tests.roles import as_staff


async def start(c: AsyncClient, consent: bool = True) -> str:
    email = f"setup-{uuid.uuid4().hex}@example.test"
    r = await c.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": PASSWORD,
            "onboarding": True,
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["onboarding_required"]
    if consent:
        await accept(c)
    return email


async def accept(c: AsyncClient) -> None:
    version = (await c.get("/api/consent/current")).json()["version"]
    r = await c.post("/api/consent", json={"version": version}, headers=csrf(c))
    assert r.status_code == 201, r.text


async def save(c: AsyncClient, data: dict, step: int, confirm: bool = False) -> dict:
    draft = (await c.get("/api/onboarding")).json()
    r = await c.patch(
        "/api/onboarding",
        json={
            "version": draft["version"],
            "step": step,
            "data": {**draft["data"], **data},
            "confirm_schedule": confirm,
        },
        headers=csrf(c),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def prepared(c: AsyncClient) -> dict:
    return await save(
        c,
        {
            "display_name": "Nila (synthetic)",
            "grade": 6,
            "subjects": ["mathematics", "english", "science"],
            "preferred_locale": "hi-IN",
            "goals": ["Understand fractions"],
            "learning_priority": "mathematics",
            "username": f"learner-{uuid.uuid4().hex[:12]}",
        },
        6,
        True,
    )


async def complete(c: AsyncClient, version: int):
    return await c.post(
        "/api/onboarding/complete",
        json={
            "version": version,
            "password": "child-password-123",
        },
        headers=csrf(c),
    )


async def test_full_journey_and_repeated_completion(new_client: NewClient) -> None:
    c = await new_client()
    await start(c)
    assert (await save(c, {"display_name": "Nila (synthetic)"}, 2))["step"] == 2
    assert (await save(c, {"grade": 6}, 3))["step"] == 3
    draft = await save(
        c, {"subjects": ["mathematics", "english", "science"], "goals": ["Understand fractions"]}, 4
    )
    assert draft["step"] == 4 and len(draft["data"]["schedule"]) == 3
    assert [s["weekday"] for s in draft["data"]["schedule"]] == [0, 2, 4]
    assert {s["duration_min"] for s in draft["data"]["schedule"]} == {20}
    assert (await save(c, {"preferred_locale": "hi-IN"}, 5))["step"] == 5
    assert (await save(c, {}, 6, True))["schedule_confirmed"]
    draft = await save(c, {"username": f"test-{uuid.uuid4().hex[:10]}"}, 6)
    result = await complete(c, draft["version"])
    assert result.status_code == 200, result.text
    child_id = result.json()["child_id"]
    again = await complete(c, draft["version"])
    assert again.json()["child_id"] == child_id
    children = (await c.get("/api/students")).json()
    assert len(children) == 1
    child = children[0]
    assert child["preferred_locale"] == "hi-IN" and child["goals"] == ["Understand fractions"]
    assert len(child["schedule"]) == 3
    assert not (await c.get("/api/auth/me")).json()["onboarding_required"]
    login = await c.post(
        "/api/auth/child-login",
        json={
            "username": child["username"],
            "password": "child-password-123",
        },
    )
    assert login.status_code == 200 and login.json()["student_id"] == child_id
    assert (await c.get("/api/onboarding")).status_code == 403


async def test_resume_requires_consent_and_survives_login(new_client: NewClient) -> None:
    c = await new_client()
    email = await start(c, consent=False)
    draft = (await c.get("/api/onboarding")).json()
    r = await c.patch(
        "/api/onboarding",
        json={"version": draft["version"], "step": 2, "data": {"display_name": "Nila (synthetic)"}},
        headers=csrf(c),
    )
    assert r.status_code == 409
    await accept(c)
    await save(c, {"display_name": "Nila (synthetic)", "grade": 6}, 3)
    await c.post("/api/auth/logout", headers=csrf(c))
    r = await c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.json()["onboarding_required"]
    restored = (await c.get("/api/onboarding")).json()
    assert restored["step"] == 3 and restored["data"]["display_name"] == "Nila (synthetic)"
    assert "password" not in str(restored)


async def test_conflicts_and_drafts_belong_to_parent(new_client: NewClient) -> None:
    first, second = await new_client(), await new_client()
    await start(first)
    await start(second)
    old = (await first.get("/api/onboarding")).json()
    await save(first, {"display_name": "Saved (synthetic)"}, 2)
    stale = await first.patch(
        "/api/onboarding",
        json={
            "version": old["version"],
            "step": 1,
            "data": {"display_name": "Stale"},
        },
        headers=csrf(first),
    )
    assert stale.status_code == 409
    assert (await second.get("/api/onboarding")).json()["data"]["display_name"] == ""
    assert (await first.get("/api/onboarding")).json()["data"][
        "display_name"
    ] == "Saved (synthetic)"
    bad = await second.patch(
        "/api/onboarding",
        json={
            "version": 1,
            "step": 1,
            "data": {"password": "must-never-save"},
        },
        headers=csrf(second),
    )
    assert bad.status_code == 422
    me = (await first.get("/api/auth/me")).json()
    async with SessionLocal() as db:
        row = await db.get(OnboardingDraft, uuid.UUID(me["user_id"]))
        assert row and "password" not in str(row.data)


async def test_schedule_edits_preserved_and_need_reconfirmation(new_client: NewClient) -> None:
    c = await new_client()
    await start(c)
    draft = await prepared(c)
    slots = draft["data"]["schedule"]
    slots[0]["start"] = "18:30"
    slots[0]["duration_min"] = 25
    draft = await save(c, {"schedule": slots, "schedule_customized": True}, 6, True)
    draft = await save(c, {"subjects": ["mathematics", "science"]}, 4)
    assert draft["data"]["schedule"][0]["start"] == "18:30:00"
    assert not draft["schedule_confirmed"]
    assert (await complete(c, draft["version"])).status_code == 422
    for slot in slots:
        if slot["subject"] == "english":
            slot["subject"] = "science"
    draft = await save(c, {"schedule": slots}, 6, True)
    assert draft["schedule_confirmed"]


async def test_username_conflict_retains_draft(new_client: NewClient) -> None:
    first, second = await new_client(), await new_client()
    await start(first)
    a = await prepared(first)
    assert (await complete(first, a["version"])).status_code == 200
    await start(second)
    b = await prepared(second)
    b = await save(second, {"username": a["data"]["username"]}, 6)
    assert (await complete(second, b["version"])).status_code == 409
    assert (await second.get("/api/students")).json() == []
    assert (await second.get("/api/onboarding")).json()["data"][
        "display_name"
    ] == "Nila (synthetic)"


async def test_schedule_failure_rolls_back_child(new_client: NewClient, monkeypatch) -> None:
    c = await new_client()
    await start(c)
    draft = await prepared(c)

    async def fail(*args, **kwargs):
        raise ScheduleError("test_failure", "Please check the schedule")

    monkeypatch.setattr(onboarding, "replace", fail)
    result = await complete(c, draft["version"])
    assert result.status_code == 422
    assert (await c.get("/api/students")).json() == []
    assert not (await c.get("/api/onboarding")).json()["completed"]


async def test_concurrent_completion_creates_one_child(new_client: NewClient) -> None:
    c = await new_client()
    await start(c)
    draft = await prepared(c)
    responses = await asyncio.gather(complete(c, draft["version"]), complete(c, draft["version"]))
    assert {r.status_code for r in responses} == {200}
    assert len({r.json()["child_id"] for r in responses}) == 1
    assert len((await c.get("/api/students")).json()) == 1


async def test_validation_and_role_boundaries(new_client: NewClient) -> None:
    c = await new_client()
    assert (await c.get("/api/onboarding")).status_code == 401
    await start(c)
    draft = (await c.get("/api/onboarding")).json()
    assert (await complete(c, draft["version"])).status_code == 422
    for fields in ({"grade": 7}, {"preferred_locale": "xx"}):
        r = await c.patch(
            "/api/onboarding", json={"version": 1, "step": 6, "data": fields}, headers=csrf(c)
        )
        assert r.status_code == 422
    draft = await prepared(c)
    draft = await save(c, {"username": "!bad"}, 6)
    r = await complete(c, draft["version"])
    assert r.status_code == 422 and "child-password-123" not in r.text
    for role in ("reviewer", "admin"):
        staff = await as_staff(new_client, role)
        assert (await staff.get("/api/onboarding")).status_code == 403
    async with SessionLocal() as db:
        assert not await db.scalar(select(Student.id).where(Student.username == "!bad"))


@pytest.mark.parametrize(
    "subjects", [["mathematics"], ["english", "science"], ["mathematics", "english", "science"]]
)
def test_suggested_schedule(subjects) -> None:
    slots = onboarding.suggested_schedule(subjects)
    assert len(slots) == 3 and [s.weekday for s in slots] == [0, 2, 4]
    assert all(s.duration_min == 20 and s.start.hour == 17 for s in slots)
    assert [s.subject for s in slots] == [subjects[i % len(subjects)] for i in range(3)]
