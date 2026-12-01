from __future__ import annotations

"""Limitation des tentatives, renforcement du hachage, duree de session."""

import base64
import hashlib
import secrets

import pytest

from webui.security import BLOCAGE, MAX_ECHECS, Limiteur
from webui.sessions import DUREE_ABSOLUE
from webui.users import PARAMS, Comptes, a_rehacher, hacher, verifier_mot_de_passe


def _entete(nom: str, mot_de_passe: str) -> dict:
    return {
        "Authorization": "Basic "
        + base64.b64encode(f"{nom}:{mot_de_passe}".encode()).decode(),
        # requete consideree comme venant d'Internet
        "CF-Connecting-IP": "41.2.3.4",
    }


# ── limiteur ───────────────────────────────────────────────────────────────


@pytest.fixture()
def limiteur(tmp_path):
    return Limiteur(tmp_path / "securite.json")


def test_blocage_apres_le_seuil(limiteur):
    for _ in range(MAX_ECHECS):
        assert limiteur.autorise("41.2.3.4")[0] is True
        limiteur.echec("41.2.3.4", "imagefinder")
    libre, attente = limiteur.autorise("41.2.3.4")
    assert libre is False
    assert attente > 0


def test_autre_adresse_non_bloquee(limiteur):
    for _ in range(MAX_ECHECS):
        limiteur.echec("41.2.3.4", "imagefinder")
    assert limiteur.autorise("88.7.6.5")[0] is True


def test_succes_remet_le_compteur_a_zero(limiteur):
    for _ in range(MAX_ECHECS - 2):
        limiteur.echec("41.2.3.4", "imagefinder")
    limiteur.succes("41.2.3.4", "imagefinder")
    for _ in range(MAX_ECHECS - 2):
        limiteur.echec("41.2.3.4", "imagefinder")
    assert limiteur.autorise("41.2.3.4")[0] is True


def test_blocage_survit_au_redemarrage(limiteur, tmp_path):
    for _ in range(MAX_ECHECS):
        limiteur.echec("41.2.3.4", "imagefinder")
    autre = Limiteur(tmp_path / "securite.json")
    assert autre.autorise("41.2.3.4")[0] is False


def test_journal_des_tentatives(limiteur, tmp_path):
    limiteur.echec("41.2.3.4", "marie")
    journal = (tmp_path / "securite.log").read_text(encoding="utf-8")
    assert "ECHEC" in journal and "marie" in journal
    assert "motdepasse" not in journal  # jamais de mot de passe journalise


# ── hachage renforce ───────────────────────────────────────────────────────


def test_parametres_renforces():
    assert PARAMS["n"] >= 65536


def test_empreinte_ancienne_acceptee_puis_rehachee(tmp_path):
    sel = secrets.token_bytes(16)
    ancienne = "scrypt$16384$8$1${}${}".format(
        base64.urlsafe_b64encode(sel).decode().rstrip("="),
        base64.urlsafe_b64encode(hashlib.scrypt(
            b"ancien-mot-de-passe", salt=sel, n=16384, r=8, p=1, dklen=32
        )).decode().rstrip("="),
    )
    assert a_rehacher(ancienne) is True

    registre = Comptes(tmp_path / "web_users.json")
    registre._enregistrer(
        {
            "version": 1,
            "users": [
                {
                    "name": "marie",
                    "role": "lecteur",
                    "hash": ancienne,
                    "created": "",
                    "updated": "",
                }
            ],
        }
    )
    assert registre.verifier("marie", "ancien-mot-de-passe") is True
    nouvelle = registre._charger()["users"][0]["hash"]
    assert nouvelle != ancienne
    assert a_rehacher(nouvelle) is False
    assert verifier_mot_de_passe("ancien-mot-de-passe", nouvelle) is True


def test_duree_de_session_absolue():
    assert DUREE_ABSOLUE >= 24 * 3600


# ── integration serveur ────────────────────────────────────────────────────


@pytest.fixture()
def app_securite(tmp_path, library_dir):
    from webui.server import create_app

    (tmp_path / "web_config.json").write_text(
        '{"local_password": true}', encoding="utf-8"
    )
    application = create_app(
        root=library_dir,
        config_path=tmp_path / "web_config.json",
        password="motdepasse-imagefinder",
        sessions_path=tmp_path / "sessions.json",
        security_path=tmp_path / "securite.json",
    )
    application.config.update(TESTING=True)
    return application


def test_trop_de_tentatives_renvoie_429(app_securite):
    client = app_securite.test_client()
    codes = []
    for index in range(MAX_ECHECS + 2):
        codes.append(
            client.get("/", headers=_entete("imagefinder", f"faux-{index}")).status_code
        )
    assert codes[0] == 401
    assert 429 in codes, f"aucun blocage observe : {codes}"
    assert codes[-1] == 429

    # meme avec le bon mot de passe : bloquee jusqu'a la fin du delai
    bloque = client.get(
        "/", headers=_entete("imagefinder", "motdepasse-imagefinder")
    )
    assert bloque.status_code == 429
    assert int(bloque.headers.get("Retry-After", "0")) > 0


def test_une_bonne_connexion_ne_bloque_pas(app_securite):
    client = app_securite.test_client()
    for _ in range(MAX_ECHECS - 2):
        client.get("/", headers=_entete("imagefinder", "faux"))
    assert (
        client.get(
            "/", headers=_entete("imagefinder", "motdepasse-imagefinder")
        ).status_code
        == 200
    )


def test_acces_local_non_limite(tmp_path, library_dir):
    """Le PC lui-meme n'est jamais bloque : on ne peut pas s'enfermer dehors."""
    from webui.server import create_app

    application = create_app(
        root=library_dir,
        config_path=tmp_path / "web_config.json",
        password="motdepasse-imagefinder",
        sessions_path=tmp_path / "sessions.json",
        security_path=tmp_path / "securite.json",
    )
    application.config.update(TESTING=True)
    client = application.test_client()
    assert client.get("/").status_code == 200
