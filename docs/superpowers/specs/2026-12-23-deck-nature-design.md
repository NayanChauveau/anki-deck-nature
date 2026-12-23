# Deck « Nature » — document de conception

Date : 2026-12-23. Statut : brouillon, à valider par Nayan.

## 1. Intention

Un deck pour **reconnaître les êtres vivants qu'on croise vraiment** (arbres, plantes à fleurs,
oiseaux, mammifères, reptiles et amphibiens, papillons, champignons…) et savoir l'essentiel sur
eux : nom, famille, où on les trouve, s'ils sont dangereux.

Le problème qu'il résout : les decks existants sont soit des listes géantes rangées par
classification (on commence par 200 mousses avant de voir un chêne), soit de petits decks
isolés par groupe. Aucun ne propose un **parcours** : les espèces les plus courantes d'abord,
tous les groupes en parallèle, par paliers.

L'ambition : devenir **le deck de référence** du domaine, publié sur engrami.app, et un socle
assez solide pour grandir pendant des années (autres régions, autres langues, et peut-être
une application engrami qui remplace Anki). Les décisions de ce document visent d'abord ce
qui ne pourra plus changer une fois publié.

Le modèle à suivre est le deck **Histoire de l'art** (`../anki-deck-art-history`) : niveaux
comme un cursus, sélection éditoriale écrite à la main, faits importés et versionnés, cartes
générées par le code, images en ligne, éditions fr et en, publication engrami par la CI.

## 2. Objectifs, non-objectifs, anti-objectifs

**Objectifs**

- Un parcours par niveaux : le Niveau 1 rassemble les espèces les plus courantes de la région,
  pour tous les groupes à la fois.
- Chaque espèce : photo → nom, famille, indices de reconnaissance, habitat, pays où elle vit,
  toxicité quand elle est dangereuse, confusions classiques.
- Un socle durable : identifiants permanents qui survivent aux changements de classification,
  base naturaliste séparée du générateur de deck, contrôles automatiques à chaque release.
- Filtrer « ce qu'on voit chez soi » par tag de pays, sans deck par pays.

**Non-objectifs (pour l'instant)**

- Les limites de taille d'engrami (50 000 notes par édition) : on ne s'en préoccupe pas.
- Les chants d'oiseaux : souhaités plus tard, hors du premier lot (voir § 10).
- Les régions hors Europe : la structure les prévoit, le contenu viendra plus tard.
- D'autres langues que fr et en au lancement.

**Anti-objectifs (ce qui serait un échec même si ça marche)**

- **Un deck qui sert à décider de manger quelque chose.** Aucune carte « est-ce comestible ? ».
  Pour les champignons et les plantes, on insiste sur les sosies dangereux.
- Une toxicité ou un habitat non sourcés, ou importés automatiquement sans relecture.
- Des photos sous licence non libre ou sans crédit.
- Un changement de classification qui casse les cartes des abonnés ou fait perdre leurs
  révisions.
- Une même espèce présente deux fois (deux niveaux, deux régions).
- Un Niveau 1 qui reflète l'endroit où les gens photographient (Royaume-Uni, Pays-Bas) plutôt
  que ce qui est courant dans toute l'Europe.

## 3. Contraintes

- **Format engrami/1** (`../deckdock/spec/engrami-1.md`) : GUID stable par note, dérivé
  d'identifiants permanents ; structure d'un notetype publié gelée (ajouter un champ en fin
  seulement, et à éviter) ; fichiers médias plats ; sortie validée par `engrami check`.
- **Identifiants permanents** : id du deck, codes d'édition, ids de notetype, ids d'espèce,
  ids de carte. Jamais renommés ni réutilisés.
- **iNaturalist** : API limitée à 100 requêtes/minute, 60 demandées, et environ 10 000 par
  jour ; des 429 sont signalés dès 60/min en continu. Viser 30 à 50/min avec reprise
  progressive sur 429. Les photos sous licence libre sont publiques sur le bucket AWS Open Data
  `inaturalist-open-data` (`https://inaturalist-open-data.s3.amazonaws.com/photos/<photo_id>/<taille>.<ext>`),
  avec des exports de métadonnées (`metadata/inaturalist-open-data-latest.tar.gz` : photos,
  observations, observateurs, taxons). Certaines lignes pointent vers des photos supprimées.
- **Licences des photos** : CC0, CC-BY, CC-BY-SA seulement. Pas de NC (engrami.app peut avoir
  une offre commerciale), pas de ND. Auteur et licence affichés au verso.
- **Sources** : toute affirmation de toxicité et tout habitat cite une source fiable (INPN,
  Tela Botanica / eFlore, centres antipoison, flores et guides reconnus, Wikipédia en dernier
  recours). Textes rédigés avec nos mots, jamais copiés.
- **Toutes les textes éditoriaux existent en fr et en en.**
- Même outillage que les autres decks : Python avec `uv`, `make`, ruff, pytest, CI GitHub
  Actions qui publie sur engrami.app.

## 4. Approches considérées

**Organisation du code** — choisi : **B**.

- A. Un seul bloc comme l'Histoire de l'art (données et fabrication mêlées). Éprouvé, rapide,
  mais la connaissance des espèces reste prisonnière d'un format pensé pour Anki.
- **B. Deux couches** : une **base naturaliste** (schéma, tests et versions propres) et un
  **générateur de deck** qui la lit. Une future application engrami ou d'autres decks
  (« Chants d'oiseaux », « Champignons dangereux ») pourront lire la base directement. Les deux
  couches vivent dans le même dépôt au début, séparables plus tard.
- C. Une base de données (SQLite, Postgres). Écartée : on perd la relecture ligne par ligne
  dans git, indispensable pour la toxicité et les sources. On pourra en générer une à partir
  des fichiers.

**Point de départ** — choisi : la structure de l'Histoire de l'art plutôt que deckdock-template
(qui obligerait à générer des centaines de fichiers YAML de cartes et à modifier deux outils
pour chaque nouveau champ).

**Classification de référence** — choisi : **iNaturalist**, reliée à GBIF et Wikidata ;
TAXREF ne sert qu'à valider les noms français officiels. Écartés : TAXREF (France seulement),
le référentiel GBIF / Catalogue of Life (il faudrait traduire en permanence vers iNaturalist,
d'où viennent observations et photos).

**Choix des espèces** — choisi : classement par observations iNaturalist. Écartés : GBIF (les
relevés scientifiques et collections favorisent les espèces étudiées, pas les espèces
courantes), une liste faite à la main dans des guides (lente, et on perd le « ce qu'on croise
vraiment »).

## 5. Structure du deck

Arborescence : `Nature › <niveau> › <région> › <groupe>`, par exemple
`Nature › 1 · Incontournables › Europe › Arbres et arbustes`.

- Le **niveau** est en haut : étudier « Niveau 1 » mélange tous les groupes. On ouvre le
  niveau suivant quand on est prêt.
- La **région** est un continent ou une grande zone. Au lancement, seulement **Europe**,
  définie comme le lieu « Europe » d'iNaturalist *(choix de Claude : frontière toute faite,
  stable et cohérente avec la source des observations ; Macaronésie, Turquie et Caucase
  suivent ce que ce lieu inclut)*. La frontière est figée avant la première publication.
  Une espèce appartient à **une seule** région, celle où elle entre dans le deck ; elle n'est
  jamais répétée ailleurs. Les pays où elle vit sont des données (§ 6), pas des decks.
- Le **groupe** est éditorial (pas un rang de classification : « Arbres et arbustes » mélange
  plusieurs familles). Groupes de départ : Arbres et arbustes · Fleurs sauvages · Oiseaux ·
  Mammifères · Reptiles et amphibiens · Papillons · Champignons. Liste extensible (insectes,
  poissons d'eau douce, fougères et mousses, vie du littoral…).
- **Taille d'un niveau** *(proposition)* : environ 20 espèces par groupe au Niveau 1, environ
  50 de plus au Niveau 2, environ 150 de plus au Niveau 3. Noms de niveaux sur le modèle de
  l'art : « 1 · Incontournables », « 2 · Amateur », « 3 · Amateur éclairé ».

## 6. La base naturaliste

Deux sortes de données, comme dans l'Histoire de l'art :

- **Éditorial, écrit à la main** (`data/`) : quelles espèces sont dans quel niveau, région et
  groupe ; textes « à retenir », habitat, toxicité, confusions, avec leurs sources ; choix ou
  exclusion de photos ; corrections de noms.
- **Importé, jamais modifié à la main** (`data/catalog/`, réécrit par `make fetch`) : nom
  latin, rang, famille et ordre, noms vernaculaires fr et en, correspondances (iNaturalist,
  GBIF, Wikidata, TAXREF), pays et statut indigène ou introduit, photos et leurs métadonnées
  (auteur, licence, URL), nombre d'observations par pays, date d'import.

La base a un **schéma JSON** et se valide seule, sans le générateur.

### 6.1 Identité des espèces

- Chaque espèce a **notre identifiant permanent**, opaque et sans signification (proposition :
  `sp-000001`, attribué séquentiellement et jamais réutilisé). Un nom latin ou un id
  iNaturalist ne convient pas : ils changent quand la classification change.
- Une table de correspondance relie chaque id à son taxon iNaturalist actuel, et aux ids
  GBIF, Wikidata et TAXREF.
- **Changements de classification**, détectés par les contrôles de release (§ 9) :
  - *Renommage ou changement d'id iNaturalist sans changement de sens* : on met à jour la
    correspondance ; notre id et les cartes restent.
  - *Découpage* (une espèce devient deux) : notre id suit l'espèce qui garde le sens habituel
    en Europe ; l'autre reçoit un nouvel id. Décision éditoriale, notée dans un journal des
    changements de classification.
  - *Fusion* (deux deviennent une) : un id survit, l'autre est **retiré** (liste des ids
    retirés, refusés par la validation à vie, comme `retired-cards.txt`).
  - Le générateur n'agit jamais seul : il bloque la release et explique ce qui a changé.

### 6.2 Choix des espèces et classement

- Un script **propose** un classement ; l'humain **décide** dans les fichiers de niveau (même
  partage que l'art : la sélection est éditoriale).
- Données : observations « research grade », sauvages (pas de plantes cultivées ni d'animaux
  captifs), dans la région, rang espèce.
- Pour corriger le biais vers les pays qui observent beaucoup : le score combine le nombre
  d'observations et le **nombre de pays européens où l'espèce est courante** (au-dessus d'un
  seuil d'observations dans le pays). La formule exacte et les seuils sont à régler par le
  constructeur et doivent être documentés et testés.

### 6.3 Pays

- Pour chaque espèce : la liste des pays européens où elle est présente, avec le statut
  indigène ou introduite (« establishment means » d'iNaturalist, recoupé avec les
  observations).
- Affichée au verso, et en tags `country::fr`, `country::be`… Les espèces introduites portent
  aussi `introduced::<pays>`.

### 6.4 Photos

- Plusieurs photos par espèce quand c'est utile (proposition : jusqu'à 3, sous des angles
  différents ; pour les arbres, feuille et écorce si possible). Liens directs vers le bucket
  Open Data, rien n'est hébergé chez nous.
- Licences admises seulement (§ 3). Crédit (auteur, licence, lien vers l'observation) au
  verso.
- Choix automatique par défaut (photos par défaut du taxon, puis les mieux notées), surcharge
  manuelle possible dans `data/`.

### 6.5 Contenu éditorial

Pour chaque espèce, en fr et en en :

- **À retenir** : 2 ou 3 indices de reconnaissance.
- **Habitat** : un ou plusieurs milieux dans un **vocabulaire contrôlé** (forêt de feuillus,
  forêt de conifères, haies et lisières, prairies, cultures, zones humides, eaux douces,
  littoral, montagne, villes et jardins…), plus une phrase libre, avec sa source.
- **Toxicité**, seulement pour les espèces dangereuses : partie en cause, pour qui (humains,
  enfants, chiens, chats, chevaux, bétail), gravité (vocabulaire contrôlé : gêne, toxique,
  très toxique, mortel), une phrase, et **une source obligatoire**. Absence de champ ≠
  « sans danger » : le deck ne dit jamais qu'une espèce est sans danger ou comestible.
- **Confusions** : paires d'espèces qu'on confond, avec le critère qui les sépare.
  Un sosie peut être **hors du deck** (la ciguë pour une ombellifère du Niveau 1) *(choix de
  Claude)* : il reçoit quand même notre id et une fiche dans la base, avec le statut
  « référence » (aucun niveau, région ni groupe, aucune carte à lui). Il n'apparaît que dans
  les cartes `pair`. La règle « une espèce une seule fois » ne porte que sur les espèces du
  deck. Une carte `pair` va dans le niveau le plus élevé de ses deux espèces du deck.
- Statut `draft` ou `reviewed` par fiche ; seules les fiches relues entrent dans le build.

**Qui écrit, qui valide** (décision de Nayan) :

- Claude rédige les brouillons de toutes les fiches, à partir de sources citées.
- **La toxicité est validée par Nayan, et par lui seul.** Une fiche qui contient une
  toxicité ne passe en `reviewed` qu'avec `toxicity_reviewed_by` et `toxicity_reviewed_on`
  renseignés. La validation refuse tout autre cas, et une toxicité modifiée après validation
  repasse en attente.
- Le reste (à retenir, habitat, confusions) passe en `reviewed` après les **contrôles
  automatiques** : source présente et joignable, vocabulaire contrôlé respecté, fr et en
  complets, aucune phrase « comestible » ou « sans danger ».
- Une commande liste les toxicités en attente de validation, avec un aperçu de chaque fiche,
  pour que Nayan les relise d'un coup.

## 7. Les cartes

Générées par le code à partir de la base, jamais écrites à la main. Un type de carte = un
`kind` ; l'id de carte est `<kind>::<id espèce>` (ou `<kind>::<id1>--<id2>` pour une paire),
permanent.

| Kind | Recto | Verso |
| --- | --- | --- |
| `identify` | une photo : « Quelle est cette espèce ? » | nom, nom latin, famille, à retenir, pays, crédit photo |
| `family` | le nom de l'espèce : « De quelle famille ? » | la famille, une ou deux espèces sœurs du deck |
| `recognize` | le nom : « Comment la reconnaître ? » | les indices, une photo |
| `habitat` | le nom : « Où la trouve-t-on ? » | les milieux, la phrase, la source |
| `danger` | le nom : « Est-elle dangereuse, et pour qui ? » (seulement si toxicité renseignée) | partie, pour qui, gravité, source |
| `pair` | deux photos : « X ou Y : laquelle est laquelle ? » | qui est où, et le critère |

Tags : `level::1`, `region::europe`, `group::arbres`, `family::fagaceae`, `kind::identify`,
`country::fr`…, `toxic` pour les espèces dangereuses.

Notetypes : un petit nombre de notetypes génériques, avec des champs assez larges pour ne
pas devoir en ajouter (structure gelée après publication).

## 8. Sorties

Comme l'Histoire de l'art : `dist/nature-{fr,en}.apkg`, `dist/engrami/{fr,en}/` validé par
`engrami check`, et un aperçu HTML local. Id du deck engrami : `nature` *(proposition,
définitif après la première publication)*. Éditions : `fr`, `en`.

## 9. Tests et contrôles

**Tests rapides** (à chaque modification, sans réseau, en CI sur chaque PR) :

- schéma et règles de la base (ids uniques, jamais retirés, une espèce une seule fois,
  sources présentes pour la toxicité et l'habitat, fr et en complets, vocabulaires contrôlés) ;
- génération des cartes et `engrami check` ;
- les clients iNaturalist, TAXREF et Open Data testés sur des **réponses enregistrées**.

**Ce qu'est une release** *(choix de Claude)* : contrairement à l'Histoire de l'art, un push
sur `main` ne publie pas. Il lance les tests rapides, construit le deck et met à jour
l'aperçu. La publication sur engrami.app se fait sur un **tag de version**, et seulement si
les contrôles de release passent sur ce commit. Les mêmes contrôles tournent aussi **chaque
semaine** sans publier, pour repérer tôt un changement en amont (photo supprimée,
classification modifiée), au lieu de le découvrir le jour d'une correction urgente.

**Contrôles de release** (réseau réel, bloquants pour la publication) :

- pour chaque espèce : le taxon iNaturalist existe toujours, est actif, garde son nom et son
  rang ; sinon, rapport du changement (renommage, découpage, fusion) ;
- chaque photo : l'URL répond, la licence est toujours admise, la photo n'a pas été retirée ;
- les pays : la liste tient toujours (alerte si un pays apparaît ou disparaît) ;
- noms français comparés à TAXREF quand il existe.

Respect des limites d'iNaturalist : requêtes groupées (plusieurs taxons par appel), 30 à 50
par minute, reprise progressive sur 429, cache local. Pour le gros des vérifications,
utiliser les **exports de métadonnées Open Data** (taxons, photos, licences) plutôt que l'API :
aucune limite, et l'API ne sert qu'à ce que les exports ne couvrent pas. Les vérifications des
URL de photos se font sur le bucket S3, pas sur l'API. Ces contrôles peuvent durer longtemps ;
c'est accepté.

## 10. Phases

1. **Socle + Niveau 1 Europe, 3 groupes** (Arbres et arbustes, Oiseaux, Fleurs sauvages) :
   base, import, identité, contrôles de release, cartes, publication. Le but est de valider
   tout le socle sur un vrai contenu.
2. Niveau 1 Europe, groupes restants.
3. Niveaux 2 et 3.
4. Plus tard : chants d'oiseaux (sources sonores sous licence admise à trouver : beaucoup de
   xeno-canto est en NC), autres régions, autres langues, lecture directe de la base par
   engrami.

## 11. Laissé au constructeur

- Organisation exacte du code et des fichiers, noms de modules, bibliothèques (par exemple
  pyinaturalist), mise en forme des cartes (HTML, CSS).
- Formule et seuils du classement (§ 6.2), seuil « courant dans un pays » (§ 6.3), en les
  documentant.
- Format exact du journal des changements de classification.
- Règles de choix automatique des photos.
