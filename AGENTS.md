# AGENTS.md — OptiRun

You are the executor for this repo. A separate orchestrator (Claude, via the user) reviews your
phase reports and may send back `FIX:` instructions. Follow this file exactly.

## 1. What we are building

OptiRun: a small, open-source cloud-style optimization platform. A signed-in user creates a
tuning run for a PID cruise-control simulation; Optuna searches the PID gains; workers pull
trials from a Redis queue and run them in parallel; a React dashboard shows trials, charts and
per-step logs live. An optional AI agent drafts the cost function from a plain-English goal.

Purpose: a portfolio repo that a hiring reviewer reads in ~10 minutes. It must prove these
skills with real, tested code:
- React/TypeScript frontend + Python/FastAPI REST backend, containerized separately
- Queue-driven parallel workers (Redis Streams consumer group) and autoscaling config (KEDA)
- Multi-store data layer: PostgreSQL (users, runs, trials), Redis (queue, live results, logs),
  Azure Blob via Azurite (log files, signal traces)
- Per-step pipeline logs streamed live (Server-Sent Events)
- OAuth2-style bearer auth (JWT) with per-user ownership: owner-only read/edit/cancel
- LangGraph agent with RAG (pgvector) that drafts code, validated and sandboxed before use
- CI/CD with GitHub Actions

## 2. Hard constraints

- **Cost: $0.** No paid APIs, no cloud resources, no API keys needed on any default path.
  Never run `terraform apply`, never create cloud resources.
- **Speed: lean.** Simplest design that meets the acceptance criteria. No speculative
  abstractions, no extra features, no gold-plating. Prefer fewer files and fewer dependencies.
- **Honesty.** Never invent benchmark or performance numbers. Report only numbers produced by
  scripts in this repo, with the command that produced them.
- **No secrets** in git. Config only through env vars; keep `.env.example` complete.
- Write all code fresh. Do not reference any employer, company-internal system or data.

## 3. Stack (use these; ask before adding anything else)

- Python 3.12, `uv` workspace. FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2 (async) +
  asyncpg, Alembic, redis-py (asyncio), optuna, numpy, azure-storage-blob, PyJWT, sse-starlette,
  httpx, pytest + pytest-asyncio, ruff, mypy.
- Agent: langgraph, pgvector (Python package), fastembed (local CPU embeddings, model
  BAAI/bge-small-en-v1.5). LLM behind an interface: `FakeLLM` (default) and `OllamaLLM`
  (optional, local, free, via HTTP to OLLAMA_URL).
- Web: React + TypeScript (strict) on Vite, Tailwind, TanStack Query, Recharts,
  @microsoft/fetch-event-source (EventSource cannot send an Authorization header),
  openapi-typescript for API types, Vitest + React Testing Library, ESLint + Prettier.
- Infra: Docker Compose with `pgvector/pgvector:pg16`, `redis:7`,
  `mcr.microsoft.com/azure-storage/azurite`. Kubernetes manifests + KEDA ScaledObject validated
  with kubeconform. GitHub Actions.

## 4. Layout

```
api/          FastAPI app: app/{main,config,auth,db,models,schemas,routes,services}, alembic/, tests/
worker/       Redis Streams consumer: runs trials, logs, sandbox. tests/
agent/        LangGraph cost-function agent service (FastAPI). tests/
sim/          Shared package: vehicle model, PID, scenarios, metrics. tests/
web/          React dashboard
deploy/k8s/   Manifests + KEDA ScaledObject + API HPA
docs/         simulator.md (RAG source), bench.md, decisions.md
docker-compose.yml  Makefile  .env.example  .github/workflows/ci.yml  PROGRESS.md
```

Makefile targets: `up`, `down`, `test`, `lint`, `fmt`, `bench`, `index` (agent docs index).

## 5. How you work (orchestration protocol)

**When the user says "Start", "Next phase", or "Continue":**
1. Read `PROGRESS.md` (create it from section 7 if missing). Pick the first phase not `DONE`.
2. Print a plan of at most 10 bullets, then implement it without waiting.
3. Work in small commits with conventional messages (feat:, fix:, test:, docs:, chore:, ci:).
4. Run `make lint` and `make test`. Fix failures. If still failing after 3 fix attempts, stop and
   mark the phase `BLOCKED` with the exact error.
5. Check every acceptance criterion of the phase yourself and run any measurement it asks for.
6. Update `PROGRESS.md` (status, date, one-line summary), commit it.
7. Print the PHASE REPORT (format below) and **STOP**. Never start the next phase on your own.
8. After printing every PHASE REPORT, write the exact same report to `reports/latest.md` (overwrite
   it) and `reports/phase-<N>.md`, where `<N>` is the phase number. The report files are ignored by
   git.

**When the user pastes a message starting with `FIX:`:** apply only those fixes, rerun
`make lint` and `make test`, commit, and print a PHASE REPORT with `Status: FIXED`.

**PHASE REPORT format (print exactly this structure, plain text):**
```
=== OPTIRUN PHASE REPORT ===
Phase: <number and name>
Status: DONE | BLOCKED | FIXED
Summary: <2-4 lines>
Acceptance criteria:
- [x] <criterion> — <evidence: command and result>
- [ ] <criterion> — <why not met>
Checks: make lint -> <pass/fail>; make test -> <N passed, M failed>
Measured numbers: <command -> result, or "none this phase">
Deviations from AGENTS.md: <list or "none">
Commits: <git log --oneline for this phase>
Questions for the orchestrator: <list or "none">
=== END REPORT ===
```

## 6. Phases

### Phase 1 — Foundation
- Repo skeleton per section 4; uv workspace (api, worker, agent, sim as members) with ruff, mypy,
  pytest configured at the root; Vite React TS app with Tailwind and one placeholder page.
- docker-compose.yml: postgres (pgvector), redis, azurite, api, worker (idle loop for now), agent
  (GET /health only), web. Healthchecks; app services wait for postgres and redis.
- CI (`.github/workflows/ci.yml`): on push/PR run `make lint` and `make test` (uv, Node 20).
- `sim/`: longitudinal vehicle model (mass, aero drag, rolling resistance, road grade) + discrete
  PID speed controller with output saturation and anti-windup; fixed step 0.05 s, NumPy only.
  `simulate(gains, scenario)` returns dict of arrays: time, target_speed, speed, command.
  Scenarios: `step` (20 -> 30 m/s), `hill`, `stop_and_go`. Metrics: overshoot %, rise time,
  settling time (2% band), IAE, control effort. Default cost = weighted sum of IAE, overshoot,
  control effort (weights in one constant).
- `docs/simulator.md`: plain-English docs of the model, every signal with units, scenarios,
  metrics and the cost function contract `def cost(signals: dict[str, np.ndarray]) -> float`.
  Clear `##` sections (it is the agent's RAG source).
- API: models + first Alembic migration — users(id, username, created_at);
  runs(id, owner_id, name, scenario, search_space JSON {kp,ki,kd: [low, high]}, n_trials,
  cost_function_source TEXT NULL, generated_by_agent BOOL, status enum
  queued|running|succeeded|failed|cancelled, best_cost, best_params JSON, created_at, updated_at);
  trials(id, run_id, number, params JSON, cost, metrics JSON, state, created_at).
- Auth: `AUTH_PROVIDER=dev` (only provider for now): `POST /api/v1/auth/dev-login {username}`
  upserts the user and returns an HS256 JWT (sub, exp 8h). All other routes except `/health`
  require `Authorization: Bearer`. Validation in `app/auth.py` behind a small provider interface
  so an Entra ID provider can be added later. Refuse to start with AUTH_PROVIDER=dev when
  ENV=production.
- Routes under `/api/v1`: POST /runs, GET /runs (mine only, paginated), GET /runs/{id},
  PATCH /runs/{id} (only while queued), POST /runs/{id}/cancel, GET /runs/{id}/trials.
- Ownership in `app/services/authz.py` only: non-owners get 404 (never 403) so ids don't leak.
- Tests: sim physics sanity (coasting on flat road slows down; command stays within limits),
  metrics on synthetic signals; API auth (missing, malformed, expired token), ownership (user B
  cannot read, patch or cancel user A's run), validation errors. API tests run against the
  compose Postgres or a test database created by the fixture.

Acceptance: `make up` starts all services; `curl localhost:8000/health` returns ok; the web page
loads on localhost:5173; `make lint` and `make test` pass; removing the check in `authz.py`
makes an ownership test fail.

### Phase 2 — Execution pipeline
- Optuna study per run with RDB storage in Postgres (separate schema `optuna`).
- POST /runs enqueues `n_trials` jobs (run_id) to Redis Stream `trials`, consumer group
  `workers`. Worker loop: XREADGROUP -> `study.ask()` -> simulate -> cost -> `study.tell()` ->
  insert trial row -> update run best_cost/best_params -> XACK. Use XAUTOCLAIM (idle > 60 s) so
  jobs from a dead worker are reclaimed.
- Run status: queued -> running (first trial) -> succeeded | failed | cancelled.
  Cancel = status cancelled + Redis key `cancel:{run_id}`; workers skip/ack remaining jobs.
- Pipeline steps logged with timestamp and level: prepare, load_scenario,
  validate_cost_function, run_trials, summarize. Each line goes to Redis Stream `logs:{run_id}`
  (MAXLEN ~ 5000) and is appended to Azurite blob `runs/{run_id}/pipeline.log` (append blob).
  On success, best-trial signals saved as `runs/{run_id}/best_signals.csv`.
- Sandbox for cost functions (`worker/sandbox.py`): AST allowlist — imports only `math` and
  `numpy`; reject dunder attribute access and names open, exec, eval, compile, __import__,
  globals, locals, getattr, setattr; must define `cost(signals)`. Execute in a subprocess with a
  2 s timeout per call and no network. The default cost function uses the same path.
- `GET /api/v1/runs/{id}/events`: SSE (sse-starlette) streaming log lines and trial results from
  Redis; owner-only; heartbeat every 15 s; supports `Last-Event-ID` resume.
- `make bench`: creates a 50-trial run with 1 worker and again with 4 workers
  (`docker compose up -d --scale worker=N`), prints wall-clock durations, writes them to
  `docs/bench.md` with date and machine note.
- Tests: end-to-end run completes against compose services; a reclaimed job after simulated
  worker death; cancel stops new trials; sandbox rejects `import os`, `open(...)`, dunder access,
  and times out `while True: pass`; SSE streams events and returns 404 for non-owners.

Acceptance: all tests pass; `make bench` ran and `docs/bench.md` contains the measured numbers.

### Phase 3 — Dashboard and agent
Web (`web/`):
- Dev login page (username) -> stores JWT in memory + sessionStorage; Bearer on every call.
- Typed client from the API's OpenAPI schema (openapi-typescript) + TanStack Query hooks.
- Pages: Runs list (status chip, progress n/N, best cost, created); New run (scenario, Kp/Ki/Kd
  ranges, trials, cost function: default or custom code in a textarea, "Draft with agent"
  button); Run detail (live header, trial table, convergence chart of cost per trial + running
  best, best-trial chart target vs actual speed and command, log panel with step badges and
  auto-scroll; Cancel/Edit only when owner and queued/running).
- Loading, empty and error states; works at laptop and phone widths; accessible labels.
- Tests: form validation; log panel renders streamed events (mock fetch-event-source); owner
  actions hidden for finished runs.
Agent (`agent/`):
- `POST /draft {goal, scenario}` -> `{code, explanation, cited_sections}`, callable only by the
  API (shared-secret header `X-Internal-Token`, internal compose network). API route
  `POST /api/v1/cost-functions/draft` (auth required, 10 requests/min per user via Redis).
- LangGraph graph: retrieve (pgvector similarity over `##` sections of docs/simulator.md,
  embedded with fastembed by `make index`) -> draft (LLM writes `cost(signals)` using only
  documented signal names) -> validate (same AST allowlist + one dry run on the `step`
  scenario) -> on failure back to draft with the error, max 2 retries -> return.
- `LLM_PROVIDER=fake` (default; returns a valid canned function shaped by the goal keywords) or
  `ollama` (OLLAMA_URL, OLLAMA_MODEL). The repo must fully work with `fake`.
- UI dialog: goal input -> shows code, explanation, cited sections -> user must click Approve to
  insert; run saves `generated_by_agent=true`.
- Tests: retry after invalid code; rejects code using an undocumented signal; retrieval returns
  the overshoot section for an overshoot goal.

Acceptance: in the browser you can log in, draft a cost function with the agent, approve it,
start a run, and watch it finish live; all tests pass.

### Phase 4 — Ship
- `deploy/k8s/`: Deployments + Services for web, api, worker, agent; postgres, redis, azurite as
  simple demo Deployments; requests/limits; readiness/liveness probes. KEDA `ScaledObject` for
  the worker using the `redis-streams` scaler on group `workers` pending entries (min 0, max 10,
  cooldown 30 s). CPU-based HPA for the api (tiers scale independently).
- CI: add kubeconform validation of `deploy/k8s` (skip CRD schema for ScaledObject or use the
  CRD catalog), and a job that builds all Docker images (no push needed).
- README.md: one-line pitch; GIF placeholder `docs/demo.gif`; Mermaid architecture diagram;
  "What this demonstrates" list (the bullets in section 1); quickstart (`cp .env.example .env &&
  make up`, open localhost:5173); how auth/ownership works; how the agent sandbox works;
  measured numbers copied from docs/bench.md; "Design decisions" (Redis Streams vs list, SSE vs
  WebSockets, 404 vs 403, sandboxing generated code, fake LLM default); running tests; next
  steps (Entra ID/MSAL provider, Terraform for Azure, surrogate warm-start). CI badge. MIT
  LICENSE.
- Fresh-clone check: `git clone . /tmp/optirun-check && cd /tmp/optirun-check && cp .env.example
  .env && make up && make test` must pass; report the result.

Acceptance: CI config validates manifests and builds images; README complete; fresh-clone
check passes.

### Bonus phases (only when the user explicitly asks, e.g. "Start Bonus B1")
- **B1 Entra ID + MSAL:** `AUTH_PROVIDER=entra` validates Entra access tokens (JWKS cached;
  issuer, audience, expiry, signature); user upserted from `oid`/`preferred_username`. Web uses
  MSAL React (redirect) when `VITE_AUTH_PROVIDER=entra`. `docs/entra-setup.md` with the free app
  registration steps. Tests with locally signed tokens and a mocked JWKS.
- **B2 Terraform (validate only):** `infra/` for Azure: resource group, ACR, AKS with KEDA
  add-on, App Service (web), Application Gateway, PostgreSQL Flexible Server, Azure Cache for
  Redis, Storage Account. CI runs `terraform fmt -check` and `terraform validate`
  (`-backend=false`). Never plan against a real subscription or apply.
- **B3 kind demo:** `make kind-demo` creates a kind cluster, installs KEDA with Helm, loads
  images, applies manifests, starts a 500-trial run and prints worker replicas every 5 s
  (0 -> N -> 0). Save real output to `docs/scale-demo.md`. Ask before installing kind/helm.
- **B4 Surrogate warm-start:** fit a scikit-learn Gaussian process on past trials of the same
  scenario and enqueue its best predicted gains as the first trial (`study.enqueue_trial`).

## 7. PROGRESS.md template

```
# Progress
| Phase | Status | Date | Summary |
|---|---|---|---|
| 1 Foundation | TODO | | |
| 2 Execution pipeline | TODO | | |
| 3 Dashboard and agent | TODO | | |
| 4 Ship | TODO | | |
```

## 8. Report files
After printing every PHASE REPORT, also write the exact same report to `reports/latest.md`
(overwrite it) and to `reports/phase-<N>.md`.
