# Journal des décisions

Décisions prises par Claude en autonomie (nuit du 23 au 24 décembre 2026), à revoir avec Nayan.
Chaque entrée : la décision, pourquoi, ce que ça coûte si c'est faux.

## Avant la nuit (pendant la construction du socle)

- **Numéros iNaturalist corrigés.** Le plan citait 47851/12716/55745 ; les vrais sont Quercus robur 56133, Erithacus rubecula 13094, Bellis perennis 55563 (vérifiés sur l'API).
- **Licences des photos** : seules CC0, CC-BY, CC-BY-SA ; les photos « tous droits réservés » ou NC sont écartées à l'import.
- **Paires de confusion** : une paire n'utilise que des fiches relues ou des fiches « référence » ; une fiche en brouillon ou dont la toxicité attend ta validation n'apparaît dans aucune paire.
- **Validation de toxicité liée au texte lu** : la page `make review` affiche une empreinte de 12 caractères ; `approve-toxicity` l'exige (`--hash`) et refuse si le texte a changé depuis.
- **Release** : publication seulement sur tag `v*`, après les contrôles réseau ; une vérification impossible (panne réseau) devient un problème bloquant `check-failed`.
- **« Introduite »** dans un pays = plus de la moitié des observations du pays marquées introduites.

## Pendant la nuit

- **Publication sur engrami.app reportée au matin.** Publier demande de créer le deck `nature` dans ton compte (connexion par lien e-mail) et un jeton `enk_…` affiché une seule fois : je ne crée rien dans ton compte et je ne manipule pas de jeton. Je laisse chaque version prête à publier (`make build`, `dist/engrami/` validé par `engrami check`) et un tag git local par version. Coût si faux : la publication attend ton réveil.
- **Pas de dépôt GitHub créé.** Créer un dépôt (même privé) et pousser, c'est sortir le travail de ta machine : je ne l'ai pas fait. Tout est dans le dépôt local `anki-deck-nature`, branche `main`. Coût : la CI ne tourne pas encore.
- **User-Agent anonyme.** Les requêtes vers iNaturalist, Wikidata, TAXREF et les sites sources s'identifient par `nature-deck/0.1`, sans ton pseudo GitHub (mon plan l'avait mis, c'était une erreur de confidentialité).
- **Deux photos par espèce** : la 1re sur la carte « Quelle est cette espèce ? », la 2e au verso de « Comment l'identifier ? ». Chaque photo vérifiée à la release est donc réellement montrée.
- **`approve-toxicity` refuse de tourner hors d'un terminal interactif** : un agent automatique ne peut pas valider une toxicité, même par erreur.
- **Noms vernaculaires contrôlés** : les mots interdits (« comestible », « edible »…) sont aussi cherchés dans les noms venus d'iNaturalist (ex. « Edible Frog ») ; il faut alors une surcharge `names`.
- **Europe = lieu « Europe » d'iNaturalist** : 53 pays. La Russie, la Turquie, la Géorgie, l'Azerbaïdjan et le Kazakhstan n'y sont pas (iNaturalist les classe en Asie) ; le Kosovo est noté `xk` (code non officiel).
- **Questions en français sans pronom genré** : « Chêne pédonculé : comment l'identifier ? », « quel est son habitat ? », « quel danger, et pour qui ? », « qui est qui ? ».
- **TAXREF inconnu** (identifiant périmé côté Wikidata) : on garde le nom français d'iNaturalist et le contrôle de release affiche un avertissement non bloquant `taxref-missing`.
- **Arbres et arbustes (Niveau 1)** : 22 espèces. Lierre compté comme arbuste (liane ligneuse). Marronnier d'Inde gardé malgré son statut planté : il est partout en ville et c'est le sosie dangereux du châtaignier. Écartés : platane, robinier, érable negundo, ailante, buddleia (plantés ou invasifs ; robinier → Niveau 2). Érable plane en « référence » (paire avec le sycomore) plutôt qu'une 3e fiche d'érable. Saules, tilleuls, églantier et ronce absents du classement (iNaturalist les observe surtout au genre ou à l'hybride) → Niveau 2. Sous-arbrisseaux (myrtille, callune…) laissés aux fleurs.
- **Classement corrigé contre le biais nord-ouest** : la relecture a montré qu'aucune espèce méditerranéenne n'entrait dans le Niveau 1 (le chêne vert n'était même pas candidat). Les candidats viennent maintenant aussi du haut du classement de *chaque pays*, pas seulement de l'Europe entière. Ajouts prévus aux arbres : chêne vert et une espèce méditerranéenne de plus ; sosies en référence : sureau yèble (pour le sureau noir) et sapin pectiné (pour l'épicéa).
- **Sorbier et sureau noir passés en « irritant »** (au lieu de « toxique ») sur recommandation de la relecture : les sources parlent de troubles digestifs, surtout à forte dose. Formulations revues pour ne jamais suggérer qu'une partie se mange cuite ou en petite quantité. C'est toi qui valides.
- **Noms français des familles** : fichier éditorial `data/families.yml` quand iNaturalist n'en donne pas (Sapindacées, Bétulacées…).
- **Oiseaux (Niveau 1)** : 25 espèces au lieu d'environ 20, pour couvrir jardins, champs, forêts, eau et rapaces. Les deux corneilles sont dans le deck : la mantelée, à l'est, est très bien classée, et la noire est celle de la France, de l'Espagne, du Royaume-Uni et de l'Allemagne. Le sud est représenté par la huppe, la cigogne blanche et la tourterelle turque. Le guêpier et la fauvette mélanocéphale passent au Niveau 2. Pas de fauvettes, pas de goélands autres que la mouette rieuse, pas de femelles de canards. Le pigeon des villes n'est pas classé par iNaturalist. Les noms anglais gardent la majuscule propre aux oiseaux (« Great Tit »). Paires : moineau domestique / friquet, buse / bondrée, corneille / freux, foulque / gallinule, hirondelle / martinet, mésange charbonnière / bleue, tourterelle turque / pigeon ramier.
- **Pays « où l'espèce est courante » corrigés de l'effort d'observation** : la corneille mantelée apparaissait en France ou en Espagne simplement parce que ces pays observent beaucoup. Désormais, un pays compte si l'espèce y pèse au moins 5 % de sa part dans son meilleur pays, une fois rapportée au nombre total d'observations du pays.
- **Statut « introduit » corrigeable à la main** (`native_in`) : par exemple, iNaturalist marque la tourterelle turque comme introduite en Allemagne, où elle s'est installée seule au XXe siècle.
- **Nouveau milieu « garrigues, maquis et landes »** pour les espèces méditerranéennes et de landes.
- **Photos d'observation désignées précisément** (`{observation, photo}`) pour qu'un choix de photo ne casse pas au prochain import.
- **Photos issues d'observations** : quand iNaturalist n'a aucune photo libre de droits dans les photos de référence d'une espèce (châtaignier, marronnier, houx), on prend des photos d'observations « research grade » sous CC0/CC-BY/CC-BY-SA, créditées avec le lien de l'observation.
- **Espèces toxiques en brouillon.** Tu es le seul à valider une toxicité : les espèces dangereuses (If, digitale, etc.) restent en `draft`, donc hors du deck, jusqu'à ta relecture groupée (`make review`). Le reste du Niveau 1 est utilisable sans elles.
