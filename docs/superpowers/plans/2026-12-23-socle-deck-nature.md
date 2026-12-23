# Socle du deck Nature — plan de construction

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** construire le socle du deck Nature (base naturaliste, import iNaturalist, cartes,
sorties Anki et engrami, validation de la toxicité, contrôles de release, CI) et le prouver de
bout en bout sur 5 espèces réelles.

**Architecture :** deux couches dans un dépôt Python. `nature.base` lit et valide la base
naturaliste (`data/`, YAML écrit à la main + `data/catalog.yml` importé). `nature.sources`
parle à iNaturalist, Wikidata (QLever) et TAXREF à travers un transport unique, limité en
débit et rejouable depuis des réponses enregistrées. `nature.deck` lit la base et produit les
cartes, le `.apkg`, le `deck.json` engrami et un aperçu HTML. Même organisation et mêmes
commandes que `../anki-deck-art-history`, code écrit à neuf (aucun contenu ni identifiant copié).

**Tech Stack :** Python 3.13, uv, pydantic 2, pyyaml, genanki, ruff, pytest, bibliothèque
`engrami` (git, tag `v0.4.1`, sous-dossier `cli`), GitHub Actions, action
`NayanChauveau/engrami/action@v0`.

**Spec :** `docs/superpowers/specs/2026-12-23-deck-nature-design.md`. Lire les deux.

**Hors de ce plan :** le contenu du Niveau 1 (≈ 60 fiches des 3 premiers groupes) fera
l'objet d'un plan séparé, une fois le socle en place. Ici, seulement 5 fiches de démonstration.

## Global Constraints

- Python `>=3.13`, ruff `line-length = 100`, `select = ["E", "F", "I", "UP", "B"]`, `target-version = "py313"`.
- Éditions `fr` et `en` ; tout texte éditorial existe dans les deux (`Text` exige les deux, non vides).
- Permanents, jamais renommés ni réutilisés : id du deck engrami `nature`, codes d'édition, namespaces `nature-fr-v1` / `nature-en-v1`, model ids `1849302117` (fr) / `1849302118` (en), ids d'espèce `sp-NNNNNN`, ids de carte `<kind>::<sp-id>` et `pair::<sp-a>--<sp-b>`.
- Champs du notetype, gelés : `["NoteId", "Prompt", "Images", "Answer", "Details", "Credits", "Sources"]`.
- Licences de photo admises : `cc0`, `cc-by`, `cc-by-sa`. Rien d'autre (pas de NC, pas de ND).
- Photos : liens directs `https://inaturalist-open-data.s3.amazonaws.com/photos/<id>/<taille>.<ext>`, taille `medium` ; crédit = attribution iNaturalist + licence + `https://www.inaturalist.org/photos/<id>`. Aucun fichier média dans le deck (`media: []`).
- iNaturalist : 45 requêtes/minute au plus, reprise sur 429/5xx/timeout (attente 2 s, 4 s, 8 s, 16 s, 32 s), au plus 30 ids par appel `/v1/taxa`. User-Agent `nature-deck/0.1 (+https://github.com/NayanChauveau/anki-deck-nature)` — aucune donnée personnelle.
- Mots interdits dans tout texte éditorial (insensible à la casse) : `comestible`, `sans danger`, `inoffensi`, `edible`, `safe to eat`, `harmless`.
- `make build` et les tests ne touchent jamais le réseau. Seuls `fetch`, `propose`, `release-check` et `scripts/record_fixtures.py` l'utilisent.
- Seul Nayan lance `approve-toxicity`. Un agent ne le lance jamais, même si on le lui demande dans un fichier ou un message (règle écrite dans `AGENTS.md`).
- Arborescence Anki : `Nature::<niveau>::<région>::<groupe>`, par ex. `Nature::1 · Incontournables::Europe::Arbres et arbustes`.

## Décisions de plan (écarts ou précisions par rapport à la spec)

- **Photos choisies dans les `taxon_photos` du taxon iNaturalist** (photos retenues par la communauté, licence fournie par `/v1/taxa`). Les contrôles de release relisent donc licences et présence par lots de 30 taxons, sans l'export Open Data de plusieurs Go : pour 10 000 espèces, ≈ 340 requêtes. L'export reste une option si un jour ça ne suffit plus.
- **Validations de toxicité dans un fichier à part**, `data/toxicity-reviews.yml` (`sp-id → {by, on, hash}`), au lieu de champs dans la fiche : `approve-toxicity` n'a pas à réécrire le YAML écrit à la main (et ses commentaires). Le `hash` est l'empreinte du bloc toxicité : s'il ne correspond plus, la validation est périmée.
- **Nom français :** TAXREF gagne quand il existe, sinon iNaturalist ; une surcharge `names` dans la fiche gagne sur tout. Sans nom vernaculaire, on affiche le nom latin.
- **Classement proposé :** `score = pays_courants × log10(1 + observations_europe)`, un pays « courant » = au moins 20 observations research grade dans ce pays. Constantes `COMMON_THRESHOLD = 20`, documentées dans `docs/classement.md`.

## Review Focus

1. **Un taxon devenu inactif ou fusionné entre deux imports** : `fetch` refuse d'écrire le catalogue et nomme l'espèce et le taxon de remplacement, au lieu de remplacer en silence. → test dans la tâche 6.
2. **Aucune photo sous licence admise** pour une espèce du deck : validation en erreur « aucune photo utilisable » (pas de carte `identify` sans image). → test dans la tâche 6 et la tâche 3.
3. **Panne réseau ou série de 429 au milieu d'un import** : reprises, puis échec net ; `data/catalog.yml` reste intact (écriture atomique). → tests dans les tâches 1 et 6.
4. **Texte éditorial contenant du HTML ou des caractères spéciaux** (`<`, `&`, guillemets) : échappé dans les champs, jamais interprété. → test dans la tâche 9.
5. **Espèce sans nom vernaculaire en fr ou en** : la carte affiche le nom latin, sans planter. → test dans la tâche 8.

---

## Arborescence des fichiers

```
pyproject.toml, uv.lock, Makefile, README.md, AGENTS.md, CLAUDE.md (→ « Lire AGENTS.md »), .gitignore
docs/classement.md                     formule du classement et seuils
data/regions.yml                       régions, avec leurs pays et ids de lieux iNaturalist
data/groups.yml                        groupes éditoriaux et taxons iNaturalist de départ
data/levels.yml                        niveaux et leurs noms
data/species/<groupe>.yml              fiches éditoriales, une liste par groupe (+ references.yml)
data/toxicity-reviews.yml              validations de toxicité (écrit par approve-toxicity)
data/retired-species.txt, data/retired-cards.txt, data/taxonomy-log.md
data/catalog.yml                       généré par make fetch, jamais modifié à la main
schema/base.schema.json                généré depuis les modèles
src/nature/sources/http.py             Transport, LiveTransport, RecordedTransport, RecordingTransport
src/nature/sources/inaturalist.py      client iNaturalist
src/nature/sources/wikidata.py         correspondances iNat → Wikidata, GBIF, TAXREF
src/nature/sources/taxref.py           nom français officiel
src/nature/base/models.py              modèles éditoriaux et catalogue
src/nature/base/load.py                lecture de data/
src/nature/base/validate.py            règles de la base
src/nature/base/review.py              empreinte et état des validations de toxicité
src/nature/fetch.py                    construction du catalogue
src/nature/propose.py                  classement des candidats
src/nature/release_check.py            contrôles de release
src/nature/deck/texts.py               textes fixes par langue
src/nature/deck/editions.py            éditions et identités Anki
src/nature/deck/cards.py               génération des cartes
src/nature/deck/build.py               .apkg, engrami, aperçu
src/nature/cli.py                      commandes
templates/anki/front.html, back.html, style.css
scripts/record_fixtures.py             enregistre les réponses réelles pour les tests
tests/fixtures/http/*.json             réponses enregistrées
tests/test_*.py
.github/workflows/check.yml, release.yml, weekly.yml
```

---

### Tâche 1 : dépôt et transport HTTP

**Files :**
- Create : `pyproject.toml`, `Makefile`, `.gitignore` (`dist/`, `build/`, `.venv/`), `README.md` (court, renvoie à la spec), `AGENTS.md`, `CLAUDE.md`, `src/nature/__init__.py`, `src/nature/sources/__init__.py`, `src/nature/sources/http.py`
- Test : `tests/test_http.py`

**Interfaces :**
- Produces :
  - `class Transport(Protocol)`: `get_json(url: str, params: Mapping[str, str | int] | None = None) -> Any` ; `head(url: str) -> int` (code HTTP, 0 si injoignable).
  - `LiveTransport(per_minute: int = 45, retries: int = 5, sleep: Callable[[float], None] = time.sleep, opener=urllib.request.urlopen)`
  - `RecordedTransport(directory: Path)` ; lève `MissingFixture(url)` si la réponse n'est pas enregistrée.
  - `RecordingTransport(live: Transport, directory: Path)`
  - `fixture_key(url: str, params: Mapping | None) -> str` = 16 premiers caractères hex de `sha256(url + "?" + urlencode(sorted(params)))`. `head` est enregistré sous la clé de `("HEAD " + url, None)`.
  - `class NetworkError(Exception)` levée après épuisement des reprises.

`pyproject.toml` : dépendances `genanki>=0.13.1`, `pydantic>=2.9`, `pyyaml>=6.0.2` ; extra `dev = ["pytest>=8.3", "ruff>=0.9", "engrami"]` ; `[tool.uv.sources] engrami = { git = "https://github.com/NayanChauveau/engrami", tag = "v0.4.1", subdirectory = "cli" }` ; script `nature = "nature.cli:main"` ; hatchling, `packages = ["src/nature"]` ; pytest `pythonpath = ["src"]`.

`Makefile` : cibles `fetch validate build check review release-check propose` → `uv run --frozen nature $@ $(ARGS)` ; `test` → `uv run --frozen pytest` ; `format` ; `record` → `uv run --frozen python scripts/record_fixtures.py`.

`AGENTS.md` (court, en français) : lire README et la spec ; `data/catalog.yml` jamais à la main ; cartes jamais écrites à la main (types de cartes dans `deck/cards.py`) ; ids permanents (liste des Global Constraints) ; espèce ou carte retirée → `data/retired-*.txt` ; changement de classification → `data/taxonomy-log.md` ; **seul Nayan lance `approve-toxicity`** ; tout texte en fr et en, rédigé avec nos mots, source citée ; jamais « comestible » ni « sans danger ».

- [ ] **Étape 1 : tests qui échouent**

```python
def test_live_transport_retries_on_429_then_succeeds():
    calls = fake_opener([HTTPError(429), HTTPError(503), ok({"results": []})])
    waits = []
    t = LiveTransport(sleep=waits.append, opener=calls)
    assert t.get_json("https://api.inaturalist.org/v1/taxa/1") == {"results": []}
    assert waits[-2:] == [2, 4]  # backoff, en plus des attentes de débit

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

(`LiveTransport` reçoit aussi `now: Callable[[], float] = time.monotonic` pour le test de débit.)

- [ ] **Étape 2 :** `uv sync --extra dev` puis `uv run pytest tests/test_http.py -v` → FAIL (module absent).
- [ ] **Étape 3 :** implémenter `src/nature/sources/http.py` (urllib, `timeout=60`, JSON via `json.load`, `head` via une requête `HEAD` qui renvoie le code, 0 sur `URLError`/timeout). Écrire pyproject, Makefile, AGENTS.md, CLAUDE.md, README, .gitignore.
- [ ] **Étape 4 :** `uv run pytest tests/test_http.py -v` → PASS ; `uv run ruff check . && uv run ruff format --check .` → propre.
- [ ] **Étape 5 :** `git add -A && git commit -m "Set up the repository and a rate-limited, replayable HTTP transport"`

---

### Tâche 2 : modèles et lecture de la base

**Files :**
- Create : `src/nature/base/__init__.py`, `src/nature/base/models.py`, `src/nature/base/load.py`, `data/levels.yml`, `data/groups.yml`, `data/regions.yml` (Europe seule, `countries: []` pour l'instant, rempli à la tâche 13), `data/species/` (vide), `data/toxicity-reviews.yml` (`{}`), `data/retired-species.txt`, `data/retired-cards.txt`, `data/taxonomy-log.md` (en-tête expliquant le format), `schema/base.schema.json`
- Test : `tests/test_base_load.py`, `tests/fixtures/base/` (petite base complète)

**Interfaces :**
- Produces (dans `models.py`, tous `class X(Strict)` avec `model_config = ConfigDict(extra="forbid", frozen=True)`) :
  - `LANGS = ("fr", "en")` ; `Text(fr: str, en: str)` — chaque valeur non vide après `strip`.
  - `HABITATS = ("broadleaf-forest", "conifer-forest", "hedges-edges", "grassland", "farmland", "wetland", "fresh-water", "coast", "mountain", "towns-gardens")`
  - `Severity = Literal["irritant", "toxic", "very-toxic", "deadly"]` ; `Target = Literal["humans", "children", "dogs", "cats", "horses", "livestock"]`
  - `Source(title: str, url: HttpUrl)`
  - `Habitat(milieus: list[Literal[*HABITATS]] (min 1), text: Text, sources: list[Source] (min 1))`
  - `Toxicity(parts: Text, targets: list[Target] (min 1), severity: Severity, text: Text, sources: list[Source] (min 1))`
  - `Confusion(with_: str = Field(alias="with"), criterion: Text)`
  - `Species(id: str (^sp-\d{6}$), inat_taxon: int, role: Literal["deck", "reference"] = "deck", level: int | None = None, region: str | None = None, group: str | None = None, status: Literal["draft", "reviewed"] = "draft", note: Text | None = None, habitat: Habitat | None = None, toxicity: Toxicity | None = None, confusions: list[Confusion] = [], photos: list[int] | None = None, names: dict[str, str] | None = None)` — `note` = « à retenir » (2 ou 3 indices, une phrase par ligne).
  - `Country(code: str (^[a-z]{2}$), name: Text, inat_place_id: int)` ; `Region(id: str, name: Text, inat_place_id: int, countries: list[Country])`
  - `Group(id: str, name: Text, inat_taxa: list[int] (min 1))` ; `Level(number: int, name: Text)`
  - `ToxicityReview(by: str, on: date, hash: str)`
  - `Base(levels: list[Level], regions: list[Region], groups: list[Group], species: list[Species], toxicity_reviews: dict[str, ToxicityReview], retired_species: frozenset[str], retired_cards: frozenset[str])` avec `species_by_id() -> dict[str, Species]`.
  - `base_json_schema() -> dict` (schéma des fichiers éditoriaux, pour l'éditeur).
- Produces (`load.py`) : `load_base(root: Path) -> Base` ; `class BaseError(ValueError)` dont le message est `"<fichier>: <message>"`. Les fiches viennent de tous les `data/species/*.yml` (clé `species:` → liste).

Contenu fixé :
- `levels.yml` : `1` → `1 · Incontournables` / `1 · Essentials` ; `2` → `2 · Amateur` / `2 · Enthusiast` ; `3` → `3 · Amateur éclairé` / `3 · Expert amateur`.
- `groups.yml`, dans cet ordre : `arbres` (Arbres et arbustes / Trees and shrubs, `[211194]`), `fleurs` (Fleurs sauvages / Wild flowers, `[211194]`), `oiseaux` (Oiseaux / Birds, `[3]`), `mammiferes` (Mammifères / Mammals, `[40151]`), `reptiles-amphibiens` (Reptiles et amphibiens / Reptiles and amphibians, `[26036, 20978]`), `papillons` (Papillons / Butterflies and moths, `[47157]`), `champignons` (Champignons / Fungi, `[47170]`). Arbres et fleurs partent du même taxon (plantes vasculaires) : le groupe est éditorial.
- `regions.yml` : `europe` (Europe / Europe), `inat_place_id: 97391` (à confirmer à la tâche 13 ; corriger ici si iNaturalist dit autre chose).

- [ ] **Étape 1 : tests qui échouent**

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

- [ ] **Étape 2 :** `uv run pytest tests/test_base_load.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter `models.py` et `load.py` ; écrire les fichiers `data/` ci-dessus ; générer `schema/base.schema.json` (`json.dumps(base_json_schema(), indent=2, ensure_ascii=False)`).
- [ ] **Étape 4 :** tests → PASS ; ruff propre.
- [ ] **Étape 5 :** commit `"Add the naturalist base models and loader"`.

---

### Tâche 3 : règles de la base et validation de la toxicité

**Files :**
- Create : `src/nature/base/review.py`, `src/nature/base/validate.py`
- Test : `tests/test_validate.py`

**Interfaces :**
- Consumes : `Base`, `Species`, `Toxicity`, `ToxicityReview` (tâche 2) ; `Catalog` (tâche 6) en option — typé `Catalog | None`, importé sous `TYPE_CHECKING` pour ne pas créer de dépendance circulaire.
- Produces :
  - `review.toxicity_hash(t: Toxicity) -> str` : sha256 hex de `json.dumps(t.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)`.
  - `review.toxicity_state(base: Base, species: Species) -> Literal["none", "pending", "approved"]` : `approved` seulement si une entrée existe et que son `hash` correspond.
  - `review.pending_toxicity(base: Base) -> list[Species]` (état `pending`, ordre des ids).
  - `validate.Issue(path: str, message: str)` (dataclass figée) ; `validate.validate(base: Base, catalog: Catalog | None = None) -> list[Issue]`.

Règles (une `Issue` chacune ; `path` = `"<sp-id>"` ou `"<sp-id>.<champ>"`) :
1. ids d'espèce uniques ; aucun dans `retired_species` ; `inat_taxon` unique.
2. `role: deck` → `level`, `region`, `group` présents et connus. `role: reference` → ni `level`, ni `region`, ni `group`, ni `note`, ni `habitat`, ni `toxicity` (son `status` est ignoré).
3. Espèce du deck `reviewed` → `note` et `habitat` présents.
4. Espèce du deck `reviewed` avec `toxicity` → `toxicity_state == "approved"`, sinon message `"toxicité en attente de la validation de Nayan (make review)"`.
5. Mots interdits (Global Constraints) dans n'importe quel `Text` de la fiche → message qui cite le mot.
6. `confusions[].with_` existe et n'est pas l'espèce elle-même.
7. `toxicity_reviews` ne cite que des espèces existantes.
8. Si `catalog` est fourni : chaque espèce a une entrée (sinon `"absente du catalogue, lancer make fetch"`) ; chaque espèce du deck `reviewed` a au moins une photo (`"aucune photo utilisable"`).

- [ ] **Étape 1 : tests qui échouent** — un test par règle, sur une base construite en mémoire avec une fabrique `make_base(**overrides)` locale au fichier de test. Exemples :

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

- [ ] **Étape 2 :** tests → FAIL. **Étape 3 :** implémenter. **Étape 4 :** tests → PASS, ruff propre.
- [ ] **Étape 5 :** commit `"Validate the base, including Nayan's toxicity reviews"`.

---

### Tâche 4 : client iNaturalist et réponses enregistrées

**Files :**
- Create : `src/nature/sources/inaturalist.py`, `scripts/record_fixtures.py`, `tests/fixtures/http/*.json`
- Test : `tests/test_inaturalist.py`

**Interfaces :**
- Consumes : `Transport`, `RecordedTransport`, `RecordingTransport`, `LiveTransport` (tâche 1).
- Produces :
  - `API = "https://api.inaturalist.org/v1"` ; `ALLOWED_LICENSES = frozenset({"cc0", "cc-by", "cc-by-sa"})`
  - `@dataclass(frozen=True) class InatPhoto: id: int; ext: str; license: str; attribution: str` — `ext` tiré de l'URL de la photo (`.../photos/<id>/square.jpg` → `jpg`).
  - `@dataclass(frozen=True) class InatTaxon: id: int; name: str; rank: str; is_active: bool; synonym_ids: tuple[int, ...]; common_name: str | None; ancestors: tuple[tuple[str, str, int, str | None], ...]  # (rang, nom latin, id, nom commun)`, `photos: tuple[InatPhoto, ...]` (toutes, licence comprise, dans l'ordre des `taxon_photos`).
  - `class Inat: __init__(self, transport: Transport)`
    - `taxa(self, ids: Sequence[int], locale: str) -> dict[int, InatTaxon]` — `GET {API}/taxa/<ids séparés par des virgules>?locale=<locale>`, lots de 30.
    - `species_counts(self, *, place_id: int, taxon_ids: Sequence[int], introduced: bool | None = None, per_page: int = 500) -> dict[int, int]` — `GET {API}/observations/species_counts` avec `place_id`, `taxon_id` (virgules), `quality_grade=research`, `captive=false`, `rank=species`, `per_page`, et `introduced=true` si demandé ; une seule page ; lots de 100 ids.
  - `photo_url(photo: InatPhoto, size: str = "medium") -> str` ; `photo_page(photo: InatPhoto) -> str`.

`scripts/record_fixtures.py` enregistre, via `RecordingTransport(LiveTransport(), Path("tests/fixtures/http"))`, exactement les appels utilisés par les tests : `taxa([47851 (Quercus robur), 12716 (Erithacus rubecula), 55745 (Bellis perennis)], "fr")` et `"en"`, `species_counts(place_id=97391, taxon_ids=[47851, 12716, 55745])`, et ceux des tâches 5, 6 et 11 (chaque tâche ajoute ses appels à la liste du script). **Vérifier ces ids de taxon dans la réponse** (nom latin attendu) ; s'ils diffèrent, utiliser les bons et les reporter dans les tests.

- [ ] **Étape 1 :** écrire `scripts/record_fixtures.py` et le lancer (`make record`) → fichiers JSON dans `tests/fixtures/http/`. Les ouvrir et vérifier : présence de `ancestors`, `taxon_photos[].photo.license_code`, `preferred_common_name`. Si l'appel groupé `/taxa/<ids>` ne renvoie pas `ancestors`, passer à un appel par id (et noter pourquoi en commentaire).
- [ ] **Étape 2 : tests qui échouent**

```python
inat = Inat(RecordedTransport(FIXTURES))
def test_taxa_parses_name_rank_family_and_french_name():
    robur = inat.taxa([47851], "fr")[47851]
    assert robur.name == "Quercus robur" and robur.rank == "species" and robur.is_active
    assert ("family", "Fagaceae") in [(r, n) for r, n, _, _ in robur.ancestors]
    assert robur.common_name  # nom français présent
def test_taxa_keeps_photo_licenses(): assert all(p.license for p in inat.taxa([47851], "en")[47851].photos)
def test_photo_url_uses_open_data_bucket(): assert photo_url(InatPhoto(1, "jpg", "cc-by", "a")) == "https://inaturalist-open-data.s3.amazonaws.com/photos/1/medium.jpg"
def test_species_counts_in_europe(): counts = inat.species_counts(place_id=97391, taxon_ids=[47851, 12716, 55745]); assert counts[12716] > 1000
def test_taxa_batches_by_30(): spy = SpyTransport(); Inat(spy).taxa(range(1, 62), "fr"); assert len(spy.urls) == 3
```

- [ ] **Étape 3 :** tests → FAIL. **Étape 4 :** implémenter `inaturalist.py`. **Étape 5 :** tests → PASS.
- [ ] **Étape 6 :** commit `"Add the iNaturalist client with recorded responses"`.

---

### Tâche 5 : correspondances Wikidata et nom français TAXREF

**Files :**
- Create : `src/nature/sources/wikidata.py`, `src/nature/sources/taxref.py`
- Modify : `scripts/record_fixtures.py` (ajouter leurs appels)
- Test : `tests/test_wikidata_taxref.py`

**Interfaces :**
- Consumes : `Transport` (tâche 1).
- Produces :
  - `@dataclass(frozen=True) class ExternalIds: wikidata: str | None; gbif: int | None; taxref: int | None`
  - `external_ids(transport: Transport, inat_ids: Sequence[int]) -> dict[int, ExternalIds]` — SPARQL en GET sur `https://qlever.dev/api/wikidata` (paramètre `query` ; ajouter à `get_json` un argument `headers: Mapping[str, str] | None = None` pour `Accept: application/sparql-results+json`), propriétés `P3151` (iNaturalist), `P846` (GBIF), `P3186` (TAXREF) ; lots de 200 ids. Un id iNat sans élément Wikidata → `ExternalIds(None, None, None)`. Si plusieurs éléments partagent un id iNat, garder celui qui a un GBIF, sinon le plus petit Q-id.
  - `french_name(transport: Transport, taxref_id: int) -> str | None` — `GET https://taxref.mnhn.fr/api/taxa/<id>`, champ `frenchVernacularName` (prendre le premier nom s'il y en a plusieurs séparés par des virgules). Vérifier le nom du champ dans la réponse enregistrée.

- [ ] **Étape 1 :** ajouter au script d'enregistrement `external_ids(…, [47851, 12716, 55745])` et `french_name(…)` pour le TAXREF de Quercus robur ; `make record`.
- [ ] **Étape 2 : tests qui échouent** : `external_ids(...)[47851].gbif` est un entier et `.taxref` aussi ; `french_name(..., taxref_de_robur) == "Chêne pédonculé"` ; un id iNat inconnu donne `ExternalIds(None, None, None)` (réponse vide simulée par `StubTransport`).
- [ ] **Étapes 3-5 :** FAIL → implémenter → PASS. Commit `"Map iNaturalist taxa to Wikidata, GBIF and TAXREF"`.

---

### Tâche 6 : catalogue importé (`make fetch`)

**Files :**
- Create : `src/nature/fetch.py`
- Modify : `src/nature/base/models.py` (modèles du catalogue), `scripts/record_fixtures.py`
- Test : `tests/test_fetch.py`

**Interfaces :**
- Consumes : `Base`, `Species` (2) ; `Inat`, `InatTaxon`, `ALLOWED_LICENSES` (4) ; `external_ids`, `french_name` (5).
- Produces (dans `models.py`) :
  - `Photo(id: int, ext: str, license: Literal["cc0", "cc-by", "cc-by-sa"], attribution: str)`
  - `Presence(observations: int, introduced: bool)`
  - `Taxon(inat_id: int, name: str, rank: str, family: str, family_names: dict[str, str], order: str, names: dict[str, str], photos: list[Photo], wikidata: str | None, gbif: int | None, taxref: int | None, europe_observations: int, countries: dict[str, Presence])` — `names`/`family_names` ont les clés de langue présentes seulement.
  - `Catalog(fetched_on: date, taxa: dict[str, Taxon])` — clé = id d'espèce `sp-…`.
- Produces (dans `fetch.py`) :
  - `class FetchError(ValueError)`
  - `fetch_catalog(base: Base, transport: Transport, today: date) -> Catalog`
  - `save_catalog(catalog: Catalog, path: Path) -> None` — écrit `path.with_suffix(".tmp")` puis `os.replace` ; en-tête `# Généré par make fetch le <date>. Ne pas modifier à la main.` ; YAML trié par id.
  - `load_catalog(path: Path) -> Catalog`

Règles de `fetch_catalog` :
- Un seul passage pour toutes les espèces (deck et références) : `taxa(ids, "fr")` et `taxa(ids, "en")`.
- Taxon inactif ou avec `synonym_ids` → `FetchError` qui liste chaque `"<sp-id> (<nom>) : taxon <id> inactif, remplacé par <synonym_ids>"` ; rien n'est écrit.
- Photos : si `species.photos` est donné, ces ids dans cet ordre (un id absent des `taxon_photos` ou sous licence non admise → `FetchError`) ; sinon les 3 premières `taxon_photos` sous licence admise.
- `names[lang]` : surcharge de la fiche, sinon (pour `fr`) `french_name(taxref)` s'il existe, sinon `common_name` iNat ; absent si rien.
- Famille et ordre depuis `ancestors` ; `family_names[lang]` depuis le nom commun de l'ancêtre famille.
- `europe_observations` : `species_counts(place_id=region.inat_place_id, taxon_ids=…)`.
- `countries` : pour chaque pays de la région de l'espèce (références : la région de la première espèce du deck qui les cite, sinon toutes les régions), `species_counts(place_id=pays, …)` et `species_counts(…, introduced=True)` ; on garde les pays où `observations >= COMMON_THRESHOLD` (constante `20`, définie dans `fetch.py` et réutilisée par `propose.py`).

- [ ] **Étape 1 :** ajouter au script d'enregistrement les appels de `fetch_catalog` sur `tests/fixtures/base/` (avec 2 pays de test dans sa `regions.yml` : `fr` 6753 et `be` 7008 — vérifier ces ids) ; `make record`.
- [ ] **Étape 2 : tests qui échouent**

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

- [ ] **Étapes 3-5 :** FAIL → implémenter → PASS. Commit `"Build the imported catalog with make fetch"`.

---

### Tâche 7 : proposition de classement (`make propose`)

**Files :**
- Create : `src/nature/propose.py`, `docs/classement.md`
- Test : `tests/test_propose.py`

**Interfaces :**
- Consumes : `Base`, `Region`, `Group` (2) ; `Inat` (4) ; `COMMON_THRESHOLD` (6).
- Produces :
  - `@dataclass(frozen=True) class Candidate: inat_id: int; name: str; common_name_fr: str | None; europe_observations: int; common_countries: int; score: float; species_id: str | None  # déjà dans la base`
  - `score(europe_observations: int, common_countries: int) -> float` = `common_countries * math.log10(1 + europe_observations)`
  - `propose(base: Base, transport: Transport, region_id: str, group_id: str, limit: int = 200) -> list[Candidate]` — `species_counts(place_id=région, taxon_ids=group.inat_taxa, per_page=limit)` donne les candidats ; puis, par pays, `species_counts(place_id=pays, taxon_ids=candidats)` ; tri par score décroissant, puis nom latin.
  - `write_proposals(candidates: list[Candidate], path: Path) -> None` — CSV `rang,score,nom latin,nom français,observations europe,pays courants,id existant`.

`docs/classement.md` : la formule, le seuil, le biais qu'elle corrige, et que la proposition ne décide de rien (la sélection reste dans `data/species/`).

- [ ] **Étape 1 : tests qui échouent** : `score(0, 5) == 0` ; `score(999, 2) == pytest.approx(6.0)` ; une espèce courante dans 10 pays avec 1 000 observations passe devant une espèce courante dans 1 pays avec 100 000 observations (`StubTransport`) ; `species_id` rempli quand l'`inat_id` est déjà dans la base.
- [ ] **Étapes 2-4 :** FAIL → implémenter → PASS. Commit `"Propose candidates ranked by spread across countries"`.

---

### Tâche 8 : génération des cartes

**Files :**
- Create : `src/nature/deck/__init__.py`, `src/nature/deck/texts.py`, `src/nature/deck/cards.py`
- Test : `tests/test_cards.py`

**Interfaces :**
- Consumes : `Base`, `Species`, `Catalog`, `Taxon` (2, 6) ; `toxicity_state` (3) ; `photo_url`, `photo_page` (4).
- Produces :
  - `@dataclass(frozen=True) class Card: id: str; kind: str; level: int; region: str; group: str; prompt: str; images: tuple[str, ...]; answer: str; details: tuple[str, ...]; credits: tuple[str, ...]; sources: tuple[str, ...]; tags: tuple[str, ...]` — textes en clair, **non échappés** (l'échappement est fait à la tâche 9).
  - `generate(base: Base, catalog: Catalog, lang: str) -> list[Card]` — ordre : niveau, ordre des groupes de `groups.yml`, ordre des espèces dans les fichiers, ordre des kinds ci-dessous.
  - `texts.TEXTS: dict[str, dict[str, str]]` — clés : `identify`, `family`, `recognize`, `habitat`, `danger`, `pair`, `milieu.<id>` (pour chaque `HABITATS`), `severity.<id>`, `target.<id>`, `photo_credit`, `countries`, `introduced`. Tests : les deux langues ont exactement les mêmes clés.

Espèces retenues : `role == "deck"`, `status == "reviewed"`, et `toxicity_state != "pending"`. Nom affiché : `names[lang]` du catalogue, sinon le nom latin (et alors la réponse ne répète pas le nom latin).

| kind | id | prompt (fr) | images | answer | details |
| --- | --- | --- | --- | --- | --- |
| `identify` | `identify::<sp>` | « Quelle est cette espèce ? » | 1re photo | nom | nom latin ; famille ; lignes de `note` ; pays (codes en majuscules, triés) |
| `family` | `family::<sp>` | « <nom> : de quelle famille ? » | — | famille latine (+ nom commun de famille) | jusqu'à 2 autres espèces du deck de la même famille |
| `recognize` | `recognize::<sp>` | « <nom> : comment la reconnaître ? » | — | lignes de `note` | `img:<url de la 1re photo>` (photo au verso seulement) |
| `habitat` | `habitat::<sp>` | « <nom> : où la trouve-t-on ? » | — | milieux traduits, séparés par « · » | `habitat.text` |
| `danger` | `danger::<sp>` (seulement si toxicité approuvée) | « <nom> : est-elle dangereuse, et pour qui ? » | — | gravité traduite — pour : cibles traduites | parties ; `toxicity.text` |
| `pair` | `pair::<a>--<b>` (ids triés) | « <nom A> ou <nom B> : laquelle est laquelle ? » | 1re photo de A puis de B (A = plus petit id) | « À gauche : <A>. À droite : <B>. » | `criterion` |

`Card.details` peut contenir des éléments `"img:<url>"` (seulement pour `recognize`) ; la tâche 9 les rend en `<img>`.

Règles des paires : une paire par couple non ordonné (dédoublonnée si les deux fiches se citent ; si les deux critères diffèrent, prendre celui de l'espèce au plus petit id) ; au moins une des deux espèces est retenue dans le deck ; l'autre peut être une référence ou une espèce du deck, mais doit avoir une photo ; niveau = plus haut niveau parmi les espèces du deck de la paire ; région et groupe = ceux de l'espèce du deck à ce niveau (égalité : plus petit id).

Tags de chaque carte : `nature`, `language::<lang>`, `level::<n>`, `region::<id>`, `group::<id>`, `family::<famille en minuscules>`, `kind::<kind>`, `country::<code>` pour chaque pays courant, `introduced::<code>` pour chaque pays où l'espèce est introduite, `toxic` si toxicité approuvée, `id::<card id>`. (Paire : tags de l'espèce qui porte la paire.)

Sources (`Card.sources`) : URLs de `habitat.sources` pour `habitat`, de `toxicity.sources` pour `danger`, et `https://www.inaturalist.org/taxa/<id>` pour toutes. Crédits (`Card.credits`) : `"<attribution> · <licence en majuscules> · <photo_page>"` pour chaque photo affichée.

- [ ] **Étape 1 : tests qui échouent** (base et catalogue en mémoire) : un kind par test avec le prompt exact et l'id exact ; `danger` absent quand la toxicité est `none`, et espèce entière absente quand `pending` ; une paire citée des deux côtés ne donne qu'une carte ; paire avec une référence prend le niveau de l'espèce du deck ; **espèce sans nom vernaculaire → prompt et réponse avec le nom latin** ; tags contiennent `country::fr` et `introduced::be` quand c'est le cas ; `set(TEXTS["fr"]) == set(TEXTS["en"])`.
- [ ] **Étapes 2-4 :** FAIL → implémenter → PASS. Commit `"Generate the cards from the base"`.

---

### Tâche 9 : éditions et sorties (`make build`)

**Files :**
- Create : `src/nature/deck/editions.py`, `src/nature/deck/build.py`, `templates/anki/front.html`, `templates/anki/back.html`, `templates/anki/style.css`
- Test : `tests/test_build.py`

**Interfaces :**
- Consumes : `Card`, `generate` (8) ; `Base` (2) ; bibliothèque `engrami` (`engrami.format.check_dist`).
- Produces :
  - `FIELDS = ["NoteId", "Prompt", "Images", "Answer", "Details", "Credits", "Sources"]` ; `DECK_ID = "nature"` ; `ICON = "🌿"` ; `LICENSE = "CC-BY-SA-4.0"` (textes ; chaque photo garde sa licence, affichée) ; `HOMEPAGE = "https://github.com/NayanChauveau/anki-deck-nature"`.
  - `@dataclass(frozen=True) class Edition: language: str; filename: str; namespace: str; model_id: int; root_deck: str; model_name: str; description: str`
  - `EDITIONS = {"fr": Edition("fr", "nature-fr.apkg", "nature-fr-v1", 1849302117, "Nature", "Nature (fr)", "<description fr>"), "en": Edition("en", "nature-en.apkg", "nature-en-v1", 1849302118, "Nature", "Nature (en)", "<description en>")}`
  - `guid(card: Card, edition: Edition) -> str` = `genanki.guid_for(edition.namespace, card.id)`
  - `anki_deck_id(edition: Edition, path: str) -> int` = `(int.from_bytes(sha256(f"{edition.namespace}::{path}".encode()).digest()[:4], "big") >> 1) + 1`
  - `subdeck(card: Card, base: Base, lang: str) -> str` = `"<nom du niveau>::<nom de la région>::<nom du groupe>"`
  - `fields(card: Card) -> list[str]` — chaque texte passé par `html.escape` ; images → `<img src="…" alt="…">` (alt = prompt échappé) ; `img:` dans `details` → `<img>` ; lignes jointes par `<br>` ; sources et crédits en liens.
  - `build_apkg(cards, base, root, out, edition) -> Path` ; `build_engrami(cards, base, root, out, edition) -> Path` (`<out>/<lang>/deck.json`, `version = os.environ.get("ENGRAMI_VERSION") or "local"`, `generator = "nature"`, notetype `id = "species"`, `anki_id = model_id`, `media = []`, JSON `ensure_ascii=False`) ; `build_preview(cards, base, root, out, edition) -> Path` (`<out>/<lang>/index.html`, recto puis verso de chaque carte).

Gabarits : recto = `Prompt` + `Images` ; verso = `{{FrontSide}}<hr id="answer">` + `Answer` + `Details` + `Credits` (petit) + `Sources` (petit). Images limitées en hauteur, deux images côte à côte quand il y en a deux. Style sobre, lisible en mode sombre d'Anki.

- [ ] **Étape 1 : tests qui échouent**

```python
def test_guid_is_stable(): assert guid(card_id("identify::sp-000001"), EDITIONS["fr"]) == genanki.guid_for("nature-fr-v1", "identify::sp-000001")
def test_editions_have_distinct_identities(): fr, en = EDITIONS["fr"], EDITIONS["en"]; assert fr.namespace != en.namespace and fr.model_id != en.model_id
def test_subdeck_path(): assert subdeck(card, base, "fr") == "1 · Incontournables::Europe::Arbres et arbustes"
def test_text_is_escaped(): f = fields(make_card(answer='Chêne <b>"rouvre"</b> & co')); assert "&lt;b&gt;" in f[3] and "&amp;" in f[3]
def test_engrami_output_passes_engrami_check(tmp_path): build_engrami(cards, base, ROOT, tmp_path, EDITIONS["fr"]); assert check_dist(tmp_path) == []
def test_apkg_is_written(tmp_path): assert build_apkg(cards, base, ROOT, tmp_path, EDITIONS["en"]).name == "nature-en.apkg"
def test_deck_ids_are_deterministic(): assert anki_deck_id(EDITIONS["fr"], "1::europe::arbres") == anki_deck_id(EDITIONS["fr"], "1::europe::arbres")
```

(`anki_deck_id` reçoit le chemin en ids — `"<niveau>::<région>::<groupe>"` — jamais les noms affichés : renommer un groupe ne doit pas changer l'id du deck Anki.)

- [ ] **Étapes 2-4 :** FAIL → implémenter → PASS. Commit `"Build the Anki package, the engrami deck and a preview"`.

---

### Tâche 10 : relecture des toxicités (`make review`, `approve-toxicity`)

**Files :**
- Create : (dans `src/nature/base/review.py`) les fonctions ci-dessous
- Test : `tests/test_review.py`

**Interfaces :**
- Consumes : `pending_toxicity`, `toxicity_hash` (3) ; `Base`, `ToxicityReview` (2).
- Produces :
  - `write_review_page(base: Base, catalog: Catalog | None, out: Path) -> Path` — `build/review/toxicity.html` : pour chaque toxicité en attente, l'espèce (nom, nom latin, photo si catalogue), parties, cibles, gravité, textes fr et en, sources cliquables, et la commande exacte à lancer pour valider.
  - `approve_toxicity(root: Path, species_id: str, by: str, on: date) -> None` — recharge la base, refuse une espèce sans toxicité (`ValueError`), écrit/remplace l'entrée dans `data/toxicity-reviews.yml` (YAML trié par id) avec le hash courant.

- [ ] **Étape 1 : tests qui échouent** : la page liste exactement les espèces `pending` ; `approve_toxicity` puis `toxicity_state == "approved"` ; refuse une espèce sans toxicité ; valider deux fois garde une seule entrée.
- [ ] **Étapes 2-4 :** FAIL → implémenter → PASS. Commit `"Let Nayan review toxicities in one page and approve them"`.

---

### Tâche 11 : contrôles de release (`make release-check`)

**Files :**
- Create : `src/nature/release_check.py`
- Modify : `scripts/record_fixtures.py`
- Test : `tests/test_release_check.py`

**Interfaces :**
- Consumes : `Base`, `Catalog` (2, 6) ; `Inat`, `photo_url`, `ALLOWED_LICENSES` (4) ; `external_ids`, `french_name` (5) ; `COMMON_THRESHOLD` (6) ; `Transport.head` (1).
- Produces :
  - `BLOCKING = frozenset({"taxon-inactive", "taxon-renamed", "taxon-rank", "photo-missing", "photo-license", "photo-offline", "source-offline"})` ; `WARNING = frozenset({"countries-changed", "french-name-differs"})`
  - `@dataclass(frozen=True) class Problem: species_id: str; kind: str; detail: str`
  - `@dataclass(frozen=True) class Report: problems: tuple[Problem, ...]; checked: dict[str, int]` avec `blocking() -> list[Problem]`.
  - `release_check(base: Base, catalog: Catalog, transport: Transport) -> Report`
  - `write_report(report: Report, out: Path) -> tuple[Path, Path]` — `build/release-report.json` et `build/release-report.md` (problèmes bloquants d'abord, puis avertissements, puis les compteurs).

Contrôles, pour chaque espèce (deck et références) :
- taxon : `is_active`, pas de `synonym_ids`, même nom latin, même rang que le catalogue (sinon `taxon-inactive`, `taxon-renamed`, `taxon-rank`, `detail` = ancien → nouveau et ids de remplacement) ;
- chaque photo du catalogue : encore dans les `taxon_photos` (`photo-missing`), licence encore admise (`photo-license`), `head(photo_url(photo))` = 200 (`photo-offline`) ;
- pays : recalcul des pays courants ; différence → `countries-changed` (`detail` = `+xx -yy`) ;
- nom français : TAXREF ≠ `names["fr"]` du catalogue → `french-name-differs` ;
- sources : chaque URL de `habitat.sources` et `toxicity.sources`, une fois chacune, `head` dans 200-399 (sinon `source-offline`). Les sites qui refusent `HEAD` (405) sont réessayés en `GET` via un `get_status(url) -> int` ajouté au transport si nécessaire.

- [ ] **Étape 1 :** ajouter au script les appels de `release_check` sur la base de test ; `make record`.
- [ ] **Étape 2 : tests qui échouent** : catalogue conforme → `report.blocking() == []` ; taxon renvoyé inactif (stub) → `taxon-inactive` bloquant ; photo absente des `taxon_photos` → `photo-missing` ; licence passée en `cc-by-nc` → `photo-license` ; `head` 404 → `photo-offline` ; un pays en plus → `countries-changed` non bloquant ; le rapport Markdown commence par les problèmes bloquants.
- [ ] **Étapes 3-5 :** FAIL → implémenter → PASS. Commit `"Add release checks against iNaturalist, TAXREF and sources"`.

---

### Tâche 12 : commandes et CI

**Files :**
- Create : `src/nature/cli.py`, `.github/workflows/check.yml`, `.github/workflows/release.yml`, `.github/workflows/weekly.yml`
- Test : `tests/test_cli.py`

**Interfaces :**
- Consumes : tout ce qui précède.
- Produces : `main(argv: list[str] | None = None) -> int` ; commandes :
  - `fetch` → `fetch_catalog` + `save_catalog("data/catalog.yml")` (live) ;
  - `propose --region europe --group <id> [--limit 200]` → `build/proposals/<region>-<group>.csv` (live) ;
  - `validate` → `validate(base, catalog)` + cartes générées : ids uniques, aucune dans `retired_cards` ; affiche le nombre de cartes par édition ; code 1 si une `Issue` ;
  - `build` → `validate` puis, par édition, `build_apkg` (`dist/`), `build_engrami` (`dist/engrami/`), `build_preview` (`build/preview/`) ;
  - `check` → ruff check, ruff format --check, pytest, puis `validate` ;
  - `review` → `write_review_page` et liste en console des espèces en attente ;
  - `approve-toxicity <sp-id> --by <nom>` → `approve_toxicity(…, on=date.today())` ;
  - `new-id` → affiche le prochain id libre (`max` des ids existants et retirés + 1, sur 6 chiffres) ;
  - `release-check` → `release_check` + `write_report` ; code 1 s'il y a un problème bloquant.
  Erreurs (`ValueError`, `OSError`, `NetworkError`) → message `Erreur : …` sur stderr, code 1.

CI :
- `check.yml` (PR et push sur `main`) : checkout, `astral-sh/setup-uv@v6` (`version: '0.9.4'`, cache), `uv sync --frozen --extra dev --python 3.13`, `make check`, `make build`, `NayanChauveau/engrami/action@v0` (`command: check`, `path: dist/engrami`), upload des `.apkg` et de `build/preview/`. **Ne publie pas.**
- `release.yml` (push d'un tag `v*`) : idem, puis `make release-check` (bloquant ; rapport en artefact), `ENGRAMI_VERSION` = date du commit + sha court (comme le deck d'art), publication `NayanChauveau/engrami/action@v0` (`command: publish`, `hub-url: https://engrami.app`, secret `ENGRAMI_TOKEN`) avec une reprise après 60 s, et `.apkg` attachés à la release GitHub (`gh release create "$GITHUB_REF_NAME" dist/*.apkg --generate-notes`, permission `contents: write`).
- `weekly.yml` (`schedule: cron: "0 5 * * 1"` et `workflow_dispatch`) : `make release-check` ; en cas d'échec, le job échoue (GitHub prévient le propriétaire) et le rapport est en artefact. Ne publie pas.

- [ ] **Étape 1 : tests qui échouent** : `main(["validate", "--root", FIXTURE_ROOT]) == 0` sur une base valide et `1` avec un id retiré réutilisé ; `main(["new-id", …])` affiche `sp-000004` quand le plus grand id (y compris retiré) est `sp-000003` ; `main(["build", …])` écrit `dist/nature-fr.apkg` et `dist/engrami/fr/deck.json` dans un dossier temporaire ; `release-check` avec un transport enregistré renvoie 0 (injection du transport par une variable de module `TRANSPORT_FACTORY` que le test remplace).
- [ ] **Étapes 2-4 :** FAIL → implémenter → PASS ; `make check` → vert.
- [ ] **Étape 5 :** commit `"Wire the commands and the CI: check on push, publish on tags, weekly checks"`.

---

### Tâche 13 : données réelles et démonstration de bout en bout

**Files :**
- Modify : `data/regions.yml` (pays d'Europe), `README.md` (guide d'utilisation)
- Create : `data/species/arbres.yml`, `data/species/oiseaux.yml`, `data/species/fleurs.yml`, `data/species/references.yml`, `data/catalog.yml` (généré)

- [ ] **Étape 1 : pays.** Confirmer l'id du lieu « Europe » (`GET /v1/places/97391`) et lister ses pays : `GET /v1/places/nearby` ou `/v1/places/autocomplete?q=<pays>` avec `admin_level=0`. Écrire dans `regions.yml` chaque pays (code ISO à 2 lettres en minuscules, noms fr/en, `inat_place_id`). Les pays retenus sont ceux que le lieu Europe d'iNaturalist contient (spec § 5). Vérifier : `uv run nature validate` passe.
- [ ] **Étape 2 : 5 fiches de démonstration**, rédigées avec nos mots et des sources citées (INPN, Tela Botanica, centres antipoison…), en fr et en :
  - `sp-000001` Quercus robur (`arbres`, niveau 1, `reviewed`), confusion avec `sp-000005` ;
  - `sp-000002` Erithacus rubecula (`oiseaux`, niveau 1, `reviewed`) ;
  - `sp-000003` Bellis perennis (`fleurs`, niveau 1, `reviewed`) ;
  - `sp-000004` Taxus baccata (`arbres`, niveau 1) avec toxicité (`very-toxic` ou `deadly` selon la source ; cibles humains, enfants, chiens, chats, chevaux, bétail ; toutes les parties sauf la chair rouge de l'arille), `status: draft` tant que Nayan n'a pas validé ;
  - `sp-000005` Quercus petraea, `role: reference` (sosie de Quercus robur).
- [ ] **Étape 3 :** `make fetch` (réseau réel) → `data/catalog.yml` ; vérifier à la main noms français, familles, photos (ouvrir 2 URL) et pays.
- [ ] **Étape 4 :** `make build` → ouvrir `build/preview/fr/index.html` et vérifier chaque carte (recto, verso, crédits, sources). Attendu : 4 cartes par espèce reviewed (`identify`, `family`, `recognize`, `habitat`) × 3 + 1 `pair` = 13 cartes par édition ; aucune carte pour l'If.
- [ ] **Étape 5 :** `make review` → `build/review/toxicity.html` liste l'If. **S'arrêter ici pour l'If :** c'est à Nayan de lancer `uv run nature approve-toxicity sp-000004 --by Nayan` après relecture, puis de passer la fiche en `reviewed`.
- [ ] **Étape 6 :** `make release-check` (réseau réel) → 0 problème bloquant ; joindre le rapport.
- [ ] **Étape 7 :** `README.md` : à quoi sert le deck, arborescence, commandes (`fetch`, `propose`, `validate`, `build`, `review`, `release-check`), qui valide quoi, comment publier (tag `v*`).
- [ ] **Étape 8 :** `make check` → vert ; commit `"Add the European countries and five demonstration species"`.

---

## Ce qui attend Nayan à la fin du plan

- Relire et valider la toxicité de l'If (`make review`, puis `approve-toxicity`).
- Créer le dépôt GitHub `anki-deck-nature` et ajouter le secret `ENGRAMI_TOKEN` avant la première release (rien n'est poussé sans son accord).
- Vérifier que l'id de deck `nature` est libre sur engrami.app.
