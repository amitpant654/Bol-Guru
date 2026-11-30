from datetime import UTC, datetime, timedelta

from app.tutor.engagement import AnswerActivity, summarize

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


def answer(question, day=0, verdict="correct"):
    return AnswerActivity(
        question_id=question, verdict=verdict, created_at=NOW - timedelta(days=day)
    )


def test_no_activity_has_no_fabricated_points_streak_or_accuracy():
    result = summarize([], 0, "Asia/Kolkata", NOW)
    assert (result.xp, result.level, result.streak, result.weekly_days) == (0, 1, 0, 0)
    assert result.accuracy is None
    assert all(day.questions == 0 for day in result.days)
    assert not any(badge.earned for badge in result.badges)


def test_repeated_question_cannot_farm_points_but_verified_mastery_counts():
    first = summarize([answer("q")], 1, "Asia/Kolkata", NOW)
    repeated = summarize([answer("q"), answer("q"), answer("q", day=1)], 1, "Asia/Kolkata", NOW)
    assert first.xp == repeated.xp == 120
    assert repeated.days[-1].questions == 1
    assert repeated.level == 2 and repeated.level_progress == 20


def test_unchecked_answers_earn_effort_but_not_correctness():
    result = summarize(
        [answer("pending", verdict="ungraded"), answer("wrong", verdict="incorrect")],
        0,
        "Asia/Kolkata",
        NOW,
    )
    assert result.xp == 20
    assert result.correct_questions == 0 and result.accuracy == 0
    assert result.checked_answers == 1


def test_streak_uses_profile_timezone_and_can_continue_from_yesterday():
    now = datetime(2026, 11, 30, 19, tzinfo=UTC)  # Dec 1 in Kolkata
    result = summarize([answer("q1"), answer("q2", 1), answer("q3", 2)], 0, "Asia/Kolkata", now)
    assert str(result.days[-1].date) == "2026-12-01"
    assert result.streak == 3 and result.weekly_days == 3
    assert next(badge for badge in result.badges if badge.id == "consistent").earned


def test_old_streak_badge_stays_earned_without_current_streak():
    result = summarize(
        [answer("q1", 10), answer("q2", 11), answer("q3", 12)], 0, "Asia/Kolkata", NOW
    )
    assert result.streak == 0 and result.weekly_days == 0
    assert next(badge for badge in result.badges if badge.id == "consistent").earned


def test_future_entries_are_not_rewarded():
    result = summarize([answer("future", -1)], 0, "Asia/Kolkata", NOW)
    assert result.xp == 0
