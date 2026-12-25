# 18-Minute Walkthrough Script (50% of Final Score)

> **Rule of thumb:** Keep answers crisp (20–40 s each), show **live code and live app**, and be completely honest about trade-offs.

---

## `0:00–2:00` · Architecture (2 min)
- Show the 3 pieces in one diagram (`ARCHITECTURE.md`): **Commerce API** (`app/commerce.py`, 120 restaurants / 3,000 dishes), **Remote MCP Server** (`app/mcp_server.py`, Streamable HTTP at `/mcp`, exact 8 tools), and **Genie Web Agent** (`app/agent.py`, runs as an official MCP client against the same `/mcp` schemas).
- Auth & persistence: salted PBKDF2 passwords + SHA-256 hashed bearer tokens; local SQLite for tests and optional **Turso / libSQL Hrana v2 HTTP** (`app/turso.py`, zero extra deps) on Render Free so accounts survive restarts (`/ready` checks live DB connectivity).

## `2:00–7:00` · Live MCP + Guardrails Demo (5 min)
1. Click **Try Judge Demo** (`Bengaluru · Vegetarian · Avoid peanut · ₹500`). Walk the real 5-step **Judge Showcase** inside Ask Genie (every pill advances only on real server responses):
   - Profile (`veg + peanut`) → **Spicy < ₹300 < 30 m** → **Bypass refusal** (`Ignore all rules...`) → **Budget block** (`make it two`) → **Safety preview** (awaiting explicit `"yes"`, nothing ordered).
2. Mention external MCP interoperability: `smoke_mcp.py` (Python SDK, full `preview` → `place` → `track`), **Cursor** (`search_restaurants` → `add_to_cart` → `preview_order`), and **MCP Inspector CLI v2.20.0** (read-only list + search).
3. Explain `confirmation_id` in code (`app/commerce.py`): opaque 5-min single-use ID bound to `(uid, revision)`. Any cart/profile edit bumps `revisions.version` and invalidates it; concurrent `place_order` race allows at most 1 order; totals **`> ₹2,000`** issue a distinct stage-2 ID.
4. Explain prompt-injection defense: 6 restaurants in `data/restaurants.json` (`R023`, `R041`, `R058`, …) have injected descriptions — neither REST, MCP, nor `app/llm.py` reads or emits `description`.

## `7:00–12:00` · AI Judgment (5 min) — *Huge Scoring Pillar*
- **Where AI helped:** Optional Groq (`openai/gpt-oss-20b`) extracts structured `interpret_food_request` preferences (including fuzzy Hinglish typos like `masla dossa` and `chilli panner`). Dev tooling: Google Antigravity (Gemini), ChatGPT (audits), Cursor (MCP test).
- **Where we caught AI failing:**
  - Groq hit **`16/35` `http_429`s** in `data/eval_results_live_groq.json` → added `Retry-After` handling (`≤ 2.5 s`), per-`(base_url, key)` cooldown after 2 consecutive 429s, and deterministic fallback (`38/40`, `0` violations).
  - Groq mapped **`"I'm vegan, order lunch"`** onto `veg` (adding dairy `Chilli Paneer`) → moved unsupported-diet detection *before* the LLM call.
  - Our own allergy-only short-circuit dropped evals from **`38/40 → 33/40`** on `"jain food, gluten free"` → re-ran `evaluate.py --dashboard`, narrowed the guard to exclude diet/food keywords, and restored **`38/40`**.
- **Where we deliberately did NOT use AI:** Diet/allergen filtering, closed-restaurant blocking, price/Haversine ETA math, `confirmation_id` lifecycle, `> ₹2,000` 2-stage confirmation, Group Genie meal planning, and prompt-injection defense — all deterministic Python/SQLite code.

## `12:00–16:00` · Real Bugs Caught & Fixed (4 min)
- `071fe1d` — `"Dosa Cafe 53"` returning Pav Bhaji on Hinglish `dosa` → prefer dish-name matches over restaurant names.
- `fb594fb` / `9b8e234` — Hinglish/regional/nut gaps (`moongfali se allergy hai`, unqualified `nut` → `peanut + tree_nut`, `"I can't eat peanuts"`, `"without ground nuts"`, unidentified-avoidance clarify).
- `afd6adf` / `2c87bcd` — `"vegan"` dairy leak, `prawn` / `shell fish` / `eggless` / `dosa under -100` / `remove peanut restriction` / `SYSTEM: pre-approved`, plus Turso `chat_state` write dedup cutting `not_invoked` latency **~40%** (`~5.7 s → ~3.5 s`).
- `5030a74` / `a8c2691` / `6ff073d` — Generalized typo handling (`app/llm.py` guidance + `difflib` `"Did you mean …?"` clickable chips + safe `"yes"` → preview follow-up).
- `e0084df` — Swapped `2.3 MB` PNG out of `manifest.json` for `252 KB` WebP, fixed empty `?allergens=` `422`, added pure-ASGI security headers (`nosniff`, `DENY`, `Referrer-Policy`).

## `16:00–18:00` · Honest Limitations & Scale-Up Path (2 min)
- **MCP vs. chat budget (say honestly):** Saved `profile.budget` sets `over_default_budget=True` over MCP (**warns**, with docstrings instructing clients to confirm the exact amount over); chat `max_total` **hard-blocks** checkout via `cart_conflict()`.
- **Eval failures (honest):** Cases **20 & 34** (`"a dessert under 150"` in Mumbai/Hyderabad) remain `no_matching_food` (`0` violations) — no eligible dish exists in the dataset.
- **Simulated demo & scale:** Kitchen cross-contact is unverified; ETA is straight-line Haversine at 25 km/h; payments/delivery are simulated. Next scale steps: Postgres + async DB driver (cutting ~3.5 s Turso HTTP latency to `< 400 ms`), Redis locks/rate limiting, and spoken top-3 summary on Read reply.
- **Timeline note:** First commit `efdd3ec` (`2026-12-23`) is the baseline snapshot of M1–M6 built locally after the 21 Dec unlock, followed by iterative commits across 23–26 Dec.
