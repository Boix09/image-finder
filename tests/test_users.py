from __future__ import annotations

"""Comptes de l'interface : hachage scrypt et authentification multiple."""

import base64
import json

import pytest

from webui.users import (
    LONGUEUR_MIN,
    Comptes,
    hacher,
    verifier_mot_de_passe,
)


def _entete(nom: str, mot_de_passe: str) -> dict:
    jeton = base64.b64encode(f"{nom}:{mot_de_passe}".encode()).decode()
    return {"Authorization": "Basic " + jeton}


# ── hachage ────────────────────────────────────────────────────────────────


def test_hachage_et_verification():
    empreinte = hacher("un-mot-de-passe-solide")
    assert empreinte.startswith("scrypt$")
    assert verifier_mot_de_passe("un-mot-de-passe-solide", empreinte) is True
    assert verifier_mot_de_passe("autre-chose", empreinte) is False


def test_deux_hachages_du_meme_mot_de_passe_different():
    assert hacher("identique-1234") != hacher("identique-1234")


def test_empreinte_invalide_ne_leve_pas():
    assert verifier_mot_de_passe("x", "") is False
    assert verifier_mot_de_passe("x", "nimportequoi") is False
    assert verifier_mot_de_passe("x", "bcrypt$1$2$3$4$5") is False


# ── registre ───────────────────────────────────────────────────────────────


@pytest.fixture()
def comptes(tmp_path):
    return Comptes(tmp_path / "web_users.json")


def test_ajout_et_verification(comptes):
    comptes.ajouter("imagefinder", "motdepasse-123", "owner")
    comptes.ajouter("marie", "motdepasse-marie", "lecteur")
    assert comptes.a_des_comptes() is True
    assert comptes.verifier("imagefinder", "motdepasse-123") is True
    assert comptes.verifier("marie", "motdepasse-marie") is True
    assert comptes.verifier("marie", "motdepasse-123") is False
    assert comptes.verifier("inconnu", "motdepasse-123") is False
    assert comptes.role("imagefinder") == "owner"
    assert comptes.role("marie") == "lecteur"


def test_mot_de_passe_jamais_en_clair(comptes, tmp_path):
    comptes.ajouter("imagefinder", "secret-tres-visible", "owner")
    contenu = (tmp_path / "web_users.json").read_text(encoding="utf-8")
    assert "secret-tres-visible" not in contenu
    assert json.loads(contenu)["users"][0]["hash"].startswith("scrypt$")


def test_changement_de_mot_de_passe(comptes):
    comptes.ajouter("marie", "ancien-mot-de-passe", "lecteur")
    comptes.definir_mot_de_passe("marie", "nouveau-mot-de-passe")
    assert comptes.verifier("marie", "nouveau-mot-de-passe") is True
    assert comptes.verifier("marie", "ancien-mot-de-passe") is False


def test_suppression(comptes):
    comptes.ajouter("marie", "motdepasse-marie", "lecteur")
    comptes.supprimer("Marie")
    assert comptes.existe("marie") is False
    with pytest.raises(ValueError):
        comptes.supprimer("marie")


def test_validations(comptes):
    with pytest.raises(ValueError):
        comptes.ajouter("marie", "court")
    with pytest.raises(ValueError):
        comptes.ajouter("nom avec espaces", "motdepasse-123")
    comptes.ajouter("marie", "motdepasse-marie", "lecteur")
    with pytest.raises(ValueError):
        comptes.ajouter("marie", "autre-mot-de-passe")
    with pytest.raises(ValueError):
        comptes.definir_role("marie", "admin")
    with pytest.raises(ValueError):
        comptes.definir_mot_de_passe("inconnu", "motdepasse-123")


def test_longueur_minimale():
    assert LONGUEUR_MIN >= 8


def test_relecture_apres_modification_externe(comptes, tmp_path):
    comptes.ajouter("marie", "motdepasse-marie", "lecteur")
    autre = Comptes(tmp_path / "web_users.json")
    autre.ajouter("paul", "motdepasse-paul", "lecteur")
    # la premiere instance doit voir le nouveau compte (relecture par mtime)
    assert comptes.existe("paul") is True


def test_amorcage_idempotent(comptes):
    assert comptes.assurer("imagefinder", "motdepasse-123", "owner") is True
    assert comptes.assurer("imagefinder", "autre-mot-de-passe", "owner") is False
    assert comptes.verifier("imagefinder", "motdepasse-123") is True


# ── integration serveur ────────────────────────────────────────────────────


@pytest.fixture()
def app_comptes(tmp_path, library_dir):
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


def test_serveur_exige_un_compte(app_comptes):
    client = app_comptes.test_client()
    assert client.get("/").status_code == 401
    assert (
        client.get("/", headers=_entete("imagefinder", "motdepasse-imagefinder")).status_code
        == 200
    )
    # client neuf : pas de cookie de session, seuls les identifiants comptent
    assert (
        app_comptes.test_client()
        .get("/", headers=_entete("imagefinder", "faux"))
        .status_code
        == 401
    )


def test_serveur_plusieurs_comptes_a_chaud(app_comptes, tmp_path):
    client = app_comptes.test_client()
    registre = Comptes(tmp_path / "web_users.json")
    registre.ajouter("marie", "motdepasse-marie", "lecteur")

    assert client.get("/", headers=_entete("marie", "motdepasse-marie")).status_code == 200
    assert (
        app_comptes.test_client()
        .get("/", headers=_entete("marie", "motdepasse-imagefinder"))
        .status_code
        == 401
    )

    registre.supprimer("marie")
    assert (
        app_comptes.test_client()
        .get("/", headers=_entete("marie", "motdepasse-marie"))
        .status_code
        == 401
    )


def test_healthz_ne_divulgue_rien_sans_auth(app_comptes):
    client = app_comptes.test_client()
    assert client.get("/healthz").get_json() == {"ok": True}
    avec = client.get(
        "/healthz", headers=_entete("imagefinder", "motdepasse-imagefinder")
    )
    assert avec.get_json()["version"]
