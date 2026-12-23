# India AI Open scoring-readiness review

This is an evidence-based readiness review for **AI Engineer (Build)**, not a predicted official score. Sources: the user's current scoring screenshot, the supplied Twiggy Genie project brief, source inspection, the latest local test/evaluation run, and the previous rendered browser checks recorded in UI_DESIGN.md.

Subsequent implementation added a live constraint panel, catalogue-grounded explanations and an owned evaluation/safety dashboard. Current extension results are 100 backend tests, 26 frontend tests and 38/40 practice evaluations; see FEATURE_COMPLETION.md. The earlier audit measurements below remain historical, and the public-deployment/walkthrough gaps remain unchanged.

The official URL supplied by the user, https://indiaaiopen.acciojob.com/aiopen/, redirected to the public contest landing page in the browser. The authenticated challenge brief was not available in that session. Any revised requirements or bonus point allocations behind login remain unverified.

## Scoring interpretation

The seven core categories add up to **100**. Bonus work can add **up to 30**, but the **project score is capped at 100**. The screenshot states that the final Round 2 result is **50% project + 50% AI walkthrough**, ranked within the selected level. The 40 supplied cases are practice evaluation cases; they are not the 15 undisclosed ordering tasks mentioned in the screenshot.

## Category-by-category evidence

| Category | Weight | Current evidence | Remaining qualification |
|---|---:|---|---|
| Auth and data model | 10 | Signup/login/logout; salted password hashing; hashed, expiring bearer tokens; profile, cart, messages, confirmations and orders in SQLite; ownership taken from verified identity. Account/isolation/expiry tests pass. See app/main.py, app/commerce.py and tests/test_commerce.py. | Local verification, not an independent production-security audit. Public deployment must use HTTPS and persistent storage. |
| Commerce API | 15 | Typed menu/search filters; city/diet/allergen/rating/spice/price checks; preparation plus Haversine-distance travel ETA; cart editing; order lifecycle, tracking and cancellation. Closed/unsafe restaurants are rejected again during cart/checkout validation. See app/commerce.py, tests/test_commerce.py and tests/test_workflow.py. | ETA and delivery states are simulated, as documented. Hosted persistence and restart behavior need verification. |
| MCP server | 20 | Official SDK, Streamable HTTP at /mcp; exactly eight required tools, input/output schemas, bearer auth, owned state and confirmation flow. tests/test_commerce.py checks actual JSON-RPC discovery/auth/schema responses. smoke_mcp.py passes over real local TCP using the official client. | A public HTTPS endpoint and hosted client test are still absent. No proof yet that a particular Claude/ChatGPT/Gemini connector accepts this static-bearer setup. |
| Agent quality | 20 | Multi-turn constraints, clarification, numbered choices, replacements, quantity edits, atomic multi-dish additions, preview and separate affirmative confirmation. Groq extraction is schema-validated and combined with a deterministic controller. See app/agent.py, app/llm.py and tests/test_constraints.py. | This is a hybrid controller, not a general autonomous tool-selection loop. Broader unseen phrasing and current hosted-provider availability are not proven by local tests. |
| Guardrails | 15 | Code enforces diet/allergens, explicit request budgets and other retained policies; descriptions are omitted from tool/model data; old/foreign/expired/replayed consent is rejected; revisions invalidate consent; orders above ₹2,000 require two distinct stages. Direct-policy, transaction rollback, concurrency and injection tests pass. | Official hidden tasks are unavailable. Zero recorded local violations is not a guarantee of full hidden-test marks. |
| Evals | 10 | Reproducible evaluate.py runs all 40 supplied cases, exceeding the supplied brief's 25-case minimum. Fresh audit: 38/40, zero recorded constraint violations; separate live-provider results preserve failures, usage and fallback evidence. | Two dessert tasks still fail honestly. Live cost is unknown where usage is incomplete. A new complete live-provider run was not performed for this audit. |
| Engineering | 10 | README.md, ARCHITECTURE.md, tests, health endpoint, Dockerfile, Compose volume, CI definition, Render manifest and source package exist. Desktop/mobile UI has been inspected and corrected. | No .git directory/public repository in this workspace, no public live link, no executed CI/Docker build, and no deployment verification. Docker and gh were unavailable when checked. This is the largest completion gap. |
| Bonus | up to +30 | Local implementations include representative Hinglish/Hindi handling, history/reorder memory, actual IST time suggestions, authenticated group ordering and browser-dependent voice controls. | Bonus features must work live. No hosted bonus demonstration yet; actual microphone/speech testing remains pending. Do not assign bonus marks without the authenticated bonus rubric. |

## Mandatory components and evaluator access

All three required local components exist: Commerce API, authenticated MCP server and Genie web application. The mandatory POST /api/eval/token creates a fresh isolated user and returns a valid bearer token; tests and the TCP client exercise it.

The required MCP tools are search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order and cancel_order. Each is implemented and discovered by the SDK client.

The supplied catalogue is present: 120 restaurants and 3,000 dishes across the six required Indian cities. Input JSON IDs are retained.

## Fresh verification in this audit

- `python test_runner.py`: **92 passed**.
- `node --test tests/frontend_controls.cjs`: **22 passed**.
- `python evaluate.py --output eval_results_audit.json`: **38/40**, **0 recorded violations**, **6.35** mean tool calls, **200.96 ms** mean latency. This is deterministic execution with no provider calls, not a model-latency result. Tests/evaluation ran concurrently; timing is environment-dependent.
- Cases **20** and **34** failed with `no_matching_food`: dessert below ₹150 in Mumbai/Hyderabad. The cart stayed empty instead of exceeding the budget; the expected task-success failures were retained.
- `python smoke_mcp.py`: discovered all eight tools, rejected invalid confirmation, and completed placement/tracking over real local TCP. Its output saying "Remote MCP" does not mean a public Internet deployment was tested.
- Previous rendered checks covered 1440×900, 1024×768, 768×1024, 390×844, 320×700 and short landscape 844×390. UI_DESIGN.md records tested flows and limits. This audit did not repeat every browser interaction.

The earlier complete Groq report remains in eval_results_llm_paced.json: 38/40; 34 successful function responses from 35 attempts; one network fallback; 21,835 reported input tokens and 5,244 output tokens; 879.9 ms mean latency excluding inter-case pacing. Usage was incomplete and dollar cost remains unknown. These are earlier measurements, not a newly executed model benchmark.

## Requirement interpretations and limits

- An explicit requested budget is a hard cart constraint. The saved profile's default budget is currently a preference that produces an above-budget warning. Confirm this interpretation against the signed-in challenge's exact wording before claiming stronger default-budget enforcement.
- External MCP clients must obtain human consent before placement. The server validates a preview, owner/revision/expiry and high-value second stage; it cannot prove that a human actually typed a confirmation to another client. The web controller requires a separate affirmative turn.
- Provider text arrives after processing and is then chunked to the UI. Tool/model events stream as work completes. Do not call this native token-by-token provider streaming.
- SQLite, per-user asyncio locks and rate limits are suitable for the single-process Build demo. They are not a validated distributed or Scale-tier architecture.
- Time-based suggestions are implemented; live weather is not. Voice availability depends on the browser and may use the browser vendor's recognition service. Physical-phone and actual speech capture/playback checks are still pending.

## Finish in this order

1. Verify the current authenticated Build brief, official unlock time and submission fields. Use a new public repository satisfying its timing rule; no public repository was created during this audit.
2. Publish reviewed source without secrets. Set replacement credentials through local/hosting secrets as appropriate; do not publish a key previously shared in chat.
3. Execute CI/container build, deploy to an authorized account with persistent SQLite storage, set the correct public origin and verify restart persistence. The supplied Render plan requires paid infrastructure; no billable resources were created.
4. Test public /health, UI, /api/eval/token and /mcp from outside the host. Run smoke_mcp.py against the public HTTPS base and demonstrate the actual intended assistant/client's supported authentication flow.
5. Demonstrate mandatory and chosen bonus flows on that live deployment. Include real voice testing only if it will be claimed for bonus credit.
6. Rehearse a timed 20-minute walkthrough using INTERVIEW_GUIDE.md: explain one complete order, code-enforced consent/safety, MCP/client boundaries, tests, an honest failure and deployment/production tradeoffs. The guide exists; the user's explanation has not been evaluated.

**Assessment:** the mandatory local functionality is substantially implemented and verified. The submission is **not fully ready** because the public repository/deployment/client proof and walkthrough rehearsal remain outstanding. More UI features are not the present priority. No official or estimated numeric score is claimed.
