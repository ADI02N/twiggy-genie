# Feature completion matrix

This is the local implementation status, not an official challenge score or a claim that a public deployment exists.

| Feature | Status | Evidence / limit |
|---|---|---|
| Inline card steppers, 1-tap quick pills & Group builder | Implemented/tested | Direct `CartEdit` steppers, 7 quick pills, FSSAI badges + spice meter, sticky menu bar, `⌘K`/`/`, visual Group Genie builder (`?v=super-2`) |
| Leaflet + OpenStreetMap maps | Implemented/tested | Vendored Leaflet 1.9.4 (BSD-2), address pin-picker, owner-scoped simulated straight-line tracking mini-map (`GET /api/orders/{id}/map`) |
| Cart pairings & IST hours status | Implemented/tested | `cart_analysis().pairings` (same-restaurant, hard rules respected) and `browse.hours_status()` (IST schedule) |
| 46 exact dish WebP images + 2 category tiles | Implemented/verified | `web/assets/dishes/`, `dish-contact-sheet.html`, `DISH_ASSETS.md`; neutral placeholder for unknown dishes; visibly labelled Illustrative |
| Editorial redesign (`web/premium.css`) | Implemented/verified | Fixed mirrored `dialog::backdrop`, Open Props + Embla Carousel + AutoAnimate (MIT), skeletons, deduplicated rows, tracking de-clutter, inline Refresh preview |
| Deterministic Group Genie | Implemented/tested | `app/group_genie.py`, `POST /api/groups/plan/apply`, single open restaurant, per-seat constraints + hard budget, reuses `app/groups.py` & MCP preview/confirm |
| Context-aware Genie | Implemented/tested | `POST /api/assistant/context`, clearable context chip, revalidation on city/open/rules, factual Q&A with zero cart mutation, no leaked descriptions/addresses/coordinates, explicit add/alternative routing |
| Helpful empty results | Implemented/tested | `empty_diagnosis()` distinguishes no match, closed, city mismatch, optional-filter combinations and hard rules; one-click optional adjustments preserve hard rules; errors stay distinct |
| Improved grouped cart | Implemented/tested | `insights.cart_analysis()` groups by restaurant with subtotals/ETA, hard vs default budget, exact conflicts, safe atomic `mode="replace"` replacements via MCP |
| Master implementation prompt | Written and applied | MASTER_IMPLEMENTATION_PROMPT.md |
| Personalised home sections | Implemented/tested | Owned favourite/order cuisine matches, honest cold start, eligible budget/30-minute rows, current filters and hard food rules, bounded real catalogue picks |
| Saved delivery addresses | Implemented/tested | Ten owned persistent entries; validated CRUD and coordinate pairs; explicit selection reuses profile/ETA/cart/group/consent invalidation |
| Dish comparison | Implemented/tested | Up to three dishes; current eligible facts/allergens, one-more-portion cart total and rule reasons; stale selections removed; normal MCP-backed Add/review |
| Signup/login, profile, isolation | Implemented/tested | Existing API tests plus cross-user tests |
| Logout and session expiration | Implemented/tested | Current token revoked; UI clears expired account data and asks for login |
| Persistent messages/cart/choices | Implemented/tested | Authenticated session restoration, bounded message history |
| Real New chat | Implemented/tested | Clears messages/request context; keeps cart/profile; invalidates consent |
| Search and safe menu filters | Implemented/tested | Typed diet, allergens, price, ETA, spice and rating validation |
| Marketplace home and restaurant menus | Implemented/tested | Cuisine/search/filter/sort, restaurant and dish views, read-only authenticated discovery constrained by saved/active rules |
| Full restaurant pages and dish details | Implemented/tested | Shareable catalogue-ID URLs, reload/back/forward, real hours/status/rating, eligible price/ETA, local menu search/sections and detailed dish review; no fabricated restaurant data |
| Smart search and recent searches | Implemented/tested | Debounced constrained restaurant/dish suggestions, keyboard selection, eight private completed searches, deduplication and clear; no provider/cart side effects |
| Private favourites | Implemented/tested | Persistent restaurant/dish hearts, 200-item owner cap, explicit idempotent saves, unavailable reasons/removal and normal MCP revalidation |
| Direct catalogue ordering | Implemented/tested | No chat required; MCP-backed add/merge/preview, whole-cart rules and existing consent flow; shared responsive cart |
| Custom browse filters | Implemented/tested | Exact price/ETA/rating, diet, spice range and extra allergen exclusions; synchronized quick controls/chips, validation/reset; saved/request rules still enforced |
| Order status animation | Implemented/tested | Original SVG scenes including delivery bike, actual SSE status, finite CSS motion, pause/resume and reduced-motion static rules; OS toggle not browser-tested |
| Cart and assistant/voice icon refresh | Implemented/tested | Larger quantity controls, clearer total/review, original genie/microphone/speaker SVGs; existing click-only voice and consent retained |
| Dish cards and cart controls | Implemented/tested | Price/rating/ETA/diet/spice/allergen details; +/−/Remove/Clear |
| Live request constraint panel | Implemented/tested | Server effective rules, saved-default distinction, follow-ups, reset and restoration; shared conservative diet merge |
| Why this dish explanations | Implemented/tested | Catalogue diet/allergens/ETA/spice and projected whole-cart totals, including replacements and merged quantities |
| Evaluation and safety dashboard | Implemented/tested | More → Evaluation & safety; completed practice snapshot with sanitized scenario traces; last 50 owned recorded turns, tool latency, model fallback/usage metrics |
| Structured order review | Implemented/tested | Address, line quantities/prices, total, ETA, expiry and high-value warning |
| Order history and tracking recovery | Implemented/tested | Owned history; latest order restored after refresh |
| Cancellation and safe reorder | Implemented/tested | Eligibility checked server-side; reorder uses current prices/profile and new consent |
| Eight authenticated MCP tools | Implemented/tested | Required names retained; optional menu filters, atomic batch and group preparation |
| Durable request guardrails | Implemented/tested | Commerce transactions check saved budget/ETA/spice/diet/allergen policy, including direct calls |
| Confirmation safety | Implemented/tested | Revision, expiry, owner, single-use, concurrent placement, second consent over ₹2,000 |
| Numbered dish choices | Implemented/tested | First/second/third/fourth and 1–4; missing references clarify |
| Explicit multi-dish orders | Implemented/tested | All dishes matched before one atomic batch; pending bundle retained on budget clarification |
| Groq integration and visible fallback | Implemented/tested earlier live | LLM_VERIFICATION.md; extraction is hybrid, not autonomous arbitrary tool execution |
| Rich tool traces | Implemented/tested | Safe arguments, timings, success and bounded result summaries; confirmation IDs/credentials omitted from UI |
| Hinglish/Hindi examples | Implemented/tested | Representative quantity, budget, time, diet and allergen phrases; not a claim of exhaustive language understanding |
| Voice input/output | Implemented, browser-dependent | Mocked UI tests verify click-only capture, transcript review and explicit read-aloud; actual microphone/browser testing pending |
| Time-based recommendations | Implemented/tested | Actual IST time; profile/constraints retained; no invented weather |
| Group ordering | Implemented/tested | Authenticated invitation/member drafts; member-only edits; group budget; host-only checkout; stale-draft/profile revalidation; normal order consent |
| Request limits | Implemented/tested | Body cap and process-local rate windows, including public auth/evaluator routes |
| Existing deterministic evaluations | Re-run | 38/40, zero recorded constraint violations; two dataset-limited dessert failures retained |
| Fresh dependency installation | Verified locally | requirements installed into a new .venv; 91 tests passed without bundled .deps |
| CI / Docker Compose / persistent deployment manifest | Prepared, not hosted | CI definition and image healthcheck; no local Docker executable, so image/CI execution is not claimed |
| Public GitHub repository and HTTPS deployment | External step pending | No connected GitHub/hosting account or gh CLI; unlock-date condition must be satisfied |
| Remote assistant interoperability | External step pending | Official SDK tested over local TCP; each actual assistant/public endpoint needs its own check |
| Visual desktop/mobile verification | Verified in-app | Desktop/tablet/phone/landscape checks and fixes recorded in UI_DESIGN.md; physical-device/microphone checks pending |
| Interview guide and submission checklist | Written | INTERVIEW_GUIDE.md and SUBMISSION_CHECKLIST.md |

## Verification commands and results

- Latest Swiggy/Zomato UX & maps update (`feat/premium-redesign`, `?v=super-2`): `python test_runner.py` **135 passed**; `node --test tests/frontend_controls.cjs` **55 passed**; TCP `smoke_mcp.py` passed (`http://127.0.0.1:8014`); `?v=super-1` browser pass passed with **0 console errors, 0 warnings, 0 Leaflet/OSM errors**. Follow-up browser re-check for the two `?v=super-2` fixes was halted by browser-subagent quota (`429`).
- Earlier premium redesign & Group Genie update (`feat/premium-redesign`): `python test_runner.py` **132 passed**; `node --test tests/frontend_controls.cjs` **52 passed**; TCP `smoke_mcp.py` passed (`http://127.0.0.1:8013`); isolated browser verification (`?v=premium-1`, 1440×900 & 390×844) passed with **0 console errors, 0 warnings, 69/69 HTTP 200/304**.
- Earlier context/empty-state/cart update: `python test_runner.py` **127 passed**; `node --test tests/frontend_controls.cjs` **50 passed**; JS syntax checks and TCP `python smoke_mcp.py` passed on an isolated server (`http://127.0.0.1:8011`); deterministic evaluation **38/40**, **0** recorded constraint violations, **366.99 ms** mean latency (cases 20/34 remain dataset-limited failures). Isolated browser verification (`?v=context-2`) **passed** at 1440×900, 1024×768, 390×844, and 320×700 with zero console errors; overflow checked visually because `evaluate_script` was blocked by policy.
- Previous personal-features update: `python test_runner.py` **121 passed**; `node --test tests/frontend_controls.cjs` **46 passed**; JavaScript syntax checks and TCP `python smoke_mcp.py` passed. Browser checks at 1440/1024/768/390/320 px verified personalised favourites after reload, saved-address save/edit/activation/persistence, old consent reset, comparison facts/additions, mobile cart review and simulated placement to the selected address. No measured page overflow or recorded warnings/errors. Physical devices, geocoding, a new full provider evaluation and official hidden tests were not exercised.
- Earlier verification entries below are historical; the completed deterministic snapshot remains 38/40, zero recorded violations, 6.35 tools and 343.43 ms mean in `eval_results_marketplace.json` / `data/evaluation_report.json`.

- `python test_runner.py`: **100 passed** after the three insights features, including owner isolation, bounded activity, report handling, redaction and profile changes.
- `node --test tests/frontend_controls.cjs`: **26 passed**, including request-panel rendering, literal explanations, dashboard privacy/error handling and the existing cart/dialog/voice/history/group controls.
- Fresh virtual environment: `python -m pip install -r requirements.txt` succeeded; `TWIGGY_BUNDLED_DEPS=0` and `.venv\Scripts\python.exe -m pytest -q tests`: **91 passed**. A Starlette test-client deprecation warning remains with the pinned HTTPX integration; tests still pass.
- Latest supplied deterministic evaluation: **38/40**, **0** recorded violations, **6.35** average tool calls, **193.43 ms** mean latency in eval_results_features.json and the shipped data/evaluation_report.json. No provider calls were made; timing is environment-dependent and is not a model-latency measurement.
- Prior real Groq evaluation remains documented separately: 38/40, 34 successful model calls / 35 attempts, one network fallback, incomplete usage/cost. It has not been relabelled as a new live run of these additional features.
- After restarting the updated app, `python smoke_mcp.py` passed over TCP. A separate live HTTP/MCP flow passed multi-dish selection/review/confirmation, history restoration, cancellation, current-price reorder, cart clearing, group membership and editing, stale confirmation rejection, refreshed group preparation, shared status, cross-user order protection and token revocation. No browser or microphone automation was used for those checks.

## Explicit limits

See SCORECARD_REVIEW.md for the current scoring-category review, public-deployment gaps and walkthrough priorities. Core categories total 100; bonus adds up to 30 with the project score capped at 100. The screenshot's final Round 2 weighting is 50% project and 50% AI walkthrough.

All orders/delivery states are simulated. ETA assumes straight-line distance and a fixed travel speed. Saved default budget is a preference with a warning; explicitly requested budgets are hard limits. Group invitations require manual sharing and expire for joining after 24 hours; a group supports at most eight members. Groups use the host's delivery profile in addition to each member's restrictions, so a restrictive host can constrain the entire group. Group carts must be re-prepared after draft changes; personal cart clearing leaves group checkout without closing the draft. Browser voice may send audio to the browser vendor's recognition service and must not be described as guaranteed offline. SQLite, locks and limits are single-process demo infrastructure. Weather, payments, real kitchens and unverified external integrations are not fabricated.
