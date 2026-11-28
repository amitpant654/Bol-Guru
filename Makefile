# All targets run tools inside containers: Docker is the only host requirement.
COMPOSE := docker compose
RUN := $(COMPOSE) --profile test run --rm --build
GITLEAKS := zricethezav/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f
TRIVY := aquasec/trivy:0.76.2@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb
PIP_AUDIT := pip-audit==2.10.1
# Versions and digests verified 2026-11-28: docs/research/security.md §D, §F

.PHONY: up down test test-e2e test-live test-e2e-live audio-fixtures audio-mix check content-check secret-scan no-fakes audit load-test

up:            ## run everything at http://localhost:3000
	$(COMPOSE) up --build

down:          ## stop and delete volumes
	$(COMPOSE) --profile test down -v

test:          ## unit + integration (no live key needed); api-test also covers the worker (ADR-0006)
	$(RUN) api-test pytest
	$(RUN) web-test npm test

test-e2e:      ## Playwright against the running compose stack
	$(COMPOSE) up --build --detach --wait --wait-timeout 300
	$(RUN) e2e

test-live:     ## live provider tests; skipped with a reason unless OPENAI_API_KEY is set
	$(RUN) api-test pytest -m live

test-e2e-live: ## @live voice E2E (needs OPENAI_API_KEY and `make audio-fixtures`); skipped without a key
	$(COMPOSE) up --build --detach --wait --wait-timeout 300
	$(RUN) e2e npx playwright test --project=live

audio-mix:     ## Phase 5 audio suite: fixtures mixed with noise/echo/background speech (after audio-fixtures)
	$(RUN) --no-deps -v ./scripts:/scripts:ro -v ./tests/e2e/fixtures:/out api-test python /scripts/mix_audio.py /out/audio

audio-fixtures: ## OBS-04: synthetic TTS clips + manifest into tests/e2e/fixtures/audio (needs OPENAI_API_KEY)
	$(RUN) --no-deps -v ./scripts:/scripts:ro -v ./tests/e2e/fixtures:/out api-test python /scripts/make_audio_fixtures.py /out/audio

check: no-fakes secret-scan content-check   ## lint + typecheck + tests
	$(RUN) api-test sh -c "ruff check . && ruff format --check . && mypy . && pytest"
	$(RUN) web-test sh -c "npm run lint && npm run typecheck && npm test"

content-check: ## content linter
	$(RUN) --no-deps api-test python -m app.content.lint /content

secret-scan:   ## gitleaks over the working tree
	docker run --rm -v "$(CURDIR):/repo:ro" $(GITLEAKS) dir /repo --no-banner --redact

no-fakes:      ## runtime code must not contain TODO/FIXME/mock/fake
	./scripts/check-no-fakes.sh

audit:         ## supply chain: pip-audit (uv.lock), npm audit (web, e2e), Trivy (every image), gitleaks (history)
	$(RUN) --no-deps api-test sh -c "uv export --frozen --format requirements-txt --no-emit-project > /tmp/requirements.txt && uv tool run $(PIP_AUDIT) -r /tmp/requirements.txt --require-hashes --disable-pip"
	$(RUN) --no-deps web-test npm audit --audit-level=high
	$(RUN) --no-deps e2e npm audit --audit-level=high
	$(COMPOSE) build api web db
	./scripts/scan-images.sh $(TRIVY)
	docker run --rm -v "$(CURDIR):/repo:ro" $(GITLEAKS) git /repo --no-banner --redact

load-test:     ## small load test of the API and report endpoints against the running stack
	$(COMPOSE) up --build --detach --wait --wait-timeout 300
	$(RUN) -v ./scripts:/scripts:ro api-test python /scripts/load_test.py
