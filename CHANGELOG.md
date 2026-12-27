# Changelog

## v3.0.0 — reliability and safety upgrade

- Added a server-enforced `PREVIEWED -> APPROVED -> PLACED` order flow; preview IDs alone cannot place orders.
- Added explicit high-value approval for orders above ₹2,000.
- Invalidate pending previews after cart/profile edits, on new previews, and on chat reset.
- Made cart writes transactional and capped per-dish quantity across repeated additions.
- Enforced profile budget as a restaurant-search ceiling.
- Hardened chat input: reject client-supplied system/tool roles and reconstruct prior conversation from server-owned history.
- Added chat reset endpoint that clears server transcript and invalidates pending previews.
- Improved SQLite path handling, WAL setup, busy timeout, and query indexes.
- Added profile/email/coordinate validation, order lifecycle correction, and ETA prep-time handling.
- Added official dataset downloader, safe ZIP extraction, canonical dataset validation, and explicit database reseed option.
- Expanded automated suite to 21 tests and deterministic API evaluation to 26 scenarios.
- Added an honest verification report identifying the official dataset, live MCP, live LLM, and hidden-test items that remain unverified.
