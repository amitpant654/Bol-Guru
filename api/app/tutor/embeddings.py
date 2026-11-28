"""OpenAI embeddings (docs/research/openai-realtime.md §J): POST /v1/embeddings."""

from typing import Any

import httpx

from app.config import Settings
from app.providers import with_retries

TIMEOUT_S = 30.0
MAX_BATCH = 64  # well under the documented 2048 inputs / 300k tokens per request


async def embed(
    cfg: Settings, texts: list[str], transport: httpx.AsyncBaseTransport | None = None
) -> tuple[list[list[float]], dict[str, Any]]:
    """Vectors in input order, plus the usage block. Raises httpx errors to the caller."""
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT_S) as client:
        r = await with_retries(  # REL-05
            lambda: client.post(
                f"{cfg.openai_base_url.rstrip('/')}/embeddings",
                json={"model": cfg.openai_embedding_model, "input": texts},
                headers={"Authorization": f"Bearer {cfg.openai_key}"},
            )
        )
    r.raise_for_status()
    body = r.json()
    vectors = [d["embedding"] for d in sorted(body["data"], key=lambda d: d["index"])]
    return vectors, dict(body.get("usage") or {})


def literal(vector: list[float]) -> str:
    """pgvector text form, passed as a bound parameter and CAST(:v AS vector) in SQL."""
    return "[" + ",".join(f"{x:.7f}" for x in vector) + "]"


def flatten(body: Any) -> str:
    """All authored strings of a variant body, for embedding."""
    if isinstance(body, str):
        return body
    if isinstance(body, dict):
        return " ".join(flatten(v) for k, v in body.items() if k != "needs_native_review")
    if isinstance(body, list):
        return " ".join(flatten(v) for v in body)
    return ""


async def embed_pending(
    db: Any, cfg: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, Any]:
    """Worker job body (ADR-0008): embed served variants without a vector for the configured
    model. Returns counts and usage; does nothing without a key."""
    from sqlalchemy import text

    from app.content.serve import allowed_statuses

    if not cfg.openai_key:
        return {"embedded": 0, "reason": "no key"}
    rows = list(
        await db.execute(
            text(
                "SELECT item_id, locale, body FROM content_variants "
                "WHERE review_status = ANY(:statuses) "
                "AND (embedding IS NULL OR embedding_model IS DISTINCT FROM :model) LIMIT :n"
            ),
            {"statuses": allowed_statuses(), "model": cfg.openai_embedding_model, "n": MAX_BATCH},
        )
    )
    if not rows:
        return {"embedded": 0}
    vectors, usage = await embed(cfg, [flatten(r.body)[:6000] for r in rows], transport)
    for r, v in zip(rows, vectors, strict=True):
        await db.execute(
            text(
                "UPDATE content_variants SET embedding = CAST(:v AS vector), "
                "embedding_model = :model WHERE item_id = :i AND locale = :l"
            ),
            {"v": literal(v), "model": cfg.openai_embedding_model, "i": r.item_id, "l": r.locale},
        )
    await db.commit()
    return {"embedded": len(rows), "usage": usage}
