# Twiggy Genie

## Live Deployment & Quick Verification

- **Live Website:** https://twiggy-genie-3rhu.onrender.com
- **MCP Server (Streamable HTTP):** `https://twiggy-genie-3rhu.onrender.com/mcp`
- **Repository:** https://github.com/ADI02N/twiggy-genie (`master`)
- **Health Check:** `GET /health` → `{"status":"ok","restaurants":120,"dishes":3000}` · `GET /ready` → verifies live SQLite/Turso connectivity (`{"status":"ready","db":"turso"}`)
- **8 Verified MCP Tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

```powershell
# Verify eval-token endpoint on the live deployment
$body = @{diet="veg"; allergens=@("peanut"); city="Pune"; budget=500} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri https://twiggy-genie-3rhu.onrender.com/api/eval/token -ContentType "application/json" -Body $body

# Verify all 8 MCP tools end-to-end
python smoke_mcp.py --base https://twiggy-genie-3rhu.onrender.com
```

| Metric | Latest Verified Result |
|---|---|
| Practice eval — deterministic | **38/40** task success, **0** constraint violations, **6.38** avg tool calls, **216.4 ms** mean latency |
| Practice eval — live Groq (`openai/gpt-oss-20b`) | **38/40** task success, **0** constraint violations, **6.38** avg tool calls, **644.72 ms** mean latency, **12,269 in / 2,955 out tokens** (`19/35` model calls succeeded; `16` `http_429` rate-limits safely handled by deterministic fallback) — see [`data/eval_results_live_groq.json`](data/eval_results_live_groq.json) |
| Known honest eval limits | Cases **20 & 34** (`"a dessert under 150"`) return `no_matching_food` with `0` violations and clarify safely rather than violating rules |
| Tests | **150 backend tests** (`python test_runner.py`) & **66 frontend tests** (`node --test tests/frontend_controls.cjs`) passing |
| Live MCP clients tested | **`smoke_mcp.py`** (Python MCP SDK — full `preview` → `place` → `track`, `TG-65229A9A1C69 PLACED`), **MCP Inspector CLI v2.20.0** (listed 8 tools + `search_restaurants`), **Cursor** (listed 8 tools + `search_restaurants` → `add_to_cart` → `preview_order`; did not call `place_order`) |
| Persistence (stateless free host) | Optional **Turso / libSQL** Hrana v2 HTTP adapter (`app/turso.py`, zero extra deps); local SQLite remains the default when unset |
| Live MCP deployment fix | Added `RENDER_EXTERNAL_HOSTNAME` + `hostname:*` handling in `app/mcp_server.py` (resolved Render `421 Misdirected Request` while keeping DNS-rebinding protection enabled) |
| Bonus features | Shareable `?join=CODE` group-order link, Web Speech voice mic & read-aloud, Hinglish phrasing, time-based suggestions |

### Test Logins & Instant Demo
- **Instant Demo (no email needed):** Open https://twiggy-genie-3rhu.onrender.com and click **Try demo** in the hero or modal, pick a city/diet/allergens/budget, and start exploring immediately.
- **Persistent Test Account (verified across Render restarts via Turso):**
  - Email: `check_d00f8e@example.com` · Password: `CheckPass#2026` *(demo account with zero private data)*
- **API / MCP Bearer Token:** Call `POST /api/eval/token` with `{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}`.

### Feature Status

| Feature | Status | Notes |
|---|---|---|
| Marketplace, search, filters, Veg/Non-veg & menus | **Working Live** | 120 restaurants, 3,000 dishes across 6 Indian cities |
| Diet, allergen (incl. `groundnut`/`ground nuts`/`moongfali` → `peanut`, unqualified `nut` → `peanut + tree_nut`, `can't eat`/`can't have`, and unidentified allergy clarification), ETA, spice & budget guardrails | **Working Live** | Enforced server-side in `app/commerce.py` on search, cart, preview & placement. Note: saved profile `budget` warns over MCP (`over_default_budget`), while a chat-stated `max_total` is hard-enforced |
| 8-tool MCP Server (`/mcp`) & `POST /api/eval/token` | **Working Live** | Verified with `smoke_mcp.py` (`TG-65229A9A1C69 PLACED`), MCP Inspector CLI v2.20.0, Cursor (read/preview), and adversarial checks |
| Revision-bound consent & ₹2,000 double confirmation | **Working Live** | Single-use 5-min `confirmation_id`, invalidated on cart/profile/city edits |
| Guided Judge Showcase, safe-alternative chips & dish diff line | **Working Live** | Real server-driven 5-step checklist inside Ask Genie, clickable `"Did you mean…?"` & safe-alt chips (never relaxing diet/allergens), 1-line comparison diff, and honest simulated-demo disclosures |
| Order placement, tracking & delivery | **Simulated** | Elapsed-time state machine & Haversine straight-line ETA (no real payment/GPS) |
| Persistence across restarts | **Working Live** | Optional Turso/libSQL HTTP adapter (`app/turso.py`) when `TURSO_DATABASE_URL` is set |
| Bonus: `?join=CODE` group links, Group Genie, Hinglish, time suggestions, voice | **Working Live** | Voice mic uses browser Web Speech API over HTTPS |

### AI Usage Log
- **Development assistance:** Built iteratively across 23–26 Dec 2026 with **Google Antigravity (Gemini)** (UI polish, WebP asset compression, Turso HTTP adapter `app/turso.py`, allergy/scroll fixes, live verification, and docs), **ChatGPT** (independent audit & review checklist), and **Cursor** (live MCP client interoperability check).
- **Runtime model:** Optional **Groq (`openai/gpt-oss-20b`)** via `app/llm.py` for structured `interpret_food_request` preference extraction, paired with a deterministic fallback parser (`app/agent.py`, `app/language.py`).
- **Human & automated verification:** Verified with **150 backend tests** (`python test_runner.py`), **66 frontend tests** (`node --test tests/frontend_controls.cjs`), **40-case deterministic & live Groq evals** (`38/40`, `0` violations), live `smoke_mcp.py`, MCP Inspector CLI v2.20.0, Cursor MCP (8 tools + search/add/preview), adversarial MCP checks, live phone mic/read-aloud check, and Chrome desktop (`1440×900`) & mobile (`393×852`) inspection. See [WALKTHROUGH_PREP.md](WALKTHROUGH_PREP.md) for the timed 18-minute walkthrough script.

---

**Continuing with another AI? Start with [AI_HANDOFF.md](AI_HANDOFF.md)** for the complete feature inventory, requirements, safeguards, code map, verification evidence and remaining work.

The live `/mcp` endpoint was also checked with the official [MCP Inspector](https://github.com/modelcontextprotocol/inspector) CLI: all eight tools listed and a read-only restaurant search returned successfully. This verifies Inspector transport/tool access; it does not establish every assistant client's authentication compatibility or guarantee a challenge score.

An original food marketplace with restaurant discovery, direct menu ordering, a conversational assistant and authenticated Streamable HTTP MCP tools. It is seeded from the India AI Open Round 2 challenge data; orders and delivery are simulated.

The master task prompt is [MASTER_IMPLEMENTATION_PROMPT.md](MASTER_IMPLEMENTATION_PROMPT.md). See [FEATURE_COMPLETION.md](FEATURE_COMPLETION.md) for the implemented features, verification evidence and external steps that remain; [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) explains the system, and [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) covers publication/deployment.

### Swiggy/Zomato UX upgrades, Leaflet maps & cart pairings (`?v=super-2`)

- **Faster browsing & ordering:** Inline `− 1 +` quantity steppers directly on dish cards & menu rows (routed through `CartEdit` / MCP), 7 one-tap quick filter pills (`Pure Veg`, `Jain`, `Fast ≤ 25 min`, `Under ₹150`, `4.5+ Rated`, `Spicy 4+`, `No Peanuts`), FSSAI-style square-dot diet badges + 5-dot chili spice meter, sticky menu search/section bar, `⌘K` / `/` search shortcut, and native View Transitions.
- **Visual Group Genie builder:** **Plan for a group** pill in the hero opens a 2–8 person preference builder that feeds into deterministic `app/group_genie.py` with zero automatic cart mutation.
- **Interactive Leaflet + OpenStreetMap maps (`web/maps.js`):** Vendored Leaflet `v1.9.4` (BSD-2) locally with address pin-dropping (populates optional `lat/lng`) and an owner-scoped simulated tracking mini-map (`GET /api/orders/{order_id}/map`, honestly labelled straight-line path, not live GPS).
- **Smart ordering:** Same-restaurant **Complete your meal** cart pairings (`cart_analysis().pairings`) within remaining hard rules and real IST schedule status (`hours_status`). Fixed the onboarding floating-pill leak and hero caption margin.

Latest verification: see the authoritative **Tests** row at the top (`150 backend`, `66 frontend`). TCP `smoke_mcp.py` passed (`http://127.0.0.1:8014`), and the `?v=super-1` browser pass passed with **0 console errors, 0 warnings, and 0 Leaflet/OSM errors** (follow-up re-check of two `?v=super-2` fixes was halted by a browser-subagent `429` quota limit).

### Premium redesign, exact dish WebP imagery and Group Genie (`feat/premium-redesign`)

- **46 exact dish images + 2 distinct category tiles:** Every distinct dish base name in `data/dishes.json` (all 3,000 dishes) now maps by **full dish base name** to its own 480×480 WebP asset under `web/assets/dishes/` (lazy-loaded, visibly labelled **Illustrative**). Unknown names render a clean neutral placeholder, never a wrong photo. See `web/assets/dish-contact-sheet.html` and `web/assets/DISH_ASSETS.md`.
- **Vendored MIT libraries (`web/assets/vendor/`):** Open Props `v1.7.23`, Embla Carousel `v8.6.0`, and AutoAnimate `v0.11.0` — zero build step, offline-ready.
- **Editorial UI polish:** Eliminated the mirrored modal backdrop bug, deduplicated home carousels, added Embla prev/next arrows and skeleton loaders, unified CTA/dialog/evaluation badge hierarchy, de-cluttered active tracking, added inline **Refresh order preview**, restored prompts after **New chat**, and fixed mobile `Sort by` clipping.
- **Group Genie (deterministic planner):** Try `"Dinner for 4 under ₹1200, one Jain, one peanut allergy, two like spicy."` Python code (`app/group_genie.py`) selects one dish per person from a single open restaurant within budget, explains why each is allowed, and adds nothing until you approve (`POST /api/groups/plan/apply` reuses `app/groups.py` and MCP `add_to_cart(group_id=...)` with normal review/confirmation).

Milestone verification: TCP `smoke_mcp.py` passed (`http://127.0.0.1:8013`), deterministic practice snapshot passed **38/40** (**0 recorded violations**, **275.33 ms** mean latency; cases 20/34 remain dataset-limited failures), and isolated browser verification (`?v=premium-1`, 1440×900 & 390×844) **passed with 0 console errors, 0 warnings, and 69/69 HTTP 200/304**. (Current suite counts are listed in the top summary table.)

### Context-aware Genie, helpful empty results and improved cart

- **Context-aware Genie:** Dish cards, dish details and restaurant pages offer **Ask Genie about this dish** / **Ask Genie about this restaurant**. Genie shows a clearable context chip with revalidated catalogue facts and current cart context, answers factual questions (price, ETA, diet/Jain, spice, listed allergens, opening hours, and honest disclaimers for unverified ingredients/nutrition/cross-contact) without mutating the cart, routes alternative requests through existing search (`action="choices"`), and routes explicit additions through `CartEdit` / MCP with normal review and consent. Raw restaurant descriptions, addresses, coordinates and credentials are excluded from responses and model payloads.
- **Helpful empty results:** Home search, filtered discovery and restaurant menu empty states explain verified causes (no catalogue match, closed restaurants, city mismatch, restrictive optional browse filters, and saved/request hard rules separately). Optional browse filters include exact one-click adjustment counts that preserve all hard rules; active request limits are never auto-relaxed and require explicit Genie/New chat changes. Up to four eligible alternatives are offered, and HTTP errors remain distinct with Retry. Local menu search/section empty states offer clear/reset/Ask Genie actions.
- **Improved cart:** The shared desktop/mobile cart groups items visually by restaurant with subtotals and per-restaurant ETAs, labels overall ETA as the longest simulated straight-line estimate, displays explicit hard-budget remaining/overage separately from the saved default-budget preference, reports server-validated conflicts (attributing budget overages to the combined cart total), and offers up to three safe explicit replacement choices routed atomically through `mode="replace"` / MCP `add_to_cart(..., mode="set", replace_dish_id=...)` with fresh preview invalidation.

Authenticated `no-store` additions: `POST /api/assistant/context` and `GET /api/cart/summary`; optional `context` on `POST /api/chat`; additive `empty_state` on `GET /api/discovery`; additive `context` and `cart_analysis` on `/api/session`, `/api/chat` and `/api/cart/edit`. The original `GET /api/cart` contract and all eight MCP tools are unchanged.

Milestone verification: JS syntax checks passed, real TCP `smoke_mcp.py` passed against an isolated server, and the deterministic practice snapshot passed **38/40**, **0 recorded constraint violations**, 6.35 avg tool calls, **366.99 ms mean latency** (cases 20/34 remain dataset-limited failures). Isolated browser verification (`?v=context-2`) **passed** at 1440×900, 1024×768, 390×844, and 320×700 with zero console errors (see [UI_DESIGN.md](UI_DESIGN.md) for verified fixes and two minor 320 px polish notes; overflow checked visually because `evaluate_script` was blocked by policy). (Current suite counts are listed in the top summary table.)

### Personalised home, saved addresses and dish comparison

The home page now includes **Inspired by your tastes**, based on cuisines in your own favourites and last 20 non-cancelled orders. Until an eligible taste match exists, **Picked for your food preferences** explains the city/diet/rules basis. Additional rows show dishes at or below the lower of ₹300 and your saved budget, and arrivals estimated within 30 minutes. Each row contains up to four picks from the current eligible discovery results. Browse filters and hard request limits still apply; explicit search/cuisine results and restaurant pages stay focused on their requested results. These are deterministic catalogue recommendations, with no provider call or fabricated popularity.

Click the delivery city or **More → Delivery addresses** to save, edit or delete up to ten private address entries. A label, supported city and address are required; optional coordinates must be supplied as a pair. **Use address** updates the existing delivery profile, recalculates ETA, removes incompatible cart items and invalidates checkout/group preparation. Diet, allergens, budget and active request limits remain in force. Saving/editing/deleting a book entry alone leaves the current delivery profile and confirmation unchanged. Without coordinates ETA uses the city centre; addresses are not geocoded. Registered accounts retain the book across login; demo identities cannot be recovered after logout.

Use **Compare** on dish cards or details, select two or three dishes, then **Compare dishes**. The table shows actual restaurant, price, catalogue rating, ETA, diet/Jain labels, spice and listed allergens, plus the cart total after one additional portion and food-rule explanations. Opening comparison revalidates the selected IDs under current filters and policy; unavailable selections are removed. Adds use the existing MCP-backed cart action and fresh order review. Comparison selections are temporary and clear on delivery/profile/policy changes or sign-out.

Authenticated `no-store` endpoints: `/api/addresses` (GET/POST), `/api/addresses/{id}` (PUT/DELETE), `/api/addresses/{id}/select` (POST), and `/api/compare?ids=...` (GET). Home sections extend `/api/discovery`; the required eight MCP tools are unchanged.

Milestone verification: TCP MCP smoke flow passed. Isolated browser checks covered 1440/1024 px desktops, a 768 px tablet and 390/320 px phones: taste-based rows after saving a favourite/reload, saved-address persistence/edit/activation, checkout reset, comparison selection/current totals, additions to the shared cart, address-based order review and simulated placement. No measured page overflow or recorded browser warnings/errors. (Current suite counts are listed in the top summary table.)

### Restaurant pages, smart search and favourites

Open a restaurant to see its illustrative banner, real rating/cuisine/city, listed opening hours, availability, eligible price/ETA range and full eligible menu. **Search this menu** and menu sections filter locally. Sections are presentation groups derived from dish names; they do not change diet/allergen rules. Click a dish name for its detail view, catalogue allergens, price/ETA, recommendation reasons and the normal MCP-backed cart action. Restaurant links use `/?restaurant=<catalogue-id>` and support reload and browser back/forward; the destination still requires your session and current delivery city. Closed restaurants show no orderable dishes. Photos remain category illustrations rather than actual restaurant/dish photos.

The homepage search suggests up to five restaurants and five dishes after a short pause. Use the arrow keys and Enter, or click a suggestion. Plain Enter/**Find food** searches all results. Suggestions obey saved restrictions, active request limits and browse filters, without provider calls or cart changes. Your last eight completed searches are stored privately; focus an empty search field to reuse them or **Clear recent searches**. Typing alone does not save history.

Use the heart on a restaurant or dish to save it. Open **Favourites** beside the restaurant/dish tabs or through **More → Favourites**. Up to 200 items are stored per account in SQLite and survive reload/login. Unavailable items remain removable, labelled with their city/closure/food-rule reason; saving does not make them orderable. Opening a favourite resets optional browse filters while preserving saved and active food rules. Registered accounts can retrieve favourites after login; anonymous demo accounts have no login identity after logout.

These preferences use authenticated, `no-store` REST endpoints: `/api/favourites` (GET/PUT), `/api/search/recent` (GET/POST/DELETE) and `/api/search/suggestions` (GET). They do not add MCP tools, change prices or invalidate an otherwise valid order confirmation. There are no fabricated reviews, addresses, ingredients or discounts.

Milestone verification: TCP MCP smoke flow passed. Tests include isolation/persistence, unavailable favourites, bounded case-insensitive recent searches, safe suggestions, payload limits, unchanged checkout consent and delayed responses across account changes. Isolated browser checks covered desktop and 390/320 px phones: suggestions/keyboard/history clearing, full pages, menu search/groups, hearts, reload/back/forward, unavailable-item removal, shared cart additions and simulated placement. The refreshed deterministic snapshot completed **38/40** tasks, zero recorded constraint violations, 6.35 tools and 343.43 ms mean latency; cases 20/34 still have no matching food. (Current suite counts are listed in the top summary table.)

The current interface combines a broad food/search homepage with an Indian editorial visual identity: locally served Libre Baskerville/DM Sans, an original thali hero, spice line art and a tomato/leaf palette. Restaurant/menu/cart data and ordering safety behavior are retained. Search and cuisine actions reveal the loaded results. [UI_DESIGN.md](UI_DESIGN.md) documents the approved references and checks; [EDITORIAL_ASSETS.md](web/assets/EDITORIAL_ASSETS.md) records image provenance, generation prompt and font licenses.

### Browse first, ask Genie when useful

The latest interface adds **Customize filters** for exact dish price, ETA, rating, diet, spice bounds and additional allergen exclusions. Applied filters stay visible as chips and synchronize with the quick controls; clearing browse filters leaves saved and active food rules intact. Custom filters are session-local and reset on reload/sign-out.

The shared cart has larger quantity controls, clearer item/allergen details and a redesigned total/review area. Ask Genie uses an original genie SVG, and voice controls show microphone/read-aloud icons. Voice remains click-only with transcript review; it never sends or confirms automatically.

Order tracking displays original SVG scenes for placed, accepted, preparing, out for delivery (a bike/rider), delivered and cancelled. The actual order SSE status drives the scene and accessible progress labels. Animations are finite (at most 4.5 seconds), offer pause/resume and use static scenes with `prefers-reduced-motion`. No animation advances the backend order. This update uses native SVG/CSS and existing JavaScript, with no animation dependency.

Earlier cart/motion browser checks covered custom filters, validation/reset, cart quantity/review, simulated placement, real status progression through the delivery bike, pause/resume, Genie/voice icons and desktop/phone layouts (1440, 1024, 390 and 320 px). Actual microphone capture and an OS-level reduced-motion toggle were not exercised; voice behavior has mocked tests and reduced-motion rules were reviewed.

Start with restaurant cards, cuisine categories or a dish/restaurant search. Filter by dish price, arrival estimate and rating, then open a restaurant's eligible menu or switch to dish suggestions. Ratings, prices and ETAs come from the real seeded catalogue. Original category images are visibly labelled illustrative; they are not photos of the listed restaurants or dishes. See [image provenance and generation prompt](web/assets/FOOD_ASSET.md).

**Add to cart** works without typing or invoking the provider. It calls the same authenticated MCP menu/cart/preview tools and whole-cart validation used by Genie. Repeated additions increase quantity, while quantity, remove, confirmation and tracking remain in the shared cart. **Ask Genie** opens the existing assistant; **Review cart** returns to ordering. Phones use separate persistent Genie and cart buttons.

Saved dietary exclusions and active request limits apply to browsing and ordering. Browse filters cannot relax them, and a dish-price filter is not a cart budget. Search/discovery does not alter the cart or confirmation. The read-only `/api/discovery` endpoint is authenticated and returns no restaurant descriptions. Existing MCP tool names, group orders, history, voice, explanations and evaluation dashboard are retained.

### Request rules, recommendation explanations and evidence

The **Current request** panel shows effective diet/allergen restrictions, the hard cart budget, arrival limit and spice range. Expand it to distinguish these from your saved default budget, which remains a preference. It updates after turns, restores after reload and resets request limits with **New chat** while retaining saved restrictions.

Each dish has **Why this dish?**, calculated from catalogue labels and the current request. Budget explanations include replacement quantities, other cart items and an existing portion of the candidate dish. Stale options that conflict with newer restrictions are identified; selecting a dish still performs normal server-side validation. No real-kitchen allergen guarantee is implied.

Open **More → Evaluation & safety** for the completed practice-evaluation snapshot and your last 50 recorded completed turns. Inspect case failures and sanitized tool traces, tool latency, refusals/blocks, clarifications, model fallbacks and reported token usage. Activity is owned by the signed-in user; traces omit free-text arguments, credentials, confirmation IDs and addresses. Recorded safety stops are not measured live violations. Missing reports remain unavailable, and partial usage is labelled; no dollar cost is invented.

Regenerate the shipped practice snapshot after relevant changes:

```powershell
python evaluate.py --dashboard --output eval_results_marketplace.json
```

This also atomically replaces `data/evaluation_report.json`, which is included in Docker/source packages. Dashboard refresh only reads the completed snapshot; it does not execute tests or call the provider. For a separately requested live-provider snapshot, use the existing `--llm` and pacing flags with `--dashboard`. The supplied practice cases do not establish an official hidden-test score.

## Run locally in 3 steps

Python 3.13 is recommended. From this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

On macOS/Linux use `source .venv/bin/activate`. Open **http://127.0.0.1:8000**. Choose **Try demo**, select a city, diet, allergens, budget and optionally delivery coordinates. Sign up/login also work with locally stored hashed credentials. Example:

> Order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian

Try "make it two", "swap the paneer for something less spicy", "yes", "track order". The app previews the actual items and waits for consent before creating a simulated order. A ₹2,000+ total requires two separate yes turns (strictly greater than ₹2,000).

To compare dishes first, ask `Show spicy choices under 300 within 30 minutes, no peanuts`. Up to four matching dish cards show unit price, dish rating, ETA, diet, spice and listed allergens. Browsing leaves the cart unchanged; **Add to cart** selects a dish and generates a preview. For an automatic suggestion, **Choose instead** replaces the suggested item in one database transaction.

Cart rows include **−**, **+** and **Remove**. Decreasing a quantity from one removes the item. Every successful edit invalidates earlier confirmation IDs and generates a new preview for a nonempty compliant cart. Edits cannot place an order. Increases that exceed an explicit budget or violate retained restrictions are rejected without changing the cart; removal/reduction remains available to recover a conflicting cart.

Use **Orders** to track, cancel eligible orders or build a fresh personal reorder at current menu prices. Refresh restores your conversation, choices, cart and latest order tracking. **New chat** clears the saved conversation and request-specific preferences while retaining your cart/profile and invalidating earlier consent. **Clear cart** also leaves any prepared group checkout without closing its draft.

Try `the second option`, `two dosas and one rice under 2000 without peanuts`, or `do dosa 1000 ke andar bina moongfali`. Multi-dish additions are atomic: if one dish cannot be matched, none are added. **Suggest for this time** uses the actual current time in India and preserves safety constraints; it does not claim live weather.

**Group order** lets a host create a budgeted draft and manually share an invitation with authenticated members in the same city. Members edit only their own contributions. The host prepares the group cart and reviews/confirms normally. Draft/member-policy/profile changes invalidate checkout; refresh the group cart before confirming again. After placement, members can refresh the shared group status without accessing the host's private order/address through personal order APIs.

Optional **Speak** fills a transcript for review before sending; **Read reply** speaks only when clicked. Support depends on the browser, and its recognition service may process audio remotely. Typed input always remains available. Actual microphone/visual-browser behavior is not covered by the mocked UI tests. See [SpeechRecognition documentation](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition).

### Enable the optional LLM

Copy `.env.example` to `.env` if it does not already exist, then set `LLM_API_KEY` locally. Do not paste keys into chat or commit the file. The current example uses Groq's [OpenAI-compatible endpoint](https://console.groq.com/docs/openai), with `LLM_PROVIDER=groq`, `LLM_BASE_URL=https://api.groq.com/openai/v1` and `LLM_MODEL=openai/gpt-oss-20b`. This model supports function calling; model availability and account limits should be checked in the provider console.

The model extracts typed dish preferences, quantities, budget, ETA, spice, diet and supported allergen exclusions. It receives the current request and structured ordering context, excluding address, coordinates, passwords, tokens and restaurant descriptions. Existing explicitly parsed constraints take precedence, and the backend retains control of all commerce tools and consent. This is an LLM-assisted controller, not a model autonomously executing arbitrary tools. Responses are currently streamed as chunks after processing rather than live model tokens.

After configuration, run:

```powershell
python check_llm.py
python evaluate.py --llm --delay-seconds 8 --output eval_results_llm_paced.json
```

The first command makes one real provider request and exits unsuccessfully on provider failure or incomplete sample extraction. The second runs all 40 supplied cases, optionally spacing requests for provider limits. Spacing is excluded from measured per-case latency. Deterministic results stay in `eval_results.json`; default LLM results go to `eval_results_llm.json`. Provider attempts, successful calls, fallback reasons and reported token usage are recorded separately. Failed calls without usage make cost unknown. When usage is complete, cost is calculated only if both per-million token rates are explicitly configured; it is an estimate from those rates, not a billing statement. Never claim a fallback-only run establishes model quality.

Restart `python run.py` after editing `.env`. The interface distinguishes **Groq configured**, **Groq used**, **Offline interpreter** and **Offline fallback**; configuration alone does not prove connectivity. `/api/agent/status` is authenticated and never returns keys. Without a key, the app remains usable offline, while `evaluate.py --llm` refuses to create a misleading LLM report.

## Architecture / milestones

| Milestone | Implementation |
|---|---|
| M1 Auth and profile | Email/password with salted PBKDF2, opaque hashed bearer tokens, SQLite profile and user-isolated state |
| M2 Commerce | 120 restaurants, 3,000 dishes, filtered catalogue, Haversine + preparation ETA, cart, immutable order snapshot, simulated lifecycle |
| M3 MCP | Official Python SDK, Streamable HTTP, 8 typed tools, per-request authentication and single-use confirmation IDs |
| M4 Genie | Natural-language interpreter, same MCP client/tools, quantity changes, swaps, clarification and explicit yes gate |
| M5 Guardrails | Server-side diet, allergy, city, open restaurant checks, fresh cart-revision confirmation, two high-value IDs, untrusted descriptions excluded |
| M6 Evals | 40 sample tasks executed through HTTP chat and the official MCP client; repeatable evaluator |
| G1 | SSE tool event trace and streamed reply chunks |
| G3 | SSE order tracking, simulated state updates |

See [ARCHITECTURE.md](ARCHITECTURE.md) for design rationale and security boundaries.

## Automated test contract

Create a fresh evaluation user:

```powershell
$profile = @{diet="veg"; allergens=@("peanut"); city="Bengaluru"; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType "application/json" -Body $profile).token
```

MCP endpoint: `http://127.0.0.1:8000/mcp`. Send header `Authorization: Bearer <token>`. The token is user-specific, expires after seven days, and is not required as a tool argument. Use a fresh token for each evaluation.

| Tool | Important arguments |
|---|---|
| search_restaurants | query, cuisine, diet, veg, max_price, min_rating, max_eta_minutes, min_spice, max_spice, allergens, city, restaurant_name, limit |
| get_menu | restaurant_id |
| add_to_cart | dish_id, quantity, mode (add/set/remove), optional replace_dish_id with mode=set |
| view_cart | none |
| preview_order | none |
| place_order | confirmation_id |
| track_order | order_id |
| cancel_order | order_id |

The catalogue filters intersect with the stored profile; user restrictions cannot be loosened through tool arguments. Menu IDs remain unchanged. Search returns available restaurants with matching dish IDs and details, and no raw description. Prices are integer rupees and delivery estimates are minutes.

### Connect a real client

Start an MCP client that supports Streamable HTTP and custom authorization headers. Point it at the above MCP URL and set the bearer token. For a remote deployed service, replace localhost with its HTTPS origin. Use the MCP Inspector's Streamable HTTP transport with the same header or configure the client with a remote-server entry, for example:

```json
{
  "mcpServers": {
    "twiggy": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {"Authorization": "Bearer REPLACE_WITH_TEST_TOKEN"}
    }
  }
}
```

Client JSON formats vary; use the client's remote HTTP configuration screen where available. The challenge contract is static bearer authentication, not an OAuth registration/login server. The included independent SDK client is the verified interoperability test:

```powershell
python smoke_mcp.py --base http://127.0.0.1:8000
```

This discovers all eight tools over real TCP, searches, gets a menu, adds an item, rejects a fake confirmation, previews, places and tracks an order. A client must obtain user consent before issuing place_order; the server enforces valid preview IDs and a second distinct ID for high-value orders, but a bearer API cannot prove human origin of an arbitrary MCP call.

## Commerce REST API

| Route | Method |
|---|---|
| /api/auth/signup, /api/auth/login | POST |
| /api/auth/logout | POST (revoke current token) |
| /api/session | GET, DELETE (restore / reset conversation) |
| /api/profile | GET, PUT |
| /api/restaurants | GET |
| /api/restaurants/{id}/menu | GET |
| /api/cart | GET, POST |
| /api/cart/edit | POST (authenticated web controls through MCP; set/remove/choose) |
| /api/orders/preview, /api/orders/place | POST |
| /api/orders/{id} | GET, DELETE |
| /api/orders | GET (owned history) |
| /api/orders/{id}/events | GET (SSE) |
| /api/chat | POST (JSON or SSE with Accept: text/event-stream) |
| /api/agent/status | GET (authenticated provider configuration; no connectivity claim) |
| /health | GET |
| /api/groups | GET, POST |
| /api/groups/join | POST (invitation code) |
| /api/groups/{id} | GET, DELETE (member view / host close) |
| /api/groups/{id}/items | POST (own contribution) |

Except for health, authentication and the challenge eval-token route, API calls require a bearer token.

## Evaluation and tests

```powershell
python test_runner.py
node --test tests/frontend_controls.cjs
python evaluate.py
```

The evaluator creates a clean temporary database, uses the supplied 40 requests verbatim, issues a fresh user token for each, runs the agent through MCP, checks the expected outcome, and sends separate yes turns for preview and high-value confirmation. It records tool calls, response latency, provider usage, violations and per-case details in `eval_results.json`.

Baseline deterministic run (no API key; local machine):

| Metric | Result |
|---|---:|
| Test cases executed | 40 |
| Task success | 38 / 40 (95%) |
| Constraint violations | 0 |
| Average tool calls | 6.38 |
| Average end-to-end latency | 216.4 ms |
| LLM token usage | 0 |
| LLM provider cost | $0 |
| Python unit/integration tests | 150 passed |
| Frontend unit tests (in-memory DOM) | 66 passed |
| Separate official SDK over real TCP | Passed |

These numbers measure the supplied intent expectations, not hidden-test success or general-purpose model quality. The cost is zero because the deterministic mode does not invoke a paid provider. Run `python evaluate.py --llm` after adding credentials for LLM-assisted results; it reports provider token counts and cost when actual provider per-million token rates are configured.

An earlier local paced Groq run also passed **38/40**, with zero recorded constraint violations: **35 provider attempts, 34 successful function responses and one network-error fallback**. Five quantity-only cases bypassed the model. Reported usage was **21,835 input / 5,244 output tokens**, with **879.9 ms** average scenario latency. Eight-second evaluation spacing is excluded from that latency. Cost is unknown because one failed request has no usage and no token rates were configured. See [LLM_VERIFICATION.md](LLM_VERIFICATION.md) for the initial failure, schema fix, completed live results and limitations. (The top summary table links the later committed `data/eval_results_live_groq.json` snapshot.)

Phase 1 verification exercised the exact spicy/₹300/30-minute/vegetarian/no-peanuts request through the streaming chat endpoint and official in-process MCP client. Tests cover tool events, preview, explicit confirmation, repeated-confirmation rejection, cart clearing, cross-user order isolation, cancellation and terminal tracking streams. Follow-up regression tests cover unit-aware time/budget parsing, coordinated allergen lists and constraint memory through unsuccessful searches, refusals, edits and application restarts. The official SDK smoke test also passed over local TCP after restarting the updated server. See [PHASE1_VERIFICATION.md](PHASE1_VERIFICATION.md) for evidence and the pending browser checklist. Later browser checks are recorded in UI_DESIGN.md.

Genie retains an ordering context in SQLite: explicit budget, ETA, spice, diet, allergen exclusions and pending dish/cuisine/category/restaurant/quantity. A follow-up such as `actually under 500` updates the budget while retaining the other constraints. Explicit mild/spicy corrections replace the old opposite spice bound. Allergens accumulate and diet restrictions stay conservative; saved profile rules always apply. Context is retained after unsuccessful requests and cart clearing, and is cleared after successful placement to start the next order. Constraint-only updates check the existing cart instead of adding a dish, and the entire cart is checked before a preview or chat confirmation.

**Failure and fix:** the first run passed 36/40. Pune has no biryani dishes, so the paneer/chicken biryani requests failed. Genie now labels an available paneer/chicken alternative instead of misrepresenting it, shows the real cart, and requests confirmation. The office order in case 5 totals ₹3,410 and requires a second explicit yes. Cases 20 and 34 remain failures against the supplied outcomes: no desserts priced at or below ₹150 in Mumbai or Hyderabad. Genie asks the user to change the dish or budget, with no unsafe substitute or budget override.

## Deployment and submission

The included Dockerfile builds the API, MCP and UI as one service, and `compose.yaml` attaches a named state volume. The live service is deployed on Render Free (`https://twiggy-genie-3rhu.onrender.com`) with `PUBLIC_URL` set to the HTTPS origin, UptimeRobot monitoring `/health` and `/ready`, and optional **Turso / libSQL** persistence (`app/turso.py`) so accounts survive restarts. (`render.yaml` also documents a Starter + 1 GB disk option.) The app has body/rate bounds, and production scale would still warrant shared distributed rate limiting. The mandatory evaluator route `/api/eval/token` remains open as required.

To build a secret-free reviewed source archive, run `python build_package.py`; it creates `dist/twiggy-genie-ready.zip` with source, tests, guides and evaluation artifacts, excluding `.env`, databases and dependency directories. The CI workflow installs clean requirements, runs Python/frontend tests and deterministic evaluations, then builds the image when pushed to an authorized repository.

Example local Docker command:

```powershell
docker build -t twiggy-genie .
docker run --rm -p 8000:8000 -v twiggy-state:/app/state -e PUBLIC_URL=http://localhost:8000 twiggy-genie
```

The public repository is already published at https://github.com/ADI02N/twiggy-genie (`master`). To fork or clone and run your own copy:

```powershell
git clone https://github.com/ADI02N/twiggy-genie.git
cd twiggy-genie
```

Deploy that repository and submit the public repository and live application/MCP URL. Confirm the remote deployment independently via `smoke_mcp.py --base https://twiggy-genie-3rhu.onrender.com`.

## Scope and limitations

- The catalogue is supplied demo data, not live kitchen availability; cross-contact cannot be verified.
- ETA uses a 25 km/h travel speed and city-centre fallback if coordinates are absent; no geocoding service or live traffic.
- No real payments, deliveries or weather integration. Voice is browser-dependent; group ordering uses simulated draft/checkout flows.
- LLM credentials are optional; live provider and fallback measurements are recorded separately from the deterministic baseline. Account limits and model behavior can change.
- The public repository (`https://github.com/ADI02N/twiggy-genie`), live Render deployment (`https://twiggy-genie-3rhu.onrender.com`), 8-tool `/mcp` endpoint, Turso persistence, and live Chrome QA (`1440×900` & `390×844`) are all verified; historical phase notes above remain for traceability.
