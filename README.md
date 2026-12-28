# Deck Nature

[![Follow on Engrami](https://engrami.app/badge/nayan/nature.svg)](https://engrami.app/fr/d/nayan/nature)

Cartes Anki et engrami, en français et en anglais, pour apprendre à reconnaître la faune et la
flore d'Europe : photo → nom, famille, indices de reconnaissance, habitat, pays où l'espèce vit,
toxicité quand elle est dangereuse, confusions classiques. Le parcours se fait par niveaux : le
Niveau 1 rassemble les espèces les plus courantes de toute l'Europe, tous groupes confondus.

Le deck ne sert jamais à décider de manger quelque chose : aucune carte ne dit qu'une espèce est
comestible ou sans danger.

Le pourquoi et le comment : [la spec](docs/superpowers/specs/2026-12-23-deck-nature-design.md).
Consignes pour les agents : [AGENTS.md](AGENTS.md). Classement des candidats :
[docs/classement.md](docs/classement.md).

## Arborescence

```
data/                      la base naturaliste (écrite à la main, sauf catalog.yml)
  levels.yml               niveaux et leurs noms
  regions.yml              régions, leurs pays et ids de lieux iNaturalist
  groups.yml               groupes éditoriaux (arbres, oiseaux…) et taxons iNaturalist de départ
  families.yml             noms français/anglais des familles (facultatif, prioritaire sur iNaturalist)
  species/<groupe>.yml     fiches des espèces, une liste par groupe
  species/references.yml   sosies hors du deck (role: reference), qui ne servent qu'aux paires
  toxicity-reviews.yml     validations de toxicité (écrit par approve-toxicity, jamais à la main)
  retired-species.txt      ids d'espèce retirés, jamais réutilisés
  retired-cards.txt        ids de carte retirés
  taxonomy-log.md          journal des changements de classification
  catalog.yml              généré par `make fetch` : noms, familles, photos, pays (jamais à la main)
schema/base.schema.json    schéma JSON des fichiers de data/, pour l'éditeur
src/nature/                le générateur (sources, base, cartes, build, commandes)
templates/anki/            gabarits des cartes
build/                     aperçu, page de relecture, rapports (non versionné)
dist/                      .apkg et paquet engrami (non versionné)
```

## Commandes

Toutes passent par `make` (ou `uv run nature <commande> --root .`).

| Commande | Réseau | Ce qu'elle fait |
| --- | --- | --- |
| `make fetch` | oui | interroge iNaturalist, Wikidata et TAXREF et réécrit `data/catalog.yml` (quelques minutes : débit limité à 45 requêtes par minute) |
| `make propose ARGS="--group oiseaux"` | oui | écrit un CSV de candidats classés pour un groupe (voir `docs/classement.md`) ; rien n'est ajouté tout seul |
| `make validate` | non | vérifie la base et les cartes (ids, vocabulaire, fr et en, sources, mots interdits, photos) |
| `make build` | non | construit le `.apkg` et le paquet engrami dans `dist/`, et l'aperçu `build/preview/<langue>/index.html` |
| `make review` | non | écrit `build/review/toxicity.html` : les toxicités en attente, avec leur empreinte |
| `make release-check` | oui | compare la base à ce que disent aujourd'hui iNaturalist, TAXREF et les sources ; rapport dans `build/release/` |
| `make new-id` | non | affiche le prochain id d'espèce libre (`sp-NNNNNN`) |
| `make check` | non | ruff, tests, puis validate |
| `make test`, `make format` | non | tests seuls, mise en forme |

## Ajouter une espèce

1. `make new-id` donne son id, permanent.
2. Écrire sa fiche dans `data/species/<groupe>.yml`, en fr et en en, avec nos mots : 2 ou
   3 indices dans `note` (un par ligne), l'habitat (milieux du vocabulaire contrôlé + une phrase
   + au moins une source), la toxicité si elle est dangereuse (source obligatoire), les
   confusions. Un sosie hors du deck va dans `species/references.yml` avec `role: reference`.
3. `make fetch`, puis `make validate` et `make build` ; vérifier l'aperçu.
   Photos : `photos: [123, {observation: 456, photo: 789}]` impose les photos, dans cet ordre.
   Un entier est une photo du taxon ; `{observation, photo}` désigne la photo d'une observation
   précise (stable, contrairement au classement par votes), lue directement chez iNaturalist :
   elle doit y être attachée, sous licence admise, et l'observation doit montrer cette espèce.
   Cartes de paires : une entrée de `confusions` accepte `photo: 1|2` (photo du catalogue montrée
   pour l'espèce qui cite) et `other_photo: 1|2` (pour l'autre espèce), 1 par défaut. Si l'indice
   n'existe pas, la carte retombe sur la photo 1 ; `make validate` le signale pour une espèce
   relue. Quand deux fiches se citent, la fiche d'id le plus petit décide du critère et des photos.
   L'id de la carte ne change pas.
   Une confusion accepte aussi `sources: [{title, url}]` (facultatif) : références du critère,
   listées dans le champ Sources de la carte de paire avant les liens iNaturalist (réunies si les
   deux fiches se citent, sans doublon) et contrôlées par `release-check` comme les sources
   d'habitat et de toxicité.
   Pays : `native_in: [fr, be]` (facultatif) force l'espèce à ne jamais être marquée
   introduite dans ces pays, quoi que disent les drapeaux d'iNaturalist (décision éditoriale ;
   les codes doivent exister dans la région de la fiche). `introduced_in: [nl]` fait
   l'inverse : l'espèce est toujours marquée introduite dans ces pays (un même pays ne peut
   être dans les deux listes).
   `countries: {exclude: [fr], include: [be]}` (facultatif, deux listes facultatives) corrige
   la liste calculée des pays courants : `exclude` retire, `include` ajoute (présence à 0
   observation, introduite seulement si iNaturalist le dit et que `native_in` ne s'y oppose pas).
   Un code ne peut être dans les deux listes. Appliqué par `make fetch` et `make release-check` ;
   `make recountry` le réapplique au catalogue sans réseau (rapide), mais retirer une exclusion
   exige `make fetch`. `make validate` signale « catalogue périmé » si le catalogue ne suit pas.
4. Passer la fiche en `status: reviewed` : seules les fiches relues entrent dans le deck.

## Qui valide quoi

- **Claude** rédige les brouillons des fiches à partir de sources citées.
- **Les contrôles automatiques** (`make validate`, `make release-check`) valident le reste :
  sources présentes et joignables, vocabulaire contrôlé, fr et en complets, aucun mot interdit,
  photos sous licence libre (CC0, CC BY, CC BY-SA) et en ligne.
- **La toxicité est validée par Nayan, et par lui seul.** Il relit `build/review/toxicity.html`
  (`make review`), puis lance
  `uv run nature approve-toxicity <sp-id> --hash <empreinte affichée> --by Nayan` et passe la
  fiche en `reviewed`. Une toxicité modifiée après validation repasse en attente. Aucun agent ne
  lance `approve-toxicity` : la commande refuse de s'exécuter hors d'un terminal interactif.

## Publier

1. `make check` et `make release-check` doivent être verts (aucun problème bloquant).
2. Créer et pousser un tag `v*` (par exemple `git tag v0.1.0 && git push origin v0.1.0`).
3. La CI (`.github/workflows/release.yml`) relance les contrôles, construit le deck, le publie
   sur engrami.app (secret `ENGRAMI_TOKEN`) et attache le `.apkg` à la release GitHub.

Les contrôles tournent aussi à chaque push (`check.yml`) et chaque semaine (`weekly.yml`).
