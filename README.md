# Image Finder

Programme Python qui cherche sur Internet les images les plus pertinentes,
populaires ou belles pour une demande en langage naturel, les classe, puis
telecharge les meilleures dans un dossier.

Il s'integre a OpenCode via un serveur MCP : il suffit de demander
« telecharge 5 belles images de voiture de sport dans le dossier voitures »
pour que l'IA utilise automatiquement le programme.

## Ce que fait le programme

1. Nettoie la demande et extrait le sujet et le dossier eventuel.
2. Interroge Yandex Images (popularite) et Wikimedia Commons (fiabilite).
3. Classe les candidats : rang, pertinence du titre, resolution, nettete,
   contraste, couleurs et exposition.
4. Telecharge un pool de candidats et ecarte les doublons visuels.
5. Enregistre les meilleures images, un `manifest.json` et une galerie
   `index.html`.

Le programme recherche des images **existantes** : il ne genere pas d'images
par IA.

## Prerequis

- Python 3.10 ou plus
- OpenCode (ou tout autre client compatible MCP)
- Connexion Internet

## Installation chez un ami

```bat
git clone https://github.com/Boix09/image-finder.git C:\tools\image-finder
cd /d C:\tools\image-finder
python install.py
```

Puis redemarrer OpenCode. L'outil est disponible dans **tous** les projets.

### Installation limitee a un projet

Utile si l'ami veut garder l'outil dans son propre projet, comme ici :

```bat
cd /d D:\son-projet
git clone https://github.com/Boix09/image-finder.git image_finder
python image_finder\install.py --project
```

Cela cree :

```text
D:\son-projet\
├── opencode.json
└── .opencode\skills\image-downloader\SKILL.md
```

Et l'outil MCP pointe vers `D:\son-projet\image_finder\mcp_server.py`.

### Ce que fait install.py

- verifie Python et installe `requests` + `Pillow` si besoin ;
- ajoute (ou met a jour) le serveur `image-finder` dans la configuration
  OpenCode, avec une sauvegarde de l'ancien fichier ;
- installe la skill `image-downloader` qui indique a l'IA quand utiliser
  l'outil ;
- verifie le serveur avec `mcp_server.py --check`.

Options :

```bat
python install.py --check       REM verifier sans modifier
python install.py --dry-run     REM afficher les actions prevues
python install.py --skip-deps   REM ne pas installer les dependances
```

## Utilisation

Une fois OpenCode redemarre, demander simplement :

```text
telecharge 3 belles images de voiture de sport dans le dossier voitures
```

L'IA appelle l'outil `download_images`. Resultat :

```text
C:\tools\image-finder\voitures\
├── 01_voiture-de-sport_1920x1280.jpg
├── 02_voiture-de-sport_735x915.jpg
├── manifest.json
└── index.html
```

Pour ouvrir la galerie :

```bat
start "" "C:\tools\image-finder\voitures\index.html"
```

## Utilisation sans IA (ligne de commande)

```bat
cd /d C:\tools\image-finder

REM Apercu sans telechargement
python image_finder.py "voiture de sport" --dry-run -n 5

REM Telechargement
python image_finder.py "telecharge 5 images de voiture de sport" -o voitures -n 5

REM Sortie JSON pour un script ou une IA
python image_finder.py "voiture de sport" --json -n 5

REM Images Wikimedia Commons (licences explicites)
python image_finder.py "paysage de montagne" --source commons -o montagnes

REM Mots exclus : un tiret devant le mot
python image_finder.py "chat -logo -dessin" -o chats -n 8
python image_finder.py 'sac -"sac a dos"' -o sacs -n 8

REM URL directe ou fichier d'URLs
python image_finder.py https://exemple.com/photo.jpg -o images
python image_finder.py --file urls.txt -o images
```

## Options principales

| Option | Description |
|---|---|
| `-o, --output` | dossier de destination |
| `-n, --limit` | nombre d'images a garder (1 a 60, defaut 10) |
| `-s, --source` | `all` (Yandex + Commons + Unsplash), `yandex`, `commons`, `pinterest`, `ddg`, `openverse`, `unsplash`, `pexels`, `pixabay`, `nasa`, `metmuseum`, `loc`, `smithsonian`, `freeimagedomain`, `brave` |
| `-j, --workers` | telechargements simultanes (defaut 6) |
| `--min-side` | petit cote minimum en pixels (defaut 700, `0` desactive) |
| `--max-mb` | taille maximale par image (defaut 25 Mo) |
| `--orientation` | `any`, `landscape`, `portrait`, `square` |
| `--dry-run` | afficher les resultats sans telecharger |
| `--json` | sortie JSON structuree |
| `--no-gallery` | ne pas creer `index.html` |
| `--raw` | ne pas nettoyer la demande |

## Utiliser avec un autre client MCP

Le serveur est standard (transport stdio). Exemple de configuration :

```json
{
  "mcpServers": {
    "image-finder": {
      "command": "python",
      "args": ["D:/tools/image-finder/mcp_server.py"]
    }
  }
}
```

Adapte le chemin. Verification rapide :

```bat
python mcp_server.py --check
```

## Interface web (v3)

Image Finder inclut une interface web autonome (Flask + Waitress) pour
chercher, organiser, afficher et supprimer vos images depuis un navigateur,
en local ou sur un serveur en ligne.

### Lancement

```bat
python web_app.py
```

Puis ouvrez `http://127.0.0.1:8420/`.

Options utiles :

| Option | Description |
|---|---|
| `--host` | adresse d'ecoute (defaut : 127.0.0.1) |
| `--port` | port d'ecoute (defaut : 8420) |
| `--root` | repertoire racine de la bibliotheque |
| `--password` | mot de passe HTTP Basic (obligatoire hors de 127.0.0.1) |
| `--insecure` | autoriser l'acces public sans mot de passe (deconseille) |
| `--open` | ouvrir le navigateur au demarrage |

Sur un serveur en ligne :

```bat
python web_app.py --host 0.0.0.0 --port 8420 --password "votre-secret"
```

L'interface inclut :
- une grande barre de recherche avec suggestions et **historique** des dernieres requetes,
- la creation et le **renommage** de dossiers (bouton au survol, double-clic ou touche `F2`),
- la destination **Automatique** par defaut (dossier = sujet recherche), modifiable au besoin,
- un bouton **Relancer la recherche** sur un dossier (rejoue la requete d'origine),
- un bouton **Parcourir** pour choisir visuellement le repertoire racine (Chrome/Edge récents),
- le changement de repertoire racine,
- une galerie en **vue grille ou liste**, filtre et tri (appliques a toute la bibliotheque),
- un aperçu (lightbox) avec edition du **titre**, telechargement, suppression et avis 👍/👎
  sur la source (qui ajuste le poids des sources),
- une **corbeille** : les suppressions sont recuperables (`Annuler` dans la notification,
  ou depuis le panneau Corbeille), purge automatique apres 7 jours,
- la detection de **doublons visuels** dans toute la bibliotheque, avec envoi vers la corbeille,
- une selection multiple : copie vers un dossier, deplacement depuis l'inbox,
  **renommage en lot** (`nom-01.jpg`, `nom-02.jpg`…) et suppression,
- un bouton **Ranger l'inbox** (classe les images posees a plat par sujet),
- un suivi de progression des recherches en temps reel, avec un apercu des
  resultats qui utilise les miniatures des sources (il ne ralentit pas les
  telechargements) et une **notification** a la fin de la recherche,
- des raccourcis : `/` ou `Ctrl+K` (recherche), `Ctrl+A` (tout selectionner),
  `Suppr` (corbeille), `Espace` (aperçu), fleches (navigation dans l'aperçu).

### Sources disponibles

`yandex`, `commons`, `pinterest`, `behance`, `dribbble`, `flickr`, `500px`,
`ddg`, `openverse`, `unsplash`, `pexels`, `pixabay`, `nasa`, `metmuseum`,
`loc`, `smithsonian`, `freeimagedomain`, `brave` — et `all` (Yandex + Commons + Unsplash).

Les sources `pinterest`, `behance`, `dribbble`, `flickr` et `500px` passent par
l'index de Yandex avec un filtre `site:` (ces sites n'offrent pas d'API de
recherche d'images ouverte). A cocher explicitement : elles ne font pas partie de `all`.

### Reglages (`web_config.json`)

| Cle | Role |
|---|---|
| `root` | dossier de la bibliotheque |
| `inbox_mode`, `inbox_folder` | mode de tri avant rangement |
| `preview_enabled` | aperçu pendant la recherche |
| `cache_max_mb` | taille max du cache de miniatures (purge automatique, 500 par defaut) |
| `trash_days` | duree de conservation dans la corbeille (7 par defaut) |
| `api_keys` | cles Unsplash / Pexels / Pixabay / Smithsonian / Brave |

### Mode Inbox

Quand la case **Mode Inbox** est cochee, chaque recherche range ses images dans
`<bibliotheque>/inbox/<sujet>/`. On trie ensuite depuis l'interface avec
« Deplacer vers ce dossier ».

### Ranger une inbox deja remplie

Si des images se retrouvent posees a plat dans `inbox/`, un utilitaire les
regroupe par sujet (deduit du nom de fichier, ex. `03_pc-gamer_1920x1080.jpg`
-> `inbox/pc-gamer/`) :

```bat
python trier_inbox.py            REM simulation : affiche le plan
python trier_inbox.py --apply    REM deplace les fichiers (rien n'est supprime)
```

Les `manifest.json` et `index.html` des dossiers concernes sont mis a jour au passage.

## Utiliser avec un autre client MCP

- **Yandex Images** : classement par popularite, mais peut limiter les requetes
  ou demander un captcha.
- **Wikimedia Commons** : source fiable avec auteur et licence.
- **Pinterest** : pas d'API de recherche publique (la recherche anonyme renvoie une
  liste vide). La source interroge Yandex avec le filtre `site:pinterest.com`, puis
  ne garde que les epingles. Les images sont des contenus d'auteurs : verifiez les
  droits avant reutilisation. Utile pour les visuels « inspiration » ; les apercus
  utilisent la variante 236px de Pinterest, donc ils ne ralentissent pas la recherche.
- **DuckDuckGo** : experimental, peut imposer un challenge anti-robot.
- **Openverse** : necessite un jeton `OPENVERSE_ACCESS_TOKEN`.

Les images trouvees via Yandex peuvent etre protegees par le droit d'auteur.
Verifie le `manifest.json` avant toute reutilisation. Utilise
`--source commons` pour privilegier les images librement reutilisables.

## Tests automatises

```bat
python -m pip install -r requirements-dev.txt
python -m pytest
```

Les tests couvrent la fusion des manifests, la galerie, le score de pertinence
et le choix des vignettes, la corbeille, les doublons, le renommage, le rangement
de l'inbox, les routes de l'interface web (CSRF, filtre/tri, avis), le journal
des recherches (reprise apres redemarrage), les mots exclus et l'export `.zip`.

`tests/test_ui_contract.py` verifie le contrat entre `app.js` et le serveur :
chaque identifiant HTML utilise existe, chaque route appelee existe, chaque source
proposee est connue du backend, chaque bouton de dossier a un gestionnaire, et
le javascript compile (`node --check`). C'est ce qui attrape les bugs qui ne se
voient qu'au navigateur.

## Comptes et mots de passe

Les acces a l'interface se gerent depuis la console (section **Comptes**) :
ajouter un compte, changer son mot de passe, le supprimer. Les mots de passe sont
**haches** (scrypt, sel aleatoire par compte) dans `web_users.json` — jamais en
clair. Ajouter ou supprimer un compte prend effet **immediatement**, sans
redemarrer le serveur.

- nom de compte : 2 a 32 caracteres (lettres, chiffres, `.`, `-`, `_`) ;
- mot de passe : 8 caracteres minimum ;
- roles : `owner` (tout) et `lecteur` (lecture) — stockes des maintenant,
  appliques avec la gestion des sessions.

Au premier demarrage avec `--password` (ou `IMAGE_FINDER_WEB_PASSWORD`), le compte
`imagefinder` est cree avec ce mot de passe hache : rien ne change pour toi, et
l'ancien mot de passe unique n'est plus stocke nulle part.

## Securite

| Mesure | Detail |
|---|---|
| Mots de passe | `scrypt` n=65536 (67 Mo par essai, ~0,5 s), sel aleatoire par compte, rehachage automatique des anciennes empreintes a la premiere connexion |
| Tentatives | 10 echecs en 5 min par adresse IP -> **429** pendant 15 min (`Retry-After`), journal `.state/securite.log` ; un succes remet le compteur a zero |
| Sessions | cookie `HttpOnly`, `SameSite=Lax`, `Secure` en HTTPS ; duree d'inactivite reglable (**30 min a 7 jours**, 12 h par defaut) et 7 jours maximum absolu |
| CSRF | jeton exige sur toutes les ecritures (`POST/PUT/PATCH/DELETE`) |
| Roles | `owner` / `lecteur` ; 17 routes destructrices ou de configuration reservees au proprietaire |
| Fuites | aucun mot de passe en clair, aucun identifiant journalise, fichiers sensibles hors git |
| Fichiers | `securiser-fichiers.bat` restreint la lecture de `web_users.json`, `web_config.json` et `.state/` au compte Windows courant |

La duree avant de redemander le mot de passe se regle dans la barre laterale
(« Redemander le mot de passe apres » : 30 min, 1 h, 4 h, 12 h, 24 h, 7 jours).
Attention : un navigateur qui memorise les identifiants Basic peut se reconnecter
seul ; pour une vraie deconnexion, utilise « Couper » dans la console ou change
le mot de passe.

L'acces depuis le PC lui-meme n'est jamais limite : on ne peut pas s'enfermer
dehors en se trompant de mot de passe.

## Mot de passe : ce PC ou Internet

Par defaut, **ce PC entre sans mot de passe** (reglage « Mot de passe demande sur
ce PC », decoche) : ouvrir `http://127.0.0.1:8420/` ne demande rien. Tout ce qui
vient d'Internet (tunnel Cloudflare, proxy) exige toujours un compte — c'est
verifie cote serveur, pas seulement cote navigateur.

Reglage dans la barre laterale de l'interface (bascule « Mot de passe demande sur
ce PC ») ou par API :

```bat
POST /api/config/local-auth   {"enabled": true}
```

Le contournement local s'applique uniquement aux requetes dont l'adresse source
est `127.0.0.1` **et** qui ne portent aucune entete Cloudflare ou de proxy : une
requete arrivee par le tunnel reste protegee, meme si elle atteint le serveur
depuis la meme machine.

## Sessions, connexions et roles

Une fois authentifie, le navigateur recoit un **cookie de session** suivi cote
serveur (`.state/sessions.json`) : c'est ce qui permet de *voir* qui est connecte
et de *couper* un acces (HTTP Basic seul n'a pas de session a detruire).

Onglet **Comptes et connexions** de la console :

| Element | Detail |
|---|---|
| Connexions actives | compte, adresse IP, navigateur, derniere activite, nombre de requetes |
| Couper cette connexion | ferme la session **et bloque l'empreinte** (compte + IP + navigateur) : la personne reste dehors |
| Debloquer | retire le blocage ; le retour est possible avec son mot de passe |
| Tout deconnecter | ferme toutes les sessions sans bloquer personne |
| Changer le mot de passe | ferme aussi les sessions de ce compte |

Roles : `owner` (tout) et `lecteur` (consultation, recherche, telechargement ;
**pas** de suppression, deplacement, renommage, corbeille videe ni changement de
configuration — reponse 403 explicite). L'onglet « Changer l'acces » bascule un
compte d'un role a l'autre.

## Console (petite fenetre de controle)

`demarrer-console.bat` ouvre une fenetre Windows qui pilote tout : demarrage et
arret de l'interface, demarrage et arret du tunnel Cloudflare, adresses, mot de
passe de la session, et journal des deux processus. Elle se reduit dans la barre
des taches. Elle detecte aussi une instance deja lancee ailleurs (ancien `.bat`).

```bat
pythonw console.py               REM fenetre seule, sans console noire
pythonw console.py --no-autostart REM ouvrir sans rien demarrer
```

Cote code : `console.py` (interface Tkinter) et `console_controller.py` (gestion
des processus, testable sans fenetre).

## Mise a jour

Projet deja clone : `mettre-a-jour.bat` (ou `git pull --ff-only`) puis redemarrer
l'interface. Les donnees locales (`images/`, `web_config.json`, `web_users.json`,
`.state/`) ne sont **jamais** touchees par un pull — details et cas de conflit dans
`MISE_A_JOUR.md`.

## Acces public et sous-domaines

`CLOUDFLARE.md` detaille les trois facons d'ouvrir l'interface depuis l'exterieur
(tunnel jetable sans compte, tunnel nomme sur ton domaine, jeton du tableau de
bord), et la mise en place d'**un sous-domaine par compte** :

```bat
python tunnel_nomme.py --sync-comptes --domaine mondomaine.org --port 8420
python configurer_cloudflare.py --mode nomme --hostname images.mondomaine.org
```

Chaque adresse personnelle (`marie.mondomaine.org`) n'accepte que le compte
correspondant ; l'adresse generale accepte tous les comptes.

## Depuis un telephone

Voir **`ACCES_TELEPHONE.md`** : meme Wi-Fi (`start-telephone.bat`), Tailscale
(deja installe sur ce PC) ou Cloudflare Tunnel. Toujours avec mot de passe.

## Docker (acces distant)

```bat
set IMAGE_FINDER_WEB_PASSWORD=un-secret
docker compose up --build
```

L'interface est exposee sur `http://<machine>:8420/`, les images et la configuration
sont conservees dans `./data`. Pour un acces depuis l'exterieur, placez un tunnel
devant (Cloudflare Tunnel, Tailscale) ou un reverse proxy HTTPS : ne publiez pas
l'application sans mot de passe.

## Partager le projet / GitHub

Voir `GUIDE_PARTAGE.md` pour les etapes detaillees : creation du depot,
publication et installation chez l'ami.

## Depannage

- `python` inconnu : utilise `py -3` sous Windows.
- L'outil n'apparait pas dans OpenCode : redemarre OpenCode, puis
  `python install.py --check`.
- Yandex timeout ou captcha : le programme continue avec Commons ; sinon
  ajoute `--source commons`.
- Aucune image valide : baisse `--min-side 0` ou change `--orientation`.

## Structure

```text
image_finder/
├── image_finder.py
├── download_images.py
├── web_app.py
├── mcp_server.py
├── install.py
├── imagefinder/
├── webui/
│   ├── config.py
│   ├── library.py
│   ├── jobs.py
│   ├── thumbs.py
│   ├── server.py
│   ├── templates/index.html
│   └── static/app.css, app.js
├── skills/image-downloader/SKILL.md.template
├── requirements.txt
├── README.md
├── GUIDE_PARTAGE.md
└── .gitignore
```
