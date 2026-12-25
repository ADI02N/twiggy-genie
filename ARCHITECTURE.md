# Architecture

## System Diagram

```
Browser (Genie)                 External MCP client
        | bearer + SSE                    | bearer + MCP
        v                                 v
 /api/chat  -> MCP Python client ---> /mcp (Streamable HTTP)
        |                                 |
        |                        identity from verified token
        |                                 v
        +---- /api/* ------------> Commerce service
                                  |             |
                      SQLite / Turso state   immutable JSON catalogue
```

## Boundaries

`app/browse.py` also owns `context_view()` / `set_context()` for revalidated dish/restaurant Genie context (persisted outside `POLICY_FIELDS` so context selection never revokes checkout consent) and `empty_diagnosis()` for honest zero-result discovery/menu explanations. `app/insights.py` owns `cart_analysis()`, the single server-side source for restaurant grouping, subtotals, simulated ETA labels, explicit hard-budget remaining/overage vs. saved default-budget preference, exact conflicts (whole-cart budget conflicts use `scope="cart"` and `dish_id=None`), and bounded safe replacements. Explicit cart replacements pass `CartEdit(mode="replace", replace_dish_id=...)` through the atomic MCP `add_to_cart(..., mode="set", replace_dish_id=...)` path and issue a fresh preview. `GET /api/cart` preserves its original `Cart` schema; `GET /api/cart/summary` returns `{cart, cart_analysis}`.

`app/browse.py` owns three additive SQLite tables: `(uid, kind, item_id)` favourites, the last eight unique completed search strings per user, and an owner-scoped delivery address book. Favourite writes are explicit/idempotent, validated against catalogue IDs, capped at 200 and scoped by the authenticated token. They never modify revisions, carts, previews or orders. User-provided owner IDs are rejected. Recent history is not collected from suggestion keystrokes and can be cleared independently.

Address inputs reject extra fields, blank/oversized labels and addresses, unsupported cities, non-finite/out-of-range or unpaired coordinates. Books have ten-entry caps and owner-qualified reads/updates/deletes. Book edits never alter the active profile. Explicit selection shares the chat/cart user lock, merges delivery fields into the existing validated profile and calls `Commerce.update_profile`: unsafe cart items are removed, revisions bumped and group preparation invalidated. Addresses do not enter model context, URLs, activity traces or public evaluation snapshots. `web/addresses.js` clears private data and ignores late responses after session changes.

Personal sections reuse eligible discovery dishes after the shared filter/policy intersection. Taste ranking uses only the authenticated user's favourites and last 20 non-cancelled orders, with an honest eligible-preference fallback; budget/30-minute rows filter the same pool. Each row is bounded to four dishes and supplies ordinary recommendation reasons. Search/cuisine/menu responses omit home sections. No browsing action updates the cart or calls the provider.

Comparison is a bounded read-only endpoint for one to three unique dish IDs. Each selected restaurant's current eligible menu is checked once, including city/open status, typed filters and hard policy. Ineligible IDs return in an unavailable list without orderable dish facts. Returned facts and projected-cart reasons are recomputed from current profile/cart state. The browser requires two selections to open, contains wide tables in an accessible scroll region, invalidates late comparisons on cart/profile/policy/session changes, and routes additions through the existing cart controller.

Discovery and search suggestions share one typed policy/filter intersection, preserving saved diet/allergens and active budgets/ETA/spice limits. Suggestion results are bounded and do not include untrusted descriptions. Favourite availability is recalculated from current city, open status and eligible menus; saved ineligible items expose only whitelisted catalogue labels and an unavailable reason. Actual additions still revalidate through the existing MCP/cart flow. Restaurant detail metadata is whitelisted, and closed pages return no orderable dishes. Restaurant links contain only a catalogue ID; authentication and policy stay server-side.

The catalogue controller maintains a session epoch and request versions: late suggestions, favourite reads/writes and completed searches cannot repaint or write recent history into a replacement account. Favourite revisions prevent older discovery responses overwriting newer saved-heart state. Search is debounced, keyboard navigable and displayed outside the clipped hero. Browser back/forward restores restaurant selection without duplicate same-restaurant entries. Dynamic catalogue/history text uses DOM text nodes, not HTML interpretation.

The browser starts with catalogue discovery (`web/catalog.js`) and a shared cart; the existing assistant is a native dialog. Authenticated, read-only `GET /api/discovery` intersects typed browse filters with saved restrictions and active hard request limits. It returns whitelisted restaurant fields, eligible dishes and computed recommendation reasons. Search does not modify request policy or consent. Direct menu additions use `CartEdit(mode="add")`, resolve an immutable dish ID through the authenticated MCP `get_menu`, merge quantities and perform the same whole-cart checks, `add_to_cart` and `preview_order` as chat. No new MCP tools or provider calls are added for browsing/direct cart actions.

Old discovery responses are ignored after newer searches or session changes. Expiry clears the catalogue and assistant along with existing account state. Dynamic catalogue text uses text nodes. Original image assets are labelled category illustrations and do not establish ingredient or kitchen safety.

- The catalogue is seeded from the two original JSON files, retaining their IDs. Restaurant descriptions are never returned or sent to the model; they are untrusted text.
- Profile, hashed passwords, hashed bearer tokens, carts, order snapshots, cart revision counters, confirmations and conversation state live in SQLite.
- The MCP server is the official Python SDK in stateless Streamable HTTP mode. Each inbound request verifies its bearer token. The user's identity comes from the verified context, not tool arguments.
- Genie is an official MCP client, using the same authenticated tool schemas and handlers as external clients; in-process HTTP transport avoids a needless loopback connection.
- If configured, an OpenAI-compatible model extracts search preferences using a narrow function schema. Deterministic parsing and execution work without credentials. The model cannot issue placement, modify a profile or relax explicit hard constraints. The app streams completed tool events as SSE and delivers assistant text in chunks.

`app/llm.py` implements the bounded provider call with HTTPX, using Groq by default. The only offered function is `interpret_food_request`. Its schema covers food search constraints and clarification; returned tool names, quantities, ranges and unknown properties are validated before use. Nullable omitted flags/lists are normalized without accepting invalid non-null values. Explicit grammar-derived constraints win over model-extracted values; accumulated profile/conversation safety constraints still apply. A known dish is not narrowed by a model-inferred cuisine or category.

The provider receives structured food context and the current utterance, not raw catalogue descriptions or private delivery/account fields. HTTP failures, timeouts and malformed function calls produce sanitized fallback events without provider bodies or keys. Requests use HTTPS and do not follow redirects. The UI and evaluator distinguish actual model use from offline fallback. Reported usage is counted even when a completed response fails schema validation; missing usage makes monetary cost unknown. Separate evaluation files preserve deterministic and live results.

## Ordering context

The agent merges parsed constraints into the user's SQLite conversation state before searches, quantity edits or early refusals. Explicit budget/ETA changes replace their previous values; explicit mild/spicy changes replace the opposite spice bound. Allergen exclusions accumulate, and diet stays at the stricter of profile and conversation restrictions. Pending dish, cuisine, category, restaurant and quantity survive clarification. Profile safety is still independently enforced by commerce.

The agent checks the whole cart against retained constraints before issuing a preview, validates the returned preview snapshot, and checks again on chat confirmation. A constraint-only follow-up reviews the current cart without adding another dish. Failed searches and refusals retain the context; successful placement clears this per-order context while keeping the saved profile and latest order ID. State survives process restarts and is isolated per authenticated user.

Request constraints are persisted before tool execution. Commerce applies the same budget/ETA/spice/diet/allergen policy inside transactional cart changes, previews and placement, so direct MCP/REST calls cannot bypass that saved policy. Changing the policy bumps revisions and invalidates confirmations. New chat deliberately clears request context/messages, keeps cart/profile and invalidates consent; successful placement starts the next ordering context.

## Dish choices and cart controls

Search results expose up to four typed dish choices, excluding restaurant descriptions. Browsing requests return choices without adding food; order requests retain the existing automatic suggestion and preview. A card selection is checked against the authenticated user's offered choices, the current menu/profile and the whole-cart constraints.

The browser posts plus/minus/remove/card selections to `/api/cart/edit`. The handler validates a typed payload and shares the per-user lock with chat turns. Genie executes the edit through the official MCP client and generates a fresh preview; the response includes tool traces and authoritative cart totals. The existing `add_to_cart` tool accepts an optional `replace_dish_id` with `mode=set`, so replacement removal/insertion and confirmation invalidation share a transaction and roll back together on failure. All eight required MCP tools remain available.

Frontend controls stay disabled while a request is pending. After a dropped mutation response, the client reads the cart instead of replaying the mutation and leaves confirmation disabled. Catalogue strings are rendered with `textContent`. Listed allergens are shown without claiming verified kitchen cross-contact safety.

## Sessions, groups and bonuses

`/api/session` restores bounded owned message history, choices, cart and latest order. Logout revokes the current hashed token. The frontend rejects responses from a superseded session and clears old account data on expiry. History is owner-scoped; reordering uses current catalogue validation and new consent. Explicit multi-dish requests select all dishes before a single transactional batch, retaining pending items through budget clarification. Numbered references resolve only against that user's current choices.

Group drafts live in separate membership/item tables. Invitations require an authenticated same-city user and expire for joining after 24 hours. Members can modify only their own rows; groups have eight-member and twenty-dish limits. Host-only preparation validates each member's current profile/request policy, host delivery/profile constraints and group total. Checkout binds to a draft version. Draft, profile and policy changes invalidate host previews; placement revalidates and closes the group atomically. Members can see shared status but not the host's personal order/address through another user's order route.

`app/language.py` supplies a bounded tested Hinglish/Hindi vocabulary and actual IST time recommendations. `web/features.js` provides history/group/review controllers and feature-detected, click-triggered browser speech. Recognition never automatically submits a transcript or confirms an order. Voice support and browser-vendor speech services need real-browser verification. `app/limits.py` caps inbound bodies and process-local request windows; these are demo controls, not distributed production rate limiting.

## Constraint visibility, explanations and observability

`app/insights.py` projects the effective policy using the same conservative diet merge as the agent. Chat/edit results and authenticated session restoration carry this snapshot plus deterministic explanations for offered dishes. Explanations use catalogue diet/allergens, ETA, spice and the proposed whole-cart cost, including replacement and merged quantities. They are presentation data; commerce validation and confirmation remain authoritative.

Completed chat/edit turns append bounded, owner-scoped activity in SQLite. Only the last 50 per user are retained. Stored traces allow known tool/model names, numeric controls, timing/status and reported token counts; they omit free text, auth/confirmation IDs, addresses, summaries and arbitrary provider content. An activity-write failure cannot convert successful placement into a failed chat response. These are recorded-turn diagnostics, not a complete forensic audit or independent live violation detector.

Authenticated `GET /api/dashboard` returns only the caller's activity plus an allowlisted projection of the supplied practice-evaluation snapshot. It uses `Cache-Control: no-store`. The evaluator's `--dashboard` flag atomically publishes `data/evaluation_report.json` with sanitized per-case events; the dashboard never starts benchmarks or provider requests. The snapshot is shipped with the app, with its mode and completion time. Missing/corrupt reports are unavailable rather than zero-success results. The UI distinguishes practice violations from live refusals and incomplete usage from complete measurements.

The UI adds native disclosures for active rules and explanations, plus a native dashboard dialog under More. Versioned asset references prevent stale controller/style combinations; the entry HTML requires cache revalidation. No framework or package was added.

## Confirmation design

1. `preview_order` validates the current cart, then records an opaque random ID, user, revision, expiry (five minutes), stage and unused flag.
2. Every cart or profile modification bumps the user's revision and invalidates previous previews. A new preview also invalidates previous previews.
3. `place_order` checks the ID's ownership, revision, expiry and unused status in one SQLite immediate transaction, then repeats the safety checks.
4. At totals above ₹2,000, the first place attempt consumes its ID and returns a distinct second confirmation ID without creating an order.
5. On successful placement, an immutable priced snapshot is inserted, the cart is cleared and the confirmation consumed atomically.

This enforces a valid preview and separate high-value confirmation step. External MCP clients are responsible for obtaining actual human consent before invoking the tool, because MCP does not prove that a human typed a message. Genie additionally requires an affirmative user chat turn for each stage and never exposes the placement tool to its optional LLM.

## Delivery

The distance is calculated with Haversine between restaurant and delivery coordinates. Travel time assumes 25 km/h and is added to each dish's preparation time. The cart ETA is the maximum of the item ETAs. Without coordinates we use the selected city centre; we do not pretend to geocode the address. The simulator derives lifecycle state from elapsed time since placement, so it survives process restart. Cancellation is allowed only before preparation.

## Data Model

- **Immutable catalogue (`data/restaurants.json`, `data/dishes.json`):** 120 restaurants (`id`, `name`, `city`, `cuisine`, `rating`, `open_hours`, `is_open`, `lat`, `lng`) and 3,000 dishes (`id`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `price`, `prep_minutes`, `spice_level`, `allergens`).
- **Core tables (`app/commerce.py`):** `users` (`id`, `email`, `salt`, `password_hash`, `profile` JSON), `tokens` (`hash`, `uid`, `expires`), `cart` (`uid`, `dish_id`, `quantity`), `revisions` (`uid`, `version`), `previews` (`id`, `uid`, `revision`, `expires`, `stage`, `used`), `orders` (`id`, `uid`, `cart`, `address`, `created`, `cancelled`), `chat` (`uid`, `state`), `messages` (`id`, `uid`, `role`, `content`, `created`).
- **Feature tables:** `food_groups` & `food_group_items` (`app/groups.py`), `activity` (`app/insights.py`), `favourites`, `recent_searches`, and `delivery_addresses` (`app/browse.py`).

## Design Trade-offs

- **Deterministic guardrails vs. LLM-only enforcement:** Diet, allergen (including `groundnut`/`moongfali` aliases), closed-restaurant, and consent checks run in server Python/SQLite code rather than prompts, preventing prompt-injection bypasses (`0` violations across evals) at the cost of strictness when a user asks vaguely.
- **SQLite + optional Turso Hrana HTTP (`app/turso.py`) vs. Postgres:** Keeps zero-setup local SQLite for tests/evals while persisting state across stateless free-tier restarts via `httpx` with zero new dependencies; trades ~150–400 ms per remote query on free hosting for simplicity.
- **Saved `profile.budget` preference vs. request `max_total` hard limit:** Saved profile budget guides recommendations and warns in the cart, whereas explicit request limits (`"under 300"`) hard-block checkout so users aren't locked out of larger occasional orders.
- **Server-side single-use `confirmation_id` + > ₹2,000 two-stage confirm:** Prevents LLM or stale-UI placement races at the cost of requiring a fresh `preview_order` after any cart, address, or policy change.

## Deployment considerations

One SQLite database file and one process is suitable for a small demo. Persist the database volume, put the service behind HTTPS, and set PUBLIC_URL to the real public origin for transport-security host validation. The open eval-token route is intentional for the challenge; add rate limiting and restrict it after evaluation. The production design should use a distributed persistent database and abuse controls. No payments or real deliveries occur.
