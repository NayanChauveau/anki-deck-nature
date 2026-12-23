# Classement des candidats

`make propose` propose, pour une région et un groupe, des espèces à placer dans un niveau.

## Formule

`score = pays courants × log10(1 + observations en Europe)`

- Un pays est « courant » pour une espèce quand iNaturalist y compte au moins 20 observations de qualité recherche (seuil `COMMON_THRESHOLD`).
- Les observations en Europe viennent de la région entière, hors individus captifs.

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
- N × ⌈P / 100⌉ pour compter les pays courants ;
- ⌈P / 30⌉ pour les noms.

Avec 50 pays environ et P de l'ordre de 500, cela fait quelques centaines de requêtes : compter
une dizaine de minutes au débit autorisé. `per_country=0` retrouve l'ancien comportement.

## Biais corrigé

Le simple nombre d'observations favorise les espèces très photographiées dans quelques pays (listes d'observateurs locaux très actifs). Multiplier par le nombre de pays courants fait passer devant une espèce répandue de partout une espèce abondante mais cantonnée à un seul pays. Le logarithme évite qu'un volume énorme écrase l'étendue.

## Ce que la proposition ne décide pas

Le fichier CSV n'est qu'une aide. La sélection reste humaine et se fait dans `data/species/` : rien n'est ajouté ni retiré automatiquement. La colonne `inat_id` donne l'identifiant iNaturalist du taxon (à reporter dans `inat_taxon` de la fiche). La colonne « id existant » signale les espèces déjà dans la base.
