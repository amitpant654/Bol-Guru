"""Live provider checks (`make test-live`): confirm the configured model IDs exist for this key.

Skipped with an explicit reason when OPENAI_API_KEY is absent.
"""

import os

import httpx
import pytest

MODEL_ENV_VARS = (
    "OPENAI_REALTIME_MODEL",
    "OPENAI_TRANSCRIBE_MODEL",
    "OPENAI_GRADER_MODEL",
    "OPENAI_EMBEDDING_MODEL",
)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not os.environ.get("OPENAI_API_KEY", "").strip(),
        reason="OPENAI_API_KEY is not set; live provider test not run",
    ),
]


@pytest.mark.parametrize("env_var", MODEL_ENV_VARS)
def test_configured_model_exists(env_var: str) -> None:
    model_id = os.environ.get(env_var, "").strip()
    assert model_id, f"{env_var} is empty"
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    r = httpx.get(
        f"{base}/models/{model_id}",
        headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
        timeout=15,
    )
    assert r.status_code == 200, f"{env_var}={model_id!r}: HTTP {r.status_code}"
