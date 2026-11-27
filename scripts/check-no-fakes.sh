#!/bin/sh
# CLAUDE.md §5: runtime code must not contain TODO/FIXME/mock/fake.
# Test code (tests/, **/tests/**) is excluded.
set -eu
cd "$(dirname "$0")/.."
hits=$(grep -rniE '\b(todo|fixme|mock|mocked|fake|faked)\b' \
  api/app api/migrations worker/worker web/app web/lib web/components content compose.yaml \
  --include='*.py' --include='*.ts' --include='*.tsx' --include='*.yaml' || true)
if [ -n "$hits" ]; then
  echo "Forbidden markers in runtime code:"; echo "$hits"; exit 1
fi
echo "no-fakes: runtime code clean"
