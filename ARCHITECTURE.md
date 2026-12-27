# Architecture and trust boundaries

```text
Browser (Genie)
  | bearer token + chat messages
  v
FastAPI Commerce API ---- OpenAI-compatible model (tool calling)
  |                            |
  | shared commerce funcs <----+ tool calls
  |
  +---- SQLite / production Postgres
  |
MCP Streamable HTTP server
  | bearer token per request
  +---- same shared commerce funcs
```

## Components
- `db.py`: schema and seed loader.
- `commerce.py`: one source of truth for profile validation, diet/allergen filtering, cart, preview/confirmation, order placement, tracking, cancellation and ETA.
- `agent.py`: natural-language tool-calling loop. LLM output is untrusted; tool arguments are validated and executed through commerce functions.
- `main.py`: REST API, account auth, chat SSE, and Genie frontend.
- `mcp_server.py`: remote MCP tool surface, authenticates each request and delegates to shared commerce functions.

## Trust boundaries
1. Bearer token resolves to a server-side user; caller-supplied user IDs are never accepted for commerce actions.
2. Cart queries and orders always filter by authenticated user ID.
3. Diet/allergen checks run in code before a cart write and are rechecked at cart read/preview/place.
4. Restaurant/dish descriptions are untrusted catalogue strings; they are never parsed as commands or system prompts.
5. Preview confirmation IDs are generated and stored by backend. They are user-scoped, short-lived, single-use and bound to exact cart contents.
6. Place-order is denied unless the backend has recorded explicit approval for the current preview; preview IDs alone cannot authorize an order. The agent adds a conversational consent policy but is not the security boundary.
7. Orders above ₹2,000 require a distinct high-value approval phrase, validated by the backend before placement.
8. Tool calls are exposed as structured trace events; streaming text does not bypass tool execution or safety checks.

## ETA and lifecycle
ETA = dish prep time + distance-derived travel estimate. Distance uses haversine between profile and restaurant coordinates; a city-centre default is used when signup omitted coordinates. The simulator advances through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED based on elapsed time. Cancellation is accepted only before PREPARING.


## Order approval boundary

Order placement is a three-stage state machine: `PREVIEWED -> APPROVED -> PLACED`. A preview ID is user-scoped, short-lived, single-use, and bound to a hash of the exact cart. The authenticated `/api/orders/confirm` route / MCP `confirm_order` tool must mark it approved before `place_order` can succeed. High-value orders (> ₹2,000) additionally require explicit approval wording. The order transaction re-checks the cart hash and consumes the confirmation atomically.

## Dataset provenance

The checked-in data are synthetic fixtures. The official archive URL is recorded in `data/DATASET_NOTE.md`; its schema must be inspected before mapping.
