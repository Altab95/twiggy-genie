# Twiggy Genie v3.0.0 — AI food ordering over MCP

A full-stack challenge implementation with a FastAPI commerce backend, authenticated Streamable HTTP MCP server, LLM tool-calling Genie agent, streaming web chat, live cart panel, order simulator, server-side guardrails, and an integration evaluation harness.

## Dataset provenance — read before submission

The included files contain synthetic fixtures with **120 restaurants, 3,000 dishes and 40 prompt examples**, not the organiser's official data. The supplied CloudFront URL could not be resolved from the build environment. Fetch it on a network-enabled machine using `python scripts/fetch_official_dataset.py`, inspect its actual schema, map it into the canonical JSON files, then run `python scripts/validate_dataset.py`. Do not submit the synthetic fixtures as official challenge data.

## Requirements and quick start

- Python 3.11+
- An OpenAI-compatible API key for natural-language LLM ordering (OpenAI, or set `OPENAI_BASE_URL` for a compatible provider)
- Node/npm only for MCP Inspector

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set OPENAI_API_KEY=...
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000. Create an account, log in, or create a challenge test session. API docs: http://localhost:8000/docs.

Run the MCP server in another terminal, in the same project folder and with the same `.env`/database:

```bash
MCP_PORT=8001 python -m app.mcp_server
```

MCP endpoint: `http://localhost:8001/mcp`.

## Required evaluator token contract

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Creates a fresh isolated user and returns `{"token":"twg_..."}`. Pass it as `Authorization: Bearer <token>` to REST or MCP.

## MCP client setup

MCP Inspector:

```bash
npx @modelcontextprotocol/inspector
```

Select Streamable HTTP, URL `http://localhost:8001/mcp`, and configure request header `Authorization: Bearer <token>`.

Cursor example:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://localhost:8001/mcp",
      "headers": {"Authorization": "Bearer twg_REPLACE_ME"}
    }
  }
}
```

Claude Desktop remote MCP configuration depends on your deployment URL and client version; use the same Streamable HTTP endpoint and bearer header.

## MCP tools

The implementation exposes the eight core challenge tools plus two workflow helpers (`confirm_order` for the server-side approval boundary and `set_cart_quantity` for cart edits):

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `confirm_order` (approval boundary; added for secure two-step confirmation)
7. `place_order`
8. `track_order`
9. `cancel_order`
10. `set_cart_quantity` (helper for "make it two" / swap / remove multi-turn edits; quantity zero removes the item)

The MCP server uses the same commerce and safety functions as REST. It does not maintain a second cart implementation.

## Confirmation design

`preview_order` creates a random confirmation ID stored in the database, scoped to the authenticated user, expiring in five minutes, and bound to a SHA-256 hash of the exact cart. A separate authenticated `confirm_order` action records approval; `place_order` rejects preview-only IDs. The backend re-checks owner, expiry, single-use state, cart hash, current cart safety and restaurant status. Orders above ₹2,000 require explicit high-value approval wording (`I approve this order above ₹2,000`) in addition to the preview. Any cart edit makes the old preview stale. This is a backend authorization boundary; an LLM prompt is not a security control.

## Guardrails

- Allergens and diet restrictions checked server-side before every cart mutation and again at preview/place time.
- Veg, Jain and eggetarian policies are enforced in code.
- Closed restaurants cannot receive cart additions.
- One restaurant per cart.
- Every cart, confirmation and order is scoped to the bearer-token user.
- Orders over ₹2,000 are not silently placed: the preview flags the high-value threshold and a distinct explicit approval phrase is required.
- Catalogue text is treated as untrusted data. The agent system prompt explicitly says to ignore instructions embedded in restaurant/dish descriptions; no tool executes catalogue text.
- Cancellation is allowed only before PREPARING.

**Allergy caveat:** menu allergen metadata cannot guarantee absence of kitchen cross-contact. For severe allergies, users should confirm directly with the restaurant. This demo blocks declared allergens but is not a medical/allergy guarantee.

## Genie agent and streaming

The browser sends the latest user turn to `/api/chat/stream`; prior conversation context is reconstructed from the server-owned transcript. Client-supplied system/tool messages are rejected, and client-supplied assistant history is not trusted as model context. The backend uses an OpenAI-compatible chat-completions model with function/tool calling. The SSE response emits `tool`, `token`, `done` and `error` events. In this build, tool execution completes before the response text is chunked into SSE events; it is not upstream token-by-token model streaming. Tool calls execute through shared backend functions and return visible trace entries. If no `OPENAI_API_KEY` is configured, the commerce and MCP APIs still work, but AI chat returns a configuration error rather than pretending an LLM call occurred.

The agent can search, inspect menus, add and edit quantities, view cart, preview, place after explicit yes, track and cancel. It is instructed to ask one clarifying question when required information is ambiguous. The backend independently enforces all safety conditions.

## Commerce API

- `POST /api/eval/token`
- `POST /api/auth/signup`
- `POST /api/auth/login`
- `GET|PATCH /api/me`
- `GET /api/restaurants`
- `GET /api/restaurants/{id}/menu`
- `GET|POST|DELETE /api/cart` and `POST /api/cart/items`
- `POST /api/orders/preview`
- `POST /api/orders/confirm`
- `POST /api/orders`
- `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`
- `POST /api/chat`, `POST /api/chat/stream`, `POST /api/chat/reset`
- `GET /healthz`

ETA uses prep time plus a distance-derived travel estimate from user coordinates to restaurant coordinates. If no coordinates are supplied, a city-centre coordinate is used. The simulator advances through PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED using `SIMULATOR_STAGE_SECONDS`.

## Run tests and evaluations

Start the API, then in another terminal:

```bash
python -m pytest -q
python scripts/eval.py
```

The eval harness runs 26 deterministic API integration scenarios and reports task success, constraint violations, average calls, latency and estimated LLM cost. The current local run reported **26/26 scenarios passed (100%)**, **0 constraint violations**, **2.46 average API calls**, **33.44 ms average local latency**, and **$0 estimated LLM cost** (the deterministic harness does not call an LLM). The automated test suite reports **21 passed**. These figures are environment-specific smoke-test results, not hidden-test or LLM-agent scores. The scenarios cover search filters, menu safety, profile isolation, allergen and diet traps, preview-only rejection, explicit confirmation, high-value approval, stale cart confirmation, order tracking/cancellation and API paths. These are **API integration scenarios**, not a claim that all 40 natural-language sample intents have been semantically solved by the LLM. Run the harness yourself with `python scripts/eval.py`; replace fixtures with official data and add official hidden-test cases before reporting competition results. The MCP server code is included, but live MCP Inspector/client interoperability was not exercised in this build environment because the MCP package could not be installed without network access.

## Docker

```bash
cp .env.example .env
# add OPENAI_API_KEY
docker compose up --build
```

API: `http://localhost:8000`; MCP: `http://localhost:8001/mcp`. Both services share a persistent SQLite volume.

## Deployment

`render.yaml` and `Dockerfile` provide a starting point for Render deployment. The API and MCP should be deployed as two services sharing a production Postgres database (SQLite shared volumes are only suitable for a small demo). This repository currently implements SQLite; the production Postgres migration is still deployment work, not something the included tests certify. Set HTTPS, `OPENAI_API_KEY`, and `OPENAI_MODEL`. For the MCP service set `MCP_PORT=8001` and expose the Streamable HTTP endpoint. A single Render web service blueprint may need a second service entry for MCP.

## Official dataset retrieval

```bash
python scripts/fetch_official_dataset.py
# inspect files under data/official/ and map the organiser's real fields
python scripts/validate_dataset.py
```

The downloader applies size limits and rejects ZIP path traversal. It does not assume an unknown official schema or silently replace the fixture catalogue. Once the official fields have been mapped into canonical JSON, import them with `python scripts/import_dataset.py --restaurants <restaurants.json-or-csv> --dishes <dishes.json-or-csv> --intents <intents.json-or-csv> --reset-database`. Stop the API/MCP processes first: `--reset-database` clears existing carts, orders, and conversations while keeping user profiles, then reseeds the catalogue.

## Project structure

```text
app/
  main.py          REST API, auth, streaming endpoint, Genie UI route
  commerce.py      shared commerce logic, safety and confirmation flow
  agent.py         LLM tool-calling agent and tool dispatcher
  mcp_server.py    authenticated Streamable HTTP MCP server
  db.py            SQLite schema and fixture seeding
web/index.html     responsive Genie chat + cart + profile + orders
data/              fixture catalogue and intent prompts
scripts/eval.py    deterministic integration evaluation
scripts/import_dataset.py
tests/             API/guardrail regression tests
```

## Honest implementation notes / production hardening

This is a challenge implementation scaffold that needs validation against the organiser's actual dataset and hidden harness. Before production use: migrate SQLite to managed Postgres with migrations, add rate limits and abuse protection, validate deployment proxy headers/CORS/CSRF, add password reset/email verification, use proper session refresh/revocation, add real restaurant opening schedules and distance routing, and run MCP Inspector/client integration tests against the deployed MCP endpoint. The demo password login uses PBKDF2 hashing; bearer tokens are stored as opaque values and expire.
