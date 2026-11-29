"""Content linter: `make content-check` (also part of `make check`).

On top of schema validation and the prerequisite DAG check done by the loader, it enforces
CUR-06 for every objective in every supported locale, plus CUR-04 / CONTENT-02 / LANG-03.
Exit code 1 on any error. The seed refuses to load content that fails this linter.
"""

import sys
from collections import Counter
from pathlib import Path

from app.content.loader import QUESTION_KINDS, ContentTree, ObjectiveDoc, load_tree

MIN_EXPLANATION_STEPS = 2
MIN_HINT_LEVELS = 3


ILLUSTRATED = {"explanation_step", "worked_example"}


def lint_objective(
    doc: ObjectiveDoc, locales: list[str], ancestors: set[str] | None = None
) -> list[str]:
    """`ancestors`: every objective this one (transitively) requires; `gap` must name one."""
    errs: list[str] = []
    items = doc.data["items"]
    kinds = Counter(i["kind"] for i in items)

    def need(kind: str, minimum: int = 1, label: str | None = None) -> None:
        if kinds[kind] < minimum:
            errs.append(f"needs at least {minimum} {label or kind} (has {kinds[kind]})")

    # CUR-06 completeness.
    need("diagnostic_question", label="diagnostic question")
    need("explanation_step", MIN_EXPLANATION_STEPS, "explanation steps")
    need("worked_example", label="worked example")
    need("practice_question", label="independent practice item")
    need("rubric", label="rubric")
    need("transfer_question", label="transfer problem")
    need("revision_config", label="spaced-revision config")
    if kinds["rubric"] > 1 or kinds["revision_config"] > 1:
        errs.append("exactly one rubric and one revision_config are allowed")

    orders = [i["structure"]["order"] for i in items if i["kind"] == "explanation_step"]
    if sorted(orders) != list(range(1, len(orders) + 1)):
        errs.append(f"explanation step orders must be 1..n without gaps (got {sorted(orders)})")

    tags = {i["structure"]["tag"] for i in items if i["kind"] == "misconception"}
    mapped = [
        m["tag"]
        for i in items
        if i["kind"] in QUESTION_KINDS
        for m in i["structure"].get("misconceptions", [])
    ]
    if not mapped:
        errs.append("needs at least 1 misconception mapping (answer -> tag) on a question")
    for tag in sorted(set(mapped) - tags):
        errs.append(f"misconception tag '{tag}' is mapped but has no misconception item")

    for item in items:
        for m in (
            item["structure"].get("misconceptions", []) if item["kind"] in QUESTION_KINDS else []
        ):
            gap = m.get("gap")
            if gap is None:
                continue
            if item["kind"] != "diagnostic_question":
                errs.append(f"{item['id']}: gap is only allowed on diagnostic questions")
            elif gap not in (ancestors or set()):
                errs.append(f"{item['id']}: gap '{gap}' is not a prerequisite of {doc.id}")
        illustration = (
            item["structure"].get("illustration") if item["kind"] in ILLUSTRATED else None
        )
        if illustration is not None:
            path = doc.path.parent.parent / "illustrations" / illustration["file"]
            if not path.is_file():
                errs.append(
                    f"{item['id']}: illustration {illustration['file']} not found at {path}"
                )
            for locale in locales:
                if not item.get("locales", {}).get(locale, {}).get("illustration_alt"):
                    errs.append(f"{item['id']}: {locale} needs illustration_alt (accessibility)")
                if not item.get("locales", {}).get(locale, {}).get("caption", "").strip():
                    errs.append(f"{item['id']}: {locale} needs an illustration explanation caption")

    for item in items:
        where = item["id"]
        if item["kind"] == "revision_config":
            continue
        variants = item.get("locales", {})
        for locale in locales:
            body = variants.get(locale)
            if body is None:
                errs.append(f"{where}: missing {locale} variant")
                continue
            # CONTENT-02: Hindi drafts must be flagged for a native reviewer.
            if locale.startswith("hi") and body.get("needs_native_review") is not True:
                errs.append(f"{where}: {locale} variant must set needs_native_review: true")
            if item["kind"] == "practice_question":
                if len(body.get("hints", [])) < MIN_HINT_LEVELS:
                    errs.append(f"{where}: {locale} needs >= {MIN_HINT_LEVELS} hint levels")
            if item["kind"] == "rubric":
                ids = {c["id"] for c in item["structure"]["criteria"]}
                if set(body["criteria"]) != ids:
                    errs.append(f"{where}: {locale} rubric must describe exactly {sorted(ids)}")
            opts = item["structure"].get("options")
            if opts is not None and len(body.get("options", [])) != len(opts):
                errs.append(f"{where}: {locale} must translate all {len(opts)} options")
        for locale in sorted(set(variants) - set(locales)):
            errs.append(f"{where}: variant for {locale}, which is not a supported pack")

    if not any(
        c["kind"] == "reasoning"
        for i in items
        if i["kind"] == "rubric"
        for c in i["structure"]["criteria"]
    ):
        errs.append("rubric needs a reasoning criterion (ENG-04)")
    return [f"{doc.path}: {e}" for e in errs]


def ancestors_of(tree: ContentTree, objective_id: str) -> set[str]:
    seen: set[str] = set()
    stack = list(tree.objectives[objective_id].data["prerequisites"])
    while stack:
        oid = stack.pop()
        if oid in seen or oid not in tree.objectives:
            continue
        seen.add(oid)
        stack.extend(tree.objectives[oid].data["prerequisites"])
    return seen


def lint_tree(tree: ContentTree) -> list[str]:
    errors = list(tree.errors)
    locales = tree.supported_locales
    if not locales:
        errors.append("no supported language packs found")
    for doc in tree.objectives.values():
        missing = [loc for loc in locales if loc not in doc.data["titles"]]
        if missing:
            errors.append(f"{doc.path}: titles missing for {missing}")
        errors.extend(lint_objective(doc, locales, ancestors_of(tree, doc.id)))
    for chapter in tree.chapters:
        for topic in chapter.data["topics"]:
            missing = [loc for loc in locales if loc not in topic["titles"]]
            if missing:
                errors.append(f"{chapter.path}: topic {topic['id']} titles missing {missing}")
    for code, pack in tree.packs.items():
        if pack["status"] == "supported":
            if not pack.get("test_set"):
                errors.append(f"language pack {code}: supported packs need a test_set")
    return errors


def main(root: Path) -> int:
    tree = load_tree(root)
    errors = lint_tree(tree)
    for err in errors:
        print(f"FAIL {err}")
    items = sum(len(o.data["items"]) for o in tree.objectives.values())
    variants = sum(
        len(i.get("locales", {})) for o in tree.objectives.values() for i in o.data["items"]
    )
    print(
        f"content-check: {len(tree.packs)} language pack(s) "
        f"({', '.join(tree.supported_locales)} supported), {len(tree.chapters)} chapter(s), "
        f"{len(tree.objectives)} objective(s), {items} item(s), {variants} locale variant(s), "
        f"{len(errors)} error(s)"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "/content")))
