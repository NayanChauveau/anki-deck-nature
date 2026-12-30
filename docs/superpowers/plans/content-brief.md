# Brief for a content agent — one group of Niveau 1 Europe

You add one group of the "Incontournables" level (Niveau 1, region Europe) to the Nature deck:
about 20 species, in French and English, each one checked against reliable sources.

Repo: /Users/nayanchauveau/Documents/projets-perso/anki-deck-nature, branch `niveau-1`. Read first:
README.md, AGENTS.md, docs/superpowers/specs/2026-12-23-deck-nature-design.md (§2 anti-goals, §5,
§6.5, §7), docs/superpowers/plans/2026-12-24-level-1-europe.md, docs/decisions.md, and the
existing species entries in data/species/*.yml as the model (format, tone, length, sources).

## Hard rules
- Never run `approve-toxicity`, never edit data/toxicity-reviews.yml. A species with a toxicity
  block is `status: draft` (Nayan validates it in the morning). Write its toxicity carefully
  anyway: severity, parts, targets, text fr/en, sources — Nayan approves what you wrote.
- Our own words, fr and en saying the same thing; 2–3 recognition clues per `note` (one per line),
  visible on a photo or in the field; habitat = milieus from the controlled vocabulary + one
  sentence; every habitat and toxicity cites ≥1 reliable source you actually opened (INPN,
  Tela Botanica/eFlore, Info Flora, Oiseaux.net, RSPB, BirdLife, Vigie-Nature, a national museum or
  agency, a poison-control centre; Wikipedia only as last resort). Never "comestible / sans danger
  / inoffensif / edible / harmless / safe to eat". A common name containing such a word (e.g.
  "Edible Frog") needs a `names` override.
- Species ids from `uv run nature new-id --root .` (one at a time, write the entry, then the next).
  Ids are permanent: never renumber.
- Be gentle with live APIs: use only the project's commands (`make propose`, `make fetch`,
  `make release-check`), never tight loops of your own.
- Commit on `niveau-1`; commits are authored by Nayan Chauveau <47757645+NayanChauveau@users.noreply.github.com>, with no Claude co-author line and no "Generated with Claude Code" line.
  Never push. Do not tag (the controller tags after review).

## Steps
1. `make propose ARGS="--region europe --group <group> --limit 200"` → build/proposals/europe-<group>.csv.
2. Choose ~20 species from the top of the ranking: common in many European countries;
   identifiable on a photo by a beginner (skip species told apart only with a lens/microscope or
   by genitalia); wild in Europe (skip mostly-planted ornamentals); not two near-identical species in
   Niveau 1 — keep the commoner one, make the other a `reference` with a `confusions` pair when the
   confusion is classic. Classic dangerous look-alikes (e.g. hemlock for wild carrot) become
   `reference` entries with a pair. Record your selection rationale (kept, skipped and why) in your
   report — the controller copies the key choices to docs/decisions.md.
3. Write the entries in data/species/<group>.yml (references in data/species/references.yml).
4. `make fetch` (takes several minutes), then `make check` (must be green), `uv run nature build --root .`,
   open build/preview/fr/index.html and build/preview/en/index.html and read every new card.
   Fix anything wrong (wrong photo, odd name, bad casing → `names` override).
5. Commit data/ (species files + catalog.yml).

## Report
Write the full report to the report file named in the dispatch: species added (id, Latin, fr, en,
reviewed/draft, toxicity yes/no), references and pairs, selection rationale, sources per entry,
for each draft toxicity what Nayan should double-check, card counts per edition, check output,
and anything surprising. Reply with ONLY: status, commits, card counts, one-line summary, report path.
