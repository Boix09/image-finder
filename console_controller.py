"""Pilotage de l'interface et du tunnel Cloudflare, sans interface graphique.

Utilise par console.py (fenetre Tkinter) et testable independamment : toutes les
commandes lancees sont des listes d'arguments fixes (aucun shell), les sorties
sont lues dans des threads et conservees dans une memoire tampon.
"""

from __future__ import annotations

import collections
import json
import os
import re
import secrets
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
# jamais de secret en clair dans les journaux
SECRET_ARG = re.compile(r"(--(?:password|token)[\s=]+)\S+", re.IGNORECASE)


def masquer_commande(commande: list[str] | str) -> str:
    """Commande affichable : mot de passe et jeton remplaces par ***."""
    texte = commande if isinstance(commande, str) else " ".join(commande)
    return SECRET_ARG.sub(lambda trouve: trouve.group(1) + "***", texte)


CONFIG_TUNNEL = Path.home() / ".cloudflared" / "config-imagefinder.yml"
NOM_TUNNEL = "imagefinder"

# relance automatique : un tunnel Cloudflare peut echouer au demarrage
# (DNS argotunnel.com indisponible une seconde) ; sans relance, le site
# reste injoignable jusqu'a un clic manuel.
MAX_RELANCES = 5
DELAI_RELANCE = 15.0


def executable_python() -> str:
    """Interpreteur a utiliser pour lancer l'interface.

    On prefere `python.exe` a `pythonw.exe` : la sortie reste lisible dans le
    journal de la console (avec pythonw, une erreur de demarrage est invisible
    et l'interface meurt sans explication). Aucune fenetre n'apparait grace a
    CREATE_NO_WINDOW.
    """
    executable = sys.executable or "python"
    if Path(executable).name.lower() == "pythonw.exe":
        candidat = Path(executable).with_name("python.exe")
        if candidat.exists():
            return str(candidat)
    return executable


def _outil(nom: str) -> str:
    """Chemin absolu d'un outil Windows.

    Indispensable : dans un shell Git/MSYS, « netstat » resout vers l'outil
    MSYS, qui ne liste PAS les sockets en ecoute (d'ou un arret impossible et
    des attentes de plusieurs minutes). On force System32.
    """
    racine = os.environ.get("SystemRoot", r"C:\Windows")
    chemin = Path(racine) / "System32" / f"{nom}.exe"
    if chemin.exists():
        return str(chemin)
    return shutil.which(nom) or nom


def _sans_fenetre() -> dict:
    """Evite qu'une fenetre noire clignote depuis la console (pythonw)."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def _executer_code(commande: list[str], timeout: float = 20) -> tuple[int, str]:
    """Comme `_executer`, mais renvoie aussi le code de sortie."""
    try:
        resultat = subprocess.run(
            commande,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            **_sans_fenetre(),
        )
        return resultat.returncode, (resultat.stdout or "") + (resultat.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return -1, ""


def _executer(commande: list[str], timeout: float = 20) -> str:
    """Execute une commande systeme et renvoie sa sortie texte.

    `errors="replace"` est indispensable : Windows repond tantot en cp1252
    (netstat : « ECOUTE » avec un accent) tantot en cp850, et un
    UnicodeDecodeError faisait echouer la lecture en silence.
    """
    try:
        resultat = subprocess.run(
            commande,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            **_sans_fenetre(),
        )
        return resultat.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def pids_qui_ecoutent(port: int) -> list[int]:
    """PID des processus en ecoute sur un port local (netstat, rapide)."""
    # Pas de « -p tcp » : sous Windows cela ne montre que l'IPv4, alors que
    # nos serveurs ecoutent souvent en IPv6 (bind sur « :: »). On filtre sur le
    # port, pas sur le protocole.
    code, sortie = _executer_code([_outil("netstat"), "-ano"], timeout=15)
    if code != 0 or not sortie.strip():
        sortie = ""  # netstat indisponible : on passera par PowerShell
    pids: set[int] = set()
    for ligne in sortie.splitlines():
        morceaux = ligne.split()
        if len(morceaux) < 5 or not morceaux[-1].isdigit():
            continue
        if morceaux[0].upper() not in {"TCP", "TCPV6"}:
            continue
        if not morceaux[1].endswith(f":{port}"):
            continue
        pid = int(morceaux[-1])
        if pid <= 0:
            continue  # PID 0 = kernel : lignes TIME_WAIT deja fermees
        # On ne filtre PAS sur l'etat : selon la charge, Windows affiche le
        # socket d'ecoute en LISTENING, ECOUTE, FIN_WAIT_1 ou ESTABLISHED.
        # Le proprietaire du port local reste le meme processus.
        pids.add(pid)
    if pids or sortie:
        # netstat a repondu : une liste vide est une vraie reponse (personne
        # n'ecoute), inutile de lancer PowerShell qui coute 10-15 s.
        return sorted(pids)
    # repli : PowerShell (netstat absent ou en echec)
    script = (
        "$OutputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        f"Get-NetTCPConnection -LocalPort {port} -State Listen "
        "-ErrorAction SilentlyContinue | "
        "Select-Object -ExpandProperty OwningProcess -Unique"
    )
    return sorted(
        {
            int(ligne)
            for ligne in _executer(["powershell", "-NoProfile", "-Command", script]).split()
            if ligne.strip().isdigit()
        }
    )


def pids_par_ligne_de_commande(motif: str, nom_processus: str = "") -> list[int]:
    """PID dont la ligne de commande contient `motif`."""
    filtre = (
        "$OutputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        "Get-CimInstance Win32_Process"
        + (f" -Filter \"name='{nom_processus}'\"" if nom_processus else "")
        + f" | Where-Object {{ $_.CommandLine -like '*{motif}*' }}"
        + " | ForEach-Object { $_.ProcessId }"
    )
    return sorted(
        {
            int(ligne)
            for ligne in _executer(["powershell", "-NoProfile", "-Command", filtre]).split()
            if ligne.strip().isdigit()
        }
    )


def pids_par_lignes_de_commande(motifs: list[str], nom_processus: str = "") -> list[int]:
    """PID dont la ligne de commande contient l'un des motifs (un seul appel)."""
    if isinstance(motifs, str):  # garde-fou : sinon on filtre caractere par caractere
        motifs = [motifs]
    conditions = " -or ".join(f"$_.CommandLine -like '*{motif}*'" for motif in motifs)
    # On exclut la session 0 : c'est celle des services Windows. Le vieux
    # service « Cloudflared » (autre tunnel) y tourne et ne doit JAMAIS etre
    # arrete par cette console.
    filtre = (
        "$OutputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        "Get-CimInstance Win32_Process"
        + (f" -Filter \"name='{nom_processus}'\"" if nom_processus else "")
        + f" | Where-Object {{ {conditions} }}"
        + " | ForEach-Object { $p = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue;"
        + " if ($p -and $p.SessionId -ne 0) { $_.ProcessId } }"
    )
    return sorted(
        {
            int(ligne)
            for ligne in _executer(["powershell", "-NoProfile", "-Command", filtre]).split()
            if ligne.strip().isdigit()
        }
    )


def pids_sessionele(nom_processus: str) -> list[int]:
    """PID d'un programme lance dans notre session (jamais ceux des services)."""
    script = (
        "$OutputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        f"Get-Process -Name '{nom_processus.replace('.exe', '')}' "
        "-ErrorAction SilentlyContinue | "
        "Where-Object { $_.SessionId -ne 0 } | ForEach-Object { $_.Id }"
    )
    return sorted(
        {
            int(ligne)
            for ligne in _executer(["powershell", "-NoProfile", "-Command", script]).split()
            if ligne.strip().isdigit()
        }
    )


def pid_vivant(pid: int) -> bool:
    """Le processus existe-t-il encore ? (tasklist, ~0,1 s)"""
    if pid <= 0:
        return False
    code, sortie = _executer_code(
        [_outil("tasklist"), "/FI", f"PID eq {pid}", "/NH"], timeout=15
    )
    return code == 0 and str(pid) in sortie


def tuer_pid(pid: int) -> bool:
    """Tue un processus et ses enfants. Vrai si la commande a reussi."""
    if pid <= 0 or pid == os.getpid():
        return False
    # Code de sortie plutot que le texte : « SUCCES » est accentue en francais
    # et illisible apres decodage.
    code, _sortie = _executer_code([_outil("taskkill"), "/PID", str(pid), "/T", "/F"])
    return code == 0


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


def url_joignable(
    url: str, timeout: float = 2.5, codes: tuple[int, ...] = (200, 401, 403)
) -> bool:
    """Le serveur repond-il ? 401 = mot de passe actif, 403 = sous-domaine.

    `codes` permet d'etre strict : pour la sonde du tunnel on n'accepte que 200
    sur /healthz, sinon un 403 de Cloudflare (protection anti-robots) ou un 530
    (tunnel mort) passerait pour « en ligne ».
    """
    requete = urllib.request.Request(
        url, headers={"User-Agent": "ImageFinder-Console/1.0"}
    )
    try:
        with urllib.request.urlopen(requete, timeout=timeout):
            return True
    except urllib.error.HTTPError as exc:
        return exc.code in codes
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
    # fichier de journal : une mort silencieuse du processus laisse des traces
    journal: Path | None = None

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
            **_sans_fenetre(),
        )
        self._journaliser(
            f"=== demarrage {time.strftime('%Y-%m-%d %H:%M:%S')} : "
            f"{masquer_commande(self.commande)} ==="
        )
        threading.Thread(target=self._lire, daemon=True).start()

    def _lire(self) -> None:
        flux = self.process.stdout if self.process else None
        if flux is None:
            return
        for ligne in flux:
            texte = ligne.rstrip()
            self.lignes.append(texte)
            self._journaliser(texte)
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

    def _journaliser(self, ligne: str) -> None:
        if self.journal is None:
            return
        try:
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            if self.journal.exists() and self.journal.stat().st_size > 1024 * 1024:
                self.journal.replace(self.journal.with_suffix(".log.1"))
            with self.journal.open("a", encoding="utf-8") as poignee:
                poignee.write(ligne + "\n")
        except OSError:
            pass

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
        # jamais vide : un demarrage sans mot de passe ouvrirait le site
        self.mot_de_passe = (mot_de_passe or "").strip() or mot_de_passe_console()
        journal = HERE / ".state"
        self.interface = Service("interface", journal=journal / "interface.log")
        self.tunnel = Service("tunnel", journal=journal / "tunnel.log")
        self.hostname = hostname_du_config()
        # Sonde l'adresse publique au plus toutes les 10 s : c'est la seule
        # facon fiable de savoir qu'un tunnel lance ailleurs est bien connecte.
        self._sonde_url = ""
        self._sonde_ok = False
        self._sonde_quand = 0.0
        self.relance_auto = True
        self._tentatives: dict[str, list[float]] = {"interface": [], "tunnel": []}
        self._derniere_relance: dict[str, float] = {}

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
        if pids_qui_ecoutent(self.port):
            return (
                f"le port {self.port} est deja utilise par un autre programme : "
                "impossible de demarrer"
            )
        commande = [
            executable_python(),
            "web_app.py",
            "--port",
            str(self.port),
        ]
        if not self.mot_de_passe:
            return "mot de passe introuvable : impossible de demarrer en securite"
        commande += ["--password", self.mot_de_passe]
        self.interface.demarrer(commande)
        # on attend le demarrage : un echec doit etre annonce tout de suite,
        # pas laisse dans le journal
        for _ in range(30):  # jusqu'a 6 s
            if url_joignable(self.url_locale, timeout=1):
                return "interface demarree"
            processus = self.interface.process
            if processus is not None and processus.poll() is not None:
                ligne = self.interface.derniere_ligne()
                return f"interface arretee au demarrage : {ligne or 'voir le journal'}"
            time.sleep(0.2)
        return "interface en cours de demarrage (verifie le journal)"

    def _arreter_par_api(self) -> bool:
        """Demande au serveur de s'arreter (route locale /api/shutdown).

        Beaucoup plus fiable que la chasse au processus : sur certains Windows,
        netstat ne liste pas les sockets des processus utilisateur et
        Get-NetTCPConnection met 6 s.
        """
        base = f"http://127.0.0.1:{self.port}"
        try:
            with urllib.request.urlopen(f"{base}/api/state", timeout=3) as reponse:
                jeton = json.loads(reponse.read().decode("utf-8")).get("csrf", "")
        except (urllib.error.URLError, OSError, ValueError):
            return False
        if not jeton:
            return False
        requete = urllib.request.Request(
            f"{base}/api/shutdown",
            data=b"{}",
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-CSRF-Token": jeton,
                "X-Requested-With": "console",
            },
        )
        try:
            with urllib.request.urlopen(requete, timeout=3):
                pass
        except (urllib.error.URLError, OSError):
            return False
        for _ in range(20):  # jusqu'a 5 s
            if not url_joignable(self.url_locale, timeout=1):
                return True
            time.sleep(0.25)
        return not url_joignable(self.url_locale, timeout=1)

    def arreter_interface(self) -> str:
        """Arrete l'interface, meme si elle n'a pas ete lancee par la console."""
        if self.interface.process is None and self._arreter_par_api():
            self.interface.externe = False
            return "interface arretee"
        if self.interface.process is not None:
            self.interface.arreter()
            self.interface.externe = False
            if not self.interface.vivant:
                return "interface arretee"
        cibles = pids_qui_ecoutent(self.port)
        if not cibles:
            # ATTENTION : on ne vise QUE notre port. Chercher « web_app.py »
            # sans le port tuait l instance de production d un autre port
            # (c est ce qui faisait mourir le site pendant les tests).
            motif = f"web_app.py --port {self.port}"
            cibles = pids_par_ligne_de_commande(motif, "python.exe")
            cibles += pids_par_ligne_de_commande(motif, "pythonw.exe")
        if not cibles:
            # rien identifie : ne jamais annoncer un arret qui n'a pas eu lieu
            if url_joignable(self.url_locale, timeout=1):
                return "interface toujours en marche : processus non identifie"
            return "interface arretee"
        for pid in sorted(set(cibles)):
            tuer_pid(pid)
        for _ in range(6):
            if not any(pid_vivant(pid) for pid in cibles):
                break
            time.sleep(0.3)
        self.interface.externe = False
        vivants = [pid for pid in cibles if pid_vivant(pid)]
        if vivants:
            detail = ", ".join(str(pid) for pid in vivants)
            return f"interface toujours en marche (processus {detail}) : arret refuse"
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
        # /healthz est la seule adresse publique qui prouve que NOTRE
        # application repond : un 403 (Cloudflare) ou un 530 (tunnel mort) ne
        # doivent pas compter comme « connecte »
        self._sonde_ok = url_joignable(
            url.rstrip("/") + "/healthz", timeout=3, codes=(200,)
        )
        return self._sonde_ok

    def demarrer_tunnel(self, jetable: bool = False) -> str:
        if self.tunnel.vivant:
            return "tunnel deja en marche"
        # un cloudflared orphelin (console fermee brutalement) ne doit pas etre
        # double : Cloudflare accepte plusieurs connecteurs, mais le bouton
        # Arreter et le journal deviennent illisibles.
        if pids_par_lignes_de_commande([NOM_TUNNEL, CONFIG_TUNNEL.name], "cloudflared.exe"):
            self.tunnel.externe = True
            return "tunnel deja en marche (processus existant)"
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
        """Arrete le tunnel, nomme ou jetable, meme lance ailleurs.

        On ne tue que les cloudflared qui nous concernent (tunnel `imagefinder`,
        notre fichier de configuration, ou notre port local) : le service Windows
        `Cloudflared` d'origine, qui pointe vers un autre tunnel, est laisse
        intact.
        """
        if self.tunnel.process is not None:
            self.tunnel.arreter()
            self.tunnel.externe = False
            self._sonde_url = ""  # jette le cache de la sonde
            if not self.tunnel.vivant:
                return "tunnel arrete"
        motifs = [NOM_TUNNEL, CONFIG_TUNNEL.name, f":{self.port}"]
        cibles = pids_par_lignes_de_commande(motifs, "cloudflared.exe")
        if not cibles:
            # ligne de commande illisible (droits) : on prend les cloudflared de
            # notre session, en laissant la session 0 (services) intacte
            cibles = pids_sessionele("cloudflared.exe")
        for pid in cibles:
            tuer_pid(pid)
        self.tunnel.externe = False
        self._sonde_url = ""  # jette le cache de la sonde
        if not cibles:
            return "tunnel arrete"
        # verification sur le processus, pas sur l'adresse : Cloudflare continue
        # de repondre quelques dizaines de secondes apres la coupure
        for _ in range(6):
            if not any(pid_vivant(pid) for pid in cibles):
                break
            time.sleep(0.3)
        restants = [pid for pid in cibles if pid_vivant(pid)]
        if restants:
            detail = ", ".join(str(pid) for pid in restants)
            return f"tunnel toujours en marche (processus {detail}) : arret refuse"
        return "tunnel arrete (l'adresse publique peut afficher une erreur une minute)"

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

    # ── surveillance ──────────────────────────────────────────────────
    def surveiller(self) -> str:
        """Relance ce que la console a lance et qui est tombe tout seul.

        Ne touche jamais a une instance lancee ailleurs (`process` a None) :
        l'utilisateur garde la main sur ce qu'il a demarre lui-meme.
        """
        if not self.relance_auto:
            return ""
        messages: list[str] = []
        for nom, service, relancer in (
            ("interface", self.interface, self.demarrer_interface),
            ("tunnel", self.tunnel, self.demarrer_tunnel),
        ):
            if service.process is None or service.vivant:
                continue
            maintenant = time.time()
            recentes = [t for t in self._tentatives[nom] if maintenant - t < 600]
            self._tentatives[nom] = recentes
            if len(recentes) >= MAX_RELANCES:
                continue
            if maintenant - self._derniere_relance.get(nom, 0.0) < DELAI_RELANCE:
                continue
            self._tentatives[nom].append(maintenant)
            self._derniere_relance[nom] = maintenant
            derniere = service.derniere_ligne()
            essai = relancer()
            messages.append(f"{nom} relance ({essai})")
            if derniere:
                messages.append(derniere[:160])
        return " · ".join(messages)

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


def mot_de_passe_console() -> str:
    """Mot de passe que la console utilise pour lancer l'interface.

    Il est PERSISTANT : sans cela, chaque ouverture de la console generait un
    nouveau mot de passe et le telephone perdait ses identifiants enregistres.
    Ordre : .state/motdepasse.txt, puis guide/tunnel-password.txt (reprise du
    mot de passe deja utilise), sinon generation.
    """
    etat = HERE / ".state" / "motdepasse.txt"
    for chemin in (etat, HERE / "guide" / "tunnel-password.txt"):
        try:
            lignes = chemin.read_text(encoding="utf-8").splitlines()
            valeur = lignes[0].strip() if lignes else ""
        except OSError:
            valeur = ""
        if len(valeur) >= 8:
            if chemin != etat:
                _ecrire_secret(etat, valeur)
            return valeur
    valeur = secrets.token_urlsafe(9)
    _ecrire_secret(etat, valeur)
    return valeur


def _ecrire_secret(chemin: Path, valeur: str) -> None:
    """Ecrit un secret lisible par le seul compte Windows courant."""
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(valeur + chr(10), encoding="utf-8")
        if os.name == "nt":
            _executer(
                [
                    _outil("icacls"),
                    str(chemin),
                    "/inheritance:r",
                    "/grant:r",
                    f"{os.environ.get('USERNAME', '')}:F",
                ]
            )
    except OSError:
        pass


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
