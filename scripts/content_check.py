"""Content linter (`make content-check`).

Phase 0: parses every YAML/JSON file under content/ and fails on any parse error.
Schema validation and the CUR-06 completeness rules are added with the content in Phase 1.
"""

import json
import sys
from pathlib import Path

import yaml


def main(root: Path) -> int:
    files = sorted(p for p in root.rglob("*") if p.suffix in {".yaml", ".yml", ".json"})
    errors = 0
    for path in files:
        try:
            with path.open(encoding="utf-8") as fh:
                json.load(fh) if path.suffix == ".json" else yaml.safe_load(fh)
        except (yaml.YAMLError, json.JSONDecodeError) as exc:
            errors += 1
            print(f"FAIL {path}: {exc}")
    print(f"content-check: {len(files)} file(s) checked, {errors} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "content")))
