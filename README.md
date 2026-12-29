# QA Sentinel AI

QA Sentinel turns a staging URL and a user story into a browser run, annotated evidence, and an executable TypeScript regression test. Each run checks desktop (1440 × 900) and mobile (390 × 844) in separate Chromium contexts. A successful viewport must finish with a visible assertion before the generator exports it.

```mermaid
flowchart LR
  U[User flow] --> C[Typer CLI or Next.js dashboard]
  C --> A[FastAPI]
  A --> D[(PostgreSQL)]
  A --> Q[Redis queue]
  Q --> W[Celery worker]
  W --> B[Chromium via destination filter]
  B --> V[Vision and DOM loop]
  V -->|Validated action| B
  V --> F[Bug detector]
  F --> D
  F --> G[Self-healing Playwright spec]
  G --> R[Optional GitHub PR or issue]
  D --> A
```

## Run the local demo

Use Python 3.12, Node 22 or 24, Docker Compose v2, Make and Chromium at `/usr/bin/chromium`. Run from the project root. On a fresh checkout, bootstrap generates random local credentials in an ignored, owner-only `.env` and starts PostgreSQL and Redis. It preserves an existing file. Use only a trusted shell-compatible file because the development wrapper sources it.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
make install
npm --prefix frontend run build
bash bootstrap.sh
```

Start each process in its own terminal from the same directory.

```sh
bash cloud.sh uvicorn app.main:app --host 127.0.0.1 --port 8100
bash cloud.sh celery -A app.worker:queue worker -l WARNING -c 1
python -m http.server 3100 --bind 127.0.0.1 --directory demo
npm --prefix frontend start -- -H 127.0.0.1
```

Open port 3000 on the local machine. Sign in with the local dashboard password from the private environment file. The development wrapper uses HTTP cookies on loopback, binds the services to local data stores and limits the browser to the demo on port 3100. It explicitly enables loopback testing and disables the Chromium sandbox for this trusted fixture because some cloud hosts lack usable user namespaces. Never use this mode with untrusted content. Keep the demo port under your control.

```sh
curl -fsS http://127.0.0.1:8100/health
bash cloud.sh make demo
bash cloud.sh make test
bash cloud.sh make lint
bash cloud.sh python benchmark.py
```

The demo clicks **Start**, checks **Ready**, exports to `frontend/generated/demo`, then replays the generated tests. The offline planner supports sequences such as `offline:click Start then see Ready` using button and heading names. It needs no account or model. Each run has its own ID. Remove old demo exports from that directory when changing the fixture.

## Docker deployment and natural-language runs

Use the standard Compose file separately from the development processes above. Copy `.env.example` to `.env` on a fresh deployment. Generate each secret independently with `openssl rand -hex 32` and store it securely. Supply a dashboard password, a JWT signing key, a 64-hex-character AES key and a URL-safe database password. Keep the vault key stable across restarts. Provide `OPENAI_API_KEY` for the vision planner. The model defaults to `gpt-4o-mini`. Set `VISION_MODEL` and optionally `VISION_URL` for a trusted compatible chat completions endpoint that accepts images and JSON mode.

```sh
make up
docker compose ps
docker compose logs worker
```

The API binds host port 8100 and Next.js binds 3000. Terminate TLS at a trusted reverse proxy, keep secure cookies enabled and use the HTTPS origin for the CLI. For local HTTP only, set `COOKIE_SECURE=false` before startup. The worker uses Microsoft's Playwright Python image and runs as pwuser. It requires access to Microsoft Container Registry and a host that supports sandboxed Chromium user namespaces. Validate a run before exposing the deployment. Keep a deny-by-default egress firewall around the worker and restrict its outbound destinations to authorized staging services and configured providers. The in-process filter is one layer of defense.

Install the CLI with `python -m pip install .` or use the editable install above. The CLI prompts for the operator password if `DASHBOARD_PASSWORD` is absent.

```sh
qasentinel run --api https://qa.example.org \
  --url https://staging.example.org \
  --flow "Sign up and create a workspace. Verify the workspace heading." \
  --export-playwright ./tests/e2e
```

The example domains stand for services you control. Use disposable test accounts and non-destructive flows. Runs can submit real forms twice. Exit code 1 indicates critical findings. Code 2 covers setup, authentication, worker or reporting errors. Generated tests prefer exact role and accessible name or label, with a recorded test ID as fallback. Changed semantics still require review. Review exports before running them independently, as ordinary Playwright tests run outside the agent’s filtering proxy.

## Evidence and reporting

- Mission Control polls every three seconds. Select a step for its screenshot and target outline, or inspect findings, network timings and the copyable test.
- Errors include failed assertions, HTTP failures, JavaScript exceptions, slow responses over 3000 ms, broken images, overflow, obscured controls, persistent busy indicators and possible no-op clicks. These layout checks are heuristics. Dynamic pages can produce false positives. No pixel baseline is required.
- Optional reporting requires `REPORT_REPO=owner/repo` and a fine-grained `GITHUB_TOKEN` with repository contents write access and the chosen issue or pull-request permission. Add `--repo https://github.com/owner/repo --report issue` or `--report pr`. Both modes create a branch with screenshots, a metadata-only HAR, and any verified specs. Nothing merges automatically. Review repository visibility before enabling this option.
- Only use synthetic data. Flows, URLs, page text, console messages and screenshots may contain sensitive information. Model requests include page evidence. Screenshots mask input controls. HAR exports omit headers, cookies, query strings and bodies. Set a retention policy for the database and report branches.

## Access and isolation

The dashboard is designed for a single trusted operator. Login issues an eight-hour HTTP-only, same-site JWT. Redis limits login attempts to 10 per minute and other API traffic to 240 requests per minute per observed client address. Proxied clients may share that address.

For authenticated tests, sign in via `POST /api/login` with a JSON password and retain the cookie. Send `POST /api/vault` over HTTPS with JSON fields `url`, `alias` and `value`. Use uppercase aliases such as `TEST_PASSWORD`. Each value is encrypted with AES-256-GCM bound to the HTTPS origin and alias. Pass `--alias TEST_PASSWORD` and refer to the alias in the flow. Never put the value in the flow. Credentialed runs withhold stored screenshots and disable GitHub reporting. Exported tests read aliases from environment variables. Use only trusted staging pages because page scripts can read form inputs.

The agent checks DNS answers, connects to the validated numeric address and rejects private, metadata and non-global addresses. The development exception permits loopback only. Top-level navigation must stay on the original origin. Cross-origin login redirects need a different test design. Service workers and downloads are disabled. Browser contexts close after each viewport. Each viewport has a 20-action budget and the browser job has a five-minute timeout.

## Context benchmark

Measured with `bash cloud.sh python benchmark.py` on the included sample using Chromium 156 and the o200k_base tokenizer. Counts compare the serialized page with the pruned accessibility text alone. The planner also receives compact DOM metadata, history, instructions and images, so total API cost will differ.

| Sample state | HTML tokens | Accessibility tokens | Reduction |
| --- | ---: | ---: | ---: |
| Before Start | 180 | 16 | 91.1% |
| Ready heading | 181 | 10 | 94.5% |

## Verification

GitHub Actions runs Ruff, pytest, TypeScript checks and a Next.js production build on pushes and pull requests. Browser integration tests use a temporary loopback fixture. The API clients for vision and GitHub are mocked during those tests. The full demo independently exercises the queue, database, CLI and exported specs. Stop Compose services with `docker compose down` to preserve the database volume.
