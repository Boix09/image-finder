"""Configuration d'un acces public (Cloudflare) pour Image Finder.

Trois modeles, du plus simple au plus complet :

  1. jetable  : tunnel temporaire, adresse aleatoire, aucun compte Cloudflare.
  2. nomme    : tunnel permanent sur TON domaine (necessite cloudflared tunnel login).
  3. jeton    : tunnel cree dans le tableau de bord Cloudflare, colle ici sous
                forme de jeton (le plus fiable quand la page d'autorisation bug).

Exemples :
    python configurer_cloudflare.py --mode jetable --port 8420
    python configurer_cloudflare.py --mode nomme --hostname images.mondomaine.org
    python configurer_cloudflare.py --mode jeton

Le script verifie cloudflared, l'autorisation et l'application locale, puis
lance le tunnel et affiche l'adresse a utiliser.
"""

from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOSSIER = Path.home() / ".cloudflared"
CERT = DOSSIER / "cert.pem"
NOM_TUNNEL = "imagefinder"


def binaire() -> str | None:
    import shutil

    trouve = shutil.which("cloudflared")
    if trouve:
        return trouve
    for chemin in (
        r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
        r"C:\Program Files\cloudflared\cloudflared.exe",
    ):
        if Path(chemin).exists():
            return chemin
    return None


def application_locale(port: int) -> bool:
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/healthz", timeout=3
        ):
            return True
    except urllib.error.HTTPError as exc:
        return exc.code in (200, 401, 403)
    except Exception:
        return False


def demander(question: str, defaut: str = "") -> str:
    suffixe = f" [{defaut}]" if defaut else ""
    reponse = input(f"{question}{suffixe} : ").strip()
    return reponse or defaut


def expliquer_installation() -> None:
    print(
        "\ncloudflared n'est pas installe.\n"
        "Windows  : winget install --id Cloudflare.cloudflared\n"
        "macOS    : brew install cloudflared\n"
        "Linux    : https://developers.cloudflare.com/cloudflare-one/connections/"
        "connect-networks/downloads/\n"
    )


def mode_jetable(exe: str, port: int) -> int:
    print("Tunnel jetable : aucune autorisation, adresse aleatoire.")
    print("L'adresse change a chaque lancement et ne survit pas a l'arret.\n")
    processus = subprocess.Popen(
        [exe, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"]
    )
    try:
        processus.wait()
    except KeyboardInterrupt:
        processus.terminate()
    return 0


def mode_nomme(exe: str, port: int, hostname: str) -> int:
    if not CERT.exists():
        print("Autorisation Cloudflare necessaire (une seule fois).")
        print("Une page va s'ouvrir : choisis ton domaine puis clique « Authorize ».\n")
        subprocess.run([exe, "tunnel", "login"], check=False)
        if not CERT.exists():
            print("Autorisation non recue. Relance le script quand c'est fait.")
            return 2

    if not hostname:
        hostname = demander("Adresse complete (ex. images.mondomaine.org)")
    if not hostname or "." not in hostname:
        print("Adresse invalide.")
        return 2

    liste = subprocess.run(
        [exe, "tunnel", "list", "--output", "json"], capture_output=True, text=True
    )
    identifiant = ""
    import json

    try:
        for tunnel in json.loads(liste.stdout or "[]"):
            if tunnel.get("name") == NOM_TUNNEL:
                identifiant = tunnel.get("id", "")
    except json.JSONDecodeError:
        pass

    if not identifiant:
        print(f"Creation du tunnel « {NOM_TUNNEL} » ...")
        creation = subprocess.run(
            [exe, "tunnel", "create", NOM_TUNNEL], capture_output=True, text=True
        )
        if creation.returncode != 0:
            print(creation.stdout or creation.stderr)
            return 1
        liste = subprocess.run(
            [exe, "tunnel", "list", "--output", "json"], capture_output=True, text=True
        )
        for tunnel in json.loads(liste.stdout or "[]"):
            if tunnel.get("name") == NOM_TUNNEL:
                identifiant = tunnel.get("id", "")

    print(f"Enregistrement DNS : {hostname}")
    subprocess.run(
        [exe, "tunnel", "route", "dns", NOM_TUNNEL, hostname], capture_output=True
    )

    config = DOSSIER / f"config-{NOM_TUNNEL}.yml"
    config.write_text(
        "\n".join(
            [
                f"tunnel: {identifiant}",
                f"credentials-file: {DOSSIER / (identifiant + '.json')}",
                "",
                "ingress:",
                f"  - hostname: {hostname}",
                f"    service: http://127.0.0.1:{port}",
                "  - service: http_status:404",
                "",
            ]
        ),
        encoding="utf-8",
    )
    subprocess.run(
        [exe, "tunnel", "--config", str(config), "ingress", "validate"], capture_output=True
    )

    print(f"\nAdresse fixe : https://{hostname}")
    print("Ctrl+C pour fermer le tunnel (l'adresse reste reservee).\n")
    processus = subprocess.Popen(
        [exe, "tunnel", "--config", str(config), "--no-autoupdate", "run", NOM_TUNNEL]
    )
    try:
        processus.wait()
    except KeyboardInterrupt:
        processus.terminate()
    return 0


def mode_jeton(exe: str, port: int, jeton: str) -> int:
    if not jeton:
        print(
            "Mode jeton :\n"
            " 1. Cloudflare -> Zero Trust -> Networks -> Tunnels -> Create a tunnel\n"
            " 2. Choisis « Cloudflared », nomme-le (imagefinder), copie le jeton\n"
            " 3. Dans l'onglet Public Hostname, ajoute :\n"
            "      subdomain : images\n"
            "      domain    : ton-domaine\n"
            "      service   : HTTP  localhost:%d\n" % port
        )
        jeton = demander("Colle le jeton (commence par eyJ)")
    if not jeton.startswith("eyJ"):
        print("Jeton invalide : il doit commencer par eyJ.")
        return 2
    print("Connexion du tunnel (Ctrl+C pour arreter)...")
    processus = subprocess.Popen(
        [exe, "tunnel", "run", "--token", jeton, "--no-autoupdate"]
    )
    try:
        processus.wait()
    except KeyboardInterrupt:
        processus.terminate()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Acces public pour Image Finder")
    parser.add_argument("--mode", choices=["jetable", "nomme", "jeton"], required=True)
    parser.add_argument("--port", type=int, default=8420)
    parser.add_argument("--hostname", default="", help="mode nomme : adresse voulue")
    parser.add_argument("--token", default="", help="mode jeton : jeton du dashboard")
    args = parser.parse_args(argv)

    exe = binaire()
    if not exe:
        expliquer_installation()
        return 2

    if not application_locale(args.port):
        print(
            f"Rien ne repond sur http://127.0.0.1:{args.port}/.\n"
            "Lance d'abord l'interface : python web_app.py --password \"mon-secret\""
        )
        return 2

    if args.mode == "jetable":
        return mode_jetable(exe, args.port)
    if args.mode == "nomme":
        return mode_nomme(exe, args.port, args.hostname)
    return mode_jeton(exe, args.port, args.token)


if __name__ == "__main__":
    raise SystemExit(main())
