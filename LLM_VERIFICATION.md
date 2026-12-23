# Groq integration verification

## Configuration and boundaries

- Provider: Groq, using `https://api.groq.com/openai/v1` with `openai/gpt-oss-20b`.
- Reference: [Groq OpenAI compatibility](https://console.groq.com/docs/openai), [model documentation](https://console.groq.com/docs/model/openai/gpt-oss-20b), [reasoning options](https://console.groq.com/docs/reasoning).
- The API key is stored only in the ignored local `.env`. It is excluded from Docker context. Never include it in reports, examples, logs or source commits.
- Function calling extracts food preferences. Backend code executes MCP tools, preserves constraints and requires confirmation. This does not claim that the model independently runs an eight-tool agent loop.

## Automated validation

- `python test_runner.py`: **78 passed**, including 19 provider tests with simulated HTTP responses. Coverage includes valid extraction, preserved explicit constraints, contextual budget corrections, nullable defaults, invalid tool names, invalid schemas, HTTP 401/429/500, missing keys, endpoint validation and usage accounting.
- `node --test tests/frontend_controls.cjs`: **10 passed**, including configured-versus-used status and visible rate-limit fallback.
- `node --check web/app.js`: passed.
- Deterministic evaluation: **38/40**, zero recorded constraint violations, 6.35 average tool calls, 154.35 ms average latency, no provider requests.

## Live provider evidence

- `python check_llm.py` made a real Groq request and returned a validated function call extracting dosa, vegetarian diet, a ₹300 budget, a 30-minute ETA and peanut exclusion.
- An initial live evaluation before nullable-schema handling scored **37/40**, with zero recorded constraint violations. There were **35 provider attempts, 10 successful function responses and 25 fallbacks**. Reported usage was **5,801 input / 5,179 output tokens**, but usage was incomplete for failed requests, so cost is unknown. Average end-to-end latency was **821.91 ms**. This mixed result is preserved in `eval_results_llm.json` and must not be presented as clean model-only accuracy.
- A sanitized diagnostic reproduced HTTP 400 `tool_use_failed`: the provider generated null for optional list/boolean fields that the original schema rejected. The schema now explicitly permits and normalizes those optional nulls. Other invalid values remain rejected and tested.
- The completed corrected run is saved separately in `eval_results_llm_paced.json`:

| Metric | Corrected live run |
|---|---:|
| Supplied scenarios | 40 |
| Successful scenarios | 38 (95%) |
| Recorded constraint violations | 0 |
| Provider attempts | 35 |
| Successful provider function responses | 34 |
| Parser fallbacks | 1 (network error) |
| Reported input tokens | 21,835 |
| Reported output tokens | 5,244 |
| Average end-to-end latency per scenario | 879.9 ms |
| Average MCP tool calls | 6.10 |
| Evaluation spacing | 8 seconds between cases, excluded from latency |
| Dollar cost | Unknown: incomplete usage for the failed request; rates not configured |

Five quantity-only clarification requests bypassed the model. This is a **hybrid LLM-assisted** result, with one explicitly recorded parser fallback, not a claim of 40 successful model calls. Cases 20 and 34 remain dataset-limited dessert requests below ₹150 in Mumbai and Hyderabad. No constraints were relaxed to improve the score. The endpoint, schema null handling, reasoning setting and live report changed from the initial unpaced run, so do not attribute the improvement to pacing alone.

## Running application

The local server was restarted with Groq configured. `/health` and the authenticated `/api/agent/status` pass, returning configured provider/model without secrets. `python smoke_mcp.py` passed over TCP after the restart, discovering all eight tools, rejecting an invalid confirmation and placing/tracking a simulated order. This MCP smoke test independently exercises commerce; it does not invoke the model.

A live TCP/SSE chat request through the running app also completed with `interpreter.mode=llm`: the spicy vegetarian/no-peanuts request under ₹300 and 30 minutes returned a **₹272 / 18-minute preview**, one successful model event and seven tool events, without placing an order. This verifies the provider integration in the running application as well as the separate evaluation harness.

## Visual verification

At the time of this provider-verification run, the browser tool denied observing `http://127.0.0.1:8000` because of a saved permission. No alternate browser, raw CDP or indirect browser automation was used to bypass it. The user subsequently updated the normal browser permission, and rendered desktop/mobile checks and fixes were completed; see UI_DESIGN.md. Actual microphone capture/playback and physical-device checks remain pending. The provider measurements above remain historical and have not been relabelled as a new run.
