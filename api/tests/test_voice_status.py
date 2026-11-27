from app.health import VOICE_KEY_MISSING, VOICE_MODEL_MISSING, voice_status


def test_missing_key_is_unconfigured_with_reason() -> None:
    s = voice_status("", "some-model")
    assert s.configured is False
    assert s.reason == VOICE_KEY_MISSING == "OPENAI_API_KEY is not set on the server"


def test_whitespace_key_counts_as_missing() -> None:
    assert voice_status("   ", "some-model").configured is False


def test_missing_model_is_unconfigured() -> None:
    s = voice_status("sk-test", "")
    assert s.configured is False
    assert s.reason == VOICE_MODEL_MISSING


def test_key_and_model_present_is_configured_without_leaking_key() -> None:
    s = voice_status("sk-secret-value", "some-model")
    assert s.configured is True
    assert s.reason is None
    assert "sk-secret-value" not in s.model_dump_json()
