# Verification report — Twiggy Genie upgraded build

## Executed locally in this build environment

- Python compile check: `python -m compileall -q app scripts tests` — passed.
- Automated tests: `python -m pytest -q` — **21 passed**.
- Deterministic API evaluation: `python scripts/eval.py` — **26/26 scenarios passed**, **0 constraint violations**. Latest run: 33.44 ms average local latency, 2.46 average API calls, $0 LLM cost because this deterministic harness does not call an LLM.
- Catalogue structural validation: `python scripts/validate_dataset.py` — passed for the included synthetic fixtures (120 restaurants, 3,000 dishes).
- Dataset import/reset flow: exercised against a temporary SQLite database using the included canonical fixture files — passed.
- Browser JavaScript syntax check: `node --check` — passed.
- REST health check: `/healthz` — passed.

## Not verified here

- The organiser's official dataset: the supplied CloudFront host could not be resolved from this environment. The checked-in catalogue remains synthetic fixtures. Use `scripts/fetch_official_dataset.py` on a network-enabled machine, inspect the archive schema, map the official data, and rerun validation/evaluation.
- Live MCP Streamable HTTP interoperability / MCP Inspector: the `mcp` dependency is declared in `requirements.txt`, but it could not be installed in this network-isolated environment. The MCP tool declarations were checked statically; this is not a live protocol test.
- Live LLM chat quality: no API key was available, so model tool-calling, natural-language intent accuracy, prompt-injection behavior under a real model, and real token/cost measurements were not exercised.
- Challenge hidden tests, external deployment, production database migration, real restaurant APIs, payments, and real delivery integrations.

A 100% local deterministic API score is not a guarantee of a 10/10 organiser or hidden-test score. This report distinguishes executed tests from unverified dependencies.
