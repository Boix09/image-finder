"""Tunnel Cloudflare NOMME : adresse fixe sur ton domaine (dpdns.org).

Prerequis (une seule fois) :
    cloudflared tunnel login      # ouvre le navigateur, cliquer "Authorize"

Usage :
    python tunnel_nomme.py --hostname images.server237.dpdns.org --port 8420

Ce que fait le script :
  1. cree le tunnel "imagefinder" s'il n'existe pas ;
  2. cree l'enregistrement DNS (CNAME) vers ce tunnel ;
  3. ecrit ~/.cloudflared/config-imagefinder.yml ;
  4. lance le tunnel et affiche l'adresse publique fixe.

Ctrl+C ferme le tunnel (l'adresse reste reservee pour la prochaine fois).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

NOM_TUNNEL = "imagefinder"
DOSSIER = Path.home() / ".cloudflared"
CERT = DOSSIER / "cert.pem"


def binaire() -> str:
    trouve = shutil.which("cloudflared")
    if trouve:
        return trouve
    for chemin in (
        r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
        r"C:\Program Files\cloudflared\cloudflared.exe",
    ):
        if Path(chemin).exists():
            return chemin
    raise SystemExit("cloudflared introuvable : installez-le d'abord")


def lancer(args: list[str], afficher: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=180)


def local_up(port: int) -> bool:
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/healthz", timeout=3
        ):
            return True
    except urllib.error.HTTPError as exc:
        return exc.code in (200, 401, 403)
    except Exception:
        return False


def tunnel_existe(exe: str) -> bool:
    resultat = lancer([exe, "tunnel", "list", "--output", "json"])
    try:
        tunnels = json.loads(resultat.stdout or "[]")
    except json.JSONDecodeError:
        return False
    return any(item.get("name") == NOM_TUNNEL for item in tunnels)


def identifiant_tunnel(exe: str) -> str:
    resultat = lancer([exe, "tunnel", "list", "--output", "json"])
    tunnels = json.loads(resultat.stdout or "[]")
    for item in tunnels:
        if item.get("name") == NOM_TUNNEL:
            return item.get("id", "")
    return ""


def synchroniser_comptes(
    domaine: str, general: str, port: int, racine: Path | None = None
) -> dict:
    """Ecrit un sous-domaine par compte dans la configuration du tunnel."""
    from webui.hosts import construire_ingress, ecrire_config, hote_pour_compte
    from webui.users import Comptes

    racine = racine or Path(__file__).resolve().parent
    exe = binaire()
    if not CERT.exists():
        raise RuntimeError(
            "aucune autorisation Cloudflare : lancez d'abord cloudflared tunnel login"
        )

    identifiant = identifiant_tunnel(exe)
    if not identifiant:
        raise RuntimeError(f"tunnel « {NOM_TUNNEL} » introuvable")

    comptes = [entree["name"] for entree in Comptes(racine / "web_users.json").lister()]
    entrees = construire_ingress(domaine, general, comptes, port)
    chemin = ecrire_config(
        DOSSIER / f"config-{NOM_TUNNEL}.yml",
        identifiant,
        DOSSIER / f"{identifiant}.json",
        entrees,
    )

    ajoutes = []
    for hote, _service in entrees:
        resultat = lancer([exe, "tunnel", "route", "dns", NOM_TUNNEL, hote])
        sortie = (resultat.stdout or resultat.stderr or "").strip()
        ajoutes.append((hote, "deja" if "already exists" in sortie.lower() else "ok"))

    validation = lancer([exe, "tunnel", "--config", str(chemin), "ingress", "validate"])

    # memorise le domaine pour que l'interface applique les restrictions
    config_web = racine / "web_config.json"
    try:
        import json

        donnees = json.loads(config_web.read_text(encoding="utf-8")) if config_web.exists() else {}
        donnees["tunnel_domain"] = domaine
        config_web.write_text(
            json.dumps(donnees, ensure_ascii=False, indent=2) + chr(10),
            encoding="utf-8",
        )
    except (OSError, json.JSONDecodeError):
        pass

    return {
        "config": str(chemin),
        "entrees": ajoutes,
        "valide": validation.returncode == 0,
        "general": general,
        "personnels": [hote_pour_compte(c, domaine) for c in comptes],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tunnel Cloudflare nomme")
    parser.add_argument(
        "--hostname",
        default="images.letserver.dpdns.org",
        help="adresse fixe (doit appartenir a un domaine du compte Cloudflare)",
    )
    parser.add_argument("--port", type=int, default=8420)
    parser.add_argument("--domaine", default="", help="domaine de base (ex. letserver.dpdns.org)")
    parser.add_argument(
        "--sync-comptes",
        action="store_true",
        help="ecrit un sous-domaine par compte puis met a jour le DNS",
    )
    args = parser.parse_args(argv)

    if args.sync_comptes:
        domaine = args.domaine or "letserver.dpdns.org"
        try:
            rapport = synchroniser_comptes(
                domaine, f"images.{domaine}", args.port
            )
        except RuntimeError as exc:
            print(f"Erreur : {exc}")
            return 2
        print(f"Configuration : {rapport['config']}")
        for hote, etat in rapport["entrees"]:
            print(f"  {hote} -> {etat}")
        print("Validation :", "OK" if rapport["valide"] else "ECHEC")
        return 0 if rapport["valide"] else 1

    try:
        sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

    exe = binaire()

    if not CERT.exists():
        print(
            "Aucune autorisation Cloudflare sur ce PC.\n"
            "Lancez d'abord, une seule fois :\n"
            f'    "{exe}" tunnel login\n'
            "puis cliquez sur « Authorize » dans le navigateur."
        )
        return 2

    if not local_up(args.port):
        print(
            f"Rien ne repond sur http://127.0.0.1:{args.port}/.\n"
            'Lancez d\'abord : python web_app.py --port 8420 --password "mon-secret"'
        )
        return 2

    if not tunnel_existe(exe):
        print(f"Creation du tunnel « {NOM_TUNNEL} » ...")
        creation = lancer([exe, "tunnel", "create", NOM_TUNNEL])
        print((creation.stdout or creation.stderr).strip())
        if creation.returncode != 0:
            return 1
    else:
        print(f"Tunnel « {NOM_TUNNEL} » deja present.")

    identifiant = identifiant_tunnel(exe)
    if not identifiant:
        print("Impossible de retrouver l'identifiant du tunnel.")
        return 1

    print(f"Enregistrement DNS : {args.hostname} -> {NOM_TUNNEL}")
    route = lancer(
        [exe, "tunnel", "route", "dns", NOM_TUNNEL, args.hostname]
    )
    sortie = (route.stdout or route.stderr).strip()
    print(sortie if sortie else "  (enregistrement deja present)")

    config = DOSSIER / f"config-{NOM_TUNNEL}.yml"
    config.write_text(
        "\n".join(
            [
                f"tunnel: {identifiant}",
                f"credentials-file: {DOSSIER / (identifiant + '.json')}",
                "",
                "ingress:",
                f"  - hostname: {args.hostname}",
                f"    service: http://127.0.0.1:{args.port}",
                "  - service: http_status:404",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(f"Configuration : {config}")

    print("\n" + "=" * 60)
    print(f"  Adresse fixe : https://{args.hostname}")
    print("  Utilisateur  : imagefinder")
    print("  Mot de passe : celui de l'application")
    print("  Ctrl+C pour fermer le tunnel")
    print("=" * 60 + "\n")

    process = subprocess.Popen(
        [exe, "tunnel", "--config", str(config), "run", NOM_TUNNEL]
    )
    try:
        process.wait()
    except KeyboardInterrupt:
        print("\nFermeture du tunnel.")
        process.terminate()
        time.sleep(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
