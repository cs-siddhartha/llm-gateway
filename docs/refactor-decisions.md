# Refactor decisions

- Keep reply and stream contracts in the shared usage module.
  - The API imports fallback orchestration solely to name the stream event type.
  - Buffered and streaming response contracts evolve together across separate modules.
- Translate gateway exceptions once at the HTTP boundary.
  - Registered exception handlers, the chat route, and SSE framing repeat status and code decisions.
  - Fallback names accounting errors individually to preserve terminal failures after a provider failure.
- Separate the SQLite ledger from budget policy.
  - Budget configuration, request admission, schema initialization, and SQL persistence share one module.
  - Both admission and reporting reconstruct the ledger path independently.
- Keep provider lookup with the adapter contract and registry.
  - The public entry point owns adapter registration and lookup alongside execution policy.
- Preserve required protocol and compatibility cases.
  - Prime streams before fallback selection and retain upstream close behavior.
  - Keep provider-specific termination and cumulative usage handling.
  - Keep cache-only fallback lookup when the spend limit is reached.
  - Keep UTC windows and the SQLite schema. Direct Python callers import `chat` from `app.services.chat.gateway` and `LLMGatewayError` from `app.errors`.

The optional comment cleanup is enabled. Existing test files are outside this cleanup scope. Verification uses temporary stub-provider checks.

All listed structural changes are implemented. Provider-specific protocol cases remain in their adapters. PricingUnavailable participates in both validation and terminal-error handling to preserve existing fallback behavior.

Verification compared the committed baseline with the refactor in separate processes using stub providers and temporary SQLite files. JSON replies, SSE events, fallback, cache, stream cancellation, validation, daily budget errors, usage totals, and invalid storage configuration produced identical results. Ruff and format checks passed with the configured maximum complexity of five.
