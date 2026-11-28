#!/bin/sh
# Trivy over every image the stack deploys: api (also worker and migrate), web, db and redis.
# The e2e image is test-only (Playwright, never deployed or exposed) and is not scanned; its
# npm dependencies are covered by `npm audit` (ADR-0011).
# HIGH/CRITICAL vulnerabilities that have a fix fail the scan; justified exceptions go in
# .trivyignore with a reason. Every image is scanned before the exit status is decided.
# Usage: scripts/scan-images.sh <trivy-image>
set -u
trivy="$1"
images="bologuru-api bologuru-web bologuru-db $(docker compose config --images | grep -E '^redis')"
failed=""
for image in $images; do
  echo "== $image"
  docker run --rm \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v bologuru-trivy-cache:/root/.cache \
    -v "$(pwd)/.trivyignore:/.trivyignore:ro" \
    "$trivy" image --quiet --severity HIGH,CRITICAL --ignore-unfixed --ignorefile /.trivyignore \
    --exit-code 1 "$image" || failed="$failed $image"
done
if [ -n "$failed" ]; then
  echo "Trivy found fixable HIGH/CRITICAL issues in:$failed"
  exit 1
fi
echo "Trivy: no fixable HIGH/CRITICAL issues in any image"
