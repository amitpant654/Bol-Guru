# Learning visuals

The nine Class 6 lessons now have original concept illustrations, with English/Hindi labels and localized descriptions. They follow the independently authored lesson text and the NCERT alignment recorded in [ncert.md](research/ncert.md). No NCERT or Xam Idea artwork or text was reproduced.

## Teaching diagrams

Canonical SVGs live in each chapter's `illustrations/` directory. Their `illustration` provenance and localized alternative descriptions are recorded on the corresponding explanation step and, where relevant, worked example in the objective YAML. The nine new diagrams cover equivalent fractions, addition with like and unlike denominators, regular and irregular past tense, time words, evaporation, drying conditions, and cooling.

The SVGs use exact fraction geometry and distinguish invisible water vapour from visible steam. These are teaching aids: no diagrams have been attached to diagnostic, practice, transfer, or assessment questions. Existing worked-example illustrations are retained. Content remains draft and requires teacher review; Hindi requires native-language review.

`web/public/learning/` contains identical copies for course-outline previews. Keep these copies synchronized with the canonical SVGs. `web/lib/lesson-visuals.ts` maps stable objective IDs to the previews. Course thumbnails are decorative alongside the lesson title; full teaching images have localized alt text, a visible description, and a link to enlarge them. English and Hindi labels appear together inside diagrams.

## Course artwork

Original artwork was made using the built-in image generation tool on 2026-11-29. Selected assets are saved in `web/public/courses/`:

- `english-visual.png`: Original editorial picture-book illustration of fictional Indian children playing cricket in a leafy school courtyard, late-afternoon light, gouache texture, violet/yellow/mint palette, landscape 3:2, no text or logos. Used as a visual context for talking about completed actions.
- `science-visual.png`: Original photographic-style terrace scene with wet blue cotton cloth drying, an unglazed terracotta matka, a shallow clear water dish, plants, sunshine and breeze, landscape 3:2. No visible water vapour, steam, smoke, particles, labels, or logos. Used to connect evaporation to daily life.
- `maths-visual.svg`: Deterministic original fraction diagram, reused from `equivalent-fractions-guide.svg`. A generated fraction-papercraft candidate was rejected because its partitions were not accurate enough for teaching.

The two raster images illustrate context; the SVGs carry the precise explanations. Existing course images remain in the repository but are no longer selected. No provider calls or external image hosts are used when students view these assets.

## Captions and voice explanations

Every illustrated teaching block has an authored `caption` in English and Hindi describing the visible elements and what they mean. The material viewer displays this explanation with its current step. The voice tool puts the same caption into its allowed speech before the worked-example steps, and the teaching prompt tells the tutor to explain those visual elements without inventing details. Hinglish preserves these authored facts in simple language. The content linter requires a nonempty caption in every supported locale. Assessment speech does not include teaching captions.
