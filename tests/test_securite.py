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


# ── duree de session reglable ─────────────────────────────────────────────


def test_duree_de_session_par_defaut():
    from webui.config import WebConfig

    assert WebConfig().session_minutes == 720  # 12 h


def test_duree_de_session_bornee():
    from webui.config import WebConfig

    config = WebConfig()
    config.session_minutes = 1
    assert config.session_minutes == 15  # jamais moins
    config.session_minutes = 999999
    assert config.session_minutes == 7 * 24 * 60  # jamais plus de 7 jours


def test_duree_de_session_survit_a_un_rechargement(tmp_path):
    from webui.config import WebConfig

    chemin = tmp_path / "web_config.json"
    config = WebConfig(chemin)
    config.session_minutes = 60
    config.save()
    assert WebConfig(chemin).session_minutes == 60


def test_reglage_reserve_au_proprietaire(app_securite, tmp_path):
    from webui.users import Comptes

    registre = Comptes(tmp_path / "web_users.json")
    registre.ajouter("lecteur", "motdepasse-lecteur-123", "lecteur")
    client = app_securite.test_client()
    entete = _entete("lecteur", "motdepasse-lecteur-123")
    page = client.get("/", headers=entete)
    jeton = next(
        (c for c in client.cookie_jar if c.name == "csrf_token"), None
    ) if hasattr(client, "cookie_jar") else None
    reponse = client.post(
        "/api/config/session",
        json={"minutes": 30},
        headers={**entete, "X-CSRF-Token": jeton.value if jeton else "x"},
    )
    assert reponse.status_code in (403, 401), reponse.status_code
    assert page.status_code == 200


def test_duree_envoyee_au_client(app_securite):
    client = app_securite.test_client()
    entete = _entete("imagefinder", "motdepasse-imagefinder")
    assert client.get("/", headers=entete).status_code == 200
    etat = client.get("/api/state", headers=entete).get_json()
    assert etat["session_minutes"] == 720


def test_une_session_trop_vieille_expire(tmp_path):
    import time

    from webui.sessions import Sessions

    registre = Sessions(tmp_path / "sessions.json", duree_inactivite=30 * 60)
    jeton = registre.ouvrir("imagefinder", "41.2.3.4", "Firefox")
    assert registre.lister()
    donnees = registre._charger()
    donnees["sessions"][0]["last_seen"] = time.time() - 31 * 60
    registre._enregistrer(donnees)
    assert registre.lister() == []
    assert registre.toucher(jeton) is None  # jeton refuse


# ── arret demande par la console ──────────────────────────────────────────


def test_arret_reserve_au_pc_local(app_securite):
    """Depuis Internet, /api/shutdown doit etre refuse (403)."""
    client = app_securite.test_client()
    entete = _entete("imagefinder", "motdepasse-imagefinder")
    assert client.get("/", headers=entete).status_code == 200
    etat = client.get("/api/state", headers=entete).get_json()
    reponse = client.post(
        "/api/shutdown", json={}, headers={**entete, "X-CSRF-Token": etat["csrf"]}
    )
    assert reponse.status_code == 403
    assert "ce PC" in reponse.get_json()["error"]


def test_arret_accepte_en_local(tmp_path, library_dir, monkeypatch):
    """En local, l'arret est accepte (le serveur sort juste apres)."""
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
    etat = client.get("/api/state").get_json()
    reponse = client.post(
        "/api/shutdown", json={}, headers={"X-CSRF-Token": etat["csrf"]}
    )
    assert reponse.status_code == 200
    assert reponse.get_json()["ok"] is True
