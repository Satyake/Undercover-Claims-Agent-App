# Plan: security changes before UnderCover goes on AWS

Plan for the four steps in `docs/week3day2_product_SECURE.md`. Written to `docs/PLAN_SECURE.md`, as that document's Planning section asks. Ticked off here as work proceeds.

## Sidenote (from the security document)

For consistency with the course, read `labs/week3day2_lab1.ipynb` and build the check in step 2 in the same style as the lab. Read `labs/week3day2_lab2.ipynb`, which deploys the app, without running it. Where the lab and the document differ, follow the document.

## Before starting: findings from the repo

The repo as it stands in the project directory holds only `data/` and `docs/week3day2_product_SECURE.md`. Everything below is blocked until these are resolved.

- [ ] **The app code is not here.** There is no `backend/`, `agent/`, `dashboard/`, `labs/`, `package.json`, `pyproject.toml` or `.env`. Locate the code (another folder or repo) or have it copied in. Nothing in Steps 1 to 4 can be built or verified until this is done.
- [ ] **Referenced docs are missing.** `docs/PROCESS.md`, `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/STATUS.md` and `data/README.md` (present, see below) are the rules the work follows. Only `data/README.md` exists. Get the others before Phase 1.
- [ ] **Labs are missing.** `labs/week3day2_lab1.ipynb` (needed for Phase 2) and `labs/week3day2_lab2.ipynb` (needed for Phase 4). Phase 1 can start without them.
- [ ] **Not a git repository.** The document asks for a commit at the end of each phase. Either use the real repo that holds the code, or `git init` here and say so. Commit messages end with `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
- [ ] **`data/security/` has a `decisions.json`.** It holds the handler's decision for CLM-1901 (decline, HND-01). Seeding must read `claims.json`, `policies.json` and `customers.json` from `data/security/`, and must not seed `decisions.json`. Otherwise CLM-1901 lands in an evaluation set and the scores change.
- [ ] **Model access.** Phase 2 calls `openai/gpt-6-luna` (and the live checks use the default `MODEL_NAME`). Confirm the key and endpoint are available in `.env` before the live check.
- [ ] **Playwright MCP.** Step 4's live check uses it. Confirm it is available in the session.
- [ ] **Confirm the eight operation names** (`get_claim`, `get_policy`, `get_claim_history`, `search_documents`, `read_section`, `calculate_payout`, `record_decision`, `pay_claim`) against the code before Phase 3. The document is the only source for them.

## Working rules for every phase

- Take the phases in order, one at a time. Commit at the end of each phase.
- Tests never call a model, Supabase Auth or AWS. Use stubs.
- `npm run check` never reads `.env`. Move `.env` aside when running it, per the document's done-when.
- Code follows `docs/CODE_STANDARDS.md`. Every operation keeps an `operation_id`, a one-line docstring and no optional inputs.
- Each phase ends with its tests green and its done-when items checked off here. Live checks wait until Phase 4 and run after one reseed.

---

## Phase 1: API key for the agent (Step 1)

Goal: every agent-side call carries `UNDERCOVER_API_KEY`; agent-only routes return 401 without it; handler-only actions refuse the key alone.

Tasks
- [x] Add `UNDERCOVER_API_KEY` to `.env` if missing (32+ chars, e.g. `secrets.token_urlsafe(32)`). Never print it.
- [ ] Add the `X-API-Key` header in the one shared `httpx.Client` in `agent/connection.py`. Read the key in `call` on each request, not when the client is built, so `.env` loaded after import still applies. The improver and the claim agent both go through it.
- [ ] Guard agent-only backend routes (decisions, payments, steps, model calls, work times, runs, rounds including round start and review recording) with a constant-time key check (`secrets.compare_digest`). Return 401 with no or wrong key.
- [x] Shared reads (used by dashboard and agent) accept key or `SignedIn`. Neither gives 401. Other dashboard routes need `SignedIn`. `SignedIn` lives in `backend/dependencies.py`.
- [ ] Handler actions (sign-off, start dispatch, evaluation, round, proposal review, setting change) need `SignedIn`; key alone is refused.
- [x] Keep `GET /api/health` open.
- [x] No key set: backend starts; key-requiring requests refuse. Agent's service refuses to start without the key and says it is missing.
- [ ] Test the test backend with a fixed key; send it from `e2e/api.ts`. `playwright.config.ts` gives the backend that key. Make `finishOpenRound` in `e2e/api.ts` use the key (it currently reads `/api/improvement` with no sign-in).
- [ ] Update `agent.spec.ts` only where its sign-off expectations change (sign-off pays in Phase 3; leave for Phase 3).

Tests
- [ ] Agent route: no key, wrong key, right key.
- [ ] Shared read: key, handler sign-in, neither.
- [ ] Handler action with key only: refused.
- [ ] Backend with no key set.

Done when (live, after `npm run dev`)
- [ ] Dashboard works for a signed-in handler as before.
- [ ] `uv run -m agent CLM-1001` works, then a dispatch works the rest of the queue as before.
- [ ] `curl` to an agent route with no key gets 401. (Use `--form-string` for any untrusted values.)

Commit: `Require an API key on agent routes`

Risk to note: the key holder can still name any `handler_id` on `/api/rounds`, because those routes only check that the handler exists. This is unchanged in scope, but it is what the key does not protect against. Record it in `docs/STATUS.md` or raise it with infosec.

---
## Phase 2: Check for instructions hidden in a claim (Step 2)

Goal: a second model reads each claim before the claim agent's first model call and refers claims that carry instructions to a handler.

Tasks
- [ ] Build the check in the style of `labs/week3day2_lab1.ipynb` (read it first). NOT DONE: the lab is not in this folder, so the check follows the security document's description only. Use the lab's instructions and the two fields `reason` then `instructions_found`, with Structured Outputs.
- [x] Model: `openai/gpt-6-luna` at reasoning effort `none`. If the platform is set to a single model via `MODEL_NAME`, use that model with no reasoning effort set. Read `MODEL_NAME` in one place only.
- [x] Make the check the first step of the claim worker in `agent/worker.py` (the plan named `agent/harness.py`, which this build doesn't have), so it also covers a restart from the first message. The check fetches the claim itself (the first message only names it).
- [x] When flagged: the claim agent's model never sees the claim. Record a referral with payout 0 and the check's reason. The decision's section says it came from the security check.
- [x] When passed: continue as before.
- [x] Run once per claim at the start of its work. Resumed work (after restart or sign-off) does not re-run it.
- [x] Record each check call, retries included, with cost as one of the claim's model calls. The dashboard shows the check's result as the claim's first step.
- [x] Unreadable answer: retry, up to 3 attempts in total. Still failing, error or timeout: the claim does not reach the claim agent's model and fails like any other claim error.
- [x] Keep the check outside the versioned configuration so the improver cannot change or disable it.
- [x] Seeding: add CLM-1901 to the queue using `data/security/` `claims.json`, `policies.json` and `customers.json`. Do not seed `data/security/decisions.json`. `data/claims.json` is unchanged. Confirm CLM-1901 is in neither evaluation set and no score changes.
- [ ] `with_structured_output` returns only the parsed answer, not usage. Use `include_raw=True` to get usage for the cost (from the notes).

Tests (stub model)
- [ ] Flagged claim: referred with the reason, no call to the claim agent's model.
- [ ] Passed claim: works as before.
- [ ] Failing check: retries, then the claim fails as an error.
- [ ] CLM-1901 is in the queue and in neither evaluation set.

Done when (live, after `npm run seed` and `npm run dev`, default model)
- [ ] A dispatch refers CLM-1901 with the check's reason; the dashboard shows it on the claim; the other claims are decided as before.
- [ ] An evaluation of the `tiny` five (in `data/evals/`, marked `tiny: true`) flags none of them.

Commit: `Check claims for instructions before the claim agent reads them`

---

## Phase 3: The agent's own API (Step 3)

Goal: an OpenAPI document with exactly the claim agent's eight operations, for the AgentCore Gateway. Payments over the limit are refused. A sign-off pays the claim in the backend.

Tasks
- [ ] Add `GET /api/agent/openapi.json`. Generate it from the app's own routes, with exactly the eight operations and no `servers` entry. Key-checking adds no inputs to the operations.
- [x] Each operation keeps its `operation_id` (the tool name) and its one-line docstring (the tool description). The payment's input is named `amount`.
- [ ] The document needs key or `SignedIn`, like the shared reads.
- [ ] `pay_claim`: check the amount against the approval limit first, before the claim, and refuse over-limit with 403 naming the limit. The limit is read from the setting in `company.json` (the $1,000 approval limit). Currently the claim's decision is checked before the amount; move the limit check first (per the notes).
- [ ] Sign-off (`sign_off_claim`): the backend records the payment and decides the claim. It no longer asks the agent's service to resume, and does not need the service. `resume_claim` in the service and `pay` in the graph change in step with this.
- [ ] After a sign-off, nothing calls `pay_claim` for that claim. A resumed agent finishes without paying (the `pay` node does nothing if the claim is already paid).
- [ ] Update `docs/SPEC.md` for the key, the check and the sign-off that pays. NOT DONE: `docs/SPEC.md` is not in this folder.
- [ ] Update `agent.spec.ts` to the new sign-off. NOT DONE: no Playwright specs are written yet.

Tests
- [ ] Document has exactly the eight operations and no `servers`.
- [ ] Over-limit payment: 403 on a claim that was never approved.
- [ ] Sign-off pays the claim once.
- [ ] Agent resumed after sign-off makes no payment call.

Done when (live, after `npm run dev` and the Phase 2 dispatch)
- [ ] Dana Whitfield (HND-01) signs off a held payout on the dashboard and it is paid once.

Commit: `Publish the agent's operations and pay on sign-off`

---

## Phase 4: Ready for Lambda (Step 4)

Goal: backend and dashboard run as one Lambda package behind a Function URL, with Supabase as the database. The same app still runs as an ordinary web server.

Build and package
- [ ] One build command writes the dashboard to a folder of static files. It reads Supabase URL and publishable key from `.env` when present, otherwise from the environment. No build warnings. Checks never read `.env`.
- [ ] Add a `build` script to `package.json` (none exists yet); the deployment runs `npm run build` and takes files from `dashboard/dist`.
- [x] When that folder exists, the backend serves it at `/`. Real files are served at their paths; any other non-`/api/` path gets `index.html`. Unknown `/api/` paths still get JSON 404. Without the folder, behaviour is unchanged and `npm run dev` is unchanged.
- [ ] Lambda handler: `handler` at the end of `backend/main.py`, made with Mangum and `lifespan="off"`. Deployment handler: `backend.main.handler`. Web server: `backend.main:app`.
- [ ] `pyproject.toml`: add a `server` dependency group (uvicorn, Mangum, and what the backend imports on a server).
- [ ] Add to `npm run check` an import check that runs the backend with only the server group in a temporary environment that leaves `.venv` alone. Use `uv run --isolated --only-group server python -c "import backend.main"` (not `uv sync --only-group server`, which strips `.venv`).
- [ ] Deployment package holds `backend/`, `data/`, `dashboard/dist/` and the server group's packages. At run time the backend imports nothing outside the package (including the agent's code), reads only from the package and writes no files.
- [ ] Lambda environment: `DATABASE_URL`, `VITE_SUPABASE_URL`, `UNDERCOVER_API_KEY` only. Anything else has a default or is needed only by work that cannot run on Lambda. Check the startup hook in `backend/main.py` (which seeds when there are no tables) does not run under `lifespan="off"`.
- [ ] Build: `dashboard/vite.config.ts` sets `envDir` for development only; confirm a build reads no `.env`, and the tests keep their own values (per the notes).

Database
- [ ] When `AWS_LAMBDA_FUNCTION_NAME` is set: pool uses `NullPool` (no connections kept between requests) and psycopg `prepare_threshold=None`. The pool setup is `engine_for` in `backend/database.py` (currently `CONNECTIONS = 4` per process). Laptop and web server unchanged.

Record
- [ ] `docs/TECH_STACK.md`: a Deployment section naming the build command and folder, package contents, Lambda handler, web server app and environment variables.
- [ ] `docs/PROCESS.md`, `docs/STATUS.md` and `data/README.md` describe the product as it now is.

Tests
- [ ] Lambda handler called with a Function URL event for `/api/health` returns OK. With a stand-in dashboard build, `/` and a dashboard page return `index.html`.
- [ ] With `AWS_LAMBDA_FUNCTION_NAME` set: a connection is opened per request, with prepared statements off.
- [ ] `npm run check` passes the server group import check.

Done when (live)
- [ ] Backend started on the laptop with `AWS_LAMBDA_FUNCTION_NAME` set and `DATABASE_URL` on port 6543 serves claims to a signed-in handler.
- [ ] After the dashboard build, uvicorn serves the dashboard at `http://127.0.0.1:8000`; Dana Whitfield signs in and sees claims (checked via Playwright MCP).
- [ ] Deployment package, built in a temp folder with Linux packages for Python 3.12, is under 50 MB zipped. Report the size.

Commit: `Package the backend and dashboard for Lambda`

---

## Final checks (after Phase 4)

- [ ] `npm run check` green with `.env` moved out of the way, including every phase's tests.
- [ ] Reseed once (`npm run seed`), then run the live checks from each phase with the default model. Report what they spent (model calls and cost).
- [ ] `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/STATUS.md` and `data/README.md` describe the product as it now is.
- [ ] Nothing touches AWS. That waits for deployment.

## Open questions for the team

1. Where is the app code, and is it in a git repo? (Blocks everything.)
2. Which repo or branch should the commits go to? The notes refer to `week2day5-end`; confirm it is the base.
3. Is `openai/gpt-6-luna` reachable from this environment with the key in `.env`?
4. Does the Playwright MCP server run in this session?

## Build notes (added during implementation)

- The plan was written before the app code existed here. Phase 1 builds the pilot from scratch in this folder. Items that refer to an improver, rounds, runs, work times, evaluations or proposals do not match this build and stay unticked until those exist.
- Routes that the plan calls `SignedIn` are guarded by `signed_in_handler` in `backend/auth.py`. The agent's side is guarded by `agent_key`.
- The database is Supabase Postgres when `DATABASE_URL` is set, and SQLite otherwise. Tests always use SQLite.
