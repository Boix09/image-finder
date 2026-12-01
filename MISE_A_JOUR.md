# Mettre à jour une installation existante

Deux cas : tu as déjà cloné le dépôt (mise à jour), ou tu arrives (première fois).

---

## 1. Tu as déjà le projet — `git pull`

> ⚠️ Une **ancienne copie ne contient pas** `mettre-a-jour.bat` (il date de la
> v3.14.5). La première mise à jour se fait donc obligatoirement avec `git pull`.

```bat
cd /d C:\chemin\vers\image-finder
git pull --ff-only
```

Ensuite, ferme et relance l'application. À partir de cette version, le raccourci
est disponible pour les fois suivantes :

```bat
mettre-a-jour.bat
```

(optionnel : `python -m pytest` vérifie que tout passe)

**Ce qui change** : le code (`webui/`, `imagefinder/`, `console.py`, `*.bat`,
les guides, `VERSION`).

**Ce qui ne bouge jamais** (ces fichiers ne sont pas dans git) :

| Fichier / dossier | Contenu |
|---|---|
| `images/` | ta bibliothèque |
| `web_config.json` | répertoire, clés API, réglages |
| `web_users.json` | tes comptes et mots de passe hachés |
| `.state/` | sessions, journal des recherches, cache |
| `.webcache/`, `.trash/` | miniatures, corbeille |
| `~/.cloudflared/` | ton tunnel Cloudflare (hors du projet) |

**Après le pull** : rien à installer (pas de nouvelle dépendance), mais il faut
**redémarrer l'interface** — le code n'est pas rechargé à chaud :

```bat
tout-arreter.bat
start.bat
```

### Si git refuse le pull

```
error: Your local changes to the following files would be overwritten by merge
```

Tu as modifié un fichier du code. Deux options :

```bat
git stash        REM met tes modifications de côté
git pull --ff-only
git stash pop    REM les remet par-dessus
```

ou, si tes modifications ne t'intéressent plus :

```bat
git checkout -- .
git pull --ff-only
```

## 2. Tu arrives — première installation

```bat
git clone https://github.com/Boix09/image-finder.git image-finder
cd image-finder
python -m pip install -r requirements.txt
python web_app.py --password "un-mot-de-passe"
```

Ce qui se passe au premier démarrage :

- le dossier `images/` est créé ;
- le compte **`imagefinder`** est créé avec le mot de passe fourni, **haché**
  dans `web_users.json` (rien en clair sur le disque) ;
- l'accès **depuis ce PC** est libre par défaut (réglage « Mot de passe demandé
  sur ce PC », décoché) ; **depuis Internet, le mot de passe est obligatoire**.

Pour un accès depuis le téléphone, voir `ACCES_TELEPHONE.md` (tunnel jetable,
Tailscale, ou tunnel nommé sur ton domaine). Chaque machine a **son propre**
tunnel : `cloudflared tunnel login` est à refaire chez chacun.

### Tests (facultatif)

```bat
python -m pip install -r requirements-dev.txt
python -m pytest
```

101 cas, aucune connexion réseau nécessaire.

---

## Version installée

```bat
type VERSION
```

La même valeur est affichée dans la fenêtre de la console et dans le pied de
page de l'interface.
