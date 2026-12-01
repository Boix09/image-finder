# Utiliser Image Finder depuis ton téléphone

Trois options, de la plus simple à la plus robuste. Dans tous les cas,
l'interface web est la même que sur l'ordinateur (recherche, galerie, corbeille,
doublons, rangement…).

> ⚠️ Dès que l'interface n'écoute pas uniquement sur `127.0.0.1`, un mot de passe
> est **obligatoire** (sinon `web_app.py` refuse de démarrer). Le nom d'utilisateur
> est toujours `imagefinder`.

---

## 1. Même Wi-Fi (le plus simple, à la maison)

```bat
cd /d D:\easyshopeht\image_finder
set IMAGE_FINDER_WEB_PASSWORD=mon-secret
python web_app.py --host 0.0.0.0 --port 8420
```

Le démarrage affiche l'adresse à ouvrir, par exemple :

```
Depuis un telephone (meme Wi-Fi) :
  http://192.168.100.60:8420/
```

Sur le téléphone : même Wi-Fi, ouvrir cette adresse, utilisateur `imagefinder`,
mot de passe `mon-secret`. Astuce : « Ajouter à l'écran d'accueil » donne une icône
comme une application.

Sur Windows, autorise Python dans le pare-feu au premier lancement
(réseaux privés uniquement).

## 2. Partout, avec Tailscale (recommandé)

Tailscale est **déjà installé sur ton PC** (adresse `100.89.155.125`, machine `xuxi`).

1. Installe Tailscale sur le téléphone (App Store / Play Store) et connecte-toi
   **avec le même compte**.
2. Sur le PC, lance l'interface :

   ```bat
   set IMAGE_FINDER_WEB_PASSWORD=mon-secret
   python web_app.py --host 0.0.0.0 --port 8420
   ```

3. Sur le téléphone, ouvre `http://100.89.155.125:8420/`.

Aucune redirection de port, aucun routeur à configurer : le trafic passe par ton
réseau privé Tailscale et fonctionne aussi en 4G.

## 3. Depuis l'extérieur sans Tailscale : Cloudflare Tunnel

```bat
cloudflared tunnel --url http://127.0.0.1:8420
```

Cloudflare affiche une URL `https://…trycloudflare.com` utilisable partout avec
HTTPS. Le mot de passe reste nécessaire. Pour une adresse stable, crée un tunnel
nommé dans ton compte Cloudflare.

Équivalents : `ngrok http 8420`, `ssh -R`, ou un VPS avec reverse proxy nginx +
Let's Encrypt (`MODIFICATIONS_A_VENIR.md`).

---

## Raccourci prêt à l'emploi

`start-telephone.bat` génère un mot de passe pour la session, lance le serveur sur
toutes les interfaces et affiche l'adresse à saisir sur le téléphone.

## Sécurité

- `--host 0.0.0.0` expose l'interface à tout appareil qui peut joindre la machine :
  mot de passe obligatoire, et ne le fais que sur un réseau de confiance.
- `--insecure` existe pour un test ponctuel, jamais pour un usage réel.
- Pour couper l'accès : arrête la fenêtre du serveur (Ctrl+C) ou `tailscale down`
  sur le PC pour le mode Tailscale.
- Changer le port : `--port 8490`. Vérifier l'état : `http://127.0.0.1:8420/healthz`.
