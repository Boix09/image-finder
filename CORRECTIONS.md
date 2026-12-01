# Corrections appliquées — Image Finder 3.7.1

Analyse complète du projet (code Python + interface web) et corrections.
Chaque point indique le symptôme observé, la cause et la correction.

---

## 1. Bugs bloquants (interface web inutilisable)

| # | Fichier | Symptôme | Cause | Correction |
|---|---------|----------|-------|------------|
| 1 | `webui/static/app.js` | **Toute l'interface web est morte** : aucun bouton, aucune recherche, aucune galerie interactive | Erreur de syntaxe : accolade `}` manquante à la fin du callback `.map()` dans `renderPreview()` → le fichier ne se parse pas (`node --check` échoue) | Accolade rétablie |
| 2 | `webui/static/app.js` | `ReferenceError: updateSourceUI is not defined` au démarrage | `updateSourceUI()` (et le code des clés API) était déclarée à l'intérieur de `bindEvents()` mais appelée au niveau module | Fonctions déplacées au niveau module |
| 3 | `webui/server.py` | `/api/thumb?path=https://…` → **500** : les aperçus des résultats de recherche ne s'affichaient jamais | `_cache_dir` et `PIL_AVAILABLE` utilisés mais jamais importés (`NameError`) | Imports ajoutés (`from .thumbs import … _cache_dir`, `PIL_AVAILABLE`) |
| 4 | `webui/static/app.js` | Enregistrement de la clé Unsplash → **404 « route inconnue »** | Le front appelait `POST /api/config/unsplash`, le serveur n'expose que `/api/config/api-key` | Front corrigé + alias `/api/config/unsplash` conservé côté serveur |

---

## 2. Bugs fonctionnels

1. **Compression gzip inconditionnelle** (`webui/server.py`) : les réponses JSON/HTML étaient compressées même si le client n'envoyait pas `Accept-Encoding: gzip` → réponses illisibles (curl, clients MCP, proxies). La compression dépend maintenant de l'en-tête.
2. **Cache-Control** (`webui/server.py`) : la règle `/api/` (`no-store`) était testée avant `/api/thumb`/`/api/image` → les miniatures n'avaient jamais leur cache long, et surtout une erreur 400 recevait `public, max-age=31536000` (erreur collée un an). Ordre corrigé + aucun cache long sur une réponse non 200.
3. **Proxy de vignettes distantes** (`webui/server.py`) : pas de limite de taille, pas de garde-fou SSRF, fichier temporaire non unique. Ajout : plafond 25 Mo, refus des URL privées/localhost/link-local/loopback, temporaire unique par process, repli propre si Pillow absent.
4. **Panneau « Clés API » mort** (`index.html` + `app.js` + `app.css`) : `#apiKeyGroup`, `#field-pexels`, `#apiSavePexels`… existaient dans le HTML mais aucun JS ne les affichait et aucune règle CSS n'existait. Implémenté : apparition selon les sources cochées, enregistrement par fournisseur, bouton « Remplacer », styles ajoutés.
5. **Badge de la clé Unsplash jamais mis à jour** : `applyState()` lisait `data.unsplash_key_configured`, le serveur n'envoyait que `api_keys_configured`. Les deux clés sont maintenant fournies et exploitées.
6. **`#cacheSummary` affiché avant sa mise à jour** (`app.js`) : le résumé du cache montrait toujours l'ancienne valeur (0 o). Ordre corrigé.
7. **Sélection des sources incohérente** (`app.js`) : la logique « Toutes » comparait à 5 sources codées en dur alors que la liste en contient 13 ; cocher une 6ᵉ source réinitialisait la sélection en la perdant, et une sélection vide était possible. Réécrite (liste réelle des cases + garde-fou « au moins une source »).
8. **Bouton « Parcourir »** (`app.js`) : `FileSystemDirectoryHandle.path` n'existe plus dans les navigateurs → champ vidé. Message explicite + repli sur le nom du dossier.
9. **Mode Inbox inversé** (`server.py`) : le mode inbox n'était appliqué que si l'utilisateur choisissait un dossier, contrairement à la promesse de l'UI. Désormais, sans dossier explicite la recherche va dans `inbox/<sujet>` et le job s'affiche sur `inbox`.
10. **Manifests écrasés** (`webui/library.py`) : copier/déplacer une sélection écrasait le `manifest.json` du dossier cible (perte de toutes les métadonnées précédentes). Fusion par nom de fichier + `updated_at`. Le déplacement retire aussi l'entrée du manifest source (elle pointait vers un fichier déplacé).
11. **Nom de dossier utilisateur transformé** (`webui/library.py`) : « Mes Images » devenait `mes-images`. Le nom fourni est conservé tel quel (toujours validé) ; seul le nom automatique reste `selection-<slug>-<date>`.
12. **Annulation / concurrence des jobs** (`webui/jobs.py`) : après `cancel()`, le thread continuait à écrire et un nouveau job pouvait démarrer en parallèle. Ajout d'un verrou `_worker_alive` et d'un message 409 clair.
13. **Reprise (resume) qui duplique les images** (`jobs.py` + `service.py`) : `downloaded_urls` ne contenait que l'URL réellement utilisée (parfois une miniature), alors que le filtre `already_downloaded` compare `candidate.image_url` → les mêmes images étaient re-téléchargées. `run_download` renvoie maintenant `original_image_url` et les deux URL sont mémorisées.
14. **`resume()` lisait les champs du job hors verrou** → copie des paramètres sous verrou.
15. **`mcp_server.initialize`** renvoyait n'importe quelle `protocolVersion` demandée ; il répond désormais une version réellement supportée (`2024-11-05`, `2025-03-26`, `2025-06-18`).

---

## 3. Sources d'images corrigées

| Source | Problème | Correction |
|--------|----------|------------|
| Library of Congress | Mauvais endpoint (`/collections/`), mauvais champ JSON, 403 non expliqué | `https://www.loc.gov/photos/` + `fo=json`, lecture de `results[].image_url`, erreur lisible en cas de 403 |
| Smithsonian | Endpoint inexistant (`/metadata/api/v1/search`) | API Open Access `api.si.edu/openaccess/api/v1.0/search`, parsing `response.rows[].content…online_media.media` |
| Brave | Interrogeait `/res/v1/web/search` (résultats web, images rarement présentes) | `/res/v1/images/search` (champs `properties.url` / `thumbnail.src`) |
| FreeImageDomain | Toutes les erreurs étaient avalées (`return []`) → « aucune image » sans explication | Erreur explicite remontée dans `source_errors` |
| Metropolitan Museum | Timeouts (10 s) et N requêtes séquentielles | Timeout `(10, 30)` + récupération des fiches en 4 threads |
| NASA | `width=None`/`height=None` (violait le type `int`) | `0` |
| `search_images` | Annotation de retour fausse (renvoie un tuple) | Annotation corrigée + docstring |
| Pinterest (nouvelle source) | Aucune API de recherche publique : la recherche anonyme renvoie `results: []` | Source `pinterest` qui interroge Yandex avec `site:pinterest.com`, ne garde que les épingles, et utilise la variante `236x` comme vignette d'aperçu |

---

## 4. Pertinence du classement (refonte du score)

`metadata_score()` ne regardait que la présence de sous-chaînes et le rang du fournisseur.
Trois défauts corrigés :

1. **La « phrase exacte » était un test de sous-chaîne** : `chat` matchait `chatoyant`,
   `chateau`… Le test se fait maintenant sur des **mots entiers** (`(?<!\w)…(?!\w)`).
2. **Aucune mesure de précision** : un titre de 12 mots contenant le sujet une fois était
   noté comme un titre de 3 mots entièrement consacré au sujet. Ajout de
   `précision = mots de la requête / mots du titre (plafonné à 8)` et d'un bonus si le
   sujet est annoncé dans les 3 premiers mots du titre.
3. **Aucun filtre des visuels techniques** : une recherche de photos remontait des
   icônes/logo/SVG. Nouvelle liste `VISUAL_NOISE_TOKENS` (logo, icon, svg, vector,
   diagramme, blason, drapeau, timbre…) et pénalité ×0.85 quand le sujet demandé n'est pas
   lui-même un de ces mots.

Nouvelle pondération (somme = 1) :

```
0.40 x rang du fournisseur
0.20 x rappel      (part de la demande presente dans le titre)
0.12 x precision   (part du titre consacree a la demande)
0.10 x phrase exacte (mots entiers)
0.08 x sujet en tete de titre
0.10 x fiabilite du fournisseur
```

Mesuré sur un jeu figé de 300 candidats (5 requêtes x Commons + Yandex) :

| Indicateur (top 10) | Avant | Après |
|---|---|---|
| Visuels techniques (icône/logo) classés | 2 | **0** |
| « chat » : premier résultat | icône `Circle-icons-chat.svg` en #2 | photo `Chat noir 2.jpg` en #1 |
| « plage » : voiture dans le top 5 | oui (`1933 MG J-Type … Plage`) | **non** |

---

## 5. Deuxième passe : dossiers, manifest, galerie, filtre

Bugs constatés en usage réel (dossier créé par recherche, rangement depuis l'inbox) :

| # | Symptôme | Cause | Correction |
|---|----------|-------|------------|
| 1 | Deuxième recherche dans le **même dossier** : le `manifest.json` ne listait plus que le dernier lot (métadonnées des images précédentes perdues) | `write_manifest()` réécrivait le fichier complet à chaque recherche | Fusion par nom de fichier, entrées conservées seulement si le fichier existe encore, `updated_at`, `average_score` |
| 2 | La galerie `index.html` ne montrait que le **dernier lot**, alors que le dossier en contenait plusieurs | `write_gallery()` ne rendait que la sélection courante | La galerie est régénérée depuis le manifest complet du dossier (avec le nombre d'images dans le titre) |
| 3 | Le **champ de filtre** (et le tri) ne cherchaient que dans la page affichée : sur 192 images avec 50/page, un filtre ne voyait que 50 images | filtre et tri faits en JavaScript sur `state.images` (page courante) | Filtre/tri **côté serveur** : `GET /api/images?q=…&sort=recent\|oldest\|name\|size`, réponse avec `total` (filtré) et `folder_total` ; le client recharge à chaque frappe (debounce 250 ms) et à chaque changement de tri ; état « aucun résultat » géré |
| 4 | Dossier créé par « Télécharger la sélection » sans nom : `selection-selection-2026-…` | double préfixe (`selection-` + slug `selection`) | `selection-<date-heure>` |
| 5 | Après une copie de sélection dans un dossier, le nouveau dossier n'apparaissait qu'après un rechargement manuel | pas de rafraîchissement de l'état | `loadState()` + `loadImages()` après la copie |
| 6 | Après un rangement depuis l'inbox, le sous-dossier vidé restait affiché (il contenait encore `index.html` et `manifest.json`) | seul le fichier image était déplacé | Nettoyage des fichiers générés, puis suppression du dossier vide ; limité à `inbox/` pour ne jamais effacer un dossier créé volontairement |
| 7 | — | `POST /api/folders/rename` existe côté serveur mais aucune interface ne l'appelle | Signalé (fonction morte) — à brancher si le renommage de dossier est souhaité |

Vérifié après correction (interface pilotée en DOM headless + API réelle) :
filtre `gta` → 9 résultats sur 25 avec mention « 9 sur 25 images », tri par nom/taille,
pagination 20/page (2 pages), lightbox (ouverture, suivant, fermeture), sélection,
copie vers « Mon Tri » (dossier visible immédiatement), suppression avec confirmation,
cycle inbox complet (recherche → `inbox/<sujet>` → rangement → dossier source supprimé).

---

## 5 bis. Troisième passe : renommage + rangement de l'inbox

- **Renommage de dossier** : `POST /api/folders/rename` existait sans interface (fonction
  morte). Ajout du bouton au survol de chaque dossier, du double-clic sur le nom et de la
  touche `F2` ; le dialogue s'ouvre en mode « Renommer » et le dossier courant suit le
  changement de nom. Styles ajoutés (`.folder-rename`).
- **`trier_inbox.py`** : utilitaire pour regrouper les images posees a plat dans `inbox/`
  en sous-dossiers par sujet (sujet deduit du nom de fichier). Simulation par defaut,
  `--apply` pour deplacer ; ne supprime jamais rien ; met a jour les `manifest.json` et
  `index.html` concernes. Deja applique sur `images/inbox` : 27 images reparties en
  `carte-de-voeux/`, `iphone-17-pro-max/`, `pc-gamer/`.

---

## 5 ter. Aperçu pendant la recherche : beaucoup plus léger

L'aperçu téléchargeait **l'image complète** de chaque résultat pour en faire une
miniature : ~20 images de 400–600 Ko pendant que les vrais téléchargements tournaient,
d'où la lenteur du processus.

| Changement | Effet |
|---|---|
| `service.preview_url()` : l'aperçu utilise la **miniature du fournisseur** (`thumb_url`), et pour Wikimedia l'URL `1600px-` est réécrite en `260px-` | mesuré sur des résultats réels : vignette **3,2–24 Ko** contre **430–590 Ko** pour l'image complète (135× à 184× plus léger) |
| Aperçu limité à 24 candidats (le panneau affiche 20 cartes) au lieu de tout le lot | JSON de progression plus petit, moins de requêtes |
| Proxy de vignettes : **3 téléchargements distants simultanés max** (sémaphore), timeout `(4, 8)` s, 8 Mo max, dégradation en image vide si le quota est saturé | l'aperçu ne prend plus les threads ni la bande passante des téléchargements |
| Front : la grille d'aperçu n'est reconstruite que si la liste change (signature) | plus de 20 requêtes de vignettes relancées toutes les 800 ms |
| Vignettes demandées en `w=200` au lieu de 240 | un peu moins de calcul serveur |

Vérifié : premier aperçu à 4,6 s, 24 vignettes transmises, 20 cartes rendues, DOM stable
sur les sondages suivants, recherche terminée sans erreur JS.

---

## 5 quater. Destination par défaut et simplification de la barre de recherche

- **Destination = « Automatique (dossier = sujet recherche) » par défaut** : le menu ne
  suit plus le dossier consulté dans la barre latérale (avant, ouvrir un dossier changeait
  silencieusement la destination de la prochaine recherche). Il ne change que si
  l'utilisateur choisit explicitement un dossier, et ce choix est conservé.
- **Bloc « Clés API » retiré de la barre de recherche** (HTML + JS + CSS) : la saisie de
  clé reste à un seul endroit, le champ repliable « Cle API Unsplash » de la barre latérale
  (il enregistre via `POST /api/config/api-key`).

## 5 quinquies. Quatrième passe : corbeille, doublons, organisation, tests, docker

### Nouveautés livrées

| # | Fonction | Détail |
|---|---|---|
| 1 | **Historique des recherches** | 12 dernières requêtes sous la barre, clic pour relancer (dossier d'origine mémorisé), bouton Effacer |
| 2 | **Notification de fin** | titre de l'onglet (`✓ 5 images téléchargées`) + notification navigateur |
| 3 | **Relancer la recherche d'un dossier** | bouton dans la barre d'outils, requête lue dans le `manifest.json` du dossier |
| 5 | **Raccourcis clavier** | `Ctrl+A` (tout sélectionner), `Suppr` (corbeille), `Espace` (aperçu), flèches dans l'aperçu |
| 6 | **Corbeille** | `.trash/` : suppression = déplacement, `Annuler` dans la notification, panneau Corbeille (restaurer / vider), purge auto après `trash_days` (7 j) |
| 7 | **Doublons visuels** | empreinte perceptuelle sur toute la bibliothèque, groupes affichés, « garder la plus grande », envoi du reste à la corbeille |
| 8 | **Titre + renommage** | édition du titre dans l'aperçu (écrite dans le manifest), renommage en lot `nom-01.jpg`, `nom-02.jpg`… |
| 9 | **Ranger l'inbox** | bouton qui affiche le plan (sujet → nombre d'images) puis déplace dans `inbox/<sujet>/` |
| 10 | **Vue liste** | bascule grille/liste persistée, lignes compactes avec miniature + métadonnées |
| 13 | **Avis 👍/👎** | ajuste le poids des sources (`provider_weights.json`, delta ±0.05, borné à ±0.30), appliqué au score suivant |
| 14 | **Sources `site:`** | Behance, Dribbble, Flickr, 500px (même mécanisme que Pinterest) |
| 15 | **Tests** | `tests/` + `pytest.ini` : 30 tests (manifest, galerie, score, corbeille, doublons, renommage, inbox, routes web, journal des jobs) |
| 16 | **Recherche persistante** | journal `.state/jobs/*.json` : un arrêt du serveur laisse la recherche « interrompue » et reprêtable depuis l'interface |
| 17 | **Purge du cache** | `cache_max_mb` (500 par défaut) : purge des plus anciennes miniatures au démarrage et périodiquement |
| 18 | **Docker** | `Dockerfile` + `docker-compose.yml` (port 8420, volume `./data`, mot de passe par variable d'environnement) |

### Bug corrigé au passage

`_merge_manifest()` ignorait les entrées déjà présentes : **modifier le titre d'une
image (ou renommer) ne changeait rien dans le manifest**. Les entrées sont désormais
mises à jour champ par champ (les valeurs vides ne écrasent pas l'existant).

## 5 sexies. Cinquième passe (v3.9.0) : accès téléphone, mots exclus, export zip, contrat d'interface

| # | Ajout | Détail |
|---|-------|--------|
| 1 | **Accès depuis le téléphone** | `web_app.py --host 0.0.0.0` affiche les adresses utiles : IP locale (`meme Wi-Fi`) et adresse Tailscale (`partout`). Les adaptateurs Docker/VirtualBox sont filtrés pour ne pas polluer la liste. Nouveau `start-telephone.bat` (mot de passe généré) et documentation `ACCES_TELEPHONE.md` (Wi-Fi, Tailscale déjà installé sur le PC, Cloudflare Tunnel). |
| 2 | **Mots exclus** | `chat -logo -dessin`, et `'"sac a dos"'` entre guillemets pour une expression. `textutil.parse_query()` sépare sujet et exclusions, `textutil.is_excluded()` filtre sur des mots entiers ; les mots exclus ne sont **jamais envoyés** aux moteurs (le titre reste propre). Si toutes les images sont écartées, la liste complète est conservée avec une note dans le journal. Indice affiché sous la barre de recherche. |
| 3 | **Export `.zip` d'un dossier** | `GET /api/folder/zip?folder=…` : images + `manifest.json` + `index.html`, archive temporaire supprimée après envoi, plafond 900 Mo, bouton ⤓ sur chaque dossier de la barre latérale (refusé pendant une recherche). |
| 4 | **Tests de contrat d'interface** | `tests/test_ui_contract.py` : identifiants HTML utilisés par `app.js`, routes `/api/...` appelées, sources proposées vs `ALLOWED_SOURCES`, gestionnaires des boutons de dossier, et `node --check`. C'est ce type de test qui aurait détecté la route `/api/config/unsplash` manquante. |
| 5 | **Bannière de démarrage fiable** | Sortie ligne par ligne (`sys.stdout.reconfigure`) : les adresses s'affichent aussi quand la sortie est redirigée vers un fichier ou un service. |
| 6 | **Correction v3.8.1** | `JobManager._worker_alive` perdu lors de l'ajout du journal : toute recherche renvoyait 500. Attribut restauré + test de régression `test_soumission_d_un_job`. |

Tests : **44 cas** (`python -m pytest`). Fichiers touchés :
`web_app.py` (adresses locales), `imagefinder/textutil.py` (`parse_query`, `is_excluded`),
`imagefinder/service.py` (filtrage des exclusions), `webui/server.py` (route zip),
`webui/templates/index.html` (indice + en-tête de dossier), `webui/static/app.js` (bouton zip),
`webui/static/app.css` (`.search-hint`, `.folder-zip`), `ACCES_TELEPHONE.md`,
`start-telephone.bat`, `tests/test_ui_contract.py`, `tests/test_features_v39.py`.

---

## 6. Limites connues (non corrigées)

- **Pertinence heuristique** : pour Wikimedia Commons le titre est le nom du fichier, donc
  « chat » remonte aussi « Brown rock chat » (un oiseau). Le score ne regarde que
  titre/rang/source (pas le contenu visuel). Seule une similarité texte-image (CLIP) réglerait
  ce cas.
- **DuckDuckGo** : bloqué par challenge anti-robot (source inutilisable en pratique).
- **Library of Congress** : renvoie 403 depuis ce réseau (blocage probablement géographique).
- **FreeImageDomain** : service apparemment hors ligne.
- **Tests** : 44 cas backend/contrat d'interface ; aucun test de bout en bout dans un
  vrai navigateur (puppeteer/playwright non installés).
- `install.py` ne configure que OpenCode ; il ne touche pas `~/.free-pi/agent/mcp.json`.
- `/healthz` répond sans authentification (expose la version).

---

## 7. Vérifications effectuées

- `python -m compileall imagefinder webui mcp_server.py web_app.py` → OK.
- `node --check webui/static/app.js` → OK (échouait avant).
- Détection de noms non définis (symtable) sur tous les modules → 0.
- Interface web pilotée dans un DOM headless (jsdom) contre le vrai serveur :
  chargement de l'état, badge des sources, panneau des clés API, recherche complète
  (`POST /api/search` → aperçus → « Recherche terminée » → galerie mise à jour), aucune erreur JS.
- Toutes les routes testées : `state`, `images`, `image`, `download`, `download-selection`,
  `move-selection`, `delete-selection`, `folders` (création/renommage/suppression),
  `root`, `config/*`, `cache/*`, `jobs/*`, 404/403/400 attendus.
- `/api/thumb` : miniature locale 200 (WebP), miniature distante 200 (240×151 WebP),
  URL privée refusée (400).
- gzip : réponses en clair sans `Accept-Encoding`, compressées avec.
- CLI : `python image_finder.py "plage" -o … -n 2 --source commons` → 2 images + manifest + galerie.
- CLI JSON : `--dry-run --json` → JSON valide.
- MCP : `python mcp_server.py --check`, `initialize`, `tools/list`, `tools/call` (dry-run) → OK.
- `python image_finder.py "chat" -n 3 --source commons` → `Chat noir 2.jpg` en 1er (avant : une icône SVG).
- Annulation puis reprise d'un job → aucun doublon dans le dossier.
- `python -m pytest` → **30 tests passent** (manifest, galerie, score, corbeille,
  doublons, renommage, inbox, routes web, journal des jobs).
- Interface pilotée en DOM headless (6 images de test) : historique, vue liste, renommage
  de sélection, titre enregistré, avis 👍, suppression → `Annuler` → restauration,
  panneau Corbeille, panneaux Doublons, dialogues Ranger l'inbox — aucune erreur JS.

---

## 8. Fichiers modifiés

```
imagefinder/sources.py      sources réparées (NASA/LoC/Smithsonian/Brave/FreeImageDomain/Met), source Pinterest
imagefinder/report.py       manifest fusionne (plus d'ecrasement), galerie generee depuis le manifest
imagefinder/service.py      original_image_url + thumb_url (apercu leger), apercu limite, type de `source`
imagefinder/textutil.py     phrase exacte sur mots entiers, precision/tete de titre, filtre visuels techniques
webui/server.py             imports manquants, proxy vignettes (sémaphore/timeouts), gzip, cache,
                            inbox, clés API, SSRF, /api/images?q=&sort= avec total/folder_total
webui/jobs.py               verrou d'exécution, resume sous verrou, URLs de reprise
webui/library.py            fusion des manifests, nom de dossier utilisateur, filtre/tri serveur,
                            nettoyage des dossiers inbox vides, nom `selection-<date>`
webui/static/app.js         syntaxe, portée des fonctions, clés API, sources, cache, Parcourir,
                            filtre/tri serveur, rafraîchissement après copie
webui/static/app.css        styles .api-key-group / .api-key-field / .btn-small
mcp_server.py               négociation de protocolVersion
trier_inbox.py              utilitaire : rangement de l'inbox par sujet
imagefinder/feedback.py     poids des sources ajustés par les avis 👍/👎
tests/, pytest.ini          suite de tests (30 cas)
Dockerfile, docker-compose.yml, .dockerignore   deploiement
requirements-dev.txt        dependances de test
webui/templates/index.html  titres dynamiques du dialogue dossier (creer / renommer)
```
