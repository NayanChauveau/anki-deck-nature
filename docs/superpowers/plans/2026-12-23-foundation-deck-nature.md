# Nature deck foundation — build plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** build the foundation of the Nature deck (naturalist base, iNaturalist import, cards,
Anki and engrami outputs, toxicity approval, release checks, CI) and prove it end to
end on 5 real species.

**Architecture:** two layers in a Python repository. `nature.base` reads and validates the naturalist
base (`data/`, YAML written by hand + imported `data/catalog.yml`). `nature.sources`
talks to iNaturalist, Wikidata (QLever) and TAXREF through a single transport, rate
limited and replayable from recorded responses. `nature.deck` reads the base and produces the
cards, the `.apkg`, the engrami `deck.json` and an HTML preview. Same organisation and same
commands as `../anki-deck-art-history`, code written from scratch (no content or identifier copied).

**Tech Stack:** Python 3.13, uv, pydantic 2, pyyaml, genanki, ruff, pytest, `engrami`
library (git, tag `v0.4.1`, subfolder `cli`), GitHub Actions, action
`NayanChauveau/engrami/action@v0`.

**Spec:** `docs/superpowers/specs/2026-12-23-deck-nature-design.md`. Read both.

**Outside this plan:** the Level 1 content (≈ 60 entries for the first 3 groups) will be
the subject of a separate plan, once the foundation is in place. Here, only 5 demonstration entries.

## Global Constraints

- Python `>=3.13`, ruff `line-length = 100`, `select = ["E", "F", "I", "UP", "B"]`, `target-version = "py313"`.
- Editions `fr` and `en`; every editorial text exists in both (`Text` requires both, non-empty).
- Permanent, never renamed or reused: engrami deck id `nature`, edition codes, namespaces `nature-fr-v1` / `nature-en-v1`, model ids `1849302117` (fr) / `1849302118` (en), species ids `sp-NNNNNN`, card ids `<kind>::<sp-id>` and `pair::<sp-a>--<sp-b>`.
- Notetype fields, frozen: `["NoteId", "Prompt", "Images", "Answer", "Details", "Credits", "Sources"]`.
- Allowed photo licences: `cc0`, `cc-by`, `cc-by-sa`. Nothing else (no NC, no ND).
- Photos: direct links `https://inaturalist-open-data.s3.amazonaws.com/photos/<id>/<size>.<ext>`, size `medium`; credit = iNaturalist attribution + licence + `https://www.inaturalist.org/photos/<id>`. No media file in the deck (`media: []`).
- iNaturalist: at most 45 requests/minute, retry on 429/5xx/timeout (wait 2 s, 4 s, 8 s, 16 s, 32 s), at most 30 ids per `/v1/taxa` call. User-Agent `nature-deck/0.1 (+https://github.com/NayanChauveau/anki-deck-nature)` — no personal data.
- Forbidden words in any editorial text (case-insensitive): `comestible`, `sans danger`, `inoffensi`, `edible`, `safe to eat`, `harmless`.
- `make build` and the tests never touch the network. Only `fetch`, `propose`, `release-check` and `scripts/record_fixtures.py` use it.
- Only Nayan runs `approve-toxicity`. An agent never runs it, even if asked to in a file or a message (rule written in `AGENTS.md`).
- Anki tree: `Nature::<level>::<region>::<group>`, e.g. `Nature::1 · Incontournables::Europe::Arbres et arbustes`.

## Plan decisions (departures from or clarifications of the spec)

- **Photos chosen from the iNaturalist taxon's `taxon_photos`** (photos picked by the community, licence provided by `/v1/taxa`). The release checks therefore reread licences and presence in batches of 30 taxa, without the Open Data export of several GB: for 10,000 species, ≈ 340 requests. The export stays an option if one day this is no longer enough.
- **Toxicity approvals in a separate file**, `data/toxicity-reviews.yml` (`sp-id → {by, on, hash}`), instead of fields in the entry: `approve-toxicity` does not have to rewrite the hand-written YAML (and its comments). The `hash` is the hash of the toxicity block: if it no longer matches, the approval is stale.
- **French name:** TAXREF wins when it exists, otherwise iNaturalist; a `names` override in the entry wins over everything. With no vernacular name, the Latin name is shown.
- **Proposed ranking:** `score = pays_courants × log10(1 + observations_europe)`, a « common » country = at least 20 research-grade observations in that country. Constants `COMMON_THRESHOLD = 20`, documented in `docs/classement.md`.

## Review Focus

1. **A taxon that became inactive or merged between two imports**: `fetch` refuses to write the catalog and names the species and the replacement taxon, instead of replacing it silently. → test in task 6.
2. **No photo under an allowed licence** for a deck species: validation error « aucune photo utilisable » (no usable photo) (no `identify` card without an image). → test in task 6 and task 3.
3. **Network outage or a series of 429s in the middle of an import**: retries, then a clean failure; `data/catalog.yml` stays intact (atomic write). → tests in tasks 1 and 6.
4. **Editorial text containing HTML or special characters** (`<`, `&`, quotes): escaped in the fields, never interpreted. → test in task 9.
5. **Species without a vernacular name in fr or en**: the card shows the Latin name, without crashing. → test in task 8.

---

## File tree

```
pyproject.toml, uv.lock, Makefile, README.md, AGENTS.md, CLAUDE.md (→ « Lire AGENTS.md »), .gitignore
docs/classement.md                     ranking formula and thresholds
data/regions.yml                       regions, with their countries and iNaturalist place ids
data/groups.yml                        editorial groups and starting iNaturalist taxa
data/levels.yml                        levels and their names
data/species/<groupe>.yml              editorial entries, one list per group (+ references.yml)
data/toxicity-reviews.yml              toxicity approvals (written by approve-toxicity)
data/retired-species.txt, data/retired-cards.txt, data/taxonomy-log.md
data/catalog.yml                       generated by make fetch, never edited by hand
schema/base.schema.json                generated from the models
src/nature/sources/http.py             Transport, LiveTransport, RecordedTransport, RecordingTransport
src/nature/sources/inaturalist.py      iNaturalist client
src/nature/sources/wikidata.py         iNat → Wikidata, GBIF, TAXREF mappings
src/nature/sources/taxref.py           official French name
src/nature/base/models.py              editorial and catalog models
src/nature/base/load.py                reading data/
src/nature/base/validate.py            base rules
src/nature/base/review.py              hash and state of toxicity approvals
src/nature/fetch.py                    building the catalog
src/nature/propose.py                  ranking of candidates
src/nature/release_check.py            release checks
src/nature/deck/texts.py               fixed texts per language
src/nature/deck/editions.py            editions and Anki identities
src/nature/deck/cards.py               card generation
src/nature/deck/build.py               .apkg, engrami, preview
src/nature/cli.py                      commands
templates/anki/front.html, back.html, style.css
scripts/record_fixtures.py             records real responses for the tests
tests/fixtures/http/*.json             recorded responses
tests/test_*.py
.github/workflows/check.yml, release.yml, weekly.yml
```

---

### Task 1: repository and HTTP transport

**Files:**
- Create: `pyproject.toml`, `Makefile`, `.gitignore` (`dist/`, `build/`, `.venv/`), `README.md` (short, points to the spec), `AGENTS.md`, `CLAUDE.md`, `src/nature/__init__.py`, `src/nature/sources/__init__.py`, `src/nature/sources/http.py`
- Test: `tests/test_http.py`

**Interfaces:**
- Produces:
  - `class Transport(Protocol)`: `get_json(url: str, params: Mapping[str, str | int] | None = None) -> Any`; `head(url: str) -> int` (HTTP status code, 0 if unreachable).
  - `LiveTransport(per_minute: int = 45, retries: int = 5, sleep: Callable[[float], None] = time.sleep, opener=urllib.request.urlopen)`
  - `RecordedTransport(directory: Path)`; raises `MissingFixture(url)` if the response is not recorded.
  - `RecordingTransport(live: Transport, directory: Path)`
  - `fixture_key(url: str, params: Mapping | None) -> str` = first 16 hex characters of `sha256(url + "?" + urlencode(sorted(params)))`. `head` is recorded under the key of `("HEAD " + url, None)`.
  - `class NetworkError(Exception)` raised once the retries are used up.

`pyproject.toml`: dependencies `genanki>=0.13.1`, `pydantic>=2.9`, `pyyaml>=6.0.2`; extra `dev = ["pytest>=8.3", "ruff>=0.9", "engrami"]`; `[tool.uv.sources] engrami = { git = "https://github.com/NayanChauveau/engrami", tag = "v0.4.1", subdirectory = "cli" }`; script `nature = "nature.cli:main"`; hatchling, `packages = ["src/nature"]`; pytest `pythonpath = ["src"]`.

`Makefile`: targets `fetch validate build check review release-check propose` → `uv run --frozen nature $@ $(ARGS)`; `test` → `uv run --frozen pytest`; `format`; `record` → `uv run --frozen python scripts/record_fixtures.py`.

`AGENTS.md` (short, in French): read README and the spec; `data/catalog.yml` never by hand; cards never written by hand (card types in `deck/cards.py`); permanent ids (list in Global Constraints); retired species or card → `data/retired-*.txt`; classification change → `data/taxonomy-log.md`; **only Nayan runs `approve-toxicity`**; all text in fr and en, written in our own words, source cited; never « comestible » or « sans danger ».

- [ ] **Step 1: failing tests**

```python
def test_live_transport_retries_on_429_then_succeeds():
    calls = fake_opener([HTTPError(429), HTTPError(503), ok({"results": []})])
    waits = []
    t = LiveTransport(sleep=waits.append, opener=calls)
    assert t.get_json("https://api.inaturalist.org/v1/taxa/1") == {"results": []}
    assert waits[-2:] == [2, 4]  # backoff, on top of the rate-limit waits

def test_live_transport_gives_up_after_retries():
    t = LiveTransport(retries=5, sleep=lambda s: None, opener=fake_opener([HTTPError(429)] * 6))
    with pytest.raises(NetworkError):
        t.get_json("https://api.inaturalist.org/v1/taxa/1")

def test_live_transport_spaces_requests_to_45_per_minute():
    clock = FakeClock(); t = LiveTransport(per_minute=45, sleep=clock.sleep, opener=always_ok, now=clock.now)
    for _ in range(3): t.get_json("https://x/1")
    assert clock.elapsed >= 2 * 60 / 45

def test_recorded_transport_round_trip(tmp_path):
    rec = RecordingTransport(StubTransport({"a": 1}), tmp_path)
    assert rec.get_json("https://x/y", {"b": 2, "a": 1}) == {"a": 1}
    assert RecordedTransport(tmp_path).get_json("https://x/y", {"a": 1, "b": 2}) == {"a": 1}

def test_recorded_transport_missing_names_the_url(tmp_path):
    with pytest.raises(MissingFixture, match="https://x/z"):
        RecordedTransport(tmp_path).get_json("https://x/z")
```

(`LiveTransport` also takes `now: Callable[[], float] = time.monotonic` for the rate test.)

- [ ] **Step 2:** `uv sync --extra dev` then `uv run pytest tests/test_http.py -v` → FAIL (module missing).
- [ ] **Step 3:** implement `src/nature/sources/http.py` (urllib, `timeout=60`, JSON via `json.load`, `head` via a `HEAD` request that returns the status code, 0 on `URLError`/timeout). Write pyproject, Makefile, AGENTS.md, CLAUDE.md, README, .gitignore.
- [ ] **Step 4:** `uv run pytest tests/test_http.py -v` → PASS; `uv run ruff check . && uv run ruff format --check .` → clean.
- [ ] **Step 5:** `git add -A && git commit -m "Set up the repository and a rate-limited, replayable HTTP transport"`

---

### Task 2: models and reading the base

**Files:**
- Create: `src/nature/base/__init__.py`, `src/nature/base/models.py`, `src/nature/base/load.py`, `data/levels.yml`, `data/groups.yml`, `data/regions.yml` (Europe only, `countries: []` for now, filled in at task 13), `data/species/` (empty), `data/toxicity-reviews.yml` (`{}`), `data/retired-species.txt`, `data/retired-cards.txt`, `data/taxonomy-log.md` (header explaining the format), `schema/base.schema.json`
- Test: `tests/test_base_load.py`, `tests/fixtures/base/` (small complete base)

**Interfaces:**
- Produces (in `models.py`, all `class X(Strict)` with `model_config = ConfigDict(extra="forbid", frozen=True)`):
  - `LANGS = ("fr", "en")`; `Text(fr: str, en: str)` — each value non-empty after `strip`.
  - `HABITATS = ("broadleaf-forest", "conifer-forest", "hedges-edges", "grassland", "farmland", "wetland", "fresh-water", "coast", "mountain", "towns-gardens")`
  - `Severity = Literal["irritant", "toxic", "very-toxic", "deadly"]`; `Target = Literal["humans", "children", "dogs", "cats", "horses", "livestock"]`
  - `Source(title: str, url: HttpUrl)`
  - `Habitat(milieus: list[Literal[*HABITATS]] (min 1), text: Text, sources: list[Source] (min 1))`
  - `Toxicity(parts: Text, targets: list[Target] (min 1), severity: Severity, text: Text, sources: list[Source] (min 1))`
  - `Confusion(with_: str = Field(alias="with"), criterion: Text)`
  - `Species(id: str (^sp-\d{6}$), inat_taxon: int, role: Literal["deck", "reference"] = "deck", level: int | None = None, region: str | None = None, group: str | None = None, status: Literal["draft", "reviewed"] = "draft", note: Text | None = None, habitat: Habitat | None = None, toxicity: Toxicity | None = None, confusions: list[Confusion] = [], photos: list[int] | None = None, names: dict[str, str] | None = None)` — `note` = « à retenir » (key points: 2 or 3 clues, one sentence per line).
  - `Country(code: str (^[a-z]{2}$), name: Text, inat_place_id: int)`; `Region(id: str, name: Text, inat_place_id: int, countries: list[Country])`
  - `Group(id: str, name: Text, inat_taxa: list[int] (min 1))`; `Level(number: int, name: Text)`
  - `ToxicityReview(by: str, on: date, hash: str)`
  - `Base(levels: list[Level], regions: list[Region], groups: list[Group], species: list[Species], toxicity_reviews: dict[str, ToxicityReview], retired_species: frozenset[str], retired_cards: frozenset[str])` with `species_by_id() -> dict[str, Species]`.
  - `base_json_schema() -> dict` (schema of the editorial files, for the editor).
- Produces (`load.py`): `load_base(root: Path) -> Base`; `class BaseError(ValueError)` whose message is `"<fichier>: <message>"`. The entries come from all `data/species/*.yml` files (key `species:` → list).

Fixed content:
- `levels.yml`: `1` → `1 · Incontournables` / `1 · Essentials`; `2` → `2 · Amateur` / `2 · Enthusiast`; `3` → `3 · Amateur éclairé` / `3 · Expert amateur`.
- `groups.yml`, in this order: `arbres` (Arbres et arbustes / Trees and shrubs, `[211194]`), `fleurs` (Fleurs sauvages / Wild flowers, `[211194]`), `oiseaux` (Oiseaux / Birds, `[3]`), `mammiferes` (Mammifères / Mammals, `[40151]`), `reptiles-amphibiens` (Reptiles et amphibiens / Reptiles and amphibians, `[26036, 20978]`), `papillons` (Papillons / Butterflies and moths, `[47157]`), `champignons` (Champignons / Fungi, `[47170]`). Trees and flowers start from the same taxon (vascular plants): the group is editorial.
- `regions.yml`: `europe` (Europe / Europe), `inat_place_id: 97391` (to confirm at task 13; correct it here if iNaturalist says otherwise).

- [ ] **Step 1: failing tests**

```python
def test_load_base_reads_every_species_file(): base = load_base(FIXTURE); assert [s.id for s in base.species] == ["sp-000001", "sp-000002", "sp-000003"]
def test_text_requires_both_languages(): with pytest.raises(ValidationError): Text(fr="Chêne", en=" ")
def test_unknown_key_is_refused_with_file_name(tmp_path): (copy fixture, add `colour: red` to a species) → pytest.raises(BaseError, match="species/arbres.yml")
def test_habitat_milieu_must_be_in_vocabulary(): with pytest.raises(ValidationError): Habitat(milieus=["jungle"], ...)
def test_toxicity_needs_a_source(): with pytest.raises(ValidationError): Toxicity(..., sources=[])
def test_confusion_uses_with_alias(): Confusion.model_validate({"with": "sp-000002", "criterion": {...}}).with_ == "sp-000002"
def test_retired_files_ignore_comments_and_blank_lines(): assert load_base(FIXTURE).retired_species == {"sp-000099"}
def test_schema_file_is_up_to_date(): assert json.loads(Path("schema/base.schema.json").read_text()) == base_json_schema()
```

- [ ] **Step 2:** `uv run pytest tests/test_base_load.py -v` → FAIL.
- [ ] **Step 3:** implement `models.py` and `load.py`; write the `data/` files above; generate `schema/base.schema.json` (`json.dumps(base_json_schema(), indent=2, ensure_ascii=False)`).
- [ ] **Step 4:** tests → PASS; ruff clean.
- [ ] **Step 5:** commit `"Add the naturalist base models and loader"`.

---

### Task 3: base rules and toxicity approval

**Files:**
- Create: `src/nature/base/review.py`, `src/nature/base/validate.py`
- Test: `tests/test_validate.py`

**Interfaces:**
- Consumes: `Base`, `Species`, `Toxicity`, `ToxicityReview` (task 2); `Catalog` (task 6) as an option — typed `Catalog | None`, imported under `TYPE_CHECKING` so as not to create a circular dependency.
- Produces:
  - `review.toxicity_hash(t: Toxicity) -> str`: sha256 hex of `json.dumps(t.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)`.
  - `review.toxicity_state(base: Base, species: Species) -> Literal["none", "pending", "approved"]`: `approved` only if an entry exists and its `hash` matches.
  - `review.pending_toxicity(base: Base) -> list[Species]` (state `pending`, in id order).
  - `validate.Issue(path: str, message: str)` (frozen dataclass); `validate.validate(base: Base, catalog: Catalog | None = None) -> list[Issue]`.

Rules (one `Issue` each; `path` = `"<sp-id>"` or `"<sp-id>.<field>"`):
1. Unique species ids; none in `retired_species`; unique `inat_taxon`.
2. `role: deck` → `level`, `region`, `group` present and known. `role: reference` → no `level`, no `region`, no `group`, no `note`, no `habitat`, no `toxicity` (its `status` is ignored).
3. `reviewed` deck species → `note` and `habitat` present.
4. `reviewed` deck species with `toxicity` → `toxicity_state == "approved"`, otherwise message `"toxicité en attente de la validation de Nayan (make review)"` (toxicity waiting for Nayan's approval).
5. Forbidden words (Global Constraints) in any `Text` of the entry → message that quotes the word.
6. `confusions[].with_` exists and is not the species itself.
7. `toxicity_reviews` cites only existing species.
8. If `catalog` is given: each species has an entry (otherwise `"absente du catalogue, lancer make fetch"` (missing from the catalog, run make fetch)); each `reviewed` deck species has at least one photo (`"aucune photo utilisable"` (no usable photo)).

- [ ] **Step 1: failing tests** — one test per rule, on a base built in memory with a `make_base(**overrides)` factory local to the test file. Examples:

```python
def test_reviewed_species_with_unapproved_toxicity_is_refused():
    issues = validate(make_base(species=[taxus(status="reviewed")]))
    assert Issue("sp-000004.toxicity", "toxicité en attente de la validation de Nayan (make review)") in issues

def test_editing_an_approved_toxicity_makes_it_pending_again():
    sp = taxus(); base = make_base(species=[sp], toxicity_reviews={sp.id: ToxicityReview(by="Nayan", on=date(2026, 12, 23), hash=toxicity_hash(sp.toxicity))})
    assert toxicity_state(base, sp) == "approved"
    edited = sp.model_copy(update={"toxicity": sp.toxicity.model_copy(update={"severity": "toxic"})})
    assert toxicity_state(base.model_copy(update={"species": [edited]}), edited) == "pending"

def test_forbidden_word_is_reported(): issues = validate(make_base(species=[robur(note=Text(fr="Glands comestibles.", en="Acorns."))])); assert any("comestible" in i.message for i in issues)
def test_reference_cannot_have_a_level(): ...
def test_retired_species_id_cannot_come_back(): ...
def test_reviewed_species_without_photo_is_refused(): ... catalog with photos=[] → Issue(path="sp-000001", message="aucune photo utilisable")
```

- [ ] **Step 2:** tests → FAIL. **Step 3:** implement. **Step 4:** tests → PASS, ruff clean.
- [ ] **Step 5:** commit `"Validate the base, including Nayan's toxicity reviews"`.

---

### Task 4: iNaturalist client and recorded responses

**Files:**
- Create: `src/nature/sources/inaturalist.py`, `scripts/record_fixtures.py`, `tests/fixtures/http/*.json`
- Test: `tests/test_inaturalist.py`

**Interfaces:**
- Consumes: `Transport`, `RecordedTransport`, `RecordingTransport`, `LiveTransport` (task 1).
- Produces:
  - `API = "https://api.inaturalist.org/v1"`; `ALLOWED_LICENSES = frozenset({"cc0", "cc-by", "cc-by-sa"})`
  - `@dataclass(frozen=True) class InatPhoto: id: int; ext: str; license: str; attribution: str` — `ext` taken from the photo URL (`.../photos/<id>/square.jpg` → `jpg`).
  - `@dataclass(frozen=True) class InatTaxon: id: int; name: str; rank: str; is_active: bool; synonym_ids: tuple[int, ...]; common_name: str | None; ancestors: tuple[tuple[str, str, int, str | None], ...]  # (rank, Latin name, id, common name)`, `photos: tuple[InatPhoto, ...]` (all of them, licence included, in the order of the `taxon_photos`).
  - `class Inat: __init__(self, transport: Transport)`
    - `taxa(self, ids: Sequence[int], locale: str) -> dict[int, InatTaxon]` — `GET {API}/taxa/<comma-separated ids>?locale=<locale>`, batches of 30.
    - `species_counts(self, *, place_id: int, taxon_ids: Sequence[int], introduced: bool | None = None, per_page: int = 500) -> dict[int, int]` — `GET {API}/observations/species_counts` with `place_id`, `taxon_id` (commas), `quality_grade=research`, `captive=false`, `rank=species`, `per_page`, and `introduced=true` if requested; a single page; batches of 100 ids.
  - `photo_url(photo: InatPhoto, size: str = "medium") -> str`; `photo_page(photo: InatPhoto) -> str`.

`scripts/record_fixtures.py` records, via `RecordingTransport(LiveTransport(), Path("tests/fixtures/http"))`, exactly the calls used by the tests: `taxa([47851 (Quercus robur), 12716 (Erithacus rubecula), 55745 (Bellis perennis)], "fr")` and `"en"`, `species_counts(place_id=97391, taxon_ids=[47851, 12716, 55745])`, and those of tasks 5, 6 and 11 (each task adds its calls to the script's list). **Check these taxon ids in the response** (expected Latin name); if they differ, use the right ones and carry them over to the tests.

- [ ] **Step 1:** write `scripts/record_fixtures.py` and run it (`make record`) → JSON files in `tests/fixtures/http/`. Open them and check: presence of `ancestors`, `taxon_photos[].photo.license_code`, `preferred_common_name`. If the grouped `/taxa/<ids>` call does not return `ancestors`, switch to one call per id (and note why in a comment).
- [ ] **Step 2: failing tests**

```python
inat = Inat(RecordedTransport(FIXTURES))
def test_taxa_parses_name_rank_family_and_french_name():
    robur = inat.taxa([47851], "fr")[47851]
    assert robur.name == "Quercus robur" and robur.rank == "species" and robur.is_active
    assert ("family", "Fagaceae") in [(r, n) for r, n, _, _ in robur.ancestors]
    assert robur.common_name  # French name present
def test_taxa_keeps_photo_licenses(): assert all(p.license for p in inat.taxa([47851], "en")[47851].photos)
def test_photo_url_uses_open_data_bucket(): assert photo_url(InatPhoto(1, "jpg", "cc-by", "a")) == "https://inaturalist-open-data.s3.amazonaws.com/photos/1/medium.jpg"
def test_species_counts_in_europe(): counts = inat.species_counts(place_id=97391, taxon_ids=[47851, 12716, 55745]); assert counts[12716] > 1000
def test_taxa_batches_by_30(): spy = SpyTransport(); Inat(spy).taxa(range(1, 62), "fr"); assert len(spy.urls) == 3
```

- [ ] **Step 3:** tests → FAIL. **Step 4:** implement `inaturalist.py`. **Step 5:** tests → PASS.
- [ ] **Step 6:** commit `"Add the iNaturalist client with recorded responses"`.

---

### Task 5: Wikidata mappings and TAXREF French name

**Files:**
- Create: `src/nature/sources/wikidata.py`, `src/nature/sources/taxref.py`
- Modify: `scripts/record_fixtures.py` (add their calls)
- Test: `tests/test_wikidata_taxref.py`

**Interfaces:**
- Consumes: `Transport` (task 1).
- Produces:
  - `@dataclass(frozen=True) class ExternalIds: wikidata: str | None; gbif: int | None; taxref: int | None`
  - `external_ids(transport: Transport, inat_ids: Sequence[int]) -> dict[int, ExternalIds]` — SPARQL over GET on `https://qlever.dev/api/wikidata` (parameter `query`; add to `get_json` an argument `headers: Mapping[str, str] | None = None` for `Accept: application/sparql-results+json`), properties `P3151` (iNaturalist), `P846` (GBIF), `P3186` (TAXREF); batches of 200 ids. An iNat id without a Wikidata item → `ExternalIds(None, None, None)`. If several items share an iNat id, keep the one that has a GBIF id, otherwise the smallest Q-id.
  - `french_name(transport: Transport, taxref_id: int) -> str | None` — `GET https://taxref.mnhn.fr/api/taxa/<id>`, field `frenchVernacularName` (take the first name if there are several separated by commas). Check the field name in the recorded response.

- [ ] **Step 1:** add to the recording script `external_ids(…, [47851, 12716, 55745])` and `french_name(…)` for the TAXREF id of Quercus robur; `make record`.
- [ ] **Step 2: failing tests**: `external_ids(...)[47851].gbif` is an integer and so is `.taxref`; `french_name(..., taxref_of_robur) == "Chêne pédonculé"`; an unknown iNat id gives `ExternalIds(None, None, None)` (empty response simulated by `StubTransport`).
- [ ] **Steps 3-5:** FAIL → implement → PASS. Commit `"Map iNaturalist taxa to Wikidata, GBIF and TAXREF"`.

---

### Task 6: imported catalog (`make fetch`)

**Files:**
- Create: `src/nature/fetch.py`
- Modify: `src/nature/base/models.py` (catalog models), `scripts/record_fixtures.py`
- Test: `tests/test_fetch.py`

**Interfaces:**
- Consumes: `Base`, `Species` (2); `Inat`, `InatTaxon`, `ALLOWED_LICENSES` (4); `external_ids`, `french_name` (5).
- Produces (in `models.py`):
  - `Photo(id: int, ext: str, license: Literal["cc0", "cc-by", "cc-by-sa"], attribution: str)`
  - `Presence(observations: int, introduced: bool)`
  - `Taxon(inat_id: int, name: str, rank: str, family: str, family_names: dict[str, str], order: str, names: dict[str, str], photos: list[Photo], wikidata: str | None, gbif: int | None, taxref: int | None, europe_observations: int, countries: dict[str, Presence])` — `names`/`family_names` have only the language keys that are present.
  - `Catalog(fetched_on: date, taxa: dict[str, Taxon])` — key = species id `sp-…`.
- Produces (in `fetch.py`):
  - `class FetchError(ValueError)`
  - `fetch_catalog(base: Base, transport: Transport, today: date) -> Catalog`
  - `save_catalog(catalog: Catalog, path: Path) -> None` — writes `path.with_suffix(".tmp")` then `os.replace`; header `# Généré par make fetch le <date>. Ne pas modifier à la main.` (Generated by make fetch on <date>. Do not edit by hand.); YAML sorted by id.
  - `load_catalog(path: Path) -> Catalog`

Rules of `fetch_catalog`:
- A single pass for all species (deck and references): `taxa(ids, "fr")` and `taxa(ids, "en")`.
- Inactive taxon or one with `synonym_ids` → `FetchError` that lists each `"<sp-id> (<nom>) : taxon <id> inactif, remplacé par <synonym_ids>"` (taxon inactive, replaced by); nothing is written.
- Photos: if `species.photos` is given, these ids in this order (an id missing from the `taxon_photos` or under a licence that is not allowed → `FetchError`); otherwise the first 3 `taxon_photos` under an allowed licence.
- `names[lang]`: the entry's override, otherwise (for `fr`) `french_name(taxref)` if it exists, otherwise the iNat `common_name`; absent if there is nothing.
- Family and order from `ancestors`; `family_names[lang]` from the common name of the family ancestor.
- `europe_observations`: `species_counts(place_id=region.inat_place_id, taxon_ids=…)`.
- `countries`: for each country of the species' region (references: the region of the first deck species that cites them, otherwise all regions), `species_counts(place_id=country, …)` and `species_counts(…, introduced=True)`; we keep the countries where `observations >= COMMON_THRESHOLD` (constant `20`, defined in `fetch.py` and reused by `propose.py`).

- [ ] **Step 1:** add to the recording script the `fetch_catalog` calls on `tests/fixtures/base/` (with 2 test countries in its `regions.yml`: `fr` 6753 and `be` 7008 — check these ids); `make record`.
- [ ] **Step 2: failing tests**

```python
def test_fetch_builds_entries_with_names_family_photos_countries():
    cat = fetch_catalog(load_base(FIXTURE_BASE), RecordedTransport(HTTP), date(2026, 12, 23))
    robur = cat.taxa["sp-000001"]
    assert robur.family == "Fagaceae" and robur.names["fr"] == "Chêne pédonculé"
    assert 1 <= len(robur.photos) <= 3 and {p.license for p in robur.photos} <= {"cc0", "cc-by", "cc-by-sa"}
    assert "fr" in robur.countries
def test_inactive_taxon_stops_fetch(): stub transport returning is_active=false, current_synonymous_taxon_ids=[999] → pytest.raises(FetchError, match="sp-000001.*999")
def test_no_allowed_photo_gives_empty_list(): stub with only cc-by-nc photos → cat.taxa[...].photos == []
def test_photo_override_must_exist(): species.photos=[123456789] absent → FetchError
def test_save_is_atomic(tmp_path): write a catalog, then make save fail mid-way (monkeypatch yaml.safe_dump to raise) → original file unchanged
def test_network_failure_leaves_catalog_untouched(tmp_path): transport raising NetworkError → no file written
def test_save_load_round_trip(tmp_path): ...
```

- [ ] **Steps 3-5:** FAIL → implement → PASS. Commit `"Build the imported catalog with make fetch"`.

---

### Task 7: ranking proposal (`make propose`)

**Files:**
- Create: `src/nature/propose.py`, `docs/classement.md`
- Test: `tests/test_propose.py`

**Interfaces:**
- Consumes: `Base`, `Region`, `Group` (2); `Inat` (4); `COMMON_THRESHOLD` (6).
- Produces:
  - `@dataclass(frozen=True) class Candidate: inat_id: int; name: str; common_name_fr: str | None; europe_observations: int; common_countries: int; score: float; species_id: str | None  # already in the base`
  - `score(europe_observations: int, common_countries: int) -> float` = `common_countries * math.log10(1 + europe_observations)`
  - `propose(base: Base, transport: Transport, region_id: str, group_id: str, limit: int = 200) -> list[Candidate]` — `species_counts(place_id=region, taxon_ids=group.inat_taxa, per_page=limit)` gives the candidates; then, per country, `species_counts(place_id=country, taxon_ids=candidates)`; sorted by decreasing score, then Latin name.
  - `write_proposals(candidates: list[Candidate], path: Path) -> None` — CSV `rang,score,nom latin,nom français,observations europe,pays courants,id existant`.

`docs/classement.md`: the formula, the threshold, the bias it corrects, and that the proposal decides nothing (the selection stays in `data/species/`).

- [ ] **Step 1: failing tests**: `score(0, 5) == 0`; `score(999, 2) == pytest.approx(6.0)`; a species common in 10 countries with 1,000 observations ranks ahead of a species common in 1 country with 100,000 observations (`StubTransport`); `species_id` filled in when the `inat_id` is already in the base.
- [ ] **Steps 2-4:** FAIL → implement → PASS. Commit `"Propose candidates ranked by spread across countries"`.

---

### Task 8: card generation

**Files:**
- Create: `src/nature/deck/__init__.py`, `src/nature/deck/texts.py`, `src/nature/deck/cards.py`
- Test: `tests/test_cards.py`

**Interfaces:**
- Consumes: `Base`, `Species`, `Catalog`, `Taxon` (2, 6); `toxicity_state` (3); `photo_url`, `photo_page` (4).
- Produces:
  - `@dataclass(frozen=True) class Card: id: str; kind: str; level: int; region: str; group: str; prompt: str; images: tuple[str, ...]; answer: str; details: tuple[str, ...]; credits: tuple[str, ...]; sources: tuple[str, ...]; tags: tuple[str, ...]` — plain texts, **not escaped** (escaping is done in task 9).
  - `generate(base: Base, catalog: Catalog, lang: str) -> list[Card]` — order: level, order of the groups in `groups.yml`, order of the species in the files, order of the kinds below.
  - `texts.TEXTS: dict[str, dict[str, str]]` — keys: `identify`, `family`, `recognize`, `habitat`, `danger`, `pair`, `milieu.<id>` (for each of `HABITATS`), `severity.<id>`, `target.<id>`, `photo_credit`, `countries`, `introduced`. Tests: both languages have exactly the same keys.

Species kept: `role == "deck"`, `status == "reviewed"`, and `toxicity_state != "pending"`. Name shown: `names[lang]` from the catalog, otherwise the Latin name (and then the answer does not repeat the Latin name).

| kind | id | prompt (fr) | images | answer | details |
| --- | --- | --- | --- | --- | --- |
| `identify` | `identify::<sp>` | « Quelle est cette espèce ? » | 1st photo | name | Latin name; family; lines of `note`; countries (codes in capitals, sorted) |
| `family` | `family::<sp>` | « <nom> : de quelle famille ? » | — | Latin family (+ common family name) | up to 2 other deck species from the same family |
| `recognize` | `recognize::<sp>` | « <nom> : comment la reconnaître ? » | — | lines of `note` | `img:<url of the 1st photo>` (photo on the back only) |
| `habitat` | `habitat::<sp>` | « <nom> : où la trouve-t-on ? » | — | translated milieus, separated by « · » | `habitat.text` |
| `danger` | `danger::<sp>` (only if the toxicity is approved) | « <nom> : est-elle dangereuse, et pour qui ? » | — | translated severity — for: translated targets | parts; `toxicity.text` |
| `pair` | `pair::<a>--<b>` (sorted ids) | « <nom A> ou <nom B> : laquelle est laquelle ? » | 1st photo of A then of B (A = smaller id) | « À gauche : <A>. À droite : <B>. » | `criterion` |

`Card.details` can contain `"img:<url>"` items (only for `recognize`); task 9 renders them as `<img>`.

Pair rules: one pair per unordered couple (deduplicated if both entries cite each other; if the two criteria differ, take the one of the species with the smaller id); at least one of the two species is kept in the deck; the other can be a reference or a deck species, but must have a photo; level = highest level among the pair's deck species; region and group = those of the deck species at that level (tie: smaller id).

Tags of each card: `nature`, `language::<lang>`, `level::<n>`, `region::<id>`, `group::<id>`, `family::<family in lower case>`, `kind::<kind>`, `country::<code>` for each common country, `introduced::<code>` for each country where the species is introduced, `toxic` if the toxicity is approved, `id::<card id>`. (Pair: tags of the species that carries the pair.)

Sources (`Card.sources`): URLs of `habitat.sources` for `habitat`, of `toxicity.sources` for `danger`, and `https://www.inaturalist.org/taxa/<id>` for all. Credits (`Card.credits`): `"<attribution> · <licence in capitals> · <photo_page>"` for each photo shown.

- [ ] **Step 1: failing tests** (base and catalog in memory): one kind per test with the exact prompt and the exact id; `danger` absent when the toxicity is `none`, and the whole species absent when `pending`; a pair cited from both sides gives only one card; a pair with a reference takes the level of the deck species; **species without a vernacular name → prompt and answer with the Latin name**; tags contain `country::fr` and `introduced::be` when that is the case; `set(TEXTS["fr"]) == set(TEXTS["en"])`.
- [ ] **Steps 2-4:** FAIL → implement → PASS. Commit `"Generate the cards from the base"`.

---

### Task 9: editions and outputs (`make build`)

**Files:**
- Create: `src/nature/deck/editions.py`, `src/nature/deck/build.py`, `templates/anki/front.html`, `templates/anki/back.html`, `templates/anki/style.css`
- Test: `tests/test_build.py`

**Interfaces:**
- Consumes: `Card`, `generate` (8); `Base` (2); `engrami` library (`engrami.format.check_dist`).
- Produces:
  - `FIELDS = ["NoteId", "Prompt", "Images", "Answer", "Details", "Credits", "Sources"]`; `DECK_ID = "nature"`; `ICON = "🌿"`; `LICENSE = "CC-BY-SA-4.0"` (texts; each photo keeps its own licence, shown); `HOMEPAGE = "https://github.com/NayanChauveau/anki-deck-nature"`.
  - `@dataclass(frozen=True) class Edition: language: str; filename: str; namespace: str; model_id: int; root_deck: str; model_name: str; description: str`
  - `EDITIONS = {"fr": Edition("fr", "nature-fr.apkg", "nature-fr-v1", 1849302117, "Nature", "Nature (fr)", "<description fr>"), "en": Edition("en", "nature-en.apkg", "nature-en-v1", 1849302118, "Nature", "Nature (en)", "<description en>")}`
  - `guid(card: Card, edition: Edition) -> str` = `genanki.guid_for(edition.namespace, card.id)`
  - `anki_deck_id(edition: Edition, path: str) -> int` = `(int.from_bytes(sha256(f"{edition.namespace}::{path}".encode()).digest()[:4], "big") >> 1) + 1`
  - `subdeck(card: Card, base: Base, lang: str) -> str` = `"<level name>::<region name>::<group name>"`
  - `fields(card: Card) -> list[str]` — each text passed through `html.escape`; images → `<img src="…" alt="…">` (alt = escaped prompt); `img:` in `details` → `<img>`; lines joined with `<br>`; sources and credits as links.
  - `build_apkg(cards, base, root, out, edition) -> Path`; `build_engrami(cards, base, root, out, edition) -> Path` (`<out>/<lang>/deck.json`, `version = os.environ.get("ENGRAMI_VERSION") or "local"`, `generator = "nature"`, notetype `id = "species"`, `anki_id = model_id`, `media = []`, JSON `ensure_ascii=False`); `build_preview(cards, base, root, out, edition) -> Path` (`<out>/<lang>/index.html`, front then back of each card).

Templates: front = `Prompt` + `Images`; back = `{{FrontSide}}<hr id="answer">` + `Answer` + `Details` + `Credits` (small) + `Sources` (small). Images limited in height, two images side by side when there are two. Plain style, readable in Anki's dark mode.

- [ ] **Step 1: failing tests**

```python
def test_guid_is_stable(): assert guid(card_id("identify::sp-000001"), EDITIONS["fr"]) == genanki.guid_for("nature-fr-v1", "identify::sp-000001")
def test_editions_have_distinct_identities(): fr, en = EDITIONS["fr"], EDITIONS["en"]; assert fr.namespace != en.namespace and fr.model_id != en.model_id
def test_subdeck_path(): assert subdeck(card, base, "fr") == "1 · Incontournables::Europe::Arbres et arbustes"
def test_text_is_escaped(): f = fields(make_card(answer='Chêne <b>"rouvre"</b> & co')); assert "&lt;b&gt;" in f[3] and "&amp;" in f[3]
def test_engrami_output_passes_engrami_check(tmp_path): build_engrami(cards, base, ROOT, tmp_path, EDITIONS["fr"]); assert check_dist(tmp_path) == []
def test_apkg_is_written(tmp_path): assert build_apkg(cards, base, ROOT, tmp_path, EDITIONS["en"]).name == "nature-en.apkg"
def test_deck_ids_are_deterministic(): assert anki_deck_id(EDITIONS["fr"], "1::europe::arbres") == anki_deck_id(EDITIONS["fr"], "1::europe::arbres")
```

(`anki_deck_id` takes the path as ids — `"<level>::<region>::<group>"` — never the displayed names: renaming a group must not change the id of the Anki deck.)

- [ ] **Steps 2-4:** FAIL → implement → PASS. Commit `"Build the Anki package, the engrami deck and a preview"`.

---

### Task 10: toxicity review (`make review`, `approve-toxicity`)

**Files:**
- Create: (in `src/nature/base/review.py`) the functions below
- Test: `tests/test_review.py`

**Interfaces:**
- Consumes: `pending_toxicity`, `toxicity_hash` (3); `Base`, `ToxicityReview` (2).
- Produces:
  - `write_review_page(base: Base, catalog: Catalog | None, out: Path) -> Path` — `build/review/toxicity.html`: for each pending toxicity, the species (name, Latin name, photo if there is a catalog), parts, targets, severity, fr and en texts, clickable sources, and the exact command to run to approve.
  - `approve_toxicity(root: Path, species_id: str, by: str, on: date) -> None` — reloads the base, refuses a species without a toxicity (`ValueError`), writes/replaces the entry in `data/toxicity-reviews.yml` (YAML sorted by id) with the current hash.

- [ ] **Step 1: failing tests**: the page lists exactly the `pending` species; `approve_toxicity` then `toxicity_state == "approved"`; refuses a species without a toxicity; approving twice keeps a single entry.
- [ ] **Steps 2-4:** FAIL → implement → PASS. Commit `"Let Nayan review toxicities in one page and approve them"`.

---

### Task 11: release checks (`make release-check`)

**Files:**
- Create: `src/nature/release_check.py`
- Modify: `scripts/record_fixtures.py`
- Test: `tests/test_release_check.py`

**Interfaces:**
- Consumes: `Base`, `Catalog` (2, 6); `Inat`, `photo_url`, `ALLOWED_LICENSES` (4); `external_ids`, `french_name` (5); `COMMON_THRESHOLD` (6); `Transport.head` (1).
- Produces:
  - `BLOCKING = frozenset({"taxon-inactive", "taxon-renamed", "taxon-rank", "photo-missing", "photo-license", "photo-offline", "source-offline"})`; `WARNING = frozenset({"countries-changed", "french-name-differs"})`
  - `@dataclass(frozen=True) class Problem: species_id: str; kind: str; detail: str`
  - `@dataclass(frozen=True) class Report: problems: tuple[Problem, ...]; checked: dict[str, int]` with `blocking() -> list[Problem]`.
  - `release_check(base: Base, catalog: Catalog, transport: Transport) -> Report`
  - `write_report(report: Report, out: Path) -> tuple[Path, Path]` — `build/release-report.json` and `build/release-report.md` (blocking problems first, then warnings, then the counters).

Checks, for each species (deck and references):
- taxon: `is_active`, no `synonym_ids`, same Latin name, same rank as in the catalog (otherwise `taxon-inactive`, `taxon-renamed`, `taxon-rank`, `detail` = old → new and replacement ids);
- each catalog photo: still in the `taxon_photos` (`photo-missing`), licence still allowed (`photo-license`), `head(photo_url(photo))` = 200 (`photo-offline`);
- countries: recomputation of the common countries; difference → `countries-changed` (`detail` = `+xx -yy`);
- French name: TAXREF ≠ the catalog's `names["fr"]` → `french-name-differs`;
- sources: each URL of `habitat.sources` and `toxicity.sources`, once each, `head` in 200-399 (otherwise `source-offline`). Sites that refuse `HEAD` (405) are retried with `GET` via a `get_status(url) -> int` added to the transport if needed.

- [ ] **Step 1:** add to the script the `release_check` calls on the test base; `make record`.
- [ ] **Step 2: failing tests**: compliant catalog → `report.blocking() == []`; taxon returned inactive (stub) → blocking `taxon-inactive`; photo missing from the `taxon_photos` → `photo-missing`; licence changed to `cc-by-nc` → `photo-license`; `head` 404 → `photo-offline`; one extra country → non-blocking `countries-changed`; the Markdown report starts with the blocking problems.
- [ ] **Steps 3-5:** FAIL → implement → PASS. Commit `"Add release checks against iNaturalist, TAXREF and sources"`.

---

### Task 12: commands and CI

**Files:**
- Create: `src/nature/cli.py`, `.github/workflows/check.yml`, `.github/workflows/release.yml`, `.github/workflows/weekly.yml`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `main(argv: list[str] | None = None) -> int`; commands:
  - `fetch` → `fetch_catalog` + `save_catalog("data/catalog.yml")` (live);
  - `propose --region europe --group <id> [--limit 200]` → `build/proposals/<region>-<group>.csv` (live);
  - `validate` → `validate(base, catalog)` + generated cards: unique ids, none in `retired_cards`; prints the number of cards per edition; exit code 1 if there is an `Issue`;
  - `build` → `validate` then, per edition, `build_apkg` (`dist/`), `build_engrami` (`dist/engrami/`), `build_preview` (`build/preview/`);
  - `check` → ruff check, ruff format --check, pytest, then `validate`;
  - `review` → `write_review_page` and a console list of the pending species;
  - `approve-toxicity <sp-id> --by <name>` → `approve_toxicity(…, on=date.today())`;
  - `new-id` → prints the next free id (`max` of the existing and retired ids + 1, on 6 digits);
  - `release-check` → `release_check` + `write_report`; exit code 1 if there is a blocking problem.
  Errors (`ValueError`, `OSError`, `NetworkError`) → message `Erreur : …` (Error: …) on stderr, exit code 1.

CI:
- `check.yml` (PR and push to `main`): checkout, `astral-sh/setup-uv@v6` (`version: '0.9.4'`, cache), `uv sync --frozen --extra dev --python 3.13`, `make check`, `make build`, `NayanChauveau/engrami/action@v0` (`command: check`, `path: dist/engrami`), upload of the `.apkg` files and of `build/preview/`. **Does not publish.**
- `release.yml` (push of a `v*` tag): the same, then `make release-check` (blocking; report as an artifact), `ENGRAMI_VERSION` = commit date + short sha (like the art deck), publishing with `NayanChauveau/engrami/action@v0` (`command: publish`, `hub-url: https://engrami.app`, secret `ENGRAMI_TOKEN`) with one retry after 60 s, and `.apkg` files attached to the GitHub release (`gh release create "$GITHUB_REF_NAME" dist/*.apkg --generate-notes`, permission `contents: write`).
- `weekly.yml` (`schedule: cron: "0 5 * * 1"` and `workflow_dispatch`): `make release-check`; on failure, the job fails (GitHub notifies the owner) and the report is an artifact. Does not publish.

- [ ] **Step 1: failing tests**: `main(["validate", "--root", FIXTURE_ROOT]) == 0` on a valid base and `1` with a reused retired id; `main(["new-id", …])` prints `sp-000004` when the largest id (retired ones included) is `sp-000003`; `main(["build", …])` writes `dist/nature-fr.apkg` and `dist/engrami/fr/deck.json` in a temporary folder; `release-check` with a recorded transport returns 0 (transport injected through a module variable `TRANSPORT_FACTORY` that the test replaces).
- [ ] **Steps 2-4:** FAIL → implement → PASS; `make check` → green.
- [ ] **Step 5:** commit `"Wire the commands and the CI: check on push, publish on tags, weekly checks"`.

---

### Task 13: real data and end-to-end demonstration

**Files:**
- Modify: `data/regions.yml` (countries of Europe), `README.md` (user guide)
- Create: `data/species/arbres.yml`, `data/species/oiseaux.yml`, `data/species/fleurs.yml`, `data/species/references.yml`, `data/catalog.yml` (generated)

- [ ] **Step 1: countries.** Confirm the id of the « Europe » place (`GET /v1/places/97391`) and list its countries: `GET /v1/places/nearby` or `/v1/places/autocomplete?q=<country>` with `admin_level=0`. Write each country into `regions.yml` (2-letter ISO code in lower case, fr/en names, `inat_place_id`). The countries kept are those that iNaturalist's Europe place contains (spec § 5). Check: `uv run nature validate` passes.
- [ ] **Step 2: 5 demonstration entries**, written in our own words with cited sources (INPN, Tela Botanica, poison control centres…), in fr and en:
  - `sp-000001` Quercus robur (`arbres`, level 1, `reviewed`), confusion with `sp-000005`;
  - `sp-000002` Erithacus rubecula (`oiseaux`, level 1, `reviewed`);
  - `sp-000003` Bellis perennis (`fleurs`, level 1, `reviewed`);
  - `sp-000004` Taxus baccata (`arbres`, level 1) with a toxicity (`very-toxic` or `deadly` depending on the source; targets humans, children, dogs, cats, horses, livestock; all parts except the red flesh of the aril), `status: draft` as long as Nayan has not approved it;
  - `sp-000005` Quercus petraea, `role: reference` (lookalike of Quercus robur).
- [ ] **Step 3:** `make fetch` (real network) → `data/catalog.yml`; check by hand the French names, families, photos (open 2 URLs) and countries.
- [ ] **Step 4:** `make build` → open `build/preview/fr/index.html` and check each card (front, back, credits, sources). Expected: 4 cards per reviewed species (`identify`, `family`, `recognize`, `habitat`) × 3 + 1 `pair` = 13 cards per edition; no card for the yew.
- [ ] **Step 5:** `make review` → `build/review/toxicity.html` lists the yew. **Stop here for the yew:** it is up to Nayan to run `uv run nature approve-toxicity sp-000004 --by Nayan` after review, then to set the entry to `reviewed`.
- [ ] **Step 6:** `make release-check` (real network) → 0 blocking problems; attach the report.
- [ ] **Step 7:** `README.md`: what the deck is for, file tree, commands (`fetch`, `propose`, `validate`, `build`, `review`, `release-check`), who approves what, how to publish (`v*` tag).
- [ ] **Step 8:** `make check` → green; commit `"Add the European countries and five demonstration species"`.

---

## What is waiting for Nayan at the end of the plan

- Review and approve the yew's toxicity (`make review`, then `approve-toxicity`).
- Create the GitHub repository `anki-deck-nature` and add the `ENGRAMI_TOKEN` secret before the first release (nothing is pushed without his agreement).
- Check that the deck id `nature` is free on engrami.app.
