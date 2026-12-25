# Point du matin — 24 décembre 2026

Ce que la nuit a produit, ce qui t'attend, et où lire les décisions.

## Où on en est

Dépôt local `~/Documents/projets-perso/anki-deck-nature` (aucun dépôt GitHub, rien de poussé).
Branche `main` = socle (v0.1.0) ; branche `niveau-1` = contenu, avec un tag par version.

| Version | Contenu | Cartes par édition |
| --- | --- | --- |
| v0.1.0 | socle + 5 fiches de démonstration | 13 |
| v0.2.0 | + arbres et arbustes (30 espèces) | 80 |
| v0.3.0 | + oiseaux (28 espèces + 5 sosies) | 197 |
| v0.4.0 | + fleurs sauvages (25 espèces + 3 sosies) | 274 |
| v0.4.1 | v0.4.0 + tes 13 toxicités validées — **publiée sur engrami.app** (en attente de modération) | 342 |
| v0.4.2 | nouveau style des cartes (release bloquée par les 403 TAXREF depuis la CI) | 342 |
| v0.4.3 | nouveau style + contrôles adaptés à la CI — **publiée par la CI**, style validé par toi | 342 |
| v0.5.0 | + mammifères (23 espèces + 4 sosies) — **publiée par la CI** | 445 |
| v0.6.1 | + reptiles et amphibiens (23 espèces + 6 sosies), 5 toxicités validées par toi — **publiée par la CI** | 559 |
| v0.7.0 | + papillons (25 espèces + 6 sosies), processionnaire validée par toi — **publiée par la CI** | 671 |
| v0.8.0 | + champignons (25 espèces + 10 sosies), 12 toxicités validées par toi — **publiée par la CI** | 798 |
| v0.9.0 | + insectes (26 espèces + 8 sosies), 5 toxicités validées par toi — release bloquée (OFB disparu), publiés avec la v0.11.0 | 919 |
| v0.10.0 | + poissons d'eau douce (20 espèces + 3 sosies) — release bloquée (MycoDB refuse la CI), publiés avec la v0.11.0 | 1005 |
| v0.11.0 | + fougères et mousses (20 espèces + 1 sosie), 3 toxicités validées par toi — **publiée par la CI** avec insectes et poissons | 1096 |
| v0.12.0 | + vie du littoral (26 espèces + 6 sosies, 11 paires), 5 toxicités validées par toi (méduses, oursin) — **publiée par la CI** | 1216 |
| v0.13.0 | + poissons de mer (26 espèces + 5 sosies, 13 paires), 5 toxicités validées par toi (vives, pastenague, rascasses) — **fin des 12 catégories du Niveau 1** | 1338 |

(Le tableau est complété au fil de la nuit.)

Chaque version : `make check` vert, aperçu relu, relecture indépendante du contenu (faits contre
sources), contrôle de release réel sans problème bloquant.

## Ce qui t'attend

1. **Valider les toxicités** (seul toi peux le faire). Dans un terminal :
   ```bash
   cd ~/Documents/projets-perso/anki-deck-nature
   make review
   open build/review/toxicity.html
   ```
   La page donne, pour chaque espèce, la commande exacte avec son empreinte
   (`uv run nature approve-toxicity sp-XXXXXX --hash <12 caractères> --by Nayan`).
   Après validation, passe la fiche en `status: reviewed`, puis `make check` et `make build`.
   Les rapports de contenu (`.superpowers/content/*-report.md`) listent, pour chaque espèce, ce
   qu'il faut vérifier (gravité choisie, sources plus faibles).
2. **Publier sur engrami.app** : créer le deck `nature` dans ton compte, copier le jeton
   (`enk_…`, affiché une seule fois), puis soit créer le dépôt GitHub et y mettre le secret
   `ENGRAMI_TOKEN` (la CI publie sur un tag `v*`), soit publier en local :
   ```bash
   export ENGRAMI_TOKEN=enk_...
   ENGRAMI_VERSION="$(date -u +%Y-%m-%dT%H:%M:%SZ)+$(git rev-parse --short HEAD)" make build
   uv run engrami publish dist/engrami --hub https://engrami.app
   ```
3. **Relire le journal des décisions** : [decisions.md](decisions.md).
4. **Fusionner `niveau-1` dans `main`** quand le contenu te convient.
