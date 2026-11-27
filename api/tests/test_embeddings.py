"""ADR-0008: the embedding job and the embedding retrieval path, against a test double of
POST /v1/embeddings (httpx.MockTransport; tests only)."""

import json
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text

from app.config import settings
from app.deps import SessionLocal
from app.tutor import embeddings, retrieval
from tests.conftest import NewClient, add_child, signup_guardian

KEYED = settings.model_copy(update={"openai_api_key": SecretStr("sk-test-not-real")})
DIM = 1536


def fake_embeddings(seen: list[dict[str, Any]]) -> httpx.MockTransport:
    """Every text gets the same unit vector: enough to prove storage and the query path."""

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        data = [
            {"object": "embedding", "index": i, "embedding": [1.0] + [0.0] * (DIM - 1)}
            for i, _ in enumerate(body["input"])
        ]
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": data,
                "model": body["model"],
                "usage": {"prompt_tokens": 10, "total_tokens": 10},
            },
        )

    return httpx.MockTransport(handle)


async def test_job_does_nothing_without_a_key() -> None:
    async with SessionLocal() as db:
        out = await embeddings.embed_pending(
            db, settings.model_copy(update={"openai_api_key": SecretStr("")})
        )
    assert out == {"embedded": 0, "reason": "no key"}


async def test_job_embeds_served_variants_and_retrieval_uses_them(
    new_client: NewClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[dict[str, Any]] = []
    transport = fake_embeddings(seen)
    async with SessionLocal() as db:
        out = await embeddings.embed_pending(db, KEYED, transport)
        assert out["embedded"] == embeddings.MAX_BATCH and out["usage"]["total_tokens"] == 10
        assert seen[0]["model"] == KEYED.openai_embedding_model
        n = await db.scalar(
            text("SELECT count(*) FROM content_variants WHERE embedding IS NOT NULL")
        )
        assert n == embeddings.MAX_BATCH
    # A question FTS can't match (no shared words) is matched through embeddings when a key exists.
    c = await new_client()
    await signup_guardian(c)
    child = await add_child(c, subjects=["mathematics", "english", "science"])
    async with SessionLocal() as db:
        import uuid

        from app.models import Student

        student = await db.get(Student, uuid.UUID(child))
        assert student is not None

        while (await embeddings.embed_pending(db, KEYED, transport))["embedded"]:
            pass  # every served variant now has a vector
        original = embeddings.embed

        async def embed(cfg: Any, texts: list[str], transport_: Any = None) -> Any:
            return await original(cfg, texts, transport)

        monkeypatch.setattr(embeddings, "embed", embed)
        match, _ = await retrieval.find(db, KEYED, student, "en-IN", "pani kyun udta hai", set())
        assert match is not None and match.method == "embedding" and match.score >= 0.99
        await db.execute(
            text("UPDATE content_variants SET embedding = NULL, embedding_model = NULL")
        )
        await db.commit()
