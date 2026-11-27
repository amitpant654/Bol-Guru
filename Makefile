# All targets run tools inside containers: Docker is the only host requirement.
COMPOSE := docker compose
RUN := $(COMPOSE) --profile test run --rm --build
GITLEAKS := zricethezav/gitleaks:v8.30.1

.PHONY: up down test test-e2e test-live check content-check secret-scan no-fakes

up:            ## run everything at http://localhost:3000
	$(COMPOSE) up --build

down:          ## stop and delete volumes
	$(COMPOSE) --profile test down -v

test:          ## unit + integration (no live key needed)
	$(RUN) api-test pytest
	$(RUN) worker-test pytest
	$(RUN) web-test npm test

test-e2e:      ## Playwright against the running compose stack
	$(COMPOSE) up --build --detach --wait --wait-timeout 300
	$(RUN) e2e

test-live:     ## live provider tests; skipped with a reason unless OPENAI_API_KEY is set
	$(RUN) api-test pytest -m live

check: no-fakes secret-scan content-check   ## lint + typecheck + tests
	$(RUN) api-test sh -c "ruff check . && ruff format --check . && mypy . && pytest"
	$(RUN) worker-test sh -c "ruff check . && ruff format --check . && mypy . && pytest"
	$(RUN) web-test sh -c "npm run lint && npm run typecheck && npm test"

content-check: ## content linter
	$(RUN) --no-deps api-test python -m app.content.lint /content

secret-scan:   ## gitleaks over the working tree
	docker run --rm -v "$(CURDIR):/repo:ro" $(GITLEAKS) dir /repo --no-banner --redact

no-fakes:      ## runtime code must not contain TODO/FIXME/mock/fake
	./scripts/check-no-fakes.sh
