# SDD ledger — plan: /Users/nayanchauveau/Documents/projets-perso/anki-deck-nature/docs/superpowers/plans/2026-12-23-foundation-deck-nature.md

Spec: docs/superpowers/specs/2026-12-23-deck-nature-design.md
Branch: socle (from main 78cf646). Repo created this session; no remote.

## Pre-flight scan

| Pair / task | Produces vs consumes | Finding |
| --- | --- | --- |
| T1 ↔ T4,T5,T6,T11,T12 | Transport.get_json/head, Recorded/Recording/LiveTransport, NetworkError | consistent; T5 adds `headers` kwarg to get_json (fixture key unchanged) |
| T2 ↔ T3 | Base, Species, Toxicity, ToxicityReview | consistent |
| T3 ↔ T6 | validate(base, catalog) rule 8 needs Catalog, created in T6 | CONFLICT: T3 cannot test rule 8 before Catalog exists |
| T3 ↔ T8,T10 | toxicity_state, toxicity_hash, pending_toxicity | consistent |
| T4 ↔ T6,T7,T11 | Inat.taxa / species_counts, InatTaxon, InatPhoto, photo_url, ALLOWED_LICENSES | consistent |
| T5 ↔ T6,T11 | external_ids, french_name | consistent |
| T6 ↔ T7,T8,T11 | Catalog/Taxon/Photo/Presence, COMMON_THRESHOLD | consistent |
| T8 ↔ T9 | Card, generate, img: prefix in details | consistent |
| T9 ↔ T12 | build_* (cards, base, root, out, edition) | consistent |
| T10 ↔ T12 | write_review_page, approve_toxicity | consistent |
| T11 ↔ T12 | release_check, write_report | consistent |
| Each task self-consistency | tests vs code vs files | T1–T13 consistent apart from the T3 row above |

Ruling: Task 3 implements and tests rules 1–7; rule 8 (catalog presence, photo required) is implemented and tested in Task 6, which creates Catalog — spec authority unchanged, only ordering — cost if wrong: none (rule just lands one task later).

## Tasks
BASE T1: 85e89a4
T1 implementer: afc438a8262735865 (sonnet)
Task 1: complete (commits 85e89a4..20ec9e2, review clean)
Parked (minor, T1 review): http.py get_json lets invalid JSON / IncompleteRead escape as raw exceptions — carry to Task 4 implementer: wrap them in NetworkError (with retry on IncompleteRead) so fetch's atomic-failure path (Review Focus 3) catches one type.
BASE T2: 20ec9e2
T2 implementer: a0aefb8fe5230bd35 (sonnet)
Task 2: review → Needs fixes (2 Important: dangling $refs in base_json_schema; non-mapping YAML root not wrapped in BaseError)
Task 2: minor (deferred): Confusion model_config could reuse Strict's; reviews/levels loads not routed through _validate; retired ids format unchecked (fixture card::sp-000099 invented); no missing-required-key loader test
Task 2: fix round 1/5 (2 addressed, 0 open; commits 0010336..58daf47)
Task 2: complete (commits 20ec9e2..58daf47, review clean)
BASE T3: 58daf47
T3 implementer: ad08eef17df31e3da (sonnet)
Task 3: review → Approved with 1 Important (no golden-vector test pinning toxicity_hash)
Task 3: minor (deferred): pending_toxicity returns reference/draft species too (review page in T10 should skip references); forbidden-word check uses lower()+substring (casefold/whitespace normalisation); two tests assert loosely on paths/messages
Task 3: fix round 1/5 (1 addressed, 0 open; commits 0cbec03..bbad292)
Task 3: complete (commits 58daf47..bbad292, review clean)
BASE T4: bbad292
T4 implementer: aae5db9406f9d716d (sonnet)
Ruling (T4 concern 1): real taxon ids are Quercus robur 56133, Erithacus rubecula 13094, Bellis perennis 55563 (plan's 47851/12716/55745 were wrong: Quercus genus, Turdus merula, Trifolium repens) — every later task and the T2 fixture base (tests/fixtures/base, which uses the wrong ids) must use the real ones; T6 dispatch fixes the fixture — cost if wrong: wrong species in fixtures, caught by recorded names.
Ruling (T4 concern 3): taxon_photos include null/NC licences; InatPhoto.license "" when none; filtering on ALLOWED_LICENSES happens in fetch (T6).
Task 4: review → Needs fixes (2 Important: species_counts/taxa params & batching untested; inactive/synonym path untested)
Task 4: minor (deferred): http.py catches broad ValueError around read; record_fixtures unknown step → bare KeyError; stale fixtures not pruned; long comment in _photo; batches-by-30 test checks count only
Task 4: fix round 1/5 (2 addressed, 0 open; commits d51d667..9b284f9)
Task 4: complete (commits bbad292..9b284f9, review clean)
BASE T5: 9b284f9
T5 implementer: a06bb0a0bdd299322 (sonnet)
T5 data: Q.robur Q165145 GBIF 2878688 TAXREF 116759 'Chêne pédonculé'; E.rubecula Q25334 GBIF 2492462 TAXREF 4001; B.perennis Q26158 GBIF 3117424 TAXREF 85740. TAXREF needs Accept application/hal+json;version=1.
Task 5: minor (deferred): wikidata batching test checks call count only; caller headers can override User-Agent (http.py:122); multi-GBIF tie-break untested; RecordingTransport header passthrough untested
Task 5: complete (commits 9b284f9..1fc9d04, review clean)
Ruling (T5 minor, TAXREF 404): fetch calls french_name only when a TAXREF id exists; a NetworkError there fails the whole fetch (atomic, nothing written) rather than silently dropping the name — cost if wrong: one bad Wikidata TAXREF id blocks fetch until fixed with a names override.
BASE T6: 1fc9d04
T6 implementer: a8531310b95b93aa3 (sonnet)
Ruling (T6 concern): introduced = more than half of a country's research-grade observations flagged introduced — spec silent on threshold; documented choice — cost if wrong: introduced:: tags off for mixed-status species, fixable in one constant.
Task 6: minor (deferred): unused two_species helper; "inactif" (inactive) wording for active-but-synonym taxa (should read "inactif ou fusionné", inactive or merged); no test for failure after iNat calls (TAXREF/QLever NetworkError); comment "no TAXREF call" not asserted; en-locale missing taxon → KeyError not FetchError (fetch.py:363/378); empty family/order silent; load_catalog missing file → FetchError; no fsync
Task 6: complete (commits 1fc9d04..4959709, review clean)
BASE T7: 4959709
T7 implementer: a0cac191891885838 (sonnet)
Task 7: minor (deferred): unknown region/group → bare StopIteration (carry to T12 CLI); europe sort lacks tie-break before [:limit]; missing taxon name → numeric id in CSV; no call-count test; docs hardcode 20 and do not mention introduced species count as common
Task 7: complete (commits 4959709..004474b, review clean)
BASE T8: 004474b
T8 implementer: afac99a87bdb2d417 (sonnet)
Ruling (T8): pair level = numerically highest level of its deck species (spec 'niveau le plus élevé', highest level; level 3 is the advanced one) — confirmed.
Task 8: review → Needs fixes (2 Important: unreviewed/pending content can enter pair cards; photo re-selection at card time can silently drop photos)
Ruling (T8 Important 1): a pair's partner may be a reference or a retained deck species, never a draft/pending deck species; the criterion comes only from retained deck species (smallest id among them) — spec: pending toxicity / unreviewed entry must not publish anything — cost if wrong: fewer pair cards until the other entry is reviewed.
Ruling (T8 Important 2): cards use taxon.photos as the single source of photos (fetch already applies the override).
Task 8: minor (deferred): pair names bypass names override (use one name function); TEXTS test should assert milieu/severity/target keys cover HABITATS/Severity/Target; missing tests (pair across levels/tie, family others excludes pending/draft); clumsy pair sort key; unused photo_credit; bare KeyError for retained species missing from catalog
Task 8: fix round 1/5 (2 addressed, 0 open; commits d5e9885..c098a44)
Task 8: complete (commits 004474b..c098a44, review clean)
BASE T9: c098a44
T9 implementer: a80f3b4f2a8613caa (sonnet)
Task 9: review → Needs fixes (2 Important: preview template substitution re-scans inserted values (injection); tests miss escaping of details/credits/URL attrs, hostile preview content, and .apkg deck name/id/guid/field order)
Task 9: minor (deferred): no https?:// guard on links/img src (javascript: possible); NoteId not escaped; build_engrami rmtree <out>/<lang> — T12 must keep dist/engrami and build/preview apart; templates re-read per card; deck.anki_id not set for the root deck (.apkg→engrami migration decision, for later)
Task 9: fix round 1/5 (2 addressed, 0 open; commits f7d4d8d..21d12f7)
Task 9: minor (deferred): preview renders {{FrontSide}} empty (front shown in adjacent panel — fine); trivial "z" assertion in preview test
Task 9: complete (commits c098a44..21d12f7, review clean)
BASE T10: 21d12f7
T10 implementer: a36ecb391fb680dea (sonnet)
Task 10: note — commit 73cd41c trailer says 'Claude Sonnet 5.5' (subagent's own attribution) instead of the session's Opus 5.5 line; leave as is (accurate for the model that wrote it).
Task 10: review → Needs fixes (1 Important, plan-mandated: approval not tied to the toxicity Nayan saw — TOCTOU)
Ruling (T10): the review page shows each toxicity's hash prefix (first 12 hex chars); approve_toxicity(root, species_id, by, on, expected_hash) requires it and raises ValueError when the current hash does not start with it; the printed command becomes `uv run nature approve-toxicity <sp-id> --hash <12 hex> --by Nayan`; Task 12 CLI makes --hash and --by required — spec: Nayan validates the text he read — cost if wrong: one extra argument to type.
Task 10: minor (deferred): approve_toxicity accepts reference species; blank `by` not rejected; no malformed-reviews-file test at this level
Task 10: fix round 1/5 (1 addressed, 0 open; commits 73cd41c..a22cb18)
Task 10: complete (commits 21d12f7..a22cb18, review clean)
BASE T11: a22cb18
T11 implementer: afa1d9cac462b4cc7 (sonnet)
Task 11: review → Needs fixes (3 Important: stale catalog silently under-checked; one upstream error aborts the run with no report; duplicated reachable_sources helper + inactive-detail logic duplicated with fetch)
Ruling (T11 #1): release_check raises ValueError listing base species absent from the catalog ("absente du catalogue, lancer make fetch": missing from the catalog, run make fetch) before any network call.
Ruling (T11 #2): add one blocking kind "check-failed" to BLOCKING (spec intent: a release must not pass a check it could not run); NetworkError during a per-species/photo/source/TAXREF check, or a failed batch call (then for every species of the batch), becomes check-failed with the error in detail, and the run continues so the report is always written — cost if wrong: a new kind string in reports.
Ruling (T11 #3): one copy of reachable_sources; one shared helper for the inactive/merged detail used by fetch and release_check.
Task 11: minor (deferred): single 45/min throttle for all hosts → ~18 h for 10k species (per-host throttle: follow-up before the base grows); native↔introduced flips not reported; happy-path test should assert problems == (); test call noise; status 0 hides 5xx; no test for names.fr-override skip
Task 11: fix round 1/5 (3 addressed, 1 open — new: `checked` counts failed checks as done; commits e0fd5e8..63011d1)
Task 11: fix round 2/5 (1 addressed, 0 open; commits 63011d1..980deb5)
Task 11: minor (deferred): source failure does not remove the citing species from checked["species"]; record_fixtures imports from tests/
Task 11: complete (commits a22cb18..980deb5, review clean)
BASE T12: 980deb5
T12 implementer: a1e68d783d6dce4f7 (sonnet)
Task 12: review → Needs fixes (3 Important: validate/check pass with missing catalog when base has species; check untested; propose/build CLI tests weak — arg order unchecked, build never produces cards)
Task 12: minor (deferred): build calls generate twice; --by "" accepted; actions pinned by tag not SHA, tag not checked to be on main; gh release create fails on re-run and artifacts upload after it; YAMLError possibly uncaught in main (check load_base wraps it); local import in test; partly tautological new-id test; release report path build/release/ instead of build/release-report.* (accepted)
Task 12: fix round 1/5 (3 addressed, 0 open; commits b997a91..8cad578)
Task 12: complete (commits 980deb5..8cad578, review clean)
BASE T13: 8cad578
T13 implementer: a1f53dc2e5e9d7605 (opus)
USER (2026-12-23 evening): overnight autonomy. Goal: Niveau 1 "Incontournables" Europe for all groups, fr+en, publish on engrami.app ("créer le truc directement sur Ngrammy", i.e. create it directly on Engrami), then grow iteratively; take decisions alone and log them in docs/decisions.md for a morning review; never stop. Toxicity approval stays Nayan's (toxic species stay draft until he approves).
T13 report: 53 countries (iNat Europe place; Russia/Türkiye/Georgia/Azerbaijan/Kazakhstan filed under Asia by iNat; Kosovo xk), 5 entries, yew iNat 47553 draft (approve cmd: uv run nature approve-toxicity sp-000004 --hash 0b98a324772c --by Nayan), Q. petraea 200942. Live release-check: 0 problems. Concerns: TAXREF 404 for Q. petraea's Wikidata TAXREF id (worked around with names.fr override); qlever.dev 429 for >1h (catalog fetched once via query.wikidata.org, no code change); FR wording "la reconnaître" for masculine names; identify shows country codes.
Task 13: review → Approved with 3 Important (robin conifer-forest unsourced; gendered FR prompts "la reconnaître"; make fetch not scalable: TAXREF 404 aborts, QLever 429 lockout no fallback/Retry-After)
Ruling (T13): fix round bundles the 3 Important + data minors 4–7 (yew habitat "notamment", bellis wording, yew "pas de cône écailleux", robin juvenile fr/en), country names instead of codes on identify, display-name first-letter capitalisation, robust real-base test — all cheap and in the same files, avoids a separate wave before content work. TAXREF 404 → no fr name + release-check warning; Wikidata: honour Retry-After (capped), fall back to query.wikidata.org/sparql on 429/5xx. Yew toxicity block must not change (keeps the approve hash 0b98a324772c).
Task 13: fix round 1/5 (10 addressed, 0 open; commits 26a062a..c39acdd)
Task 13: complete (commits 8cad578..c39acdd, review clean)
Ruling (privacy): USER_AGENT embeds the GitHub handle (from the plan's Global Constraint) and is sent to iNaturalist/Wikidata/TAXREF — personal data to outside services without the user asking; switch to a generic "nature-deck/0.1" in the final fix wave.
Final review: Ready after fixes — 1 Critical (User-Agent handle), 4 Important (forbidden words only on entry texts not on generated cards/names; base↔catalog drift unnoticed by validate; photos 2–3 fetched/checked but unused; deck species rank not enforced) + triage "fix now" minors.
Ruling (final #4): PHOTOS_PER_TAXON = 2; identify shows photo 1, recognize shows photo 2 when present (else photo 1) — spec §6.4 several angles, and every checked photo is used.
Ruling (final extra): approve-toxicity refuses when stdin is not a TTY (an unattended agent cannot approve, AGENTS.md rule made mechanical); QLever attempt retries=1 before WDQS fallback; release-check prints progress per batch.
FINAL FIX BASE: $(git rev-parse --short HEAD)
Final fix wave: re-review Approved (11 addressed). Minor (deferred): failed taxa batch prints no progress line; sources progress printed before the check; credits not scanned for forbidden words; isatty guard AttributeError on closed stdin.
Ruling (finish): merge socle into main locally (fast-forward/merge, no push) and tag v0.1.0 on main — user granted overnight autonomy; local and reversible.
