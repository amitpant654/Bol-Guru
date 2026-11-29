"""Illustration captions are shared by the viewer and the voice tutor's authored speech."""

from pathlib import Path

from app.content.lint import lint_tree
from app.content.loader import load_tree
from app.tutor import service, tools
from app.voice import realtime


def test_every_illustration_explanation_is_spoken_before_its_steps() -> None:
    tree = load_tree(Path("/content"))
    for objective in tree.objectives.values():
        for item in objective.data["items"]:
            if not item["structure"].get("illustration"):
                continue
            for body in item["locales"].values():
                message = service.Message(kind="block", item_kind=item["kind"], body=body)
                spoken = tools.say_lines(service.View.model_construct(messages=[message]))
                assert body["caption"] in spoken
                if body.get("steps"):
                    assert spoken.index(body["caption"]) < spoken.index(body["steps"][0])


def test_visual_explanations_do_not_enter_question_speech() -> None:
    message = service.Message(
        kind="question",
        item_kind="assessment_question",
        body={"prompt": "What is the answer?", "caption": "A teaching explanation"},
    )
    assert tools.say_lines(service.View.model_construct(messages=[message])) == [
        "What is the answer?"
    ]
    assert "authored caption" in realtime.instructions("en-IN", "TEACHING", "Stay")
    assert "authored caption" not in realtime.instructions("en-IN", "ASSESSMENT", "Stay")


def test_linter_requires_localized_illustration_explanations() -> None:
    tree = load_tree(Path("/content"))
    objective = next(iter(tree.objectives.values()))
    item = next(i for i in objective.data["items"] if i["structure"].get("illustration"))
    item["locales"]["hi-IN"].pop("caption")
    assert any("hi-IN needs an illustration explanation caption" in e for e in lint_tree(tree))
