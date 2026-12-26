# Deployment and submission status (26 December 2026)

## Verified locally
- Official dataset loaded: 120 restaurants, 3,000 dishes, 40 intents; source IDs preserved.
- `python -m compileall -q app scripts tests` passed.
- `pytest -q`: 5 passed.
- Local API smoke test: `/health` returned 120 / 3000; `/app/` returned 200; eval token, menu, safe cart add, preview and place-order returned successful responses.
- Offline deterministic intent policy harness: 40 intents, 1.0 checked policy/search pass rate, 0 checked constraint failures, 8.09 ms mean local elapsed time in the recorded run. This is NOT an end-to-end LLM/MCP run; tool calls and LLM cost are 0.

## Not yet verified / blocked
- GitHub connector sees `Pravallika273/twiggy-genie` as public but reports `push: false`; files could not be committed via that connection.
- Vercel project creation was rejected with HTTP 403 permission denied.
- A Hatchable project was created, but its execution model is a V8 isolate with a managed SDK and not a Python host. The Python/SQLite app was not deployed to that incompatible environment.
- External MCP client interoperability, full LLM tool-calling loop, production database persistence and public/incognito live URL are not yet verified.

Do not submit this project claiming a live deployment or full end-to-end AI evaluation until these gaps are resolved.
