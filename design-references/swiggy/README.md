# Saved UI references — for later

User-provided screenshots saved from temporary attachments into the project. The user asked to retain these for future work only; this does not authorize implementing the pictured features now. No application code or UI was changed while saving them.

| Screenshot | Reference pattern |
|---|---|
| [01-food-categories.png](01-food-categories.png) | Two rows of large food category images, labels, generous spacing and carousel arrows. |
| [02-app-banner-and-cities.png](02-app-banner-and-cities.png) | Dark app promotion banner with phone/QR composition; city discovery button grid. |
| [03-cuisine-results.png](03-cuisine-results.png) | Cuisine title, subtitle, pill filters, result count and restaurant image cards with rating/ETA/cuisine/location. |
| [04-app-banner-and-cities-repeat.png](04-app-banner-and-cities-repeat.png) | Repeated banner/city screenshot, retained as supplied. |
| [05-dineout-hero-and-filters.png](05-dineout-hero-and-filters.png) | Wide rounded photographic hero, order/dineout tabs and compact filter pills. |
| [06-search-and-cuisines.png](06-search-and-cuisines.png) | Dedicated search view with a wide search input and horizontal cuisine shortcuts. |
| [07-navigation-and-restaurant-grid.png](07-navigation-and-restaurant-grid.png) | Desktop navigation, cuisine heading, filter row and four-column restaurant grid. |

These are visual references from Swiggy, not Twiggy assets or current product requirements. For later design work, adapt spacing, hierarchy, navigation and discovery patterns to Twiggy branding and real catalogue data while retaining the required MCP tools, dietary/allergen/budget guardrails, remembered request constraints and explicit confirmation. Pictured app downloads, city coverage, offers, dineout bookings and delivery promises are ideas to discuss later, not implemented capabilities.

## Additional ideas explicitly deferred by the user

The user asked to save these ideas and discuss feasibility only. Do not implement them until requested later.

- Order status animations for placed, accepted and out for delivery; use an animated delivery bike for out for delivery. Drive visuals from the actual simulated backend status, retain readable status labels and respect reduced-motion preferences.
- An original genie icon for Ask Genie, with an accessible button label.
- A visible microphone/speak icon for the existing optional voice controls. Keep typed input, explicit microphone activation, transcript review and the normal order-confirmation gate. Existing project requirements notes permit optional voice input/output; official bonus eligibility is not established by this note.
- Redesign the cart with clearer item rows, quantity/remove actions, totals and order review while retaining existing safety and confirmation behavior.
- Customizable filters; define the exact controls later. Browse filters must preserve saved dietary/allergen restrictions and active request limits.

No application code or runtime UI was changed when these ideas were recorded.

## Later implementation

The user subsequently authorized these five saved ideas. They are now implemented; see `UI_DESIGN.md` and `README.md` in the project root for behavior and verification. The remaining reference-only ideas (app promotions, QR downloads, expanded city coverage and dineout) remain deferred.
