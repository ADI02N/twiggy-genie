# Twiggy Genie interface redesign

## Swiggy/Zomato UX upgrades & Leaflet maps (`?v=super-2`)

Added `web/super.css` and `web/maps.js` with vendored **Leaflet 1.9.4** (BSD-2): inline `− 1 +` card steppers, 7 one-tap quick filter pills, visual Group Genie builder (`#groupBuilderDialog`), FSSAI-style square-dot diet badges + 5-dot spice meter, sticky menu bar, `⌘K`/`/` search shortcut, View Transitions, same-restaurant cart pairings, real IST hours pill, address pin-picker map, and simulated straight-line tracking mini-map. Fixed onboarding floating-pill visibility and hero `"Illustrative serving"` margin.

Browser verification (`?v=super-1`, `http://127.0.0.1:8014`, Non-veg Bengaluru demo, `1440×900` & `390×844`) passed with **0 console errors, 0 warnings, and 0 Leaflet/OSM errors** ([recording_7.mp4](file:///C:/Users/ADITYA/.gemini/antigravity/brain/1773ce92-8da2-4fdf-839d-9b58784001a5/recording_7.mp4)). Fixed two items caught in that pass (`?v=super-2`): `mountCarousel` now checks `root.parentElement || root.parentNode` to prevent duplicate Embla arrows on re-render, and `#groupBuilderForm` locks seat count to visible rows with a `wheel` blur guard + side-by-side buttons. The tiny `?v=super-2` browser re-check hit a subagent quota `429` and remains pending manual confirmation.

## Premium redesign, 46 dish images and Group Genie (`feat/premium-redesign`)

- **Phase 1 audit** caught the Chromium mirrored `dialog::backdrop` artifact, 39/46 dish-type image mismatches (2,539 / 3,000 dishes), duplicate `All food`/`Street Food` circles, repeated home carousel dishes, thick OS scrollbars, inconsistent dialog typography/CTAs/Refresh buttons, tracking + empty-cart clutter, and mobile `Sort by` clipping.
- **Phase 2 vendored MIT libs (`web/assets/vendor/`):** Open Props `v1.7.23`, Embla Carousel `v8.6.0`, AutoAnimate `v0.11.0`. Skipped full Lucide UMD (~97 kB gzip) and GSAP (non-MIT license).
- **Phase 3 images:** Generated 8 uniform editorial 3×2 grids, sliced to **46 exact dish WebP files + 2 category tiles** (480×480, lazy-loaded, 1.6 MB total), verified via `dish_contact_sheet.png` and `web/assets/dish-contact-sheet.html`; documented in `web/assets/DISH_ASSETS.md`.
- **Phase 4 polish (`web/premium.css`, `?v=premium-1`):** Clean scrim backdrop, Embla carousels with circular arrows, contextual skeletons, deduplicated home sections, strong primary Add CTA and balanced secondary actions in Dish details, inline Refresh buttons, terracotta `FAILED` badge in dashboard, tracking de-clutter, inline `Refresh order preview`, restored quick prompts on `New chat`, desktop floating pill hidden on home, and fixed mobile `Sort by`.
- **Phase 5 Group Genie (`app/group_genie.py`):** Renders `.group-plan-card` in Genie with single-restaurant selection, per-person diet/allergen/spice reasons, hard budget check, and explicit `Add group plan to cart` action.
- **Final browser verification (`http://127.0.0.1:8013`, Non-veg Bengaluru demo):** **Passed** at `1440×900` and `390×844` with **0 console errors, 0 warnings, and 69/69 HTTP 200/304**. Minor non-blocking notes: floating pill shows briefly behind the pre-login onboarding scrim, `"Illustrative serving"` hero caption sits close to the bottom divider line, and lazy-loaded `<img>` tags can optionally carry explicit layout dimensions in CSS.

## Context-aware Genie, helpful empty results and improved cart

Added **Ask Genie about this dish** actions on dish cards/details and **Ask Genie about this restaurant** on restaurant pages, opening `#assistantDialog` with a clearable `#assistantContext` chip displaying revalidated facts, current cart context and stale/ineligible warnings. Added structured `#homeEmptyState` / `#menuEmptyState` cards explaining verified causes, optional-filter adjustments (preserving all hard rules), active-limit notes, eligible alternatives and Ask Genie actions while keeping HTTP error/Retry states separate. Upgraded the shared desktop/mobile cart with restaurant group headers/subtotals/ETAs, `#cartBudgetBar` (explicit hard budget vs. saved default preference), `#cartConflicts` with explicit atomic replacement actions, and the simulated longest-restaurant ETA note. Static assets bumped to `context-1`.

Validation: **127 backend and 50 frontend tests**, JS syntax checks, TCP MCP smoke (isolated server) and deterministic evaluation (**38/40**, 0 recorded violations, 366.99 ms mean latency) passed. Isolated browser verification (`?v=context-2`, Bengaluru Vegetarian ₹500 demo) **passed** at 1440×900, 1024×768, 390×844, and 320×700 with zero console errors and no observed horizontal scrollbars (`evaluate_script` was blocked by policy, so overflow was checked visually). Issues caught and fixed during verification:
- Added `all_optional` (`Reset optional browse filters`) adjustment button when multiple optional browse filters jointly leave zero matches while preserving saved/hard rules.
- Styled `#cartBudgetBar.is-over` with a warm over-budget tint, increased spacing above restaurant groups, and updated `#cartNote` when cart conflicts block confirmation.
- Fixed `320×700` horizontal overflow and floating cart multi-line wrapping (`overflow-x: clip`, tighter 320 px widths/sizes), and added an inline SVG favicon to eliminate `favicon.ico` 404.
- Minor remaining `320×700` polish: floating cart button text slightly ellipsizes (`"Your meal · 2..."`) beside `₹433`, `"Order with Genie"` wraps onto two lines, and the long context placeholder inside `#messageInput` shows a small internal scrollbar. Static assets bumped to `context-2`.

## Personalised sections, delivery spots and comparison

Ponytail implementation reuses the existing editorial type, food-category art, cards, native dialogs and ordering controller. Home sections explain whether picks follow eligible preferences or cuisines from owned favourites/order history; budget and short-ETA rows remain grounded in actual eligible menus. Horizontal card rows contain their own scrolling on phones. Comparison toggles update in place to preserve focus/row position; a selected-count tray stays below the sticky desktop header and at the top of the scroll area on phones.

The delivery-city control and More menu open a private address book with visible labels, current-address status and 44 px actions. Saving an entry and using it have distinct results; the dialog explains city-related cart removal and checkout reset. Optional coordinate pairs have visible ETA fallback guidance. The comparison table uses native column/row headers and a labelled keyboard-focusable scroll region, with actual prices, ratings, ETA, food labels, allergens and projected one-more-portion totals. Its Add actions use the original MCP cart flow.

Validation: **121 backend and 46 frontend tests**, JavaScript syntax checks and TCP MCP smoke passed. Isolated demo browser checks covered 1440×900, 1024×768, 768×1024, 390×844 and 320×700. Verified a favourite changing the home row after reload, saved-address persistence/edit/selection, old confirmation invalidation, current comparison totals, keyboard/touch controls, comparison additions, mobile order review and simulated placement to the saved address. No measured page overflow or recorded console warnings/errors. Fixed the desktop comparison tray being covered by the header and increased address action touch sizes. Physical phones, microphone/OS settings, geocoding and a new full live-provider/official evaluation were not tested.

## Restaurant pages, smart search and favourites

Built on the existing FoodRush/Masala Medley visual direction using Ponytail's smallest complete scope. The restaurant page pairs an illustrative cuisine banner with real whitelisted metadata, save action, opening hours and eligible price/ETA facts. Local menu search and dish-name-based food groups keep the eligible menu usable; dish details retain catalogue allergens, price/ETA, reasons, heart and the shared MCP-backed Add action. Category artwork now follows the dish family where possible rather than only its restaurant's cuisine, and remains explicitly illustrative. Native detail/favourites dialogs have accessible close actions and sticky headers.

The homepage search uses a fixed dropdown so it is not clipped by the hero. It offers typed restaurant/dish options, arrow-key/Enter selection, Escape dismissal and an eight-entry private recent list with a clear action. Focus scrolling and resize do not cancel a pending lookup; scrolling an open popup dismisses it. Saving history occurs only on completed searches/selection, not on typing. Hearts use the existing original SVG system, with a versioned sprite URL so an earlier cached sprite cannot hide the new icon.

Favourites open from the browse tabs or More menu and show unavailable saved items with removal still enabled. Account changes clear private UI state and invalidate pending work. Favourite navigation resets optional browse filters but keeps hard food rules. Link reload and browser back/forward work without duplicate same-restaurant history entries. The original cart, Genie, voice, group/history/dashboard and finite tracking animations remain connected.

Validation: **117 backend / 41 frontend tests passed**, plus the TCP MCP smoke flow and the 40-case deterministic evaluation (38 successes, zero recorded constraint violations). Browser checks in an isolated demo covered 1440×900, 1024×768, 390×844 and 320×700 with no measured horizontal overflow or recorded console warnings/errors. Verified actual suggestions, keyboard selection, recent-list clearing, page links/reload/back/forward, menu groups/search, hearts and persistence, unavailable favourite removal after a new dairy restriction, cart conflict recovery and simulated placement from dish details. Actual microphone/audio, OS reduced-motion switching and a full live-model evaluation were not rerun for this update.

## FoodRush + Masala Medley direction

The user approved references 1 and 3 from `design-references/VISUAL_SHORTLIST.md`. FoodRush informed the broad food/search composition and responsive marketplace hierarchy; Masala Medley informed editorial typography and Indian food styling. Original illustration and line art provide Twiggy's own identity. No reference-site photos, logos, promotional claims or application code were imported.

Design tokens: white `#FFFFFF`, ink `#35231F`, tomato `#B93825`, burgundy headline `#5B271F`, leaf `#28553E`, blush `#FCEEE8`, border `#E9E3DC`. Libre Baskerville is reserved for the hero and major discovery/menu headings; DM Sans serves the interface and item details. Both fonts are locally served with their SIL OFL notices. This follows the approved Indian editorial direction rather than the generic palette/font suggestions from the skill's search output.

The hero spans the desktop grid above preferences and the discovery/cart columns. An original transparent thali cutout balances the headline; original spice line art stays subtle. Larger cuisine circles and more readable restaurant/dish cards retain actual catalogue facts. Menus hide the hero and cuisine strip. On phones the composition crops decorative imagery without covering text; persistent Genie/cart actions remain available. Hero search and cuisine choices reveal completed results, with failures retaining the error/retry path. Existing catalogues, filters, cart, confirmations and authenticated tools are unchanged.

The existing `market.css` was replaced instead of adding another theme stylesheet. `polish.css` continues to own the previously implemented cart, custom filter and animation details. Status animations remain finite and gated by motion preferences; the new hero is static. [EDITORIAL_ASSETS.md](web/assets/EDITORIAL_ASSETS.md) records the original image prompt, built-in generator mode, vector artwork and font sources/licenses.

Verification: 109 backend tests and 33 frontend tests pass. New coverage checks that hero search reveals fresh results without a cart mutation, and failed searches do not trigger result scrolling. Isolated browser checks covered 1440×900, 1024×768, 768×1024, 390×844 and 320×700, with no measured horizontal overflow. Checked search, menus, add/increase/decrease, fresh previews, Genie quantity edits, retained budget/ETA/diet/allergens, broader custom filters remaining constrained, simulated confirmation, live tracking and pause/resume. Voice controls remain available; actual microphone and OS motion-preference toggling were not exercised. No browser console warnings/errors were recorded. New asset versions prevent the previous stylesheet being reused from browser cache.

## Cart, filters and order motion update

Implemented the user's saved animation/icon/cart/filter ideas using Ponytail, UI/UX Pro Max, SVG Animation, Micro-interaction and Accessible Animation. The supplied Swiggy screenshots informed pill-shaped browse controls and clearer item hierarchy. Their assets, city coverage, promotions, QR codes and dineout services were not imported.

The existing palette and local typefaces remain: white `#FFFFFF`, ink `#232B27`, orange `#C9431B`, apricot `#FFF0E6`, green `#276345` and neutral `#F3F5F2`. A shared desktop/mobile cart uses larger touch controls, legible item/allergen details, a compact tracking region and distinct total/review sections. The filter dialog uses two columns on larger screens and one at 320 px, with visible labels, native number constraints, inline range errors and an accessible close action. Exact values synchronize with the quick filters and applied chips; additional filters intersect existing server rules. No browse action changes checkout consent.

An original genie SVG identifies the assistant; microphone and speaker SVGs identify optional voice actions. Recognition updates the text/accessible label without removing the microphone icon. Typed input and transcript review remain available.

Static inline SVG scenes change only when actual SSE status changes. CSS gives placed/delivered checks a draw-on, accepted a short pulse, preparation rising steam and delivery a short bike ride. No loop exceeds 4.5 seconds; a pause button stops the current scene's animation. Positive `prefers-reduced-motion: no-preference` gating leaves a fully readable static scene otherwise. Motion does not control order progression. Authentication expiry clears tracking and custom-filter state, and an aborted tracking stream cannot repaint a later session.

Validation: 109 backend tests, 32 frontend tests, JavaScript syntax checks and the TCP MCP smoke flow pass. Rendered checks used an isolated Pune demo at 1440×900, 1024×768, 390×844 and 320×700, with no measured horizontal overflow. Verified custom exact values, invalid spice bounds, selected exclusions, quantity/review/placement, accepted/preparing/delivery scenes, pause/resume and Genie/voice icons. The bike had the expected 4.5-second CSS animation and paused state. No browser console warnings/errors were recorded. OS-level reduced-motion emulation and physical microphone/audio were not available in this pass; those remain unverified rather than claimed as exercised.

## Marketplace update

The current home is a food marketplace: compact food/search hero, horizontal cuisine categories, price/ETA/rating filters, restaurant cards and a dish view. Restaurant menus use compact text-first rows so real dish details take priority over repeated category images. Genie is available through **Ask Genie**, retaining the original conversation, request panel, choices, traces and voice controls in a native dialog. **Review cart** links the assistant to the shared cart. The desktop cart stays visible; phone layouts keep separate Genie and cart buttons.

The white/orange/green palette, local fonts and vanilla stack remain. Original imagegen category imagery replaces the initial meal illustration on the home; labels distinguish it from catalogue photography. [FOOD_ASSET.md](web/assets/FOOD_ASSET.md) records the built-in generator mode, saved asset and exact prompt. No Swiggy/Zomato code, assets or branding were copied. Ponytail remains a development workflow, not a runtime library.

Verification for this update: 108 backend and 29 frontend tests passed, including direct additions, policy enforcement, stale discovery responses, session clearing and generic model-extracted browsing words. In an isolated browser demo, inspected 1440×900 and 1024×768 desktops and 390×844 and 320×700 phones; no measured horizontal overflow. Checked menus, direct addition, review, one simulated order, quantity-budget refusal, removal and the Genie dialog. A fresh live Groq browsing request returned choices with the remembered limits. This is a focused browser check, not a full accessibility audit or a physical-device/microphone test. Earlier redesign notes below describe the previous interface and its historical verification.

## Direction and scope

Food discovery with a conversational ordering assistant. The reference patterns in [UI_RESEARCH.md](UI_RESEARCH.md) informed the discovery shortcuts, restrained controls, persistent cart and explicit review. No third-party application code, photos, fonts or icon assets were copied. The original vanilla HTML/CSS/JavaScript stack and API contracts remain in place. Ponytail guided the implementation scope and regression review; it is a development skill, not an application dependency.

The initial generic assistant shell was replaced with a meal illustration, actual food prompts and a two-column discovery/cart layout. The visual emphasis belongs to food and the next ordering action. Tool activity remains expandable in the conversation. Dietary, budget and allergen preferences remain visible, including on mobile.

## Design plan

- Palette: white `#FFFFFF`, neutral `#F3F5F2`, ink `#232B27`, orange `#C9431B`, apricot `#FFF0E6`, green `#276345`. Orange marks request/confirmation actions; green identifies food preferences and dietary information. Dietary labels also use words and markers, so color is not the only signal.
- Typography: locally available Bahnschrift, with Trebuchet MS as the display fallback; Segoe UI/Arial for body text and controls. No font download is required. Headings are left aligned with compact spacing; supporting copy stays quieter.
- Layout: delivery/account header, visible preference strip, discovery/conversation area and a persistent desktop cart. Mobile keeps the request composer in view and opens the full cart/review in a native dialog from its fixed summary button. Short landscape screens allow document scrolling. Voice and language controls use a native expandable disclosure.
- Principles: give dishes and prices priority; keep one clear confirmation action; use original illustrative food art without implying it is a restaurant photograph; keep secondary tools accessible without filling the main interface with controls.

```text
Brand       Delivery city               Orders / Group / Profile
Diet / allergen / budget preferences                 Edit
---------------------------------------------------------------
Discovery + conversation                 Your meal
Meal illustration + food prompts          Quantity / remove
Actual matching dish details              Review / tracking
Request composer + voice                  Total / confirm
```

The plan was checked against the earlier generic layout diagnosis. Rather than adding a decorative assistant identity, the hero uses a food illustration; the redundant workspace rail, orb, emoji icons and repeated uppercase labels were removed. Real result cards display dataset values without invented food photos, promotional prices, delivery guarantees or ratings.

## Existing behavior retained

Account/demo login, profile editing, remembered constraints, natural-language ordering, streamed replies, expandable tool traces and fallback notices remain available. Dish choices retain price, rating, ETA, dietary, spice and allergen details. Cart quantity controls, remove/clear, expiring review, extra confirmation, order tracking/history/reordering/cancellation, group ordering and explicit voice input/read-aloud remain connected to the existing controllers.

The synchronized mobile quantity/total summary opens a native cart dialog with focus containment, Escape dismissal and a return button. It reuses the live cart panel and restores the desktop panel when resized. Completed dish results scroll to their heading, while streamed replies follow the newest message. Mobile fields use 16px text, and quantity controls have 44px touch targets. All dynamic catalogue text continues to use text nodes. No new framework or package was installed.

Rendered testing also found a stale selection in restored sessions: a removed dish could remain marked as in the cart and disabled after reload. The session response now validates the selected dish against the current cart, matching the chat response behavior.

## Verification

- `python test_runner.py`: 92 passed, including the SVG asset endpoints and removal/session-restore regression.
- `node --test tests/frontend_controls.cjs`: 22 passed. Added cases cover the mobile summary, accessible busy state, dietary labels, cart-dialog restoration/resizing and result scrolling.
- JavaScript syntax checks passed.
- Source checks resolved the local SVG assets and icon references; the HTML IDs remain unique.
- Measured main text/action color pairs exceed 4.5:1: orange/white 4.88, muted/white 5.13, preference text/background 7.06, banner note/background 6.20, green/white 7.10 and allergen text/white 6.70. These calculations are not a full accessibility audit.

## Rendered browser verification

After the user updated the saved browser permission, normal in-app browser access succeeded. Testing used an isolated demo account and a temporary tab; the user's original session was left unchanged.

- Inspected desktop at 1440×900 and a compact desktop at 1024×768; tablet at 768×1024; phone at 390×844 and 320×700; short landscape at 844×390. DOM measurements showed no horizontal overflow. Portrait phone/tablet layouts keep the composer above the cart summary. Short landscape uses a bounded message area and document scrolling.
- Verified real UI discovery, prices/ratings/ETA/allergen labels, choosing/replacing a dish, quantity increases/decreases, removal, cart dialog, review, simulated confirmation, tracking and order history.
- Verified a quantity increase above the remembered ₹300 request limit retained the old quantity and disabled confirmation.
- Confirmed a removed dish could be added again after reload, and confirmed new matching results started at their heading.
- Inspected mobile onboarding, group forms and voice/language disclosure; verified Escape dismissal and opening tracking from history. No browser warning/error logs were recorded during the check.

Not verified: physical iOS/Android devices, real microphone capture or speech playback, and real delivery/payment integrations. Orders remain simulated. Browser size emulation is not a substitute for a physical-device test.

## Constraint, explanation and dashboard extension

The current request is a native disclosure between the chat header and message log. It shows the server's effective rules and expands to explain saved default budget versus hard request budget. The saved-preference strip remains distinct. Each dish has a catalogue-grounded Why this dish? disclosure with proposed-cart arithmetic. More contains Evaluation & safety and Sign out, preserving a compact four-control mobile header.

The dashboard is a native dialog with a persistent close header, a completed practice-report snapshot, selectable failed/passed cases and sanitized traces. A separate section covers only the current user's last 50 recorded completed turns, tool latency and model usage/fallbacks. Missing snapshots and incomplete usage are explicitly labelled; no hidden-test or live-violation claim is inferred. Versioned assets and entry-page cache revalidation prevent old controllers being mixed with new markup.

The extension passed 100 backend tests and 26 frontend tests. Rendered checks covered the live rules, explanations, report/case selection, trace expansion and cart review/restoration at desktop and 390px/320px phone sizes. No new dependency was added.
