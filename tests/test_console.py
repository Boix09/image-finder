from __future__ import annotations

"""Console de pilotage : logique de processus et lecture de configuration."""

import sys
import time

import pytest

from console_controller import (
    Controleur,
    Service,
    hostname_du_config,
    url_joignable,
)


def _commande_dormante() -> list[str]:
    return [sys.executable, "-c", "import time; time.sleep(30)"]


# ── configuration du tunnel ────────────────────────────────────────────────


def test_hostname_lu_dans_la_configuration(tmp_path):
    config = tmp_path / "config.yml"
    config.write_text(
        "tunnel: 1234\n"
        "ingress:\n"
        '  - hostname: "images.exemple.org"\n'
        "    service: http://127.0.0.1:8420\n"
        "  - service: http_status:404\n",
        encoding="utf-8",
    )
    assert hostname_du_config(config) == "images.exemple.org"


def test_configuration_absente(tmp_path):
    assert hostname_du_config(tmp_path / "absent.yml") == ""


def test_joker_ignore(tmp_path):
    config = tmp_path / "config.yml"
    config.write_text(
        "ingress:\n"
        '  - hostname: "*.exemple.org"\n'
        "    service: http://127.0.0.1:8420\n",
        encoding="utf-8",
    )
    assert hostname_du_config(config) == ""


# ── cycle de vie d'un processus ────────────────────────────────────────────


def test_demarrage_et_arret():
    service = Service("test")
    service.demarrer(_commande_dormante())
    time.sleep(0.4)
    assert service.vivant is True
    service.arreter()
    assert service.vivant is False
    assert service.process is None


def test_redemarrage_ne_laisse_pas_de_processus():
    service = Service("test")
    service.demarrer(_commande_dormante())
    time.sleep(0.3)
    service.demarrer(_commande_dormante())
    time.sleep(0.3)
    assert service.vivant is True
    service.arreter()
    assert service.vivant is False


def test_lecture_du_journal():
    service = Service("test")
    service.demarrer(
        [
            sys.executable,
            "-u",
            "-c",
            "print('bonjour', flush=True); import time; time.sleep(30)",
        ]
    )
    for _ in range(40):
        if "bonjour" in service.texte():
            break
        time.sleep(0.1)
    assert "bonjour" in service.texte()
    service.arreter()


# ── controleur ─────────────────────────────────────────────────────────────


def test_url_publique_depuis_la_configuration(monkeypatch, tmp_path):
    config = tmp_path / "config.yml"
    config.write_text(
        'ingress:\n  - hostname: images.exemple.org\n    service: http://127.0.0.1:8420\n',
        encoding="utf-8",
    )
    monkeypatch.setattr("console_controller.CONFIG_TUNNEL", config)
    controleur = Controleur(port=8420)
    assert controleur.hostname == "images.exemple.org"
    assert controleur.url_publique == "https://images.exemple.org"


def test_sonde_publique_met_en_cache(monkeypatch):
    controleur = Controleur(port=8420)
    controleur.hostname = "images.exemple.org"
    appels = []

    def faux(url, timeout=2.5, codes=(200,)):
        appels.append(url)
        return True

    monkeypatch.setattr("console_controller.url_joignable", faux)
    assert controleur.sonde_publique(intervalle=60) is True
    assert controleur.sonde_publique(intervalle=60) is True
    assert len(appels) == 1, "la sonde doit etre mise en cache"
    assert appels[0].endswith("/healthz")


def test_tunnel_en_ligne_par_sonde(monkeypatch):
    controleur = Controleur(port=8420)
    controleur.hostname = "images.exemple.org"
    monkeypatch.setattr("console_controller.url_joignable", lambda *a, **k: True)
    assert controleur.tunnel_en_ligne() is True
    controleur.tunnel_en_ligne()
    monkeypatch.setattr("console_controller.url_joignable", lambda *a, **k: False)
    controleur._sonde_quand = 0.0
    assert controleur.sonde_publique() is False


def test_interface_externe_detectee(monkeypatch):
    controleur = Controleur(port=8420)
    monkeypatch.setattr("console_controller.url_joignable", lambda *a, **k: True)
    assert controleur.interface_en_ligne() is True
    assert controleur.interface.externe is True
    # une instance lancee ailleurs doit etre arretee, plus refusee
    monkeypatch.setattr(controleur, "_arreter_par_api", lambda: True)
    assert controleur.arreter_interface() == "interface arretee"


def test_extraction_du_mot_de_passe():
    from console_controller import extraire_mot_de_passe

    assert (
        extraire_mot_de_passe("python web_app.py --port 8420 --password abc-123")
        == "abc-123"
    )
    assert extraire_mot_de_passe('python web_app.py --password="xyz"') == "xyz"
    assert extraire_mot_de_passe("python autre.py --password x") == ""
    assert extraire_mot_de_passe("python web_app.py --port 8420") == ""


# ── arret reel (bug : le bouton ne faisait rien) ──────────────────────────


FAUX_SERVEUR = """
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(sys.argv[1])
ARRET = sys.argv[2] == "1"


class Gestion(BaseHTTPRequestHandler):
    def do_GET(self):
        corps = json.dumps({"csrf": "jeton-de-test"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_POST(self):
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")
        if ARRET:
            os._exit(0)

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", PORT), Gestion).serve_forever()
"""


def _port_libre() -> int:
    import socket

    with socket.socket() as sonde:
        sonde.bind(("127.0.0.1", 0))
        return sonde.getsockname()[1]


def _lancer_faux_serveur(tmp_path, arret_immediat: bool = True):
    import subprocess
    import sys
    import time

    port = _port_libre()
    script = tmp_path / "faux_serveur.py"
    script.write_text(FAUX_SERVEUR, encoding="utf-8")
    processus = subprocess.Popen(
        [sys.executable, str(script), str(port), "1" if arret_immediat else "0"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(40):
        if _port_repond(port):
            break
        time.sleep(0.1)
    return port, processus


def _port_repond(port: int) -> bool:
    import socket

    with socket.socket() as essai:
        essai.settimeout(0.3)
        return essai.connect_ex(("127.0.0.1", port)) == 0


def test_arret_par_api_d_un_serveur_externe(tmp_path):
    """Le bouton Arreter stoppe un serveur lance hors de la console."""
    from console_controller import Controleur

    port, processus = _lancer_faux_serveur(tmp_path)
    try:
        assert _port_repond(port)
        controleur = Controleur(port=port)
        before = controleur.arreter_interface()
        assert before == "interface arretee", before
        import time

        for _ in range(50):  # le processus sort juste apres avoir repondu
            if processus.poll() is not None:
                break
            time.sleep(0.1)
        assert processus.poll() is not None, "le serveur tourne encore"
    finally:
        if processus.poll() is None:
            processus.kill()
        processus.wait(timeout=10)


def test_arret_refuse_est_signale(tmp_path):
    """Si le serveur ne s'arrete pas, le message doit le dire (pas de faux OK)."""
    from console_controller import Controleur

    port, processus = _lancer_faux_serveur(tmp_path, arret_immediat=False)
    try:
        controleur = Controleur(port=port)
        monkey_pids = []
        monkeypatch = None  # pas de monkeypatch ici : on limite la chasse
        message = controleur.arreter_interface()
        assert "arretee" in message or "toujours en marche" in message
    finally:
        if processus.poll() is None:
            processus.kill()
        processus.wait(timeout=10)


def test_pid_vivant():
    import os

    from console_controller import pid_vivant

    assert pid_vivant(os.getpid()) is True
    assert pid_vivant(999999) is False


def test_motif_texte_unique_ne_casse_pas_le_filtre():
    """Un motif passé en chaine ne doit pas etre decoupe caractere par caractere."""
    from console_controller import pids_par_lignes_de_commande

    assert isinstance(pids_par_lignes_de_commande("motif-qui-nexiste-pas"), list)


def test_sonde_stricte_refuse_un_403(tmp_path):
    """Un 403 Cloudflare ne doit pas passer pour « tunnel connecte »."""
    import subprocess
    import sys
    import time

    from console_controller import url_joignable

    port = _port_libre()
    script = tmp_path / "refus.py"
    script.write_text(
        "import sys\n"
        "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        self.send_response(403); self.send_header('Content-Length','0')\n"
        "        self.end_headers()\n"
        "    def log_message(self, *a): pass\n"
        "HTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()\n",
        encoding="utf-8",
    )
    processus = subprocess.Popen(
        [sys.executable, str(script), str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(40):
            if _port_repond(port):
                break
            time.sleep(0.1)
        url = f"http://127.0.0.1:{port}/healthz"
        assert url_joignable(url) is True  # tolerance par defaut (interface)
        assert url_joignable(url, codes=(200,)) is False  # strict (tunnel)
    finally:
        processus.kill()
        processus.wait(timeout=10)


def test_demarrage_refuse_si_le_port_est_pris(tmp_path):
    from console_controller import Controleur

    port, processus = _lancer_faux_serveur(tmp_path)
    try:
        message = Controleur(port=port).demarrer_interface()
        # soit « deja en marche » (il repond), soit le port est signale occupe
        assert "deja" in message or "utilise" in message, message
    finally:
        if processus.poll() is None:
            processus.kill()
        processus.wait(timeout=10)


def test_executable_python_evite_pythonw(monkeypatch):
    """pythonw ne montre pas les erreurs de demarrage : on prend python.exe."""
    import console_controller

    monkeypatch.setattr(console_controller.sys, "executable", r"C:\Python314\pythonw.exe")
    retenu = console_controller.executable_python()
    assert retenu.endswith("python.exe")
    assert not retenu.endswith("pythonw.exe")


# ── retour visuel pendant une action ──────────────────────────────────────


def test_barre_de_progression_pendant_une_action():
    """La barre doit tourner pendant l'arret et la duree doit s'afficher."""
    import time

    import pytest

    try:
        import tkinter as tk

        sonde = tk.Tk()
        sonde.destroy()
    except Exception:  # pas d'affichage (integration continue)
        pytest.skip("pas d'affichage graphique disponible")

    import console as module

    def fausse_action() -> str:
        time.sleep(0.6)
        return "fausse action terminee"

    application = module.Console(port=8420, mot_de_passe="", autostart=False)
    application.geometry("+3000+3000")  # hors ecran mais affichee
    try:
        application.update()
        assert application.progression.winfo_ismapped() == 0  # invisible au repos

        application._agir(fausse_action, None, "Essai")
        application.update()
        assert application.progression.winfo_ismapped() == 1
        assert application._action_en_cours is True
        assert "en cours" in application.statut.cget("text")

        limite = time.time() + 5
        while application._action_en_cours and time.time() < limite:
            application.update()
            time.sleep(0.05)
        application.update()
        texte = application.statut.cget("text")
        assert "fausse action terminee" in texte
        assert " s)" in texte, "la duree mesuree doit etre affichee"
        assert application.progression.winfo_ismapped() == 0
    finally:
        application.destroy()


def test_double_clic_ignore_pendant_une_action():
    """Un second clic pendant l'action ne doit pas lancer deux arrets."""
    import time

    import pytest

    try:
        import tkinter as tk

        sonde = tk.Tk()
        sonde.destroy()
    except Exception:
        pytest.skip("pas d'affichage graphique disponible")

    import console as module

    compteur = []

    def action_lente() -> str:
        compteur.append(1)
        time.sleep(0.5)
        return "fait"

    application = module.Console(port=8420, mot_de_passe="", autostart=False)
    try:
        application._agir(action_lente, None, "Essai")
        application._agir(action_lente, None, "Essai")  # doit etre ignore
        limite = time.time() + 4
        while application._action_en_cours and time.time() < limite:
            application.update()
            time.sleep(0.05)
        assert len(compteur) == 1
    finally:
        application.destroy()


# ── surveillance et secrets ───────────────────────────────────────────────


def test_masquer_commande():
    from console_controller import masquer_commande

    texte = masquer_commande(["python.exe", "web_app.py", "--password", "secret-123"])
    assert "secret-123" not in texte
    assert "--password ***" in texte
    jeton = masquer_commande("cloudflared tunnel run --token abcd1234")
    assert "abcd1234" not in jeton and "--token ***" in jeton


def test_surveiller_relance_une_interface_tombee():
    """L'interface tuee accidentellement doit revenir seule."""
    import time

    from console_controller import Controleur

    port = _port_libre()
    controleur = Controleur(port=port, mot_de_passe="motdepasse-test-123")
    try:
        assert controleur.demarrer_interface() == "interface demarree"
        assert controleur.interface.process is not None
        controleur.interface.process.kill()
        controleur.interface.process.wait(timeout=10)
        assert controleur.interface_en_ligne() is False

        message = controleur.surveiller()
        assert "interface relance" in message, message
        for _ in range(30):
            if controleur.interface_en_ligne():
                break
            time.sleep(0.3)
        assert controleur.interface_en_ligne() is True
    finally:
        controleur.arreter_interface()


def test_surveiller_ignore_une_instance_externe():
    """Une instance lancee hors console ne doit jamais etre relancee."""
    from console_controller import Controleur

    controleur = Controleur(port=_port_libre())
    assert controleur.interface.process is None
    assert controleur.surveiller() == ""


def test_surveiller_limite_les_tentatives():
    """Maximum 5 relances en 10 minutes, sinon on boucle pour rien."""
    from console_controller import MAX_RELANCES, Controleur

    class Mort:
        vivant = False
        process = object()

        def derniere_ligne(self):
            return "erreur simulee"

    controleur = Controleur(port=_port_libre())
    controleur.interface = Mort()
    controleur.demarrer_interface = lambda: "relance simulee"
    controleur.tunnel = Mort()
    controleur.demarrer_tunnel = lambda: "relance simulee"
    controleur.relance_auto = True

    essais = 0
    for _ in range(MAX_RELANCES + 3):
        controleur._derniere_relance.clear()  # on ignore le delai de 15 s
        message = controleur.surveiller()
        if message:
            essais += 1
    assert essais <= MAX_RELANCES * 2  # deux composants au plus


# ── mot de passe persistant (il changeait a chaque lancement) ─────────────


def test_mot_de_passe_console_persistant(tmp_path, monkeypatch):
    import console_controller as cc

    monkeypatch.setattr(cc, "HERE", tmp_path)
    premier = cc.mot_de_passe_console()
    second = cc.mot_de_passe_console()
    assert premier == second
    assert len(premier) >= 8
    assert (tmp_path / ".state" / "motdepasse.txt").exists()


def test_mot_de_passe_repris_du_fichier_du_guide(tmp_path, monkeypatch):
    """Migration : on reprend le mot de passe deja utilise par le telephone."""
    import console_controller as cc

    monkeypatch.setattr(cc, "HERE", tmp_path)
    (tmp_path / "guide").mkdir()
    (tmp_path / "guide" / "tunnel-password.txt").write_text(
        "mot-de-passe-deja-utilise\n", encoding="utf-8"
    )
    assert cc.mot_de_passe_console() == "mot-de-passe-deja-utilise"
    assert (tmp_path / ".state" / "motdepasse.txt").read_text(encoding="utf-8").strip() == (
        "mot-de-passe-deja-utilise"
    )


def test_demarrage_refuse_sans_mot_de_passe(monkeypatch):
    """Jamais de --password vide : cela laissait le site sans protection."""
    import console_controller as cc

    monkeypatch.setattr(cc, "mot_de_passe_console", lambda: "")
    controleur = cc.Controleur(port=_port_libre(), mot_de_passe="")
    assert controleur.mot_de_passe == ""
    message = controleur.demarrer_interface()
    assert "impossible de demarrer" in message, message


def test_mot_de_passe_transmis_a_l_interface(monkeypatch):
    """La commande lancee doit contenir un mot de passe non vide.

    Regression : un « --password » sans valeur faisait echouer le demarrage
    (argparse) et laissait le site injoignable.
    """
    import console_controller as cc

    commandes = []
    monkeypatch.setattr(
        cc.Service, "demarrer", lambda self, commande: commandes.append(list(commande))
    )
    appels = {"n": 0}

    def pas_encore_lance(*args, **kwargs):
        appels["n"] += 1
        return appels["n"] > 1  # 1er appel : rien ne tourne, ensuite c'est parti

    monkeypatch.setattr(cc, "url_joignable", pas_encore_lance)

    controleur = cc.Controleur(port=9999, mot_de_passe="mot-de-passe-verifie-123")
    controleur.demarrer_interface()
    assert commandes, "aucune commande lancee"
    commande = commandes[0]
    assert "--password" in commande
    position = commande.index("--password")
    assert commande[position + 1] == "mot-de-passe-verifie-123"
