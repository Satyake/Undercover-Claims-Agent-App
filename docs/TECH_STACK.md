# Tech stack

- Backend: Python 3.13 (3.12 on Lambda), FastAPI, SQLAlchemy, Pydantic, PyJWT for Supabase sign-in.
- Database: Supabase Postgres through `DATABASE_URL`, SQLite when it is unset (tests, first runs). Tables are prefixed `uc_`.
- Agent: LangChain `create_agent` through OpenRouter. Default model `openai/gpt-6-luna`, or `MODEL_NAME`.
- Dashboard: React, Vite, Supabase JS for sign-in.
- Checks: ruff, pyright, pytest (80% coverage gate), ESLint, Prettier, tsc, vitest, Playwright.

## API rules

Every operation has an `operation_id`, a one-line docstring and no optional inputs. The claim agent's eight operations are published at `GET /api/agent/openapi.json`.

## Deployment

- Build the dashboard: `npm run build`. It writes static files to `dashboard/dist`, reading the `VITE_` variables from `.env` when that file exists and from the environment otherwise.
- Package: the server dependency group (`uv export --only-group server`, installed for Linux with Python 3.12), plus `backend/`, `data/` (without `data/evals/`), and `dashboard/dist/`. The zipped package was 17.4 MB.
- Lambda handler: `backend.main.handler` (Mangum, lifespan off, so nothing seeds on Lambda).
- Web server: `uvicorn backend.main:app`. It serves the dashboard at `/` when `dashboard/dist` exists.
- Environment on Lambda: `DATABASE_URL` (the Supabase transaction pooler on port 6543), `VITE_SUPABASE_URL` and `UNDERCOVER_API_KEY`. The sign-in keys come from `VITE_SUPABASE_URL`. On Lambda each request opens its own connection, with prepared statements off.
- The import check `npm run check:server` runs the backend with only the server group installed, in an isolated environment.
