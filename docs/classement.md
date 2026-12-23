# Classement des candidats

`make propose` propose, pour une région et un groupe, des espèces à placer dans un niveau.

## Formule

`score = pays courants × log10(1 + observations en Europe)`

- Un pays est « courant » pour une espèce quand iNaturalist y compte au moins 20 observations de qualité recherche (seuil `COMMON_THRESHOLD`).
- Les observations en Europe viennent de la région entière, hors individus captifs.

## Biais corrigé

Le simple nombre d'observations favorise les espèces très photographiées dans quelques pays (listes d'observateurs locaux très actifs). Multiplier par le nombre de pays courants fait passer devant une espèce répandue de partout une espèce abondante mais cantonnée à un seul pays. Le logarithme évite qu'un volume énorme écrase l'étendue.

## Ce que la proposition ne décide pas

Le fichier CSV n'est qu'une aide. La sélection reste humaine et se fait dans `data/species/` : rien n'est ajouté ni retiré automatiquement. La colonne `inat_id` donne l'identifiant iNaturalist du taxon (à reporter dans `inat_taxon` de la fiche). La colonne « id existant » signale les espèces déjà dans la base.
