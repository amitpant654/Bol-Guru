"""SQLAlchemy models. The schema itself is owned by the Alembic migrations in migrations/.

Every curriculum level is its own table with a stable string id and a `version` (CUR-01).
Locale-specific material lives in content_variants, one row per (item, locale) (CUR-04).
See docs/decisions/0004-curriculum-content-model.md.
"""

import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JsonB = JSONB


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- auth and family


class Family(Base):
    __tablename__ = "families"
    id: Mapped[uuid.UUID] = _uuid_pk()
    created_at: Mapped[datetime] = _created()


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(16))
    family_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("families.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = _created()


class Consent(Base):
    __tablename__ = "consents"
    id: Mapped[uuid.UUID] = _uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    guardian_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    version: Mapped[str] = mapped_column(String(32))
    accepted_at: Mapped[datetime] = _created()


class Student(Base):
    __tablename__ = "students"
    id: Mapped[uuid.UUID] = _uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    display_name: Mapped[str] = mapped_column(String(60))
    grade: Mapped[int] = mapped_column(SmallInteger)
    subjects: Mapped[list[str]] = mapped_column(ARRAY(String(16)))
    preferred_locale: Mapped[str] = mapped_column(String(16))
    goals: Mapped[list[str]] = mapped_column(ARRAY(Text))
    learning_priority: Mapped[str | None] = mapped_column(String(16))
    timezone: Mapped[str] = mapped_column(String(64), server_default="Asia/Kolkata")
    synthetic: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    # ADR-0012: the child's own sign-in, set by the guardian. Null until set.
    username: Mapped[str | None] = mapped_column(String(32), unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    session_epoch: Mapped[int] = mapped_column(Integer, server_default="0")  # +1 ends sessions


class OnboardingDraft(Base):
    __tablename__ = "onboarding_drafts"
    guardian_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    step: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    data: Mapped[dict[str, Any]] = mapped_column(JsonB, server_default="{}")
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    completed: Mapped[bool] = mapped_column(Boolean, server_default="false")
    completed_student_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("students.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ScheduleSlot(Base):
    __tablename__ = "schedule_slots"
    id: Mapped[uuid.UUID] = _uuid_pk()
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    weekday: Mapped[int] = mapped_column(SmallInteger)  # 0 = Monday, ISO order
    local_start_time: Mapped[time] = mapped_column(Time)  # in the student's profile timezone
    duration_min: Mapped[int] = mapped_column(SmallInteger)
    subject: Mapped[str] = mapped_column(String(16))
    # ADR-0010: a replace closes rows instead of deleting them; current = valid_to IS NULL.
    valid_from: Mapped[datetime] = _created()
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = _created()
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # no FK: survives deletion
    actor_role: Mapped[str] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(160))
    details: Mapped[dict[str, Any]] = mapped_column(JsonB, server_default="{}")


# ---------------------------------------------------------------- curriculum hierarchy


class Grade(Base):
    __tablename__ = "grades"
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    names: Mapped[dict[str, str]] = mapped_column(JsonB)
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class Textbook(Base):
    __tablename__ = "textbooks"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    grade_id: Mapped[int] = mapped_column(ForeignKey("grades.id"))
    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.id"))
    title: Mapped[str | None] = mapped_column(Text)
    medium: Mapped[str] = mapped_column(String(8))
    edition: Mapped[str | None] = mapped_column(Text)
    ncert_code: Mapped[str | None] = mapped_column(String(16))
    source_url: Mapped[str | None] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(String(16))
    verified_at: Mapped[date | None] = mapped_column(Date)
    verified_by: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class Chapter(Base):
    __tablename__ = "chapters"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    textbook_id: Mapped[str] = mapped_column(ForeignKey("textbooks.id", ondelete="CASCADE"))
    number: Mapped[int | None] = mapped_column(SmallInteger)
    title: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(String(16))
    verified_at: Mapped[date | None] = mapped_column(Date)
    verified_by: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class Topic(Base):
    __tablename__ = "topics"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    chapter_id: Mapped[str] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"))
    titles: Mapped[dict[str, str]] = mapped_column(JsonB)
    position: Mapped[int] = mapped_column(SmallInteger)
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class Objective(Base):
    __tablename__ = "objectives"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    topic_id: Mapped[str] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    titles: Mapped[dict[str, str]] = mapped_column(JsonB)
    position: Mapped[int] = mapped_column(SmallInteger)
    entry_point: Mapped[bool] = mapped_column(Boolean, server_default="false")
    mastery: Mapped[dict[str, Any]] = mapped_column(JsonB)  # ENG-04 thresholds per objective
    rights: Mapped[str] = mapped_column(String(24))
    provenance: Mapped[dict[str, Any]] = mapped_column(JsonB)
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class ObjectivePrerequisite(Base):
    __tablename__ = "objective_prerequisites"
    objective_id: Mapped[str] = mapped_column(
        ForeignKey("objectives.id", ondelete="CASCADE"), primary_key=True
    )
    prerequisite_id: Mapped[str] = mapped_column(
        ForeignKey("objectives.id", ondelete="CASCADE"), primary_key=True
    )


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[str] = mapped_column(String(140), primary_key=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey("objectives.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class PracticeSet(Base):
    __tablename__ = "practice_sets"
    id: Mapped[str] = mapped_column(String(140), primary_key=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey("objectives.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class Assessment(Base):
    __tablename__ = "assessments"
    id: Mapped[str] = mapped_column(String(140), primary_key=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey("objectives.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class ContentItem(Base):
    __tablename__ = "content_items"
    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey("objectives.id", ondelete="CASCADE"))
    container: Mapped[str] = mapped_column(String(16))  # lesson|practice_set|assessment|objective
    container_id: Mapped[str] = mapped_column(String(140))
    kind: Mapped[str] = mapped_column(String(32))
    position: Mapped[int] = mapped_column(SmallInteger)
    structure: Mapped[dict[str, Any]] = mapped_column(JsonB)  # locale-independent (answer keys)
    rights: Mapped[str] = mapped_column(String(24))
    provenance: Mapped[dict[str, Any]] = mapped_column(JsonB)
    version: Mapped[int] = mapped_column(Integer, server_default="1")


class ContentVariant(Base):
    """`search` (generated tsvector) and `embedding` (vector) exist in the table (migration 0006)
    but are read only through app/tutor/retrieval.py's SQL, so they are not mapped here."""

    __tablename__ = "content_variants"
    item_id: Mapped[str] = mapped_column(
        ForeignKey("content_items.id", ondelete="CASCADE"), primary_key=True
    )
    locale: Mapped[str] = mapped_column(String(16), primary_key=True)
    body: Mapped[dict[str, Any]] = mapped_column(JsonB)
    body_hash: Mapped[str] = mapped_column(String(64))
    review_status: Mapped[str] = mapped_column(String(16), server_default="draft")
    needs_native_review: Mapped[bool] = mapped_column(Boolean, server_default="false")
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    embedding_model: Mapped[str | None] = mapped_column(String(64))


class LanguagePack(Base):
    __tablename__ = "language_packs"
    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    script: Mapped[str] = mapped_column(String(8))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    data: Mapped[dict[str, Any]] = mapped_column(JsonB)


# ---------------------------------------------------------------- progress (CUR-05)
# Completion (content covered) and mastery (verified evidence) are separate tables and are
# never derived from each other. Mastery writes arrive with ENG-04 (Phase 3).


class ObjectiveCompletion(Base):
    __tablename__ = "objective_completion"
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), primary_key=True
    )
    objective_id: Mapped[str] = mapped_column(
        ForeignKey("objectives.id", ondelete="CASCADE"), primary_key=True
    )
    blocks_completed: Mapped[int] = mapped_column(Integer, server_default="0")
    blocks_total: Mapped[int] = mapped_column(Integer, server_default="0")
    updated_at: Mapped[datetime] = _created()


class ObjectiveMastery(Base):
    __tablename__ = "objective_mastery"
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), primary_key=True
    )
    objective_id: Mapped[str] = mapped_column(
        ForeignKey("objectives.id", ondelete="CASCADE"), primary_key=True
    )
    mastered: Mapped[bool] = mapped_column(Boolean, server_default="false")
    evidence: Mapped[dict[str, Any]] = mapped_column(JsonB, server_default="{}")
    updated_at: Mapped[datetime] = _created()


class BlockView(Base):
    """First time each authored block was shown to a student: windowed completion (ADR-0010)."""

    __tablename__ = "block_views"
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), primary_key=True
    )
    block_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    objective_id: Mapped[str] = mapped_column(ForeignKey("objectives.id", ondelete="CASCADE"))
    first_shown_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------- lessons and attempts (ENG-05)


class LessonSession(Base):
    """One lesson run, text or voice. `state` is the engine checkpoint; writes go through
    app.tutor.service.save_state, which checks `state_version` (optimistic concurrency)."""

    __tablename__ = "lesson_sessions"
    id: Mapped[uuid.UUID] = _uuid_pk()
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    lesson_id: Mapped[str] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    mode: Mapped[str] = mapped_column(String(8))
    locale: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(8), server_default="active")
    call_id: Mapped[str | None] = mapped_column(String(128), unique=True)  # never sent to browser
    state: Mapped[dict[str, Any]] = mapped_column(JsonB)
    state_version: Mapped[int] = mapped_column(Integer, server_default="1")
    metrics: Mapped[dict[str, Any]] = mapped_column(JsonB, server_default="{}")
    started_at: Mapped[datetime] = _created()
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Attempt(Base):
    __tablename__ = "attempts"
    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lesson_sessions.id", ondelete="CASCADE")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    question_id: Mapped[str] = mapped_column(String(160))
    attempt_key: Mapped[str] = mapped_column(String(200))
    purpose: Mapped[str] = mapped_column(String(16))
    answer_source: Mapped[str] = mapped_column(String(16))  # transcript | typed
    answer_text: Mapped[str | None] = mapped_column(Text)
    parsed: Mapped[dict[str, Any]] = mapped_column(JsonB, server_default="{}")
    verdict: Mapped[str] = mapped_column(String(24))
    misconception_tag: Mapped[str | None] = mapped_column(String(64))
    grader: Mapped[str] = mapped_column(String(16))  # deterministic | rubric_model | none
    grader_model: Mapped[str | None] = mapped_column(String(64))
    rubric_version: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[float | None] = mapped_column(Float)
    evidence: Mapped[dict[str, Any]] = mapped_column(JsonB, server_default="{}")
    hints_used: Mapped[int] = mapped_column(Integer, server_default="0")
    independent: Mapped[bool] = mapped_column(Boolean, server_default="false")  # ENG-04 evidence
    created_at: Mapped[datetime] = _created()


class RevisionItem(Base):
    """ENG-07: one spaced-revision schedule per mastered objective."""

    __tablename__ = "revision_items"
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), primary_key=True
    )
    objective_id: Mapped[str] = mapped_column(
        ForeignKey("objectives.id", ondelete="CASCADE"), primary_key=True
    )
    step: Mapped[int] = mapped_column(Integer, server_default="0")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = _created()


class DoubtGap(Base):
    """A child's question that no served content answered (ADR-0008): the authoring backlog.
    Holds the child's words (synthetic profiles only); deleted with the child (SAFE-03)."""

    __tablename__ = "doubt_gaps"
    id: Mapped[uuid.UUID] = _uuid_pk()
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lesson_sessions.id", ondelete="SET NULL")
    )
    subject: Mapped[str | None] = mapped_column(String(16))
    locale: Mapped[str] = mapped_column(String(16))
    question_text: Mapped[str] = mapped_column(Text)
    best_score: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------- parent assistant (Phase 6)


class ParentSession(Base):
    """A guardian's `parent_assistant` voice call (PARENT-01, ADR-0010)."""

    __tablename__ = "parent_sessions"
    id: Mapped[uuid.UUID] = _uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    guardian_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    locale: Mapped[str] = mapped_column(String(16))
    call_id: Mapped[str | None] = mapped_column(String(128), unique=True)  # never sent to browser
    status: Mapped[str] = mapped_column(String(8), server_default="active")
    metrics: Mapped[dict[str, Any]] = mapped_column(JsonB, server_default="{}")
    started_at: Mapped[datetime] = _created()
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SchedulePreview(Base):
    """A proposed schedule change (SPEC §6.2). Writing one changes nothing; only
    app.schedule.confirm applies it. Expiry is `expires_at`, never a stored status."""

    __tablename__ = "schedule_previews"
    id: Mapped[uuid.UUID] = _uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    guardian_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    parent_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("parent_sessions.id", ondelete="SET NULL")
    )
    change: Mapped[dict[str, Any]] = mapped_column(JsonB)
    before: Mapped[list[dict[str, Any]]] = mapped_column(JsonB)
    after: Mapped[list[dict[str, Any]]] = mapped_column(JsonB)
    status: Mapped[str] = mapped_column(String(12), server_default="pending")
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_via: Mapped[str | None] = mapped_column(String(8))
