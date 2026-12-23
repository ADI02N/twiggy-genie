# Twiggy Genie UI research and Ponytail assessment

## What was checked

Reviewed the current HTML/CSS structure, repository manifests and CI, the available local Ponytail skill/plugin manifest, public GitHub documentation, design-reference categories and indexed YouTube descriptions/chapters. No application code or dependencies were changed for this research. The existing saved localhost browser denial prevents a rendered-page inspection. Full video footage and the inaccessible NextOrders live demo were not inspected.

## Diagnosis from the current source

The interface has grown around a generic three-column assistant shell. A gradient orb, repeated small labels, emoji icons and text-heavy panels establish little connection to the food catalogue. Recent features add competing header/composer controls. The stylesheet has several overlapping mobile rules, including competing top-bar heights. This is a source-level assessment, not a claim based on viewing the running page.

The design pass should establish a clear food identity and a browse → choose/edit → review → confirm hierarchy. Keep natural-language ordering prominent and tool traces available, while giving the actual meal choices more visual space.

## Shortlisted GitHub references

| Reference | Useful patterns | Fit for this project |
|---|---|---|
| [NextOrders Food](https://github.com/nextorders/food) | Food storefront, menu discovery, persistent desktop cart | Strong food-specific reference. Its Nuxt/Vue stack is different; adapt layout ideas in existing HTML/CSS rather than adopting the full application. README identifies MIT licensing. Live demo could not be inspected. |
| [Lucide](https://github.com/lucide-icons/lucide) | Consistent SVG icons for basket, location, filters, orders and voice | Closest direct fit: SVGs work in vanilla HTML/JS. Repository identifies ISC licensing; retain required notices when reusing assets. |
| [shadcn/ui](https://github.com/shadcn-ui/ui) | Accessible component states, dialogs, forms and drawers | Reference for interaction/state quality. Its component ecosystem is React-oriented; adding a React build merely for styling would increase migration work. Repository identifies MIT licensing. |
| [assistant-ui](https://github.com/assistant-ui/assistant-ui) | Composer behavior, message states and inline tool/approval interactions | Useful for selected assistant interactions. It is a TypeScript/React library, so a full adoption would be an architectural change. Use as a pattern reference for the current project. Repository identifies MIT licensing. |

These references serve different purposes; popularity or permissive licensing alone does not establish a suitable design. Preserve notices for reused code, and check imagery separately from a repository's code license. Do not copy another project's full storefront or application logic into a challenge submission.

## Websites

- [Mobbin: restaurant mobile websites](https://mobbin.com/explore/mobile/app-categories/restaurant-mobile-website): includes ordering, filtering and selection references associated with Swiggy, Zomato, Uber Eats and other shipped products. Best starting point for real flows. Some detail views may require an account/subscription; no purchase is needed to adopt the general design process.
- [Lapa Ninja: food and drinks](https://www.lapa.ninja/category/food-drinks/): useful for food-brand typography, imagery and color direction. Landing-page references do not by themselves establish good cart or confirmation behavior.
- [Dribbble: food-ordering websites](https://dribbble.com/tags/food-ordering-website): optional visual exploration. Treat individual shots as concepts until the full interaction, accessibility and responsive behavior are checked.

## YouTube shortlist

These recommendations are based on indexed titles, descriptions and published chapter metadata; they are not summaries of fully watched videos.

1. [Juxtopposed — I Tested Food Delivery UI from Around the World](https://www.youtube.com/watch?v=USwP7w9BKC0). The creator describes comparing the same ordering task across countries. Published chapters include Wolt at **4:10** and Zomato at **17:27**. Useful research question: how easily can someone find a meal and understand the next ordering step?
2. [DesignCode — Design and Prototype a Delivery App for iOS in Figma](https://www.youtube.com/watch?v=O7AMgLh3-Go). A food-delivery prototyping reference; the indexed description points to Figma and Mobbin. Useful for planning screens before changing markup. It is a mobile/iOS design reference, not a ready-made web implementation.
3. [DSCODE — Modern Food Delivery App UI Design in Figma + Mobbin](https://www.youtube.com/watch?v=nh4E48zsfE8). The indexed description covers a mobile flow from browsing through checkout and delivery. Use it as an additional flow/layout study; do not assume the tutorial's code, images or Figma assets are licensed for reuse.

## Recommended visual direction

**Direction: a modern Indian food marketplace with a conversational ordering assistant.**

- Palette proposal: white `#FFFFFF`, light neutral `#F5F6F3`, ink `#1D2421`, saffron-orange `#F36B24`, restrained green `#2C5E46`, warning amber `#8B5A14`. Verify contrast in the actual components before implementation.
- Typography: a clear sans-serif body and a distinctive, restrained display treatment. Use actual food/category content for hierarchy rather than oversized generic assistant copy.
- Photography: curate licensed or original imagery by dish family; label illustrative images accurately. The supplied catalogue has no verified restaurant/dish photography, so stock imagery must not be represented as a photograph of the actual listed meal.
- Icons: use a small consistent SVG set for location, cart, filters, history and speech.
- Desktop: delivery/account header; compact natural-language request composer; prominent food/category/results area; persistent cart/review alongside it. Keep conversation and expanded tool traces accessible without letting them dominate the initial food-discovery view.
- Mobile: concise header, scrollable food results, a persistent cart-summary button and a usable cart/review drawer or sheet. Keep primary actions reachable and supplementary features in an overflow/menu.
- Details: stronger dish titles and price hierarchy; clear allergen disclosure; one dominant next action; loading/success/error/empty states; deliberate spacing; minimal motion.

Illustrative desktop structure:

```text
Twiggy Genie        Deliver to Bengaluru        Orders   Account
What would you like? [natural-language request              Send]
Diet / allergen / budget preferences
---------------------------------------------------------------
Food categories + matching dish cards             Cart + review
Food images / prices / ratings / ETA               Line items
Chat reply + expandable tool activity              Address/total
                                                   Confirm
```

Before implementing, consolidate the competing CSS rules, map every DOM hook used by app.js/features.js, preserve the API/tool contracts and all safety/error states, then re-run the Python/frontend checks and visually verify desktop/mobile when permission permits. No framework migration is needed to begin this redesign.

## Ponytail: installed, used, and needed?

Local evidence: the Codex plugin cache contains **Ponytail 5.4.0**, its skills are available in this session, and its plugin manifest describes instruction/lifecycle-hook capabilities. `PONYTAIL_DEFAULT_MODE` was unset, and no per-user Ponytail config.json was found at the documented APPDATA location. Automatic hook approval/activation has not been established.

No Ponytail references were found in the project source/manifests/configuration search before this research file. It is absent from requirements.txt and the project's CI workflow. Earlier implementation work did not explicitly invoke the Ponytail skill. This does not prove that an external lifecycle hook never ran.

[Ponytail's documentation](https://github.com/DietrichGebert/ponytail) presents it as an agent-instruction and review workflow. It is an optional development aid; the Twiggy application runs independently of it. Its useful role here is to constrain the redesign to the smallest complete change, reuse existing helpers, and review regression risks. It supplies no food layout, imagery or replacement design system. No evidence in this audit establishes guaranteed time/token savings or visual-quality improvements.

**Recommendation:** use the available Ponytail rules for the next design implementation/review, alongside the references above. Keep its scope subordinate to the challenge requirements: validation, user isolation, confirmation, accessibility and meaningful tests remain essential. Do not add Ponytail to Python requirements, Docker or application UI merely to say the project “uses” it. Do not remove requested features under a minimalism label.

## Acceptance for the next UI pass

1. A clear meal-discovery identity is visible before the first request.
2. Request composer, matched dishes, cart and confirmation have an obvious order and visual hierarchy.
3. Every existing ordering, profile, group, voice and history feature remains accessible.
4. Tool traces remain visible on demand and safe errors remain readable.
5. Existing behavior tests pass, with focused updates for changed DOM interactions.
6. Real viewport, keyboard and contrast checks are completed; no screenshot or usability result is fabricated.

Not checked: full video footage, live-demo visuals, host hook activation or real-user usability. Before reusing code or photos, verify the relevant license and attribution requirements.
