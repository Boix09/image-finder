from __future__ import annotations

"""Sessions, coupure d'acces et roles."""

import base64
import time

import pytest

from webui.sessions import Sessions, empreinte


def _entete(nom: str, mot_de_passe: str) -> dict:
    jeton = base64.b64encode(f"{nom}:{mot_de_passe}".encode()).decode()
    return {"Authorization": "Basic " + jeton}


# ── registre ───────────────────────────────────────────────────────────────


@pytest.fixture()
def registre(tmp_path):
    return Sessions(tmp_path / "sessions.json")


def test_ouverture_et_activite(registre):
    identifiant = registre.ouvrir("marie", "41.2.3.4", "Chrome/120")
    assert identifiant
    liste = registre.lister()
    assert liste[0]["user"] == "marie"
    assert liste[0]["requests"] == 1
    registre.toucher(identifiant)
    assert registre.lister()[0]["requests"] == 2


def test_coupure_par_empreinte(registre):
    registre.ouvrir("marie", "41.2.3.4", "Chrome/120")
    registre.bloquer("marie", "41.2.3.4", "Chrome/120")
    assert registre.lister() == []
    assert registre.est_bloque("marie", "41.2.3.4", "Chrome/120") is True
    assert registre.ouvrir("marie", "41.2.3.4", "Chrome/120") is None
    # un autre navigateur n'est pas concerne
    assert registre.est_bloque("marie", "41.2.3.4", "Firefox/121") is False
    assert registre.ouvrir("marie", "41.2.3.4", "Firefox/121")


def test_deblocage(registre):
    registre.bloquer("marie", "41.2.3.4", "Chrome/120")
    registre.debloquer("marie", "41.2.3.4", "Chrome/120")
    assert registre.est_bloque("marie", "41.2.3.4", "Chrome/120") is False
    assert registre.lister_blocages() == []


def test_blocage_temporaire_expire(registre):
    registre.bloquer("paul", "1.1.1.1", "Safari", secondes=-1)
    assert registre.est_bloque("paul", "1.1.1.1", "Safari") is False


def test_empreinte_normalise_le_compte():
    assert empreinte("Marie", "1.1.1.1", "X") == empreinte("marie", "1.1.1.1", "X")


def test_fermeture(registre):
    identifiant = registre.ouvrir("marie", "1.1.1.1", "X")
    assert registre.fermer(identifiant) is True
    assert registre.fermer(identifiant) is False
    assert registre.lister() == []


def test_fermer_tout_pour_un_compte(registre):
    registre.ouvrir("marie", "1.1.1.1", "X")
    registre.ouvrir("marie", "2.2.2.2", "Y")
    registre.ouvrir("paul", "3.3.3.3", "Z")
    assert registre.fermer_tout("marie") == 2
    assert [s["user"] for s in registre.lister()] == ["paul"]


def test_session_expiree_ignoree(registre, monkeypatch):
    registre.ouvrir("marie", "1.1.1.1", "X")
    donnees = registre._charger()
    donnees["sessions"][0]["last_seen"] = time.time() - 13 * 3600
    registre._enregistrer(donnees)
    assert registre.lister() == []


# ── integration serveur ────────────────────────────────────────────────────


@pytest.fixture()
def app_session(tmp_path, library_dir):
    from webui.server import create_app

    (tmp_path / "web_config.json").write_text(
        '{"local_password": true}', encoding="utf-8"
    )
    application = create_app(
        root=library_dir,
        config_path=tmp_path / "web_config.json",
        password="motdepasse-imagefinder",
        sessions_path=tmp_path / "sessions.json",
    )
    application.config.update(TESTING=True)
    return application


def test_cookie_de_session_evite_de_redonner_le_mot_de_passe(app_session):
    client = app_session.test_client()
    premier = client.get("/", headers=_entete("imagefinder", "motdepasse-imagefinder"))
    assert premier.status_code == 200
    assert "imagefinder_session" in premier.headers.get("Set-Cookie", "")
    # deuxieme requete : aucun identifiant, seul le cookie
    assert client.get("/", headers=_entete("imagefinder", "FAUX")).status_code == 200


def test_session_visible_dans_le_registre(app_session, tmp_path):
    client = app_session.test_client()
    client.get("/", headers=_entete("imagefinder", "motdepasse-imagefinder"))
    registre = Sessions(tmp_path / "sessions.json")
    liste = registre.lister()
    assert len(liste) == 1
    assert liste[0]["user"] == "imagefinder"
    assert liste[0]["requests"] >= 1


def test_acces_coupe_immediatement(app_session, tmp_path):
    from webui.users import Comptes

    client = app_session.test_client()
    client.get("/", headers=_entete("imagefinder", "motdepasse-imagefinder"))
    registre = Sessions(tmp_path / "sessions.json")
    session = registre.lister()[0]
    registre.bloquer(session["user"], session["ip"], session["browser"])

    # le cookie de la session coupee ne vaut plus rien
    assert client.get("/").status_code == 401
    # et les identifiants sont refuses aussi tant que le blocage tient
    assert (
        app_session.test_client()
        .get("/", headers=_entete("imagefinder", "motdepasse-imagefinder"))
        .status_code
        == 401
    )
    registre.debloquer(session["user"], session["ip"], session["browser"])
    assert (
        app_session.test_client()
        .get("/", headers=_entete("imagefinder", "motdepasse-imagefinder"))
        .status_code
        == 200
    )
    assert Comptes(tmp_path / "web_users.json").existe("imagefinder")


def test_role_lecteur_interdit_les_suppressions(app_session, tmp_path):
    from webui.users import Comptes

    comptes = Comptes(tmp_path / "web_users.json")
    comptes.ajouter("marie", "motdepasse-marie", "lecteur")

    client = app_session.test_client()
    etat = client.get("/api/state", headers=_entete("marie", "motdepasse-marie")).get_json()
    assert etat["role"] == "lecteur"
    assert etat["user"] == "marie"
    entetes = dict(_entete("marie", "motdepasse-marie"))
    entetes["X-CSRF-Token"] = etat["csrf"]

    refus = client.delete(
        "/api/images",
        json={"path": "chats/01_chat_800x600.jpg", "confirm": True},
        headers=entetes,
    )
    assert refus.status_code == 403
    assert "proprietaire" in refus.get_json()["error"]

    # le proprietaire, lui, peut supprimer (client neuf : pas de cookie marie)
    proprietaire = app_session.test_client()
    etat_p = proprietaire.get(
        "/api/state", headers=_entete("imagefinder", "motdepasse-imagefinder")
    ).get_json()
    entetes_p = dict(_entete("imagefinder", "motdepasse-imagefinder"))
    entetes_p["X-CSRF-Token"] = etat_p["csrf"]
    permis = proprietaire.delete(
        "/api/images",
        json={"path": "chats/01_chat_800x600.jpg", "confirm": True},
        headers=entetes_p,
    )
    assert permis.status_code == 200


def test_role_proprietaire_peut_supprimer(app_session, tmp_path):
    from webui.users import Comptes

    assert Comptes(tmp_path / "web_users.json").role("imagefinder") == "owner"
