# Utiliser Image Finder depuis ton téléphone

Une seule adresse à ouvrir sur le téléphone, avec un mot de passe. Trois façons
d'obtenir cette adresse, de la plus simple à la plus robuste.

> ⚠️ Dès que l'interface n'écoute plus seulement sur `127.0.0.1`, un mot de passe
> est **obligatoire** (sinon `web_app.py` refuse de démarrer). Le nom
> d'utilisateur est toujours `imagefinder`.

---

## 1. Adresse fixe : https://images.letserver.dpdns.org (recommandé)

C'est la solution en place : un **tunnel Cloudflare nommé** (`imagefinder`) relié au
domaine `letserver.dpdns.org` de ton compte Cloudflare. L'adresse **ne change pas**,
même après un redémarrage du PC, et le certificat d'autorisation est enregistré sur
le PC (`%USERPROFILE%\.cloudflared\`).

```bat
cd /d D:\easyshopeht\image_finder
demarrer-console.bat
```

La **console** (petite fenetre Windows, reductible dans la barre des taches)
demarre l'interface et le tunnel, affiche l'adresse fixe, le mot de passe de la
session et le journal. Boutons Demarrer / Arreter pour chaque partie, plus un
« Tunnel jetable » pour une adresse temporaire.

Variante sans fenetre : `demarrer-tunnel-fixe.bat`.

Sur le téléphone : ouvrir **https://images.letserver.dpdns.org**, saisir
`imagefinder` et le mot de passe affiché par le script.

À savoir :

- le tunnel nommé (id `41a4dbbd-…`) et l'enregistrement DNS sont créés une fois
  pour toutes : rien à refaire ;
- pour changer d'adresse (par ex. `photos.letserver.dpdns.org`) :
  `python tunnel_nomme.py --hostname photos.letserver.dpdns.org` ;
- pour supprimer proprement : `cloudflared tunnel delete imagefinder` puis
  supprimer l'enregistrement CNAME dans le tableau de bord Cloudflare ;
- démarrage automatique au boot possible : `cloudflared service install`
  (à lancer en administrateur, une seule fois).

## 1 bis. Tunnel jetable (adresse aléatoire, sans rien préparer)

Un tunnel rend l'interface joignable depuis Internet sans toucher à la box : pas
de redirection de port, pas d'adresse IP à retenir, ça fonctionne en 4G.

```bat
cd /d D:\easyshopeht\image_finder
demarrer-tunnel.bat
```

Le script fait deux choses : il lance l'interface locale avec un mot de passe,
puis ouvre le tunnel et affiche une adresse du type :

```
============================================================
  Adresse publique : https://soon-happen-tablets-com.trycloudflare.com
  Utilisateur      : imagefinder
  Mot de passe     : celui de l'application
  Ctrl+C pour fermer le tunnel
============================================================
```

Sur le téléphone : ouvrir cette adresse, saisir `imagefinder` et le mot de passe,
puis « Ajouter à l'écran d'accueil » pour avoir une icône.

**Points à connaître**

- L'adresse **change à chaque lancement** (c'est un tunnel « rapide », sans compte
  Cloudflare). Pour une adresse fixe, créer un tunnel nommé dans un compte
  Cloudflare et un domaine : `cloudflared tunnel login`, puis
  `cloudflared tunnel create imagefinder` et `cloudflared tunnel route dns …`.
- Cloudflare limite parfois la création de tunnels rapides (erreur `429`). Le
  script bascule alors automatiquement sur **serveo** et affiche une adresse
  `…serveousercontent.com` — même usage.
- Le tunnel s'arrête quand tu fermes la fenêtre (Ctrl+C). Rien ne reste ouvert.

Sans passer par le script, les mêmes commandes à la main :

```bat
REM fenetre 1
python web_app.py --port 8420 --password "mon-secret"

REM fenetre 2
python tunnel.py --port 8420
REM ou : cloudflared tunnel --url http://127.0.0.1:8420 --no-autoupdate
```

## 2. Tailscale (adresse fixe, aucun tunnel)

Tailscale est **déjà installé sur ton PC** (adresse `100.89.155.125`, machine
`xuxi`). Il crée un réseau privé entre tes appareils.

1. Installer Tailscale sur le téléphone et se connecter **avec le même compte**.
2. Sur le PC : `start-telephone.bat` (ou `python web_app.py --host 0.0.0.0 --port 8420`).
3. Sur le téléphone : ouvrir `http://100.89.155.125:8420/`.

Avantage : l'adresse ne change jamais et rien n'est exposé publiquement.
Inconvénient : il faut Tailscale installé sur chaque appareil.

## 3. Même Wi-Fi (à la maison, sans rien installer)

```bat
set IMAGE_FINDER_WEB_PASSWORD=mon-secret
python web_app.py --host 0.0.0.0 --port 8420
```

Le démarrage affiche l'adresse locale à ouvrir, par exemple
`http://192.168.100.60:8420/`. Windows demande d'autoriser Python dans le pare-feu
au premier lancement (réseaux privés uniquement).

---

## Comptes

Chaque personne a son **propre compte et son propre mot de passe**, créés depuis
la console (section « Comptes »). Ils sont stockés hachés dans `web_users.json` :
un ajout ou une suppression prend effet tout de suite, sans redémarrer.

## Sécurité

- Le tunnel expose l'interface à Internet : **mot de passe obligatoire**, long et
  unique. `demarrer-tunnel.bat` en génère un à chaque lancement.
- `--insecure` existe pour un test ponctuel, jamais pour un usage réel.
- `/healthz` reste joignable sans mot de passe mais ne divulgue plus la version.
- Pour couper l'accès : Ctrl+C dans la fenêtre du tunnel (ou `tailscale down`).
- Vérifier que rien n'est ouvert : plus aucune fenêtre `cloudflared` / `tunnel.py`.

## Dépannage

| Symptôme | Solution |
|---|---|
| Le téléphone ne charge rien | Vérifier l'adresse exacte (elle change à chaque lancement) ; réessayer après quelques secondes. |
| « Authentification requise » en boucle | Utilisateur `imagefinder` en minuscules ; le mot de passe est celui affiché par le script. |
| Erreur `429` côté Cloudflare | Le script bascule sur serveo automatiquement ; sinon `python tunnel.py --driver serveo`. |
| Le port est déjà utilisé | `python web_app.py --port 8421` puis `python tunnel.py --port 8421`. |
| Page d'avertissement du tunnel | Normal sur les tunnels gratuits : un clic sur « continuer » suffit. |

## Fichiers utiles

| Fichier | Rôle |
|---|---|
| `demarrer-tunnel.bat` | lance l'interface + le tunnel, affiche l'adresse publique |
| `tunnel.py` | ouvre le tunnel (Cloudflare, sinon serveo) et surveille l'application |
| `start-telephone.bat` | lance l'interface sur toutes les interfaces (Wi-Fi / Tailscale) |
| `guide/tunnel-url.txt` | dernière adresse publique obtenue |
