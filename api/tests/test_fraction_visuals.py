from types import SimpleNamespace

from app.tutor import service
from app.tutor.tools import say_lines
from app.tutor.visuals import fraction_visual


def test_prompt_fractions_only_no_solved_answer():
    visual = fraction_visual(
        "Write a fraction equal to 1/2 that has 6 as its denominator.", "en-IN"
    )
    assert visual is not None
    assert visual["fractions"] == [{"numerator": 1, "denominator": 2}]
    assert "3/6" not in visual["caption"]
    assert "1 of 2 equal pieces" in visual["caption"]


def test_comparison_and_localized_caption():
    visual = fraction_visual("क्या 2/4 और 1/2 बराबर मात्रा हैं?", "hi-IN")
    assert visual is not None
    assert len(visual["fractions"]) == 2
    assert "4 बराबर हिस्सों में से 2 रंगे हैं" in visual["caption"]


def test_invalid_fractions_and_unrelated_prompts():
    for prompt in ("Water evaporates", "1/0", "-1/2", "1/999", "100/2"):
        assert fraction_visual(prompt, "en-IN") is None


def test_diagrams_are_bounded_and_unique():
    visual = fraction_visual("1/2 + 1/2 + 1/3 + 1/4 + 1/5 + 1/6", "en-IN")
    assert visual is not None
    assert len(visual["fractions"]) == 4


def test_question_visual_and_voice_caption_exclude_answer_keys():
    item = service.Item(
        id="q1",
        kind="diagnostic_question",
        objective_id="math.c6.fractions.o1",
        version=1,
        structure={"answer": {"value": "3/6"}},
        body={"prompt": "Write a fraction equal to 1/2 with denominator 6.", "answer": "3/6"},
        is_draft=False,
    )
    body = service._question_body(item, teaching=True)
    assert body["fraction_visual"]["fractions"] == [{"numerator": 1, "denominator": 2}]
    assert "answer" not in body
    message = service.Message(kind="question", item_kind=item.kind, body=body)
    view = SimpleNamespace(messages=[message], tutor_mode="TEACHING")
    assert body["fraction_visual"]["caption"] in say_lines(view)
    assert "3/6" not in " ".join(say_lines(view))
    assert "fraction_visual" not in service._question_body(item, teaching=False)
    view.tutor_mode = "ASSESSMENT"
    assert body["fraction_visual"]["caption"] not in say_lines(view)


def test_non_math_prompts_have_no_automatic_fraction_picture():
    item = service.Item(
        "q", "practice_question", "english.c6.past.e1", 1, {}, {"prompt": "Read 1/2 aloud"}, False
    )
    assert "fraction_visual" not in service._question_body(item, teaching=True)
