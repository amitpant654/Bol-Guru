# Docker submission

Prepare BoloGuru for an external reviewer who clones a public GitHub repository and starts it with one Docker Compose command. A fresh checkout must show the actual app on an exposed port without creating a `.env` file.

## In scope

- Use the existing repository, `https://github.com/amitpant654/Bol-Guru`, for submission. Keep it publicly accessible and ensure the submitted commit contains the intended current app.
- Provide the requested `docker-compose.yml` entry point.
- Expose the app on port 3000 and show BoloGuru rather than a default server page.
- Provide `.env.example` with placeholder values and usable startup defaults when `.env` is absent.
- Check the existing Compose configuration, service dependencies, migrations, seeding and Dockerfiles before proposing changes.
- Keep the change minimal: provide the Docker setup needed to open the existing website on the exposed port. The user does not request a hosting redesign or new application features.

## Existing constraints

- `compose.yaml` already defines the web app, API, worker, PostgreSQL, Redis and one-shot migration/seed service. The web service exposes `${WEB_PORT:-3000}:3000`; `.env.example` and configuration defaults already exist. These findings establish configuration intent, not current runtime proof.
- Repository instructions require preserving the existing Compose contract and supporting keyless startup. The requested filename needs to fit that contract without creating two configurations that drift apart.
- Docker was previously unavailable on the user's Mac. A clean runtime startup remains unverified until Docker can run or a suitable Docker-enabled environment is available.
- The user confirmed the existing Git origin, `https://github.com/amitpant654/Bol-Guru.git`, as the submission repository. A metadata lookup returned HTTP 404 and a public page fetch failed; public visibility remains unconfirmed. This is not proof that the repository is private.
- All preceding application changes were committed and pushed in `422ba01` before Docker setup began.

## Proposed approach

- Reuse the existing Docker configuration and its necessary dependencies to open the website. Service selection is an implementation detail; do not introduce a new hosting architecture.
- Preserve `compose.yaml` and add a single-source `docker-compose.yml` entry after checking compatibility. Avoid maintaining two copies of the stack.
- Preserve existing keyless startup behavior. Live OpenAI voice is not required for this website startup submission and must not require committing an API key.
- Plan Docker build-context exclusions for service-local `.env` files while retaining `.env.example`.
- Include a short startup command in the README and validate the Compose configuration without a `.env` file.
- Where Docker is available, verify startup in an isolated Compose project and confirm the actual website responds on port 3000. If Docker remains unavailable, report that runtime verification is pending.

## Acceptance checks

- The existing Bol-Guru repository is the submission source; public access remains a separate verification requirement before submission.
- `docker compose -f docker-compose.yml up --build` starts the website and its required dependencies.
- `http://localhost:3000` displays BoloGuru rather than a default server page.
- Startup requires no `.env` file; `.env.example` contains placeholders. Provider-dependent features retain their existing availability behavior.

## Remaining verification

- Docker runtime availability and anonymous GitHub access remain unverified. These are checks to perform, not choices the user must make before reviewing this minimal plan.
- The user requested committing and pushing all current changes before Docker implementation, then asked to continue after the push completed. This authorizes the minimal Docker setup. Repository visibility changes remain outside this immediate action.

## Implementation result

- `docker-compose.yml` is a symbolic link to `compose.yaml`; both entry files resolve to identical configuration. The existing Next.js runtime exposes port 3000. README documents the explicit startup command.
- `.env.example` already supplies the optional configuration template. API and web build contexts now exclude local environment files.
- Configuration validation passes with no `.env` and no inherited application settings. Full container startup remains unverified because Docker daemon access was unresponsive after retry. Existing containers and volumes were left untouched.

## Research

The requirements researcher confirmed that most startup configuration already exists; the missing requested filename, public GitHub verification and a clean runtime test are the main gaps. The Nov 28 clean-clone Docker proof predates current changes and cannot establish readiness of the current tree. The user authorized committing and pushing the current work, then continuing with the minimal Docker setup.
