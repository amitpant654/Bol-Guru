"""OpenAI embeddings (docs/research/openai-realtime.md §J): POST /v1/embeddings."""

from typing import Any

import httpx

from app.config import Settings

TIMEOUT_S = 30.0
MAX_BATCH = 64  # well under the documented 2048 inputs / 300k tokens per request


async def embed(
    cfg: Settings, texts: list[str], transport: httpx.AsyncBaseTransport | None = None
) -> tuple[list[list[float]], dict[str, Any]]:
    """Vectors in input order, plus the usage block. Raises httpx errors to the caller."""
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT_S) as client:
        r = await client.post(
            f"{cfg.openai_base_url.rstrip('/')}/embeddings",
            json={"model": cfg.openai_embedding_model, "input": texts},
            headers={"Authorization": f"Bearer {cfg.openai_key}"},
        )
    r.raise_for_status()
    body = r.json()
    vectors = [d["embedding"] for d in sorted(body["data"], key=lambda d: d["index"])]
    return vectors, dict(body.get("usage") or {})


def literal(vector: list[float]) -> str:
    """pgvector text form, passed as a bound parameter and CAST(:v AS vector) in SQL."""
    return "[" + ",".join(f"{x:.7f}" for x in vector) + "]"
