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

    def faux(url, timeout=2.5):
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
    assert "externe" in controleur.arreter_interface()


def test_extraction_du_mot_de_passe():
    from console_controller import extraire_mot_de_passe

    assert (
        extraire_mot_de_passe("python web_app.py --port 8420 --password abc-123")
        == "abc-123"
    )
    assert extraire_mot_de_passe('python web_app.py --password="xyz"') == "xyz"
    assert extraire_mot_de_passe("python autre.py --password x") == ""
    assert extraire_mot_de_passe("python web_app.py --port 8420") == ""
