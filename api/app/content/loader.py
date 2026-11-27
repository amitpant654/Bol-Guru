"""Load and validate the authored content tree under content/ (CONTENT-01, LANG-02).

Layout:
  content/schema/*.schema.json            JSON Schema 2020-12
  content/curriculum.yaml                 grades and subjects
  content/language-packs/<bcp47>/pack.yaml
  content/<subject>/**/chapter.yaml       + objectives/<name>.yaml next to it

`load_tree` returns parsed documents plus a list of human-readable errors. It never touches
the database; the seed (app/seed.py) writes what it returns, and the linter (lint.py) adds
the CUR-06 completeness rules on top.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

# Container that owns each kind of item (ADR-0004).
CONTAINER_OF = {
    "explanation_step": "lesson",
    "worked_example": "lesson",
    "misconception": "lesson",
    "diagnostic_question": "practice_set",
    "practice_question": "practice_set",
    "transfer_question": "practice_set",
    "assessment_question": "assessment",
    "rubric": "objective",
    "revision_config": "objective",
}
QUESTION_KINDS = {
    "diagnostic_question",
    "practice_question",
    "transfer_question",
    "assessment_question",
}


@dataclass
class ObjectiveDoc:
    path: Path
    chapter_id: str
    topic_id: str
    position: int
    data: dict[str, Any]

    @property
    def id(self) -> str:
        return str(self.data["id"])


@dataclass
class ChapterDoc:
    path: Path
    data: dict[str, Any]


@dataclass
class ContentTree:
    curriculum: dict[str, Any] = field(default_factory=dict)
    packs: dict[str, dict[str, Any]] = field(default_factory=dict)
    chapters: list[ChapterDoc] = field(default_factory=list)
    objectives: dict[str, ObjectiveDoc] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def supported_locales(self) -> list[str]:
        return sorted(c for c, p in self.packs.items() if p.get("status") == "supported")


def _validators(schema_dir: Path) -> dict[str, Draft202012Validator]:
    schemas = {p.name: json.loads(p.read_text()) for p in sorted(schema_dir.glob("*.json"))}
    registry: Registry[Any] = Registry().with_resources(
        (name, Resource.from_contents(s)) for name, s in schemas.items()
    )
    return {
        name.removesuffix(".schema.json"): Draft202012Validator(
            s, registry=registry, format_checker=FormatChecker()
        )
        for name, s in schemas.items()
        if name != "common.schema.json"
    }


class _StrDateLoader(yaml.SafeLoader):
    """SafeLoader that keeps dates as strings, so they validate as JSON Schema "date"."""


def _timestamp_as_str(loader: yaml.SafeLoader, node: yaml.Node) -> str:
    assert isinstance(node, yaml.ScalarNode)
    return str(loader.construct_scalar(node))


_StrDateLoader.add_constructor("tag:yaml.org,2002:timestamp", _timestamp_as_str)


def _read_yaml(path: Path, errors: list[str]) -> Any:
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=_StrDateLoader)  # noqa: S506
    except (OSError, yaml.YAMLError) as exc:
        errors.append(f"{path}: cannot parse: {exc}")
        return None


def _check(validator: Draft202012Validator, doc: Any, path: Path, errors: list[str]) -> bool:
    found = sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))
    for err in found:
        where = "/".join(str(p) for p in err.absolute_path) or "(root)"
        errors.append(f"{path}: {where}: {err.message}")
    return not found


def find_cycle(edges: dict[str, list[str]]) -> list[str] | None:
    """Return one prerequisite cycle as a path of objective ids, or None (CUR-03)."""
    state: dict[str, int] = {}  # 1 = on stack, 2 = done

    def visit(node: str, stack: list[str]) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in edges.get(node, []):
            if state.get(nxt) == 1:
                return [*stack[stack.index(nxt) :], nxt]
            if state.get(nxt) is None and (cycle := visit(nxt, stack)):
                return cycle
        stack.pop()
        state[node] = 2
        return None

    for start in sorted(edges):
        if state.get(start) is None and (cycle := visit(start, [])):
            return cycle
    return None


def load_tree(root: Path) -> ContentTree:
    tree = ContentTree()
    errors = tree.errors
    validators = _validators(root / "schema")

    cur_path = root / "curriculum.yaml"
    cur = _read_yaml(cur_path, errors)
    if cur is not None and _check(validators["curriculum"], cur, cur_path, errors):
        tree.curriculum = cur

    for pack_path in sorted(root.glob("language-packs/*/pack.yaml")):
        pack = _read_yaml(pack_path, errors)
        if pack is None or not _check(validators["language-pack"], pack, pack_path, errors):
            continue
        if pack["code"] != pack_path.parent.name:
            errors.append(f"{pack_path}: code {pack['code']} does not match its directory")
        tree.packs[pack["code"]] = pack

    for chapter_path in sorted(root.glob("*/**/chapter.yaml")):
        chapter = _read_yaml(chapter_path, errors)
        if chapter is None or not _check(validators["chapter"], chapter, chapter_path, errors):
            continue
        tree.chapters.append(ChapterDoc(chapter_path, chapter))
        for topic in chapter["topics"]:
            for position, name in enumerate(topic["objectives"], start=1):
                obj_path = chapter_path.parent / "objectives" / f"{name}.yaml"
                obj = _read_yaml(obj_path, errors)
                if obj is None or not _check(validators["objective"], obj, obj_path, errors):
                    continue
                if obj["id"] in tree.objectives:
                    errors.append(f"{obj_path}: duplicate objective id {obj['id']}")
                    continue
                tree.objectives[obj["id"]] = ObjectiveDoc(
                    obj_path, chapter["chapter"]["id"], topic["id"], position, obj
                )

    item_ids: set[str] = set()
    for doc in tree.objectives.values():
        for item in doc.data["items"]:
            if not item["id"].startswith(doc.id + "."):
                errors.append(f"{doc.path}: item {item['id']} must start with '{doc.id}.'")
            if item["id"] in item_ids:
                errors.append(f"{doc.path}: duplicate item id {item['id']}")
            item_ids.add(item["id"])
        for prereq in doc.data["prerequisites"]:
            if prereq not in tree.objectives:
                errors.append(f"{doc.path}: unknown prerequisite {prereq}")
        if not doc.data["prerequisites"] and "entry_point" not in doc.data:
            errors.append(f"{doc.path}: no prerequisites, so entry_point.reason is required")

    cycle = find_cycle({o.id: list(o.data["prerequisites"]) for o in tree.objectives.values()})
    if cycle:
        errors.append(f"prerequisite cycle: {' -> '.join(cycle)}")
    return tree
