from httpx import AsyncClient
from sqlalchemy import text

from app.config import settings
from app.deps import engine
from tests.conftest import NewClient, csrf
from tests.roles import as_staff, as_student

ITEM = "math.c6.fractions.o3-add-unlike.step-1"


async def test_list_filters_by_status_and_locale(new_client: NewClient) -> None:
    c = await as_staff(new_client, "reviewer")
    rows = (await c.get("/api/review/items", params={"locale": "hi-IN", "limit": 500})).json()
    assert rows and all(r["locale"] == "hi-IN" and r["needs_native_review"] for r in rows)
    kinds = {
        r["kind"] for r in (await c.get("/api/review/items", params={"kind": "rubric"})).json()
    }
    assert kinds == {"rubric"}


async def test_detail_shows_locales_side_by_side(new_client: NewClient) -> None:
    c = await as_staff(new_client, "reviewer")
    item = (await c.get(f"/api/review/items/{ITEM}")).json()
    assert [v["locale"] for v in item["variants"]] == ["en-IN", "hi-IN"]
    assert item["rights"] == "original_authored"
    assert item["provenance"]["author"] == "Claude (AI draft)"


async def decide(c: AsyncClient, decision: str, locale: str = "en-IN") -> int:
    r = await c.post(
        f"/api/review/items/{ITEM}/variants/{locale}/decision",
        json={"decision": decision, "note": "checked"},
        headers=csrf(c),
    )
    return r.status_code


async def test_decisions_are_audited_and_revisable(new_client: NewClient) -> None:
    c = await as_staff(new_client, "reviewer")
    assert await decide(c, "reject") == 200
    assert await decide(c, "approve") == 200
    item = (await c.get(f"/api/review/items/{ITEM}")).json()
    en = next(v for v in item["variants"] if v["locale"] == "en-IN")
    assert en["review_status"] == "approved" and en["review_note"] == "checked"
    actions = [h["action"] for h in item["history"][:2]]
    assert actions == ["content.approved", "content.rejected"]
    assert item["history"][0]["details"]["to"] == "approved"


async def test_unknown_variant_is_404(new_client: NewClient) -> None:
    c = await as_staff(new_client, "reviewer")
    assert await decide(c, "approve", locale="mr-IN") == 404


async def test_serve_mode_approved_only(new_client: NewClient) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE content_variants SET review_status = 'approved' WHERE item_id = :i"),
            {"i": ITEM},
        )
    c, _ = await as_student(new_client)
    oid = "math.c6.fractions.o3-add-unlike"
    original = settings.content_serve_mode
    try:
        object.__setattr__(settings, "content_serve_mode", "approved_only")
        items = (await c.get(f"/api/student/material/{oid}", params={"locale": "en-IN"})).json()
        assert [i["id"] for i in items["items"]] == [ITEM]
        assert items["items"][0]["is_draft"] is False
    finally:
        object.__setattr__(settings, "content_serve_mode", original)
    drafts = (await c.get(f"/api/student/material/{oid}", params={"locale": "en-IN"})).json()
    assert len(drafts["items"]) > 1
