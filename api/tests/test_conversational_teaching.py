import pytest

from app.voice import realtime


@pytest.mark.parametrize(
    "locale,style", [("en-IN", "default"), ("hi-IN", "default"), ("en-IN", "hinglish")]
)
def test_teaching_uses_source_facts_without_reading_paragraphs(locale, style):
    prompt = realtime.instructions(locale, "TEACHING", "Stay on this lesson.", style)
    assert "Do not read the page aloud" in prompt
    assert "own simple words" in prompt
    assert "explain why each step follows" in prompt
    assert "Use that caption as context, not a script" in prompt
    assert "never invent facts" in prompt
    assert "Speak only the authored text" not in prompt
    assert "current unanswered question exact" in prompt


def test_assessment_still_reads_questions_exactly():
    prompt = realtime.instructions("en-IN", "ASSESSMENT", "Stay on this lesson.")
    assert realtime.ASSESSMENT in prompt
    assert realtime.TEACHING not in prompt
    assert "Read each question exactly as given" in prompt


def test_explanation_only_is_not_caption_recitation():
    assert "Do not read" in realtime.EXPLANATION_ONLY
    assert "recite the caption" in realtime.EXPLANATION_ONLY
    assert "what the idea means" in realtime.EXPLANATION_ONLY
