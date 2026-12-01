"""Pilotage de l'interface et du tunnel Cloudflare, sans interface graphique.

Utilise par console.py (fenetre Tkinter) et testable independamment : toutes les
commandes lancees sont des listes d'arguments fixes (aucun shell), les sorties
sont lues dans des threads et conservees dans une memoire tampon.
"""

from __future__ import annotations

import collections
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent

URL_CLOUDFLARE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)
CONFIG_TUNNEL = Path.home() / ".cloudflared" / "config-imagefinder.yml"
NOM_TUNNEL = "imagefinder"


def cloudflared_path() -> str | None:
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


def hostname_du_config(chemin: Path | None = None) -> str:
    """Premiere adresse declaree dans la configuration du tunnel nomme."""
    chemin = chemin or CONFIG_TUNNEL
    try:
        texte = chemin.read_text(encoding="utf-8")
    except OSError:
        return ""
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        if ligne.startswith("- hostname:"):
            valeur = ligne.split(":", 1)[1].strip().strip("\"'")
            if valeur and "*" not in valeur:
                return valeur
    return ""


def url_joignable(url: str, timeout: float = 2.5) -> bool:
    """200 ou 401 : le serveur repond (401 = mot de passe actif)."""
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except urllib.error.HTTPError as exc:
        return exc.code in (200, 401, 403)
    except Exception:
        return False


@dataclass
class Service:
    """Un processus surveille (interface ou tunnel)."""

    nom: str
    commande: list[str] = field(default_factory=list)
    process: subprocess.Popen | None = None
    debut: float = 0.0
    lignes: collections.deque = field(default_factory=lambda: collections.deque(maxlen=400))
    url: str = ""
    externe: bool = False

    # ── cycle de vie ───────────────────────────────────────────────────
    def demarrer(self, commande: list[str]) -> None:
        self.arreter()
        self.commande = list(commande)
        self.lignes.clear()
        self.url = ""
        self.externe = False
        self.debut = time.time()
        self.process = subprocess.Popen(
            self.commande,
            cwd=str(HERE),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            encoding="utf-8",
            errors="replace",
        )
        threading.Thread(target=self._lire, daemon=True).start()

    def _lire(self) -> None:
        flux = self.process.stdout if self.process else None
        if flux is None:
            return
        for ligne in flux:
            texte = ligne.rstrip()
            self.lignes.append(texte)
            trouve = URL_CLOUDFLARE.search(texte)
            if trouve:
                self.url = trouve.group(0)

    def arreter(self) -> None:
        process = self.process
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        self.process = None

    @property
    def vivant(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def derniere_ligne(self) -> str:
        return self.lignes[-1] if self.lignes else ""

    def texte(self, nombre: int = 200) -> str:
        return "\n".join(list(self.lignes)[-nombre:])


class Controleur:
    """Gere l'interface web et le tunnel Cloudflare."""

    def __init__(self, port: int = 8420, mot_de_passe: str = "") -> None:
        self.port = port
        self.mot_de_passe = mot_de_passe
        self.interface = Service("interface")
        self.tunnel = Service("tunnel")
        self.hostname = hostname_du_config()
        # Sonde l'adresse publique au plus toutes les 10 s : c'est la seule
        # facon fiable de savoir qu'un tunnel lance ailleurs est bien connecte.
        self._sonde_url = ""
        self._sonde_ok = False
        self._sonde_quand = 0.0

    # ── interface web ──────────────────────────────────────────────────
    @property
    def url_locale(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def interface_en_ligne(self) -> bool:
        if self.interface.vivant:
            return True
        # Une instance lancee ailleurs (ancien .bat) compte comme "en marche".
        self.interface.externe = url_joignable(self.url_locale)
        return self.interface.externe

    def demarrer_interface(self) -> str:
        if self.interface_en_ligne():
            return "interface deja en marche"
        commande = [
            sys.executable or "python",
            "web_app.py",
            "--port",
            str(self.port),
        ]
        if self.mot_de_passe:
            commande += ["--password", self.mot_de_passe]
        self.interface.demarrer(commande)
        return "interface en cours de demarrage"

    def arreter_interface(self) -> str:
        if self.interface.externe and not self.interface.vivant:
            return "instance externe : a fermer depuis sa propre fenetre"
        self.interface.arreter()
        return "interface arretee"

    # ── tunnel Cloudflare ─────────────────────────────────────────────
    def tunnel_disponible(self) -> bool:
        return cloudflared_path() is not None

    @property
    def url_publique(self) -> str:
        if self.hostname:
            return f"https://{self.hostname}"
        return self.tunnel.url

    def tunnel_en_ligne(self) -> bool:
        if self.tunnel.vivant:
            return any(
                "Registered tunnel connection" in ligne
                for ligne in self.tunnel.lignes
            )
        return self.sonde_publique()

    def sonde_publique(self, intervalle: float = 10.0) -> bool:
        """Le tunnel repond-il depuis l'exterieur ? (resultat mis en cache)"""
        url = self.url_publique
        if not url:
            return False
        maintenant = time.time()
        if url == self._sonde_url and maintenant - self._sonde_quand < intervalle:
            return self._sonde_ok
        self._sonde_url = url
        self._sonde_quand = maintenant
        self._sonde_ok = url_joignable(url.rstrip("/") + "/healthz", timeout=3)
        return self._sonde_ok

    def demarrer_tunnel(self, jetable: bool = False) -> str:
        if self.tunnel.vivant:
            return "tunnel deja en marche"
        # verification fraiche : le cache de la sonde peut dater d'avant un arret
        if self.sonde_publique(intervalle=0):
            self.tunnel.externe = True
            return "tunnel deja connecte (lance ailleurs)"
        binaire = cloudflared_path()
        if not binaire:
            return "cloudflared introuvable : installez-le d'abord"
        if jetable or not CONFIG_TUNNEL.exists():
            self.tunnel.demarrer(
                [binaire, "tunnel", "--url", self.url_locale, "--no-autoupdate"]
            )
            return "tunnel jetable en cours d'ouverture (adresse temporaire)"
        self.tunnel.demarrer(
            [
                binaire,
                "tunnel",
                "--config",
                str(CONFIG_TUNNEL),
                "--no-autoupdate",
                "run",
                NOM_TUNNEL,
            ]
        )
        return "tunnel nomme en cours de connexion"

    def arreter_tunnel(self) -> str:
        self.tunnel.arreter()
        return "tunnel arrete"

    def verifier_tunnel(self) -> str:
        binaire = cloudflared_path()
        if not binaire or not CONFIG_TUNNEL.exists():
            return "aucune configuration de tunnel nomme"
        resultat = subprocess.run(
            [binaire, "tunnel", "--config", str(CONFIG_TUNNEL), "ingress", "validate"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        sortie = (resultat.stdout or resultat.stderr).strip().splitlines()
        return sortie[-1] if sortie else "configuration valide"

    # ── resume pour l'affichage ───────────────────────────────────────
    def etat(self) -> dict:
        return {
            "interface_active": self.interface_en_ligne(),
            "interface_externe": self.interface.externe and not self.interface.vivant,
            "url_locale": self.url_locale,
            "tunnel_actif": self.tunnel_en_ligne(),
            "tunnel_lance": self.tunnel.vivant or self.tunnel_en_ligne(),
            "tunnel_externe": self.tunnel_en_ligne() and not self.tunnel.vivant,
            "url_publique": self.url_publique,
            "hostname": self.hostname,
            "tunnel_disponible": self.tunnel_disponible(),
            "mot_de_passe_affiche": self.mot_de_passe_affiche(),
            "journal_interface": self.interface.texte(40),
            "journal_tunnel": self.tunnel.texte(40),
        }

    def mot_de_passe_affiche(self) -> str:
        """Le mot de passe reellement utilise par l'instance qui tourne.

        La recherche (PowerShell) est couteuse : on ne la refait pas plus d'une
        fois par minute tant qu'elle ne donne rien.
        """
        if self.interface.vivant:
            return self.mot_de_passe
        if self.interface.externe:
            if not getattr(self, "_mdp_externe", ""):
                maintenant = time.time()
                dernier = getattr(self, "_mdp_essai", 0.0)
                if maintenant - dernier > 60:
                    self._mdp_essai = maintenant
                    self._mdp_externe = mot_de_passe_instance_locale()
            return getattr(self, "_mdp_externe", "")
        return self.mot_de_passe

    def tout_arreter(self) -> None:
        self.tunnel.arreter()
        self.interface.arreter()


def extraire_mot_de_passe(ligne_commande: str) -> str:
    """Recupere --password "..." dans une ligne de commande de web_app.py."""
    if not ligne_commande or "web_app.py" not in ligne_commande:
        return ""
    morceaux = ligne_commande.split()
    for index, morceau in enumerate(morceaux):
        if morceau == "--password" and index + 1 < len(morceaux):
            return morceaux[index + 1].strip("\"'")
        if morceau.startswith("--password="):
            return morceau.split("=", 1)[1].strip("\"'")
    return ""


def mot_de_passe_instance_locale() -> str:
    """Mot de passe de l'instance deja lancee (lecture de sa ligne de commande)."""
    try:
        resultat = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | "
                "Where-Object { $_.CommandLine -like '*web_app.py*' } | "
                "Select-Object -ExpandProperty CommandLine",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    for ligne in (resultat.stdout or "").splitlines():
        trouve = extraire_mot_de_passe(ligne)
        if trouve:
            return trouve
    return ""


def mot_de_passe_depuis_environnement() -> str:
    return os.environ.get("IMAGE_FINDER_WEB_PASSWORD", "").strip()
