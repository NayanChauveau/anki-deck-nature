# Classement des candidats

`make propose` propose, pour une région et un groupe, des espèces à placer dans un niveau.

## Formule

`score = pays courants × log10(1 + observations en Europe)`

- Un pays est « courant » pour une espèce quand les deux conditions suivantes sont vraies (voir « Pays courants » plus bas) : au moins 20 observations de qualité recherche (seuil `COMMON_THRESHOLD`), et une part des observations du pays au moins égale à 7 % (`RELATIVE_SHARE`) de la part de référence de l'espèce.
- Les observations en Europe viennent de la région entière, hors individus captifs.

## Pays courants

Le seuil de 20 observations seul compte aussi les pays qui observent énormément : la corneille mantelée, très présente à l'est, se retrouvait « courante » en France, en Espagne ou aux Pays-Bas, où quelques individus suffisent à dépasser 20 observations. La règle tient donc compte de l'effort d'observation du pays.

Pour une espèce et un pays :

- `part = observations de l'espèce dans le pays / observations du pays`, où le total du pays est le nombre d'observations de qualité recherche, non captives, **tous taxons confondus** ;
- `référence` de l'espèce = **médiane de ses 3 meilleures parts** parmi les pays dont le total atteint `MIN_COUNTRY_TOTAL` (500 000). Les petits pays (Féroé, Man, Vatican…) sont jugés mais ne servent jamais à construire la référence : une part énorme sur peu d'observations écraserait sinon tous les autres pays (c'est ce qui retirait la corneille mantelée d'Allemagne ou de Pologne). Si aucun pays n'atteint le total minimal, tous servent ;
- le pays est courant si `observations ≥ COMMON_THRESHOLD` (20) **et** `part ≥ RELATIVE_SHARE (0,07) × référence`.

Calibrage (comptes réels, `tests/fixtures/country_effort.json`, test `tests/test_country_rule.py`) : avec `MIN_COUNTRY_TOTAL` = 500 000, toutes les valeurs de `RELATIVE_SHARE` de 0,04 à 0,11 respectent les cas de référence ; on prend 0,07, au milieu. Rapport « part du pays / référence » : les pays attendus sont à 0,12 ou plus (République tchèque pour la corneille : 0,12 ; France pour le chêne : 0,14), les pays à exclure à 0,04 ou moins (France pour la corneille : 0,04).

Une seule fonction (`common_countries`, dans `nature/fetch.py`) applique la règle ; `make fetch`, `make propose` et `make release-check` l'utilisent, sans duplication. Les totaux des pays coûtent une requête par pays (`GET /v1/observations?place_id=…&quality_grade=research&captive=false&per_page=0`, lecture de `total_results`), faite une seule fois par exécution. Un pays sans aucune observation n'est jamais courant. Fonction pure testable : `select_common`.

### Correction éditoriale : `countries`

Piège YAML : `no` (Norvège) non quoté est lu comme le booléen faux. Dans `native_in` et `countries.exclude/include`, écrire les codes entre guillemets (`"no"`) ; le chargement refuse sinon, en nommant le fichier et la fiche.

Une fiche peut corriger la liste calculée : `countries: {exclude: [codes], include: [codes]}` (les deux listes sont facultatives). `exclude` retire des pays de la liste ; `include` en ajoute (un pays ajouté sans présence chez iNaturalist reçoit 0 observation, et n'est « introduit » que si les données le disent, `native_in` l'emportant toujours). Les codes doivent exister dans la région de l'espèce et ne peuvent figurer dans les deux listes. La correction s'applique là où le catalogue est construit (`make fetch`) et dans la comparaison de `make release-check` (pas de faux `countries-changed`). `make recountry` la réapplique à `data/catalog.yml` hors ligne (avec `native_in` : un drapeau « introduite » sur un pays listé devient faux), depuis les comptes déjà stockés ; si on retire une exclusion, il faut un `make fetch`, car les pays écartés ne sont pas gardés. `make validate` signale « catalogue périmé, lancer make fetch » quand le catalogue ne correspond pas aux corrections.

## Lot de candidats

Le lot n'est plus seulement le haut de la région : c'est l'**union** de
(a) les `limit` espèces les plus observées de la région (200 par défaut) et
(b) les `per_country` espèces les plus observées du groupe dans **chaque pays** de la région
(30 par défaut). Le haut de la région seul écartait les espèces très communes dans le sud mais
moins photographiées au total (par exemple *Quercus ilex*) : biais vers le nord-ouest, contraire
à l'anti-objectif de la spec (§ 2). Toutes les espèces du lot sont ensuite notées par la même
formule ; une espèce n'y figure qu'une fois.

Requêtes (pour N pays, un lot de P espèces, E espèces ajoutées par les pays), toutes bornées et
groupées :

- 1 pour le haut de la région ;
- N pour les hauts par pays (`taxon_id` = taxons du groupe, `per_page` = `per_country`) ;
- ⌈E / 100⌉ pour les totaux Europe des espèces ajoutées ;
- N × ⌈P / 100⌉ pour compter les pays courants, plus N pour les totaux des pays ;
- ⌈P / 30⌉ pour les noms.

Avec 50 pays environ et P de l'ordre de 500, cela fait quelques centaines de requêtes : compter
une dizaine de minutes au débit autorisé. `per_country=0` retrouve l'ancien comportement.

## Complexes d'espèces : `--include-complexes`

Les requêtes de comptes demandent `rank=species` : un taxon qu'iNaturalist observe surtout au rang « complexe » (rang `complex`, par exemple la renoncule âcre) n'y figure donc pas et n'est jamais proposé. `make propose ARGS="--group fleurs --include-complexes"` interroge aussi `rank=complex` (une requête de plus par appel de comptage) et garde ces taxons dans le CSV, marqués `complex` dans la colonne `rang taxonomique` (`species` sinon). Un complexe n'est pas une espèce du deck : l'humain choisit l'espèce membre à classer. Sans l'option, le comportement est inchangé. Le comportement réel de l'API pour ces taxons n'a pas pu être vérifié hors ligne (aucune fixture enregistrée) : vérifier à la prochaine proposition réelle.

## Biais corrigé

Le simple nombre d'observations favorise les espèces très photographiées dans quelques pays (listes d'observateurs locaux très actifs). Multiplier par le nombre de pays courants fait passer devant une espèce répandue de partout une espèce abondante mais cantonnée à un seul pays. Le logarithme évite qu'un volume énorme écrase l'étendue.

## Ce que la proposition ne décide pas

Le fichier CSV n'est qu'une aide. La sélection reste humaine et se fait dans `data/species/` : rien n'est ajouté ni retiré automatiquement. La colonne `inat_id` donne l'identifiant iNaturalist du taxon (à reporter dans `inat_taxon` de la fiche). La colonne « id existant » signale les espèces déjà dans la base.
