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
| v0.13.0 | + poissons de mer (26 espèces + 5 sosies, 13 paires), 5 toxicités validées par toi (vives, pastenague, rascasses) — **publiée par la CI**, fin des 12 catégories du Niveau 1 | 1338 |

(Le tableau est complété au fil de la nuit.)

Chaque version : `make check` vert, aperçu relu, relecture indépendante du contenu (faits contre
sources), contrôle de release réel sans problème bloquant.

## Ce qui t'attend

1. **Mettre à jour Anki** : Outils › Engrami › Vérifier, puis Appliquer (v0.13.0, 1338 cartes).
2. **Tester le deck en vrai** quelques jours et noter ce qui gêne (cartes, photos, paires).
3. **Fusionner `niveau-1` dans `main`** quand le contenu te convient.
4. **Relire le journal des décisions** si tu veux : [decisions.md](decisions.md).

Petits restes, sans urgence : remettre les sources de l'OFB quand le site reviendra ; photo de la
paire carotte sauvage (montrer tige et bractées) ; taxonomie du lapin ; ménage des branches de
travail. Outils pour le Niveau 2 : exclure un taxon dans `propose`, limiter le débit par site.
