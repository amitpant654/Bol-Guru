"""Unit tests for the content loader, schema validation, DAG check and CUR-06 linter."""

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.content.lint import lint_tree
from app.content.loader import find_cycle, load_tree

CONTENT = Path("/content")
O3 = "maths/class-6/ganita-prakash/ch07-fractions/objectives/o3-add-unlike.yaml"


@pytest.fixture
def tree_copy(tmp_path: Path) -> Path:
    shutil.copytree(CONTENT, tmp_path / "content")
    return tmp_path / "content"


def edit(root: Path, rel: str, fn: Callable[[dict[str, Any]], None]) -> None:
    path = root / rel
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    fn(doc)
    path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")


def errors_after(root: Path, rel: str, fn: Callable[[dict[str, Any]], None]) -> list[str]:
    edit(root, rel, fn)
    return lint_tree(load_tree(root))


def items(doc: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [i for i in doc["items"] if i["kind"] == kind]


def test_seed_content_is_clean() -> None:
    tree = load_tree(CONTENT)
    assert lint_tree(tree) == []
    assert tree.supported_locales == ["en-IN", "hi-IN"]
    assert {c for c, p in tree.packs.items() if p["status"] == "planned"} == {"mr-IN", "es"}
    assert len(tree.objectives) == 3


def test_scn_math_01_mapping_present() -> None:
    o3 = load_tree(CONTENT).objectives["math.c6.fractions.o3-add-unlike"].data
    diag = next(i for i in o3["items"] if i["id"].endswith("diag-1"))
    assert {"answer": "2/6", "tag": "added_denominators"} in diag["structure"]["misconceptions"]


def test_find_cycle() -> None:
    assert find_cycle({"a": ["b"], "b": ["c"], "c": []}) is None
    cycle = find_cycle({"a": ["b"], "b": ["c"], "c": ["a"]})
    assert cycle is not None and cycle[0] == cycle[-1]
    assert find_cycle({"a": ["a"]}) == ["a", "a"]


def test_prerequisite_cycle_is_reported(tree_copy: Path) -> None:
    rel = O3.replace("o3-add-unlike", "o1-equivalent")

    def add_cycle(d: dict[str, Any]) -> None:
        d["prerequisites"] = ["math.c6.fractions.o3-add-unlike"]
        d.pop("entry_point")

    assert any("prerequisite cycle" in e for e in errors_after(tree_copy, rel, add_cycle))


def test_schema_rejects_review_status_in_files(tree_copy: Path) -> None:
    def approve(d: dict[str, Any]) -> None:
        d["items"][0]["locales"]["en-IN"]["review_status"] = "approved"

    assert errors_after(tree_copy, O3, approve)


def test_schema_rejects_unknown_rights(tree_copy: Path) -> None:
    assert errors_after(tree_copy, O3, lambda d: d.update(rights="copied_from_ncert"))


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (
            lambda d: d.update(items=[i for i in d["items"] if i["kind"] != "diagnostic_question"]),
            "diagnostic question",
        ),
        (
            lambda d: d.update(items=[i for i in d["items"] if i["kind"] != "worked_example"]),
            "worked example",
        ),
        (
            lambda d: d.update(items=[i for i in d["items"] if i["kind"] != "transfer_question"]),
            "transfer problem",
        ),
        (lambda d: d.update(items=[i for i in d["items"] if i["kind"] != "rubric"]), "rubric"),
        (
            lambda d: d.update(items=[i for i in d["items"] if i["kind"] != "revision_config"]),
            "spaced-revision",
        ),
        (
            lambda d: d.update(items=[i for i in d["items"] if i["kind"] != "practice_question"]),
            "independent practice",
        ),
        (
            lambda d: items(d, "practice_question")[0]["locales"]["en-IN"]["hints"].pop(),
            "hint levels",
        ),
        (lambda d: items(d, "explanation_step")[0]["locales"].pop("hi-IN"), "missing hi-IN"),
        (
            lambda d: items(d, "explanation_step")[0]["locales"]["hi-IN"].pop(
                "needs_native_review"
            ),
            "needs_native_review",
        ),
        (
            lambda d: d.update(items=[i for i in d["items"] if i["kind"] != "misconception"]),
            "has no misconception item",
        ),
        (
            lambda d: [
                q["structure"].pop("misconceptions", None)
                for q in d["items"]
                if "question" in q["kind"]
            ],
            "misconception mapping",
        ),
        (lambda d: items(d, "explanation_step")[1]["structure"].update(order=7), "orders"),
    ],
)
def test_linter_enforces_cur06(
    tree_copy: Path, mutate: Callable[[dict[str, Any]], None], expected: str
) -> None:
    errs = errors_after(tree_copy, O3, mutate)
    assert any(expected in e for e in errs), errs


def test_linter_requires_entry_point_reason(tree_copy: Path) -> None:
    rel = O3.replace("o3-add-unlike", "o1-equivalent")
    errs = errors_after(tree_copy, rel, lambda d: d.pop("entry_point"))
    assert any("entry_point" in e for e in errs)


def test_planned_pack_must_stay_empty(tree_copy: Path) -> None:
    errs = errors_after(
        tree_copy, "language-packs/mr-IN/pack.yaml", lambda d: d.update(ui_strings={"hi": "x"})
    )
    assert errs
