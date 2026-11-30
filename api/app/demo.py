"""Stable synthetic demo identities and public-demo access policy."""

import uuid

from app.config import Settings

DEMO_DOMAIN = "demo.bologuru.test"
DEMO_NS = uuid.UUID("6f0b2f4e-0d8f-4e55-9b7c-1c5d3e0a9b10")


def demo_id(name: str) -> uuid.UUID:
    return uuid.uuid5(DEMO_NS, name)


DEMO_USER_IDS = frozenset(demo_id(role) for role in ("guardian", "reviewer", "admin"))
DEMO_STAFF_IDS = frozenset(demo_id(role) for role in ("reviewer", "admin"))
DEMO_STUDENT_IDS = frozenset(demo_id(name) for name in ("child-asha", "child-kabir"))


def demo_staff_read_only(cfg: Settings, user_id: uuid.UUID | None) -> bool:
    return cfg.public_demo_access and user_id in DEMO_STAFF_IDS


def demo_login_disabled(cfg: Settings, identity: uuid.UUID | None) -> bool:
    return (
        cfg.is_production
        and not cfg.public_demo_access
        and identity in DEMO_USER_IDS | DEMO_STUDENT_IDS
    )


def demo_action_error(
    cfg: Settings, user_id: uuid.UUID | None, method: str, path: str, student_id: str
) -> str | None:
    if method in {"GET", "HEAD", "OPTIONS"} or not cfg.public_demo_access:
        return None
    if demo_staff_read_only(cfg, user_id):
        return (
            "Shared demo staff accounts are read-only. Use a private staff account to edit content."
        )
    if user_id == demo_id("guardian") and student_id in {str(s) for s in DEMO_STUDENT_IDS}:
        if method == "DELETE" or (method == "PUT" and path.endswith("/login")):
            return (
                "These shared demo sign-ins are fixed. "
                "Create another synthetic profile to try this."
            )
    return None
