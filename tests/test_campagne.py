from __future__ import annotations

"""Campagne de verification : 50+ comportements differents, un test par point.

Chaque test vise un usage reel (interface, API, securite, console) et doit
rester lisible : si un de ces tests casse, on sait exactement quoi regarder.
"""

import base64
import io
import time
import zipfile
from pathlib import Path

import pytest


# ── outils ────────────────────────────────────────────────────────────────


def entete(nom: str = "imagefinder", mot_de_passe: str = "", ip: str = "41.2.3.4") -> dict:
    texte = base64.b64encode(f"{nom}:{mot_de_passe}".encode()).decode()
    return {"Authorization": f"Basic {texte}", "CF-Connecting-IP": ip}


def ecrire(payload, csrf: str) -> dict:
    return {"X-CSRF-Token": csrf, "Content-Type": "application/json"}


@pytest.fixture()
def app_protege(tmp_path, library_dir):
    """Application avec mot de passe exige, pour les tests d'acces."""
    from webui.server import create_app

    (tmp_path / "web_config.json").write_text(
        '{"local_password": true, "tunnel_domain": "letserver.dpdns.org"}',
        encoding="utf-8",
    )
    application = create_app(
        root=library_dir,
        config_path=tmp_path / "web_config.json",
        password="motdepasse-campagne",
        sessions_path=tmp_path / "sessions.json",
        security_path=tmp_path / "securite.json",
    )
    application.config.update(TESTING=True)
    return application


# ── 1. etat et catalogue ──────────────────────────────────────────────────


def test_01_etat_expose_les_cles_attendues(client):
    donnees = client.get("/api/state").get_json()
    for cle in ("csrf", "session_minutes", "local_password", "security"):
        assert cle in donnees, cle


def test_02_images_liste_et_total(client):
    donnees = client.get("/api/images").get_json()
    assert donnees["ok"] is True
    assert donnees["total"] == 3
    assert len(donnees["images"]) == 3


def test_03_images_filtre_par_dossier(client):
    donnees = client.get("/api/images?folder=chats").get_json()
    assert donnees["total"] == 2
    assert all("chats" in item["path"] for item in donnees["images"])


def test_04_images_tri_par_nom(client):
    donnees = client.get("/api/images?sort=name").get_json()
    # le tri porte sur le nom de fichier (ou le titre), pas sur le dossier
    noms = [str(item["title"] or item["name"]).casefold() for item in donnees["images"]]
    assert noms == sorted(noms)


def test_05_images_taille_de_page_bornee(client):
    donnees = client.get("/api/images?page_size=9999").get_json()
    assert donnees["page_size"] == 50  # ramene a la valeur par defaut


def test_06_images_page_hors_limites(client):
    donnees = client.get("/api/images?page=0&page_size=-5").get_json()
    assert donnees["page"] == 1 and donnees["page_size"] == 50


def test_07_recherche_texte_dans_la_bibliotheque(client):
    donnees = client.get("/api/images?q=chat").get_json()
    assert donnees["total"] == 2


# ── 2. fichiers servis ────────────────────────────────────────────────────


def test_08_miniature_renvoie_une_image(client):
    reponse = client.get("/api/thumb?path=chats/01_chat_800x600.jpg&w=64")
    assert reponse.status_code == 200
    assert reponse.mimetype in ("image/jpeg", "image/png", "image/webp")


def test_09_miniature_largeur_bornee(client):
    assert client.get("/api/thumb?path=voitures/01_voiture_800x600.jpg&w=99999").status_code == 200


def test_10_image_brute(client):
    reponse = client.get("/api/image?path=chats/01_chat_800x600.jpg")
    assert reponse.status_code == 200
    assert len(reponse.data) > 100


def test_11_chemin_inexistant_refuse(client):
    assert client.get("/api/image?path=../secret.txt").status_code in (400, 403, 404)


def test_12_telechargement_d_une_image(client):
    reponse = client.get("/api/download?path=chats/01_chat_800x600.jpg")
    assert reponse.status_code == 200
    assert "attachment" in reponse.headers.get("Content-Disposition", "")


# ── 3. corbeille ──────────────────────────────────────────────────────────


def test_13_suppression_part_dans_la_corbeille(client, csrf):
    reponse = client.post(
        "/api/delete-selection",
        json={"paths": ["chats/02_chat_800x600.jpg"]},
        headers=hecrire(client, csrf),
    )
    assert reponse.status_code == 200
    assert reponse.get_json()["deleted"] == 1
    assert client.get("/api/trash").get_json()["count"] == 1


def test_14_corbeille_vide_au_depart(client):
    donnees = client.get("/api/trash").get_json()
    assert donnees["items"] == [] and donnees["bytes"] == 0


def test_15_restauration_depuis_la_corbeille(client, csrf):
    client.post(
        "/api/delete-selection",
        json={"paths": ["chats/01_chat_800x600.jpg"]},
        headers=hecrire(client, csrf),
    )
    entree = client.get("/api/trash").get_json()["items"][0]
    assert client.post(
        "/api/trash/restore", json={"ids": [entree["id"]]}, headers=hecrire(client, csrf)
    ).status_code == 200
    assert client.get("/api/trash").get_json()["count"] == 0


def test_16_vidage_de_la_corbeille(client, csrf):
    client.post(
        "/api/delete-selection",
        json={"paths": ["voitures/01_voiture_800x600.jpg"]},
        headers=hecrire(client, csrf),
    )
    assert client.post("/api/trash/empty", headers=hecrire(client, csrf)).status_code == 200
    assert client.get("/api/trash").get_json()["count"] == 0


def test_17_suppression_sans_chemin_refusee(client, csrf):
    reponse = client.post(
        "/api/delete-selection", json={"paths": []}, headers=hecrire(client, csrf)
    )
    assert reponse.status_code == 400


# ── 4. titres et dossiers ─────────────────────────────────────────────────


def test_18_titre_modifie(client, csrf):
    reponse = client.patch(
        "/api/images",
        json={"path": "chats/01_chat_800x600.jpg", "title": "Mon chat roux"},
        headers=hecrire(client, csrf),
    )
    assert reponse.status_code == 200


def test_19_titre_trop_long_refuse(client, csrf):
    reponse = client.patch(
        "/api/images",
        json={"path": "chats/01_chat_800x600.jpg", "title": "x" * 300},
        headers=hecrire(client, csrf),
    )
    assert reponse.status_code == 400


def test_20_creation_dossier(client, csrf):
    reponse = client.post(
        "/api/folders", json={"name": "nouveau"}, headers=hecrire(client, csrf)
    )
    assert reponse.status_code == 200
    assert reponse.get_json()["folder"] == "nouveau"


def test_21_renommage_dossier(client, csrf):
    client.post("/api/folders", json={"name": "avant"}, headers=hecrire(client, csrf))
    reponse = client.post(
        "/api/folders/rename",
        json={"old_name": "avant", "new_name": "apres"},
        headers=hecrire(client, csrf),
    )
    assert reponse.status_code == 200


def test_22_suppression_dossier_exige_confirmation(client, csrf):
    client.post("/api/folders", json={"name": "ajeter"}, headers=hecrire(client, csrf))
    sans = client.delete(
        "/api/folders", json={"path": "ajeter"}, headers=hecrire(client, csrf)
    )
    assert sans.status_code == 400
    avec = client.delete(
        "/api/folders",
        json={"path": "ajeter", "confirm": True},
        headers=hecrire(client, csrf),
    )
    assert avec.status_code == 200


# ── 5. archive et doublons ────────────────────────────────────────────────


def test_23_archive_zip_valide(client):
    reponse = client.get("/api/folder/zip?folder=chats")
    assert reponse.status_code == 200
    with zipfile.ZipFile(io.BytesIO(reponse.data)) as archive:
        noms = archive.namelist()
    assert any("01_chat" in nom for nom in noms)


def test_24_archive_dossier_absent(client):
    assert client.get("/api/folder/zip?folder=inexistant").status_code in (400, 404)


def test_25_doublons_listes(client):
    donnees = client.get("/api/duplicates").get_json()
    assert donnees["ok"] is True
    assert "groups" in donnees or "duplicates" in donnees


def test_26_plan_de_rangement_inbox(client):
    assert client.get("/api/inbox/plan").status_code == 200


# ── 6. avis (feedback) ────────────────────────────────────────────────────


def test_27_avis_enregistre_puis_relu(client, csrf):
    reponse = client.post(
        "/api/feedback",
        json={"provider": "unsplash", "verdict": "up"},
        headers=hecrire(client, csrf),
    )
    assert reponse.status_code == 200
    assert reponse.get_json()["ok"] is True
    assert client.get("/api/feedback").status_code == 200


def test_28_avis_invalide_refuse(client, csrf):
    sans_fournisseur = client.post(
        "/api/feedback", json={"verdict": "up"}, headers=hecrire(client, csrf)
    )
    assert sans_fournisseur.status_code == 400
    mauvais_verdict = client.post(
        "/api/feedback",
        json={"provider": "unsplash", "verdict": "peut-etre"},
        headers=hecrire(client, csrf),
    )
    assert mauvais_verdict.status_code == 400


def test_29_effacement_des_avis(client, csrf):
    assert client.delete("/api/feedback", headers=hecrire(client, csrf)).status_code == 200


# ── 7. reglages ───────────────────────────────────────────────────────────


def test_30_reglage_duree_de_session(client, csrf):
    reponse = client.post(
        "/api/config/session", json={"minutes": 60}, headers=hecrire(client, csrf)
    )
    assert reponse.get_json()["session_minutes"] == 60
    assert client.get("/api/state").get_json()["session_minutes"] == 60


def test_31_duree_de_session_bornee(client, csrf):
    assert (
        client.post(
            "/api/config/session", json={"minutes": 1}, headers=hecrire(client, csrf)
        ).get_json()["session_minutes"]
        == 15
    )
    assert (
        client.post(
            "/api/config/session", json={"minutes": 999999}, headers=hecrire(client, csrf)
        ).get_json()["session_minutes"]
        == 10080
    )


def test_32_reglage_apercu(client, csrf):
    reponse = client.post(
        "/api/config/preview", json={"preview_enabled": False}, headers=hecrire(client, csrf)
    )
    assert reponse.get_json()["preview_enabled"] is False


def test_33_limites_de_cache(client, csrf):
    reponse = client.post(
        "/api/config/limits", json={"cache_max_mb": 32}, headers=hecrire(client, csrf)
    )
    assert reponse.status_code == 200


def test_34_cle_api_stockee_mais_masquee(client, csrf):
    client.post(
        "/api/config/api-key",
        json={"provider": "unsplash", "key": "cle-secrete-de-test"},
        headers=hecrire(client, csrf),
    )
    reponse = client.get("/api/config/api-key?provider=unsplash")
    texte = reponse.get_data(as_text=True)
    assert "cle-secrete-de-test" not in texte


def test_35_mot_de_passe_local_desactivable(client, csrf):
    reponse = client.post(
        "/api/config/local-auth", json={"enabled": False}, headers=hecrire(client, csrf)
    )
    assert reponse.get_json()["local_password"] is False


def hecrire(client, jeton: str) -> dict:
    """Entetes d'ecriture : jeton anti-CSRF."""
    return {"X-CSRF-Token": jeton, "Content-Type": "application/json"}


# ── 8. acces protege ─────────────────────────────────────────────────────


def test_36_etat_refuse_sans_identifiants(app_protege):
    client = app_protege.test_client()
    assert client.get("/api/state", headers={"CF-Connecting-IP": "41.2.3.4"}).status_code == 401


def test_37_mauvais_mot_de_passe_refuse(app_protege):
    client = app_protege.test_client()
    reponse = client.get("/", headers=entete("imagefinder", "faux"))
    assert reponse.status_code == 401


def test_38_bon_mot_de_passe_accepte(app_protege):
    client = app_protege.test_client()
    assert client.get("/", headers=entete("imagefinder", "motdepasse-campagne")).status_code == 200


def test_39_cookie_httponly_et_samesite(app_protege):
    client = app_protege.test_client()
    cookie = client.get("/", headers=entete("imagefinder", "motdepasse-campagne")).headers.get(
        "Set-Cookie", ""
    )
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie


def test_40_cookie_secure_en_https(app_protege):
    client = app_protege.test_client()
    entetes = dict(entete("imagefinder", "motdepasse-campagne"))
    entetes["X-Forwarded-Proto"] = "https"
    cookie = client.get("/", headers=entetes).headers.get("Set-Cookie", "")
    assert "Secure" in cookie


def test_41_csrf_absent_refuse(app_protege):
    client = app_protege.test_client()
    identifiants = entete("imagefinder", "motdepasse-campagne")
    client.get("/", headers=identifiants)
    reponse = client.post("/api/config/session", json={"minutes": 60}, headers=identifiants)
    assert reponse.status_code == 403


def test_42_csrf_faux_refuse(app_protege):
    client = app_protege.test_client()
    identifiants = entete("imagefinder", "motdepasse-campagne")
    client.get("/", headers=identifiants)
    reponse = client.post(
        "/api/config/session",
        json={"minutes": 60},
        headers={**identifiants, "X-CSRF-Token": "faux-jeton"},
    )
    assert reponse.status_code == 403


def test_43_lecteur_ne_peut_pas_supprimer(app_protege, tmp_path):
    from webui.users import Comptes

    registre = Comptes(tmp_path / "web_users.json")
    registre.ajouter("lecteur", "motdepasse-lecteur-123", "lecteur")
    client = app_protege.test_client()
    identifiants = entete("lecteur", "motdepasse-lecteur-123")
    assert client.get("/", headers=identifiants).status_code == 200
    jeton = client.get("/api/state", headers=identifiants).get_json()["csrf"]
    reponse = client.post(
        "/api/delete-selection",
        json={"paths": ["chats/01_chat_800x600.jpg"]},
        headers={**identifiants, "X-CSRF-Token": jeton},
    )
    assert reponse.status_code == 403


def test_44_healthz_libre(app_protege):
    client = app_protege.test_client()
    assert client.get("/healthz", headers={"CF-Connecting-IP": "41.2.3.4"}).status_code == 200


def test_45_pas_d_enumeration_de_comptes(app_protege):
    client = app_protege.test_client()
    inconnu = client.get("/", headers=entete("inconnu", "motdepasse-campagne"))
    existant = client.get("/", headers=entete("imagefinder", "faux"))
    assert inconnu.status_code == existant.status_code == 401
    assert inconnu.get_data() == existant.get_data()


# ── 9. limitation des tentatives ─────────────────────────────────────────


def test_46_blocage_apres_dix_echecs(app_protege):
    from webui.security import MAX_ECHECS

    client = app_protege.test_client()
    codes = [
        client.get("/", headers=entete("imagefinder", f"faux-{i}")).status_code
        for i in range(MAX_ECHECS + 1)
    ]
    assert 429 in codes
    assert codes[-1] == 429


def test_47_bon_mot_de_passe_bloque_aussi(app_protege):
    from webui.security import MAX_ECHECS

    client = app_protege.test_client()
    for i in range(MAX_ECHECS):
        client.get("/", headers=entete("imagefinder", f"faux-{i}"))
    bloque = client.get("/", headers=entete("imagefinder", "motdepasse-campagne"))
    assert bloque.status_code == 429
    assert int(bloque.headers["Retry-After"]) > 0


def test_48_journal_ne_contient_jamais_le_mot_de_passe(app_protege, tmp_path):
    client = app_protege.test_client()
    client.get("/", headers=entete("imagefinder", "faux-123"))
    journal = (tmp_path / "securite.log").read_text(encoding="utf-8")
    assert "faux-123" not in journal
    assert "ECHEC" in journal


# ── 10. sessions ─────────────────────────────────────────────────────────


def test_49_connexion_cree_une_session_visible(app_protege, tmp_path):
    from webui.sessions import Sessions

    client = app_protege.test_client()
    client.get("/", headers=entete("imagefinder", "motdepasse-campagne"))
    liste = Sessions(tmp_path / "sessions.json").lister()
    assert len(liste) == 1 and liste[0]["user"] == "imagefinder"


def test_50_coupure_puis_deblocage(app_protege, tmp_path):
    from webui.sessions import Sessions

    client = app_protege.test_client()
    client.get("/", headers=entete("imagefinder", "motdepasse-campagne"))
    registre = Sessions(tmp_path / "sessions.json")
    session = registre.lister()[0]
    registre.bloquer(session["user"], session["ip"], session["browser"])
    assert client.get("/", headers=entete("imagefinder", "motdepasse-campagne")).status_code == 401
    registre.debloquer(session["user"], session["ip"], session["browser"])
    assert client.get("/", headers=entete("imagefinder", "motdepasse-campagne")).status_code == 200


# ── 11. sous-domaines ────────────────────────────────────────────────────


def test_51_sous_domaine_reserve_au_compte(app_protege, tmp_path):
    from webui.users import Comptes

    Comptes(tmp_path / "web_users.json").ajouter("marie", "motdepasse-marie-123", "lecteur")
    client = app_protege.test_client()
    entetes = dict(entete("imagefinder", "motdepasse-campagne"))
    entetes["Host"] = "marie.letserver.dpdns.org"
    assert client.get("/", headers=entetes).status_code == 403


def test_52_sous_domaine_personnel_accepte(app_protege, tmp_path):
    from webui.users import Comptes

    Comptes(tmp_path / "web_users.json").ajouter("marie", "motdepasse-marie-123", "lecteur")
    client = app_protege.test_client()
    entetes = dict(entete("marie", "motdepasse-marie-123"))
    entetes["Host"] = "marie.letserver.dpdns.org"
    assert client.get("/", headers=entetes).status_code == 200


def test_53_hote_general_ouvert_a_tous(app_protege):
    client = app_protege.test_client()
    entetes = dict(entete("imagefinder", "motdepasse-campagne"))
    entetes["Host"] = "images.letserver.dpdns.org"
    assert client.get("/", headers=entetes).status_code == 200


def test_54_ingress_une_entree_par_compte(app_protege):
    from webui.hosts import construire_ingress

    # ordre : domaine, adresse generale, comptes, port
    entrees = construire_ingress(
        "letserver.dpdns.org", "images.letserver.dpdns.org", ["imagefinder", "marie"], 8420
    )
    hotes = [hote for hote, _cible in entrees if hote]
    assert "images.letserver.dpdns.org" in hotes
    assert "imagefinder.letserver.dpdns.org" in hotes
    assert "marie.letserver.dpdns.org" in hotes


# ── 12. hachage et console ───────────────────────────────────────────────


def test_55_scrypt_renforce_et_sel_unique():
    from webui.users import PARAMS_DEFAUT, hacher

    # PARAMS est allege par les fixtures de test : on verifie la valeur reelle
    assert PARAMS_DEFAUT["n"] >= 65536
    premier, second = hacher("motdepasse-identique"), hacher("motdepasse-identique")
    assert premier != second  # sel aleatoire par compte


def test_56_secrets_masques_dans_les_journaux():
    from console_controller import masquer_commande

    texte = masquer_commande(
        ["python.exe", "web_app.py", "--password", "secret-xyz", "--token", "jeton-abc"]
    )
    assert "secret-xyz" not in texte and "jeton-abc" not in texte


def test_57_executable_python_evite_pythonw(monkeypatch):
    import console_controller as cc

    monkeypatch.setattr(cc.sys, "executable", r"C:\Python314\pythonw.exe")
    assert cc.executable_python().endswith("python.exe")


# ── 13. cas limites et nouveau dialogue ──────────────────────────────────


def test_58_dialogue_compte_montre_la_barre(tmp_path):
    """Creer un compte hache en 0,5 s : la fenetre doit montrer qu'elle travaille."""
    import time

    import pytest

    try:
        import tkinter as tk

        sonde = tk.Tk()
        sonde.destroy()
    except Exception:
        pytest.skip("pas d'affichage graphique")

    import console as module
    from webui.users import Comptes

    application = module.Console(port=8420, mot_de_passe="", autostart=False)
    application.geometry("+3000+3000")
    try:
        reel = Comptes(tmp_path / "web_users.json")

        class Lent:
            """Enregistrement ralenti : on doit voir la barre pendant l'attente."""

            def ajouter(self, nom, mot_de_passe, role):
                import time as _t

                _t.sleep(0.6)
                return reel.ajouter(nom, mot_de_passe, role)

            def lister(self):
                return reel.lister()

        application.comptes = Lent()
        fenetre = module.DialogueCompte(application, mode="ajout")
        fenetre.geometry("+3100+3100")
        fenetre.champ_nom.insert(0, "essai")
        fenetre.champ_mdp.insert(0, "motdepasse-essai-123")
        fenetre.champ_conf.insert(0, "motdepasse-essai-123")
        fenetre._valider()
        fenetre.update()
        assert fenetre.barre.winfo_ismapped() == 1, "la barre doit tourner pendant le hachage"

        limite = time.time() + 15
        while fenetre.winfo_exists() and time.time() < limite:
            fenetre.update()
            time.sleep(0.05)
        assert "essai" in [compte["name"] for compte in reel.lister()]
    finally:
        application.destroy()


def test_59_recherche_tres_longue_tronquee(client):
    reponse = client.get("/api/images?q=" + "a" * 5000)
    assert reponse.status_code == 200
    assert len(reponse.get_json()["query"]) <= 200


def test_60_caracteres_unicode_acceptes(client):
    assert client.get("/api/images?q=%C3%A9l%C3%A8ve%20%F0%9F%90%B1").status_code == 200


def test_61_tri_inconnu_retombe_sur_recent(client):
    donnees = client.get("/api/images?sort=nimportequoi").get_json()
    assert donnees["sort"] == "recent"


def test_62_archive_dossier_vide(client, csrf):
    client.post("/api/folders", json={"name": "vide"}, headers=hecrire(client, csrf))
    reponse = client.get("/api/folder/zip?folder=vide")
    assert reponse.status_code in (200, 400, 404)


def test_63_un_controleur_ne_tue_pas_un_autre_port():
    """Regression : arreter l'interface d'un port ne doit pas tuer un autre serveur.

    Le repli par ligne de commande visait « web_app.py » sans le port : il
    supprimait l'instance de production pendant les tests.
    """
    import time

    from console_controller import Controleur

    port_production, port_autre = _deux_ports_libres()
    production = Controleur(port=port_production, mot_de_passe="motdepasse-test-123")
    autre = Controleur(port=port_autre, mot_de_passe="motdepasse-test-123")
    try:
        assert production.demarrer_interface() == "interface demarree"
        # on arrete une interface qui n'existe pas sur un autre port
        autre.arreter_interface()
        time.sleep(1)
        assert production.interface_en_ligne() is True, "le serveur de production a ete tue"
    finally:
        production.arreter_interface()


def _deux_ports_libres() -> tuple[int, int]:
    import socket

    ports = []
    while len(ports) < 2:
        with socket.socket() as sonde:
            sonde.bind(("127.0.0.1", 0))
            port = sonde.getsockname()[1]
        if port not in ports:
            ports.append(port)
    return ports[0], ports[1]


def test_64_doublons_mis_en_cache_sur_disque(client, tmp_path):
    """Le calcul des empreintes doit etre reutilise (15 s -> instantane)."""
    assert client.get("/api/duplicates").status_code == 200
    cache = tmp_path / ".state" / "empreintes.json"
    assert cache.exists(), "le cache des empreintes doit etre ecrit"
    import json

    donnees = json.loads(cache.read_text(encoding="utf-8"))
    assert len(donnees) == 3
    assert client.get("/api/duplicates").status_code == 200
