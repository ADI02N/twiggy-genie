# Requirements review and implementation backlog

This is the **original review and implementation backlog**, retained to explain the findings that motivated later work. The tables and tasks below are historical, not the current missing-feature list. See [FEATURE_COMPLETION.md](FEATURE_COMPLETION.md) for the implemented/tested features and remaining external verification. The master execution prompt is [MASTER_IMPLEMENTATION_PROMPT.md](MASTER_IMPLEMENTATION_PROMPT.md). No document claims an official challenge score or completed visual-browser verification.

## Current coverage

| Requirement | Current implementation | Remaining work |
|---|---|---|
| M1: accounts and preferences | Signup/login, address, city, diet, allergens, budget and isolated users | Test the browser forms; revoke the current token on logout; handle expired sessions clearly |
| M2: commerce | Catalogue, profile-safe menus, search filters, distance ETA, cart operations and UI controls, order snapshots and lifecycle | Add menu filter parity where needed; validate legacy REST inputs consistently |
| M3: remote MCP | Eight typed tools, Streamable HTTP, bearer authentication, preview IDs | Deploy HTTPS and verify a remote SDK client and intended assistant clients; do not assume every assistant supports manually configured bearer headers |
| M4: conversation | Persistent ordering constraints, dish-choice browsing, quantity edits, swaps, clarification, explicit confirmation; real Groq extraction tested | Support multi-dish and reference-based requests; expand paraphrase coverage |
| M5: guardrails | Profile diet/allergens, closed/cross-city restaurants, revision-bound expiring single-use previews, high-value second confirmation, descriptions omitted | Fix parsing gaps; enforce request constraints against the whole cart at preview/placement; add adversarial and concurrency tests |
| M6: evaluations | Deterministic and live Groq runs both 38/40 with zero recorded violations; 78 Python and 10 frontend unit tests; provider/fallback/usage metrics separated | Broader adversarial and paraphrase coverage; dollar cost needs complete usage and configured rates |
| Engineering/submission | Dockerfile, Render configuration, README, architecture notes | Verify a clean dependency install and container; persistent storage, public repository, deployed health/UI/MCP checks and submission links |

## Priority 0: correctness before new features

The following reproduced gaps have now been fixed and covered by regression tests without altering the user's demo conversation:

1. `something spicy under 30 minutes` parses both `max_total=30` and `max_eta=30`. Money parsing must distinguish currency and time units.
2. `dosa without peanuts and dairy` records only peanut. Parse coordinated allergen lists and supported aliases; clarify unsupported restrictions instead of silently ignoring them.
3. `dosa under 1` correctly asks for clarification, but following with `dosa` previews a ₹272 item. Retain the pending budget until the user explicitly changes it.

Further source-review gaps need targeted regression tests before changes:

- Fixed: ETA and spice constraints now persist with budget/diet/allergens and are validated on follow-up additions, swaps, previews and chat confirmations.
- Fixed: new restrictions are retained before failed/refused searches and quantity requests, including when the cart is empty.
- Commerce placement revalidates stored profile restrictions, but does not know every request-specific constraint held by the agent. Define a validated ordering context and bind its constraints to preview revision, so web edits and direct tools cannot accidentally bypass the intended policy.
- Default budget is currently a preference that can be exceeded with a warning; explicit conversational budgets are intended hard limits. Keep this distinction documented and tested. Confirm against any more detailed official rubric supplied later.
- Implemented: `find`/`show`/`browse`/`options`/`choices` requests present dish choices without adding; selecting a card creates a preview.
- Ensure `New chat` has defined behavior: it currently clears displayed messages only, retaining server conversation state and cart. Either label it accurately or add a real reset endpoint that invalidates pending confirmation and clearly explains retained state.

Acceptance: each regression fails before its fix and passes after; the existing suite and 40 supplied evaluations still run; no earlier constraint is silently dropped.

## Priority 1: a usable ordering interface

- Implemented: dish cards show restaurant name, unit price, dish rating, ETA, diet, spice and listed allergens; compare up to four matching options.
- Implemented: cart plus/minus/remove controls and card selection go through authenticated MCP with a fresh preview. Successful changes invalidate previous confirmation IDs; invalid increases preserve the cart.
- Show a readable order review with items, total, address, ETA and the extra-confirmation warning above ₹2,000.
- Expand tool traces to show relevant arguments and safe result summaries; distinguish model, tool and fallback events. Current traces show names, time and success only.
- Replace the permanently displayed `MCP connected` text with a status supported by an actual check or recent tool execution.
- Restore order tracking after refresh; expose order history and cancellation before preparation. Current frontend remembers the active order only in memory.
- Show honest session and stream errors; disable conflicting actions during processing.
- Verify desktop and mobile layouts and keyboard interaction. Keep the current stack and design unless a specific issue warrants change.

Acceptance: a user can inspect choices, edit the cart, approve the correct preview, place a simulated order, refresh, recover tracking and cancel an eligible order.

## Priority 2: real LLM-assisted conversation

The current model extracts query, cuisine, category, restaurant name, quantity, budget, ETA, spice, diet and supported allergen exclusions, with clarification flags and active ordering context. Real Groq calls have been tested and evaluated; see `LLM_VERIFICATION.md`. It does not autonomously plan the eight-tool workflow; backend code runs that workflow. The system chunks a completed assistant response rather than streaming live model tokens. Explain these boundaries honestly in the walkthrough.

- Configure one OpenAI-compatible provider through a local ignored `.env`; never put a key in chat, source or the UI.
- Expand validated intent extraction to supported constraints and actions, with recent conversation context and explicit rules about retaining/changing constraints.
- Keep safety checks and the placement confirmation gate in backend code.
- Support `the second option`, multi-item orders, corrections, unavailable-item recovery and meaningful clarification.
- Surface provider failures and deterministic fallback to users and evaluation reports.
- Run all supplied scenarios with confirmed successful provider calls. Report model, successful/failed calls, fallback rate, tokens, latency and cost using verified provider rates; label unknown cost as unknown.

Acceptance: natural paraphrases and multi-turn corrections work with actual provider calls, and a provider outage still produces a safe, clearly identified fallback.

## Priority 3: hidden-test and deployment readiness

- Test direct authenticated MCP calls, invalid argument shapes, allergen combinations, negated instructions, cart/profile changes after preview, expired/replayed/foreign confirmation IDs and concurrent placement.
- Strengthen evaluation checks for ETA/spice, cart immutability on refusal, clarification context and actual order contents. Retain the two dataset-limited dessert failures honestly rather than weakening budgets to improve the percentage.
- Add bounded requests/rate controls and useful logs without secrets. Keep `/api/eval/token` available as the challenge requires.
- Build and run the container from a clean environment. Ensure SQLite persists across deployment restart; the current Render configuration does not attach persistent storage.
- Publish a new public repository satisfying the challenge's creation-date rule, deploy HTTPS, verify `/mcp` from outside the local machine, then verify intended assistant connections with their supported authentication flow.
- Prepare a concise demo and interview walkthrough covering MCP boundaries, confirmation, guardrails, evaluation failures and SQLite scaling limits.

## Priority 4: optional bonus features

Implement after mandatory behavior is reliable; do not claim exact bonus eligibility without the official detailed rubric.

1. Broader Hinglish understanding, including amounts, diet and allergen exclusions; current support is limited to a few words such as `haan` and `teekha`.
2. Previous order history and safe reordering, with current availability/prices/profile revalidated and a new confirmation required.
3. Voice input/output with a text fallback and explicit permission for microphone use.
4. Time-based recommendations using the existing catalogue. Add weather only if it improves the demo enough to justify an external integration.
5. Group orders last: per-member restrictions, shared totals, ownership and consent introduce more complexity than the other bonus features.

Suggested sequence: fix parsing/context/whole-cart validation, add cart and choice controls, connect and evaluate a real LLM, complete deployment, then select bonuses within the remaining time.
