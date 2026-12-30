# Morning report — December 24, 2026

What the night produced, what is waiting for you, and where to read the decisions.

## Where we are

Local repository `~/Documents/projets-perso/anki-deck-nature` (no GitHub repository, nothing pushed).
Branch `main` = foundation (v0.1.0); branch `niveau-1` = content, with one tag per version.

| Version | Content | Cards per edition |
| --- | --- | --- |
| v0.1.0 | foundation + 5 demonstration entries | 13 |
| v0.2.0 | + trees and shrubs (30 species) | 80 |
| v0.3.0 | + birds (28 species + 5 lookalikes) | 197 |
| v0.4.0 | + wild flowers (25 species + 3 lookalikes) | 274 |
| v0.4.1 | v0.4.0 + your 13 approved toxicities — **published on engrami.app** (awaiting moderation) | 342 |
| v0.4.2 | new card style (release blocked by the TAXREF 403s from the CI) | 342 |
| v0.4.3 | new style + checks adapted to the CI — **published by the CI**, style approved by you | 342 |
| v0.5.0 | + mammals (23 species + 4 lookalikes) — **published by the CI** | 445 |
| v0.6.1 | + reptiles and amphibians (23 species + 6 lookalikes), 5 toxicities approved by you — **published by the CI** | 559 |
| v0.7.0 | + butterflies and moths (25 species + 6 lookalikes), processionary approved by you — **published by the CI** | 671 |
| v0.8.0 | + fungi (25 species + 10 lookalikes), 12 toxicities approved by you — **published by the CI** | 798 |
| v0.9.0 | + insects (26 species + 8 lookalikes), 5 toxicities approved by you — release blocked (OFB gone), published with v0.11.0 | 919 |
| v0.10.0 | + freshwater fish (20 species + 3 lookalikes) — release blocked (MycoDB refuses the CI), published with v0.11.0 | 1005 |
| v0.11.0 | + ferns and mosses (20 species + 1 lookalike), 3 toxicities approved by you — **published by the CI** with insects and fish | 1096 |
| v0.12.0 | + seashore life (26 species + 6 lookalikes, 11 pairs), 5 toxicities approved by you (jellyfish, sea urchin) — **published by the CI** | 1216 |
| v0.13.0 | + sea fish (26 species + 5 lookalikes, 13 pairs), 5 toxicities approved by you (weevers, stingray, scorpionfish) — **published by the CI**, end of the 12 categories of Level 1 | 1338 |

(The table is filled in as the night goes on.)

Each version: `make check` green, preview reviewed, independent review of the content (facts against
sources), real release check with no blocking problem.

## What is waiting for you

1. **Update Anki**: Outils › Engrami › Vérifier (Tools › Engrami › Check), then Appliquer (Apply) (v0.13.0, 1338 cards).
2. **Test the deck for real** for a few days and note what bothers you (cards, photos, pairs).
3. **Merge `niveau-1` into `main`** when you are happy with the content.
4. **Read the decision log** if you want: [decisions.md](decisions.md).

Small leftovers, not urgent: restore the OFB sources when the site comes back; photo for the
wild carrot pair (show the stem and bracts); rabbit taxonomy; clean up the work
branches. Tools for Level 2: exclude a taxon in `propose`, limit the rate per site.
