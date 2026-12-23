# Editorial redesign assets

The user authorized a redesign inspired by FoodRush's marketplace composition and Masala Medley's Indian editorial character. Reference links and attribution are recorded in `design-references/VISUAL_SHORTLIST.md`; neither design's images, logos or code were copied into Twiggy.

## Original hero

Saved asset: `web/assets/indian-thali-hero.png`.

Generated with the built-in image_gen tool through the imagegen skill, with `transparent_background=true`; no CLI fallback. The generated PNG was copied unchanged from the Codex generated-images directory into this project. Its transparency is preserved. The page labels it an illustrative serving, not a photograph of an actual catalogue meal or restaurant. Catalogue diet/allergen data remains authoritative for each listed item.

Final generation prompt:

> Use case: product-mockup. Create one original premium editorial food photograph cutout for the hero of Twiggy Genie, an Indian food ordering website. Subject: a beautiful vegetarian Indian thali seen from directly overhead, a large round brushed brass platter with saffron basmati rice in the middle, two folded soft rotis, and four small bowls arranged around it containing rich paneer tomato curry, yellow dal, cucumber raita and green vegetable sabzi. Include a few tiny red chilies and fresh coriander leaves as natural styling immediately beside the platter. Clean appetizing real food textures, not illustration or plastic 3D. All food vegetarian. The entire platter and its rim must be visible, centred with generous transparent padding all around. Warm directional studio daylight, gentle realistic contact shadow, restrained sophisticated styling for an Indian culinary brand. Square composition. True transparent background, isolated cutout, no table, no background scenery, no person, no hands, no text, no watermark, no logos, no UI. This is illustrative category imagery, not an actual listed restaurant or dish photograph.

## Original vector artwork

`web/assets/spice-lines.svg` is a hand-authored decorative pepper, star-anise and leaf motif. It uses no external icon library and is hidden from assistive technology because it adds no ordering information. Existing original Genie, voice and order-status SVGs remain in use.

## Locally served fonts

- `fonts/LibreBaskerville.ttf`: normal variable font, downloaded from the Google Fonts repository's `ofl/librebaskerville/LibreBaskerville[wght].ttf`.
- `fonts/DMSans.ttf`: normal variable font, downloaded from `ofl/dmsans/DMSans[opsz,wght].ttf`.
- The accompanying copyright/license notices are preserved as `LibreBaskerville-OFL.txt` and `DMSans-OFL.txt` beside the fonts.

Sources: https://github.com/google/fonts/tree/main/ofl/librebaskerville and https://github.com/google/fonts/tree/main/ofl/dmsans . Both use the SIL Open Font License; see the full notices. The site serves fonts locally with `font-display: swap` and system fallbacks, without a Google Fonts runtime request. Source bundles include the fonts and license files.
