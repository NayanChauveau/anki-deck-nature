# Niveau 1 « Incontournables » Europe — plan de contenu

Spec : `docs/superpowers/specs/2026-12-23-deck-nature-design.md`. Socle : plan
`2026-12-23-socle-deck-nature.md` (terminé).

**But :** remplir le Niveau 1 Europe pour les 7 groupes, en fr et en en, une version utilisable
après chaque groupe. Environ 20 espèces par groupe.

## Une version par groupe

| Version | Contenu ajouté |
| --- | --- |
| v0.1.0 | socle + 5 fiches de démonstration |
| v0.2.0 | Arbres et arbustes |
| v0.3.0 | Oiseaux |
| v0.4.0 | Fleurs sauvages |
| v0.5.0 | Mammifères |
| v0.6.0 | Reptiles et amphibiens |
| v0.7.0 | Papillons |
| v0.8.0 | Champignons |
| v0.9.0 | Insectes (hors papillons) |
| v0.10.0 | Poissons d'eau douce |
| v0.11.0 | Fougères et mousses |
| v0.12.0 | Vie du littoral |
| v0.13.0 | Poissons de mer |

Chaque version : `make check` vert, `make build` relu dans l'aperçu, `make release-check` sans
problème bloquant, commit, tag git local `vX.Y.Z`. Publication sur engrami.app quand Nayan aura
créé le deck et son jeton (voir `docs/decisions.md`).

## Étapes pour un groupe

1. `make propose ARGS="--region europe --group <id> --limit 200"` → `build/proposals/europe-<id>.csv`.
   Pour `arbres` et `fleurs` (même taxon de départ), trier à la main : ligneux → arbres,
   herbacées à fleurs visibles → fleurs.
2. **Choisir ~20 espèces** en haut du classement, avec ces règles (décisions à noter dans
   `docs/decisions.md`) :
   - courante dans beaucoup de pays (le classement s'en charge) ;
   - reconnaissable sur une photo par un débutant : écarter les espèces qu'on ne distingue qu'à la
     loupe ou au microscope ;
   - sauvage en Europe : écarter les plantes surtout plantées (ornement) si iNaturalist les compte ;
   - pas deux espèces quasi identiques au même niveau : la plus courante au Niveau 1, l'autre
     en « référence » (sosie) avec une carte paire.
3. Écrire les fiches (`data/species/<groupe>.yml`, ids via `make new-id`) : 2–3 indices, habitat
   (vocabulaire contrôlé + une phrase), sources fiables vérifiées en ligne, fr et en, nos mots.
   Espèce dangereuse → bloc `toxicity` sourcé et **`status: draft`** (Nayan valide). Les sosies
   dangereux classiques (ex. ciguë) en fiche `reference` avec une paire.
4. `make fetch` (réseau, doux), `make check`, `make build`, relire l'aperçu de chaque nouvelle carte.
5. Relecture de contenu par un relecteur indépendant (faits contre sources, fr = en).
6. `make release-check`, commit, tag.
