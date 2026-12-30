# Level 1 « Incontournables » (Essentials) Europe — content plan

Spec: `docs/superpowers/specs/2026-12-23-deck-nature-design.md`. Foundation: plan
`2026-12-23-foundation-deck-nature.md` (done).

**Goal:** fill Level 1 Europe for the 7 groups, in fr and en, with a usable version
after each group. About 20 species per group.

## One version per group

| Version | Content added |
| --- | --- |
| v0.1.0 | foundation + 5 demonstration entries |
| v0.2.0 | Trees and shrubs |
| v0.3.0 | Birds |
| v0.4.0 | Wild flowers |
| v0.5.0 | Mammals |
| v0.6.0 | Reptiles and amphibians |
| v0.7.0 | Butterflies and moths |
| v0.8.0 | Fungi |
| v0.9.0 | Insects (excluding butterflies and moths) |
| v0.10.0 | Freshwater fish |
| v0.11.0 | Ferns and mosses |
| v0.12.0 | Seashore life |
| v0.13.0 | Sea fish |

Each version: `make check` green, `make build` reviewed in the preview, `make release-check` with no
blocking problem, commit, local git tag `vX.Y.Z`. Publishing on engrami.app once Nayan has
created the deck and its token (see `docs/decisions.md`).

## Steps for a group

1. `make propose ARGS="--region europe --group <id> --limit 200"` → `build/proposals/europe-<id>.csv`.
   For `arbres` and `fleurs` (same starting taxon), sort by hand: woody plants → trees,
   herbaceous plants with visible flowers → flowers.
2. **Choose ~20 species** from the top of the ranking, with these rules (decisions to record in
   `docs/decisions.md`):
   - common in many countries (the ranking takes care of this);
   - recognisable on a photo by a beginner: drop species that can only be told apart with a
     hand lens or a microscope;
   - wild in Europe: drop plants that are mostly planted (ornamental) if iNaturalist counts them;
   - not two near-identical species in the same level: the commoner one in Level 1, the other
     as a « reference » (lookalike) with a pair card.
3. Write the entries (`data/species/<group>.yml`, ids from `make new-id`): 2–3 clues, habitat
   (controlled vocabulary + one sentence), reliable sources checked online, fr and en, our own words.
   Dangerous species → sourced `toxicity` block and **`status: draft`** (Nayan approves). The classic
   dangerous lookalikes (e.g. hemlock) as a `reference` entry with a pair.
4. `make fetch` (network, gentle), `make check`, `make build`, review the preview of each new card.
5. Content review by an independent reviewer (facts against sources, fr = en).
6. `make release-check`, commit, tag.
