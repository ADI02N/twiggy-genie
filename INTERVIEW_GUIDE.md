# Twiggy Genie walkthrough and interview guide

## Two-minute introduction

Twiggy Genie is a simulated food marketplace that can be used from its chat interface or an authenticated MCP client. The same commerce service owns the catalogue, cart, request constraints, confirmations and order lifecycle. Groq interprets varied food preferences; deterministic code validates constraints and decides whether an action is allowed. The model cannot place an order by inventing a function name.

## Demonstration

1. Use a fresh Bengaluru demo profile, vegetarian, peanut exclusion, with a demo delivery address.
2. Ask `Show spicy choices under 300 within 30 minutes, no peanuts`. Compare real catalogue price/rating/ETA/allergen labels and inspect the tool trace.
3. Say `the second option`. Use the cart buttons and show that a quantity exceeding ₹300 is refused without changing the cart.
4. Read the structured order review. Confirm separately. Show the cleared cart and simulated tracking, then refresh to restore the conversation and latest order.
5. Open Orders, demonstrate eligible cancellation or reorder. Reorder uses current availability/prices and produces a fresh preview; it cannot reuse old consent.
6. Start New chat and demonstrate `two dosas and one rice under 2000`. If any requested dish cannot be matched, the whole addition is refused and the previous cart stays unchanged.
7. Demonstrate `do dosa 1000 ke andar bina moongfali` and `haan` only after a preview. Voice, if supported, merely fills a transcript until the user sends it.
8. For a group demo, use two independently authenticated sessions in the same city. Host creates a group and shares the invitation manually; members add their own safe dishes. Host prepares a group cart. A member's subsequent change invalidates the host's preview. Refresh group checkout and confirm separately.

Expand Current request to show the difference between a saved default and an explicit hard budget. Open Why this dish? and explain the projected whole-cart total, not just one dish price. In More → Evaluation & safety, inspect failed practice case 20 or 34, then a passing case's sanitized tool trace. Distinguish this public practice snapshot from the signed-in user's recorded live activity, and explain that safety stops are not measured violations and partial token usage is not a billing total.

## Questions and answers

**What is MCP?** A standard way for assistants to discover typed tools and call them. A restaurant's ordinary HTTP API is like its private ordering form; MCP is the standard counter that different assistants can understand.

**Server versus client?** The MCP server exposes and authenticates the eight tools. Genie uses the official MCP client to call those tools. An external compatible assistant can also call them with its own bearer token.

**Why not just call REST?** REST endpoints are still useful for the application. MCP adds discoverable input/output schemas and a standard assistant integration. Both paths share commerce validation, so bypassing the chat UI cannot bypass saved restrictions.

**Where is the AI?** Groq returns a bounded `interpret_food_request` function call. The result is validated with Pydantic and merged with persistent food context. Explicit parsed constraints take priority. HTTP/schema failures produce visible offline fallback. This is a hybrid controller, not an autonomous model loop executing arbitrary commerce functions.

**What is actually streamed?** Tool/model events are sent as processing completes. The final assistant text is currently chunked after processing; do not claim native token-by-token provider generation.

**Why confirmation IDs?** Words such as “yes” alone do not identify a cart. A confirmation is tied to the authenticated user, cart/policy revision, expiry, stage and unused flag. Cart/profile/policy changes invalidate it. SQLite transactions prevent two concurrent placement attempts from consuming the same ID twice. Above ₹2,000, the first consent produces a distinct second ID without an order.

**Does the backend prove human consent for an external assistant?** No. It enforces a valid preview and high-value second stage. External clients remain responsible for obtaining actual user consent. The web controller requires a separate affirmative turn.

**How are allergens and diet enforced?** The saved profile and active request constraints are checked in code. Search and menus filter candidates; transactional cart changes, previews and placement validate again. Diet/allergen restrictions accumulate conservatively in a conversation. Real kitchen cross-contact is not verifiable from this dataset.

**Prompt injection?** Restaurant descriptions are excluded from typed agent-facing results and model input. Catalogue names are rendered as text. Unknown model function names or invalid argument schemas are rejected. The model never receives the placement function.

**Clarify versus act?** A missing numbered choice, unclear quantity target, unsupported restriction, or unavailable constrained request gets clarification. Browsing returns choices without cart mutations. All dishes in an explicit multi-dish request must match before one atomic batch addition.

**Why SQLite?** It is a small, inspectable, transactional database suitable for this single-process demo. Persistent storage is mandatory in deployment. Many simultaneous writers and multiple application replicas need a shared database, distributed coordination, and production abuse controls. Current locks and rate limits are process-local.

**How do group orders stay safe?** Membership is authenticated. Each member edits only their own draft rows. Draft validation checks the host's delivery profile, each member's current restrictions and the group budget. Host-only preparation binds the cart to a draft version. Edits invalidate previews; placement checks the draft again and closes the group atomically.

**One failure and improvement?** The original interpreter confused “under 30 minutes” with ₹30 and lost restrictions after failed searches. Unit-aware parsing and durable policy validation fixed these. A real Groq run also exposed null optional fields causing function validation errors; nullable defaults were normalized without accepting invalid values. Two dessert requests below ₹150 remain genuine dataset-limited failures.

## Honest evidence

Use FEATURE_COMPLETION.md and SCORECARD_REVIEW.md for the current local results and scoring gaps. LLM_VERIFICATION.md records the earlier complete real Groq run, including fallback and incomplete cost data. Do not present deterministic latency as model latency or previous measurements as a new run. Local rendered browser checks are recorded in UI_DESIGN.md. A public MCP URL, hosted assistant interoperability, physical-device behavior and actual microphone capture/playback still need their own verification.
