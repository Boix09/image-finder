from __future__ import annotations

"""Reglage « mot de passe sur ce PC » : local libre, Internet protege."""

import base64
import json

import pytest

from webui.users import Comptes


def _entete(nom: str, mot_de_passe: str) -> dict:
    return {
        "Authorization": "Basic "
        + base64.b64encode(f"{nom}:{mot_de_passe}".encode()).decode()
    }


@pytest.fixture()
def fabrique(tmp_path, library_dir):
    """Cree une application avec le reglage local_password voulu."""

    def _creer(local_password: bool):
        from webui.server import create_app

        config = tmp_path / "web_config.json"
        config.write_text(
            json.dumps({"local_password": local_password}), encoding="utf-8"
        )
        application = create_app(
            root=library_dir,
            config_path=config,
            password="motdepasse-imagefinder",
            sessions_path=tmp_path / "sessions.json",
        )
        application.config.update(TESTING=True)
        return application

    return _creer


def test_par_defaut_le_pc_local_entre_sans_mot_de_passe(fabrique):
    app = fabrique(False)
    client = app.test_client()
    # le client de test vient de 127.0.0.1 : consideré comme local
    assert client.get("/").status_code == 200


def test_acces_internet_toujours_protege(fabrique):
    app = fabrique(False)
    client = app.test_client()
    # une requete passee par le tunnel porte l'entete Cloudflare
    assert client.get("/", headers={"CF-Connecting-IP": "41.2.3.4"}).status_code == 401
    assert (
        client.get("/", headers={"X-Forwarded-For": "41.2.3.4"}).status_code == 401
    )
    assert (
        client.get(
            "/",
            headers={
                "CF-Connecting-IP": "41.2.3.4",
                **_entete("imagefinder", "motdepasse-imagefinder"),
            },
        ).status_code
        == 200
    )


def test_reglage_actif_exige_le_mot_de_passe_en_local(fabrique):
    app = fabrique(True)
    client = app.test_client()
    assert client.get("/").status_code == 401
    assert (
        client.get(
            "/", headers=_entete("imagefinder", "motdepasse-imagefinder")
        ).status_code
        == 200
    )


def test_modification_du_reglage(fabrique, tmp_path):
    app = fabrique(False)
    client = app.test_client()
    etat = client.get("/api/state").get_json()
    assert etat["local_password"] is False
    assert etat["local_request"] is True

    reponse = client.post(
        "/api/config/local-auth",
        json={"enabled": True},
        headers={"X-CSRF-Token": etat["csrf"]},
    )
    assert reponse.status_code == 200
    assert json.loads((tmp_path / "web_config.json").read_text())["local_password"] is True

    # desormais, meme en local, il faut le mot de passe
    assert app.test_client().get("/").status_code == 401


def test_reglage_reserve_au_proprietaire(fabrique, tmp_path):
    app = fabrique(False)
    Comptes(tmp_path / "web_users.json").ajouter(
        "marie", "motdepasse-marie", "lecteur"
    )
    # requete « venue d'Internet » : le role du compte s'applique vraiment
    distant = {"CF-Connecting-IP": "41.2.3.4", **_entete("marie", "motdepasse-marie")}
    etat = app.test_client().get("/api/state", headers=distant).get_json()
    refus = app.test_client().post(
        "/api/config/local-auth",
        json={"enabled": True},
        headers={"X-CSRF-Token": etat["csrf"], **distant},
    )
    assert refus.status_code == 403
