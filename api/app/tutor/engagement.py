"""Learning rewards derived from saved evidence, never idle time or client counters."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel


class AnswerActivity(BaseModel):
    question_id: str
    verdict: str
    created_at: datetime


class DayActivity(BaseModel):
    date: date
    questions: int
    correct: int


class Badge(BaseModel):
    id: str
    progress: int
    target: int
    earned: bool


class Engagement(BaseModel):
    timezone: str
    xp: int
    level: int
    level_progress: int
    level_target: int = 100
    streak: int
    weekly_days: int
    weekly_target: int = 3
    questions: int
    correct_questions: int
    mastered: int
    checked_answers: int
    accuracy: int | None
    days: list[DayActivity]
    badges: list[Badge]


def summarize(
    answers: list[AnswerActivity], mastered: int, timezone: str, now: datetime
) -> Engagement:
    zone = ZoneInfo(timezone)
    today = now.astimezone(zone).date()
    # One answer date/question counts once, even when a submission is retried.
    daily: dict[date, set[str]] = {}
    correct_daily: dict[date, set[str]] = {}
    questions: set[str] = set()
    correct: set[str] = set()
    checked = right = 0
    for answer in answers:
        if answer.created_at > now:
            continue
        day = answer.created_at.astimezone(zone).date()
        daily.setdefault(day, set()).add(answer.question_id)
        questions.add(answer.question_id)
        if answer.verdict in {"correct", "incorrect", "partial"}:
            checked += 1
            right += answer.verdict == "correct"
        if answer.verdict == "correct":
            correct.add(answer.question_id)
            correct_daily.setdefault(day, set()).add(answer.question_id)
    streak = 0
    cursor = today if today in daily else today - timedelta(days=1)
    while cursor in daily:
        streak += 1
        cursor -= timedelta(days=1)
    longest = run = 0
    previous = None
    for day in sorted(daily):
        run = run + 1 if previous is not None and day == previous + timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    # Lifetime points cannot be farmed by repeating the same question or reopening a page.
    xp = 10 * len(questions) + 10 * len(correct) + 100 * mastered
    badges = [
        ("first_answer", len(questions), 1),
        ("explorer", len(questions), 10),
        ("consistent", longest, 3),
        ("skill_builder", mastered, 1),
    ]
    return Engagement(
        timezone=timezone,
        xp=xp,
        level=xp // 100 + 1,
        level_progress=xp % 100,
        streak=streak,
        weekly_days=sum(day in daily for day in days),
        questions=len(questions),
        correct_questions=len(correct),
        mastered=mastered,
        checked_answers=checked,
        accuracy=round(100 * right / checked) if checked else None,
        days=[
            DayActivity(
                date=day,
                questions=len(daily.get(day, set())),
                correct=len(correct_daily.get(day, set())),
            )
            for day in days
        ],
        badges=[
            Badge(id=key, progress=min(value, target), target=target, earned=value >= target)
            for key, value, target in badges
        ],
    )
