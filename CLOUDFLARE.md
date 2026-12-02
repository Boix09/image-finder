# Accès public (Cloudflare Tunnel)

Objectif : ouvrir l'interface depuis un téléphone ou un autre PC, sans ouvrir de
port sur la box et sans exposer ton adresse IP.

`cloudflared` doit être installé :

```
winget install --id Cloudflare.cloudflared      (Windows)
brew install cloudflared                        (macOS)
```

Trois modèles. Choisis selon ce que tu as.

| Modèle | Compte Cloudflare nécessaire | Adresse | Durée |
|---|---|---|---|
| 1. Jetable | non | `https://xxx.trycloudflare.com` aléatoire | tant que le processus tourne |
| 2. Nommé sur ton domaine | oui (+ un domaine) | `https://images.mondomaine.org` fixe | permanente |
| 3. Jeton | oui | fixe, définie dans le tableau de bord | permanente |

Un mot de passe d'interface est **obligatoire** dès que l'application n'écoute
plus seulement sur `127.0.0.1` : `web_app.py` refuse de démarrer sans.

---

## Modèle 1 — tunnel jetable (aucun compte, 30 secondes)

```bat
python configurer_cloudflare.py --mode jetable --port 8420
```

Cloudflare renvoie une adresse `https://…trycloudflare.com`. Elle change à chaque
lancement et ne survit pas à l'arrêt du processus.

- limite de Cloudflare : **200 requêtes simultanées** (au-delà → `429`) ;
- pas de Server-Sent Events ;
- idéal pour montrer l'interface ou tester.

Variante avec accès par e-mail (code à usage unique, sans mot de passe à créer) :

```bat
cloudflared tunnel --url http://127.0.0.1:8420 --allowed-mail moi@exemple.com
```

---

## Modèle 2 — tunnel nommé sur ton domaine

### Étape 0 : un domaine

Un domaine gratuit suffit : `dpdns.org` (DigitalPlat) — sous-domaine obtenu en
quelques minutes, avec les serveurs de noms pointés vers Cloudflare :

```
ce-quetuveux.dpdns.org  NS  sandy.ns.cloudflare.com
ce-quetuveux.dpdns.org  NS  vasilii.ns.cloudflare.com
```

Vérifie : `nslookup -type=NS ce-quetuveux.dpdns.org`.

### Étape 1 : autoriser le PC (une seule fois)

```bat
cloudflared tunnel login
```

Le navigateur s'ouvre : **clique d'abord sur le domaine** dans la liste, puis sur
**Authorize**. Le fichier `%USERPROFILE%\.cloudflared\cert.pem` apparaît.

### Étape 2 : créer et brancher

```bat
python configurer_cloudflare.py --mode nomme --hostname images.ce-quetuveux.dpdns.org
```

Le script crée le tunnel `imagefinder`, l'enregistrement DNS, la configuration
(`~/.cloudflared/config-imagefinder.yml`), puis démarre le tunnel.

### Étape 3 : lancer au quotidien

```bat
demarrer-console.bat          (fenêtre de contrôle : bouton Démarrer Cloudflare)
demarrer-tunnel-fixe.bat      (sans fenêtre)
```

### Plusieurs personnes : un sous-domaine par compte

Une seule commande écrit la configuration avec **une adresse par compte** et met
le DNS à jour :

```bat
python tunnel_nomme.py --sync-comptes --domaine ce-quetuveux.dpdns.org --port 8420
```

Résultat :

```
images.ce-quetuveux.dpdns.org       -> tous les comptes
marie.ce-quetuveux.dpdns.org        -> seulement le compte marie
paul.ce-quetuveux.dpdns.org         -> seulement le compte paul
```

La restriction est appliquée par l'application : si `imagefinder` ouvre
`marie.…`, il reçoit **403 « cette adresse est réservée au compte marie »**.
Le bouton **Sous-domaines par compte** de la console fait la même chose.

> La même adresse ne peut pas être partagée entre plusieurs comptes : chaque
> sous-domaine personnel n'accepte que son propriétaire.

---

## Modèle 3 — jeton du tableau de bord (le plus fiable)

Quand la page **Authorize** ne s'affiche pas ou renvoie une erreur :

1. Cloudflare → **Zero Trust** → **Networks → Tunnels** → **Create a tunnel** ;
2. **Cloudflared** → nom : `imagefinder` → **Save** ;
3. copie le **jeton** affiché (commence par `eyJ`) ;
4. onglet **Public Hostname** → **Add a public hostname** :
   - Subdomain : `images`
   - Domain : `ce-quetuveux.dpdns.org`
   - Service : `HTTP` → `localhost:8420`
5. sur le PC :

```bat
python configurer_cloudflare.py --mode jeton
```

Le jeton est un secret : ne le colle pas dans un dépôt ni dans une conversation.

---

## Un ami qui clone ton projet

Point important : un tunnel Cloudflare ne peut servir une adresse que dans **le
compte Cloudflare qui le possède**. Un ami **ne peut pas** brancher son propre
tunnel sur ton domaine. Trois solutions :

| Solution | Ce qu'il fait | Tu gardes le contrôle ? |
|---|---|---|
| **A. Jeton chez toi** | tu crées un tunnel `marie` dans ton compte, tu lui donnes le jeton ; elle le colle dans `--mode jeton` | oui : supprime le tunnel, l'accès tombe |
| **B. Son propre domaine** | il prend un `dpdns.org` gratuit + son compte Cloudflare et refait les étapes du modèle 2 | non, mais c'est indépendant |
| **C. Jetable** | `--mode jetable`, adresse aléatoire, pour un test | non, et ça s'arrête quand il ferme |

Pour donner une adresse personnelle à un ami avec la solution A, ajoute ensuite
un *Public Hostname* `marie.<ton-domaine>` sur son tunnel dans ton tableau de bord.

---

## Dépannage

| Symptôme | Cause / solution |
|---|---|
| `429 Tunnelstore request failed` | quota des tunnels jetables atteint : réessaie plus tard, ou utilise `serveo` (`python tunnel.py --driver serveo`) |
| page **Authorize** introuvable | ouvre `cloudflared tunnel login` et clique **sur le domaine** avant le bouton |
| `Failed to fetch resource` après Authorize | relance `cloudflared tunnel login` (jeton expiré) |
| erreur `1016` | l'adresse existe mais le tunnel n'est pas lancé |
| erreur `530` / `1033` | le DNS pointe vers un tunnel supprimé |
| `403 cette adresse est réservée…` | tu ouvres le sous-domaine personnel d'un autre compte |
| rien ne répond en local | `python web_app.py --port 8420 --password "…"` d'abord |
| le port est pris | `--port 8421` partout (application **et** tunnel) |

## Sécurité

- Mot de passe obligatoire, un compte par personne, mots de passe hachés
  (`web_users.json`) ;
- la console permet de **voir les connexions** et de **couper** un accès ;
- `/healthz` répond sans authentification mais ne divulgue plus la version ;
- un tunnel jetable expose l'interface à Internet : à réserver aux tests courts ;
- arrêter le tunnel (`Ctrl+C`, ou bouton Arrêter dans la console) ferme l'accès
  immédiatement.

## Ancien service Windows `Cloudflared` (tunnel `taskflow-dev`)

| | |
|---|---|
Etat depuis le 02/12/2026 | **arrete**, demarrage **manuel** (n'est plus lance au demarrage du PC) |
A quoi il servait | un tunnel cree en mai 2026 pour exposer un serveur de dev a ton telephone |
Pourquoi il est inutile | le projet TaskFlow est deploye sur Vercel (`taskflow-ecru-five.vercel.app`), il n'a pas besoin de tunnel |
Le remettre en service | PowerShell **en administrateur** : `Start-Service Cloudflared` (et `Set-Service Cloudflared -StartupType Automatic` pour le rendre permanent) |

Image Finder **n'utilise pas** ce service : son propre tunnel `imagefinder` est lance par la console.
Les boutons de la console ne peuvent pas l'arreter (protection : les processus de la
session 0, celle des services Windows, sont ignores).

Le tunnel `panelzz` (cree en juillet 2026) n'a aucune connexion : il dort.
