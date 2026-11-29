"""Reviewers can author chapter content with scoped filters and draft resets."""

from sqlalchemy import text

from app.deps import engine
from tests.conftest import NewClient, csrf
from tests.roles import as_staff, as_student

OBJECTIVE = "english.c6.past.e1-regular-ed"


def payload() -> dict:
    return {
        "objective_id": OBJECTIVE,
        "kind": "explanation_step",
        "structure": {"order": 1},
        "variants": {
            "en-IN": {
                "title": "An original example",
                "text": "We use the past tense for a finished action.",
            }
        },
    }


async def test_chapter_filters_and_authoring_lifecycle(new_client: NewClient) -> None:
    client = await as_staff(new_client, "reviewer")
    chapters = await client.get("/api/review/chapters?grade=6&subject=english&status=draft")
    assert chapters.status_code == 200, chapters.text
    assert chapters.json() and all(
        c["grade"] == 6 and c["subject"] == "english" for c in chapters.json()
    )
    assert (await client.get("/api/review/chapters?grade=10")).json() == []
    created = await client.post("/api/review/items", json=payload(), headers=csrf(client))
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["variants"][0]["review_status"] == "draft"
    assert item["structure"]["order"] > 1
    item_id = item["id"]
    assert (
        await client.post(
            f"/api/review/items/{item_id}/variants/en-IN/decision",
            json={"decision": "approve"},
            headers=csrf(client),
        )
    ).status_code == 200
    changed = {
        "structure": item["structure"],
        "expected_version": item["version"],
        "variants": {"en-IN": {"title": "Updated title", "text": "An action finished yesterday."}},
    }
    edited = await client.patch(f"/api/review/items/{item_id}", json=changed, headers=csrf(client))
    assert edited.status_code == 200, edited.text
    assert edited.json()["variants"][0]["review_status"] == "draft"
    assert edited.json()["variants"][0]["reviewed_at"] is None
    assert edited.json()["history"][0]["action"] == "content.edited"
    assert (
        await client.patch(f"/api/review/items/{item_id}", json=changed, headers=csrf(client))
    ).status_code == 409
    # A source-content refresh must preserve this reviewer-authored item and its edit.
    from pathlib import Path

    from app.content.loader import load_tree
    from app.seed import seed_content

    async with engine.begin() as conn:
        await seed_content(conn, load_tree(Path("/content")))
        value = await conn.scalar(
            text(
                "SELECT body->>'title' FROM content_variants "
                "WHERE item_id = :id AND locale = 'en-IN'"
            ),
            {"id": item_id},
        )
        assert value == "Updated title"


async def test_authoring_is_reviewer_only_and_validated(new_client: NewClient) -> None:
    student, _ = await as_student(new_client)
    assert (await student.get("/api/review/chapters")).status_code == 403
    assert (
        await student.post("/api/review/items", json=payload(), headers=csrf(student))
    ).status_code == 403
    reviewer = await as_staff(new_client, "reviewer")
    invalid = payload()
    invalid["variants"]["en-IN"].pop("text")
    response = await reviewer.post("/api/review/items", json=invalid, headers=csrf(reviewer))
    assert response.status_code == 422, response.text
