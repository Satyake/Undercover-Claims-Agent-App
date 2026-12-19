# UnderCover Claims Agent

UnderCover is a travel insurance demo built around a fictional insurer. A claims handler can review a queue, ask an AI agent to investigate a claim, and sign off on decisions that need human approval. The agent looks up policy terms, checks claim history, and calculates payouts through the same API the dashboard uses.

All [sample claims, customers, and policies](data/README.md) are fictional. Payments are simulated.

## How AgentCore Gateway works

**The FastAPI backend runs on AWS Lambda.** It contains the [Python functions](backend/api.py) that implement all eight claims tools. During setup, the [deployment notebook](setting%20up%20deployment_aws.ipynb) fetches their OpenAPI definitions from `/api/agent/openapi.json` and registers them with Amazon Bedrock AgentCore Gateway.

Gateway shares each tool's name, purpose, and required inputs with the AI agent through the Model Context Protocol (MCP). When the agent calls a tool, Gateway forwards permitted requests to Lambda, where the backend runs the corresponding function.

For example, when the notebook calls `get_claim("CLM-1001")`:

1. The Gateway verifies the caller's AWS identity and checks whether the policy allows the request.
2. It adds the backend API key and sends `GET /api/claims/CLM-1001` to FastAPI on Lambda.
3. FastAPI reads the claim from PostgreSQL and returns it through the Gateway.

### Tool calls and payment approval

```mermaid
flowchart TD
    A["AI agent or notebook"] -->|MCP tool call| G["AgentCore Gateway verifies IAM identity"]
    G --> C{"Does Cedar allow this call?"}
    C -->|No| X["Gateway rejects the call"]
    C -->|Yes| L["FastAPI on Lambda checks the request"]
    L -->|Valid request| D[("Supabase PostgreSQL")]
    H["Signed-in handler in the dashboard"] -->|Sign off a pending claim| L
```

For example, Cedar blocks a `pay_claim` call for **$1,001**. A handler can approve a claim already waiting for sign-off through a separate dashboard request. The rejected call itself does not create an approval request.

### How Cedar controls tool access

Cedar is the language used to write access rules for AgentCore Gateway. IAM verifies who is calling. With enforcement enabled, Gateway checks the Cedar rules to decide whether that caller can use the requested tool with the supplied inputs. If no rule grants permission, Gateway denies the call.

UnderCover uses two rules. One lets IAM callers in the deployment account use the seven non-payment tools. The other permits `pay_claim` only when the amount is at most $1,000.

- **$1,000:** Gateway forwards permitted requests to Lambda. The backend still checks that the claim was approved and the amount matches the decision.
- **$1,001:** Gateway blocks the request before it reaches Lambda. A claims handler must sign off through the dashboard.

The local [agent client](agent/connection.py) calls FastAPI directly, so the backend also enforces the approval limit independently.

## Run locally

Use Node.js 22 or newer, Python 3.13, and [uv](https://docs.astral.sh/uv/). Run commands from the repository root.

~~~sh
git clone https://github.com/Satyake/Undercover-Claims-Agent-App.git
cd Undercover-Claims-Agent-App
npm ci
uv sync --locked
~~~

### Try the API first

Create a file named `.env` in the repository root. Generate a private key with `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"` and paste the result in place of the placeholder.

~~~dotenv
UNDERCOVER_API_KEY=replace-with-generated-key
~~~

Run `npm run dev:backend`. The first local startup loads the sample data into SQLite. You can try the API without Supabase, AWS, or a model provider.

| Request | Expected result |
| --- | --- |
| [GET /api/health](http://127.0.0.1:8000/api/health) | 200 |
| [GET /api/claims](http://127.0.0.1:8000/api/claims) without credentials | 401 |
| GET /api/claims with the key in the `X-API-Key` header | 200 and the claims queue |

Explore the endpoints in the [interactive API docs](http://127.0.0.1:8000/docs).

### Start the dashboard and agent

Add these settings to the same `.env` file. Only the two `VITE_` values belong in the browser bundle.

~~~dotenv
VITE_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=your-publishable-key
AGENT_SERVICE_URL=http://127.0.0.1:8100
OPENROUTER_API_KEY=your-openrouter-key
~~~

1. Create a confirmed Supabase Auth user whose email matches a handler in [data/handlers.json](data/handlers.json). Use a project with RS256 or ES256 signing keys. The backend checks the token and matches the email to a handler.
2. Stop the standalone backend, then run `npm run dev`. This starts the dashboard on port 5173, the API on 8000, and the agent service on 8100.
3. Open the [dashboard](http://127.0.0.1:5173), sign in, and select a claim to review its story, decision, and processing steps.

OpenRouter is needed for live agent runs. To work one claim from another terminal, run `uv run -m agent CLM-1001`. Choose an open claim from the queue. **Omitting the claim ID runs the whole queue.** Live runs can incur model charges and change claim records. Set `MODEL_NAME` to select an available OpenRouter model.

### Storage and access

- Leave `DATABASE_URL` unset for local SQLite. Set it to a PostgreSQL connection string to use a shared database. Supabase sign-in works independently of this choice.
- **`npm run seed` drops and recreates the application's `uc_` tables** in the configured database. Use it only when you intend to replace those records with sample data.
- A signed-in handler or the agent key can read claims. Decisions and payments require the agent key. Sign-off and starting an agent run through the dashboard require a signed-in handler.

## Tests

Stop local servers before running the suite. Playwright starts its own API and dashboard on ports 8000 and 5173 with a separate SQLite database.

~~~sh
npx playwright install chromium
npm run check
~~~

Run individual checks with `npm run check:python`, `npm run check:server`, `npm run check:ts`, or `npm run e2e`.

## AWS Lambda deployment

The [deployment notebook](setting%20up%20deployment_aws.ipynb) packages the React dashboard and FastAPI backend together. It targets Python 3.12 on Linux x86-64 and uses `backend.main.handler` as the Lambda entry point.

1. Configure AWS credentials and a region. Set `DATABASE_URL` to an initialized PostgreSQL database. Lambda skips the local startup seed.
2. Run `uv pip install ipykernel boto3 requests langchain-mcp-adapters mcp` after syncing the project. Select the project virtual environment as the notebook kernel.
3. Open the notebook from the project root. Its build cell uses `npm.cmd` on Windows. On macOS or Linux, change that executable to `npm`.
4. Review the target account, IAM permissions, and public URL settings before running the creation cells. The notebook creates a new function and a public Function URL. Use the update workflow in AWS for an existing function.

The agent service runs separately. To enable dashboard-triggered runs in AWS, deploy the service and set `AGENT_SERVICE_URL` in Lambda to an address it can reach. Configure the agent's `BACKEND_URL` to point back to the deployed API and use the same private `UNDERCOVER_API_KEY` on both services.

See [the technical overview](docs/TECH_STACK.md) for the stack and agent API.

The [original security plan](docs/PLAN_SECURE.md) records the four implementation phases. Its initial findings and checklist reflect the project at the time of planning.
