"""Public demo opt-in preserves production settings and isolates shared accounts."""

import uuid

import pytest
from fastapi import Response
from pydantic import SecretStr

from app.config import Settings, unsafe_config
from app.demo import demo_action_error, demo_id, demo_login_disabled, demo_staff_read_only
from app.health import demo_accounts


def public_demo(**updates: object) -> Settings:
    cfg = Settings(
        app_env="production",
        seed_demo_data=True,
        public_demo_access=True,
        secret_key=SecretStr("a-strong-test-signing-secret-with-48-characters"),
        content_serve_mode="approved_only",
    )
    return cfg.model_copy(update=updates)


def test_public_demo_is_explicit_and_keeps_production_guards() -> None:
    assert unsafe_config(public_demo()) == []
    assert unsafe_config(public_demo(public_demo_access=False))
    assert unsafe_config(public_demo(seed_demo_data=False))
    assert unsafe_config(public_demo(secret_key=SecretStr("short")))
    assert unsafe_config(public_demo(content_serve_mode="allow_drafts"))
    assert unsafe_config(public_demo(store_raw_audio=True))


def test_public_demo_credentials_are_offered_only_when_enabled() -> None:
    offered = demo_accounts(public_demo())
    assert offered is not None and offered.public_access
    assert offered.password == "bologuru-demo"
    assert len(offered.accounts) == 5
    assert demo_accounts(public_demo(public_demo_access=False)) is None
    assert demo_accounts(public_demo(seed_demo_data=False)) is None
    custom = demo_accounts(public_demo(demo_password=SecretStr("private-password-override")))
    assert custom is not None and custom.password is None


@pytest.mark.parametrize("role", ["reviewer", "admin"])
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_shared_staff_cannot_change_live_content_or_create_staff(role: str, method: str) -> None:
    cfg = public_demo()
    assert demo_staff_read_only(cfg, demo_id(role))
    assert demo_action_error(cfg, demo_id(role), method, "/api/review/items/test", "")
    assert demo_action_error(cfg, demo_id(role), "GET", "/api/review/items", "") is None
    assert demo_action_error(cfg, uuid.uuid4(), method, "/api/review/items/test", "") is None
    assert (
        demo_action_error(
            cfg.model_copy(update={"public_demo_access": False}),
            demo_id(role),
            method,
            "/api/review/items/test",
            "",
        )
        is None
    )


def test_shared_child_credentials_remain_usable() -> None:
    cfg = public_demo()
    guardian = demo_id("guardian")
    child = str(demo_id("child-asha"))
    assert demo_action_error(cfg, guardian, "DELETE", f"/api/students/{child}", child)
    assert demo_action_error(cfg, guardian, "PUT", f"/api/students/{child}/login", child)
    assert demo_action_error(cfg, guardian, "PUT", f"/api/students/{child}/schedule", child) is None
    other = str(uuid.uuid4())
    assert demo_action_error(cfg, guardian, "DELETE", f"/api/students/{other}", other) is None


def test_disabling_public_demos_also_disables_existing_identities_and_sessions() -> None:
    disabled = public_demo(public_demo_access=False, seed_demo_data=False)
    for name in ["guardian", "reviewer", "admin", "child-asha", "child-kabir"]:
        assert demo_login_disabled(disabled, demo_id(name))
        assert not demo_login_disabled(public_demo(), demo_id(name))
    assert not demo_login_disabled(disabled, uuid.uuid4())
    local = disabled.model_copy(update={"app_env": "development"})
    assert not demo_login_disabled(local, demo_id("admin"))


async def test_demo_endpoint_does_not_wait_for_health_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from unittest.mock import AsyncMock

    from app import health

    for field, value in [
        ("app_env", "production"),
        ("public_demo_access", True),
        ("seed_demo_data", True),
    ]:
        monkeypatch.setattr(health.settings, field, value)
    checks = [
        AsyncMock(side_effect=AssertionError("Readiness must not gate demo metadata"))
        for _ in range(3)
    ]
    for name, check in zip(["check_db", "check_redis", "check_worker"], checks, strict=True):
        monkeypatch.setattr(health, name, check)
    response = Response()
    result = await health.demo_signins(response)
    assert result is not None and len(result.accounts) == 5
    assert response.headers["cache-control"] == "no-store"
    for check in checks:
        check.assert_not_awaited()
