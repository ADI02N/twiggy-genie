# Phase 1 verification

For the later complete local feature implementation, current test counts and remaining external steps, see [FEATURE_COMPLETION.md](FEATURE_COMPLETION.md). The sections below retain earlier verification runs as historical evidence.

## Cart controls and dish choices follow-up

- `python test_runner.py`: **59 passed**, including browsing without mutations, typed dish details, plus/minus/remove, alternative selection, preview invalidation, explicit-budget rejection, retained constraints, high-value confirmation, cross-user isolation, stale profile choices and transaction rollback.
- `node --test tests/frontend_controls.cjs`: **8 passed** with an in-memory DOM and stubbed network. Covers actual button handlers, rendered details, mutation payloads, disabled controls, safe text rendering, budget refusal and dropped-response recovery. These are unit tests, not visual browser verification.
- `python evaluate.py`: **38/40**, zero recorded constraint violations, 6.35 average tool calls and 158.62 ms average latency, no provider calls.
- `python smoke_mcp.py`: passed over TCP after restarting the updated server.
- A fresh live HTTP session returned four matching dish choices without cart changes, selected a ₹272 dish, rejected doubling it against a ₹500 limit, selected a ₹341 alternative and removed it to an empty cart. Each successful nonempty edit returned a new preview, without placing an order.
- Refresh the app and ask `Show spicy choices under 300 within 30 minutes, no peanuts`. Check the dish cards, Add to cart/Choose instead, cart +/−/Remove, displayed totals, disabled confirmation on errors and fresh confirmation after edits. Visual browser verification remains pending.

## Constraint-memory follow-up

- `python test_runner.py`: **43 passed**, including regression cases for money/time units, coordinated allergen lists, clarification, refusals, quantity changes, whole-cart checks, user isolation and process-restart persistence. The first regression run before implementation reproduced 16 failures.
- `python evaluate.py`: **38/40**, zero recorded constraint violations, 6.35 average tool calls and 160.08 ms average latency. Additional cart checks increase tool calls compared with the original baseline. No LLM provider calls.
- `python smoke_mcp.py`: passed against the restarted local server over TCP, discovering all eight tools, rejecting an invalid confirmation, placing a simulated order and tracking it.
- A fresh live HTTP conversation kept a ₹1 budget, a 30-minute ETA, vegetarian diet and both dairy/peanut exclusions through a failed dosa search and a repeated `dosa` request. `actually under 500` updated only the budget and returned a ₹272 compliant preview.
- The updated server was restarted successfully at `http://127.0.0.1:8000`. No browser automation was used for these checks.

Per-order constraints survive clarification and refusal and clear after successful placement. Saved profile restrictions remain in force. The following sections record the earlier Phase 1 baseline and its pending browser checklist.

## Initial Phase 1 verification

- `python test_runner.py`: 14 tests passed, using temporary databases.
- `node --check web/app.js`: JavaScript syntax check passed.
- `python evaluate.py`: 38/40 supplied intents passed (95%), zero recorded constraint violations, 5.28 average tool calls and 145.23 ms average latency. No LLM calls or token usage; provider cost $0. Full results are in `eval_results.json`.
- The exact request below generated streamed tool events and a constrained cart preview. Explicit confirmation placed a simulated order and emptied the cart. Repeating confirmation did not place another order.
- Tests exercised account signup/login, authentication errors, frontend asset delivery, cross-user order isolation, all simulated lifecycle statuses, cancellation and delivered/cancelled terminal SSE streams.

These are in-process API/MCP and streaming contract tests, not browser rendering tests or a new real-TCP smoke-test result. Tracking progression is checked by advancing stored order timestamps; tests do not wait for a real delivery.

## Fixes

1. Reproduced `paneer biryani` followed by `make it two, no dairy`: the original code previewed a ₹682 cart containing dairy. Quantity edits now refuse this conflict, retain the newly stated restriction and require a fresh preview before confirmation. Regression cases also cover a new Jain restriction, ₹300 limit and one-minute ETA.
2. Starting a frontend chat turn clears the earlier confirmation state. A stream that ends without a `done` event now displays an interruption message and leaves confirmation disabled.
3. Hidden account-form sections are disabled so their validation cannot block another account mode. Email and password are required for signup/login.

The frontend fixes have syntax validation only; they still need interactive browser checks.

## Pending visual checks

The browser origin permission gate denied access to `http://127.0.0.1:8000`. No alternate browser or indirect browser automation was attempted.

Start the application if needed:

```powershell
cd "C:\Users\ADITYA\Documents\ChatGPT\Rinosorous\twiggy-genie"
python run.py
```

Open `http://127.0.0.1:8000` manually. Use **Try demo**, select **Bengaluru**, **Vegetarian**, and **peanut**, then start the demo. Send:

> Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian.

1. Expand the tool trace. Check search, menu, cart and preview calls appear before placement.
2. Check the cart total is at most ₹300 and ETA at most 30 minutes. The test suite independently checks vegetarian/allergen/spice labels.
3. Click **Confirm order** and verify the simulated order ID, empty cart and changing tracking status. By default, statuses advance every 15 seconds.
4. Send `yes` again; it should request a new preview instead of ordering again.
5. In a separate demo session for Pune, request `paneer biryani`, then `make it two, no dairy`. Expect refusal, unchanged quantity and disabled confirmation.
6. Check signup/login/demo tabs, preference editing and narrow-screen layout. Check that a disconnected chat stream leaves confirmation disabled.

The two supplied evaluation failures remain dessert requests below ₹150 in Mumbai and Hyderabad, where no matching desserts were found. These results do not establish hidden-test performance. Real LLM testing and public deployment remain pending.
