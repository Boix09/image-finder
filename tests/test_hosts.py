from __future__ import annotations

"""Sous-domaines par compte : construction des adresses et des regles ingress."""

from webui.hosts import (
    compte_pour_hote,
    construire_ingress,
    domaine_depuis_config_tunnel,
    domaine_valide,
    ecrire_config,
    hote_pour_compte,
    normaliser_hote,
)

DOMAINE = "letserver.dpdns.org"
GENERAL = "images.letserver.dpdns.org"
COMPTES = ["imagefinder", "marie", "paul"]


# ── adresses ───────────────────────────────────────────────────────────────


def test_adresse_personnelle():
    assert hote_pour_compte("marie", DOMAINE) == "marie.letserver.dpdns.org"
    assert hote_pour_compte("Marie", DOMAINE) == "marie.letserver.dpdns.org"
    assert hote_pour_compte("", DOMAINE) == ""
    assert hote_pour_compte("nom avec espaces", DOMAINE) == ""


def test_normalisation():
    assert normaliser_hote("Images.Example.ORG:8443") == "images.example.org"
    assert normaliser_hote("") == ""


def test_domaine_valide():
    assert domaine_valide("letserver.dpdns.org")
    assert not domaine_valide("pas un domaine")
    assert not domaine_valide("")


# ── correspondance adresse -> compte ───────────────────────────────────────


def test_adresse_personnelle_impose_son_compte():
    assert compte_pour_hote("marie." + DOMAINE, COMPTES, DOMAINE, GENERAL) == "marie"


def test_adresse_generale_ouverte():
    assert compte_pour_hote(GENERAL, COMPTES, DOMAINE, GENERAL) == ""


def test_adresse_locale_sans_restriction():
    assert compte_pour_hote("127.0.0.1", COMPTES, DOMAINE, GENERAL) == ""
    assert compte_pour_hote("127.0.0.1:8420", COMPTES, DOMAINE, GENERAL) == ""


def test_sous_domaine_inconnu_refuse():
    resultat = compte_pour_hote("inconnu." + DOMAINE, COMPTES, DOMAINE, GENERAL)
    assert resultat.startswith("?")


def test_autre_domaine_ignore():
    assert compte_pour_hote("marie.autre.org", COMPTES, DOMAINE, GENERAL) == ""


def test_sans_domaine_configure_aucune_restriction():
    assert compte_pour_hote("marie." + DOMAINE, COMPTES, "", GENERAL) == ""


# ── configuration cloudflared ──────────────────────────────────────────────


def test_regles_ingress_une_par_compte():
    entrees = construire_ingress(DOMAINE, GENERAL, COMPTES, 8420)
    hotes = [hote for hote, _ in entrees]
    assert hotes[0] == GENERAL
    assert "marie." + DOMAINE in hotes
    assert "paul." + DOMAINE in hotes
    assert len(hotes) == len(set(hotes))
    assert all(service == "http://127.0.0.1:8420" for _, service in entrees)


def test_doublon_general_evite():
    entrees = construire_ingress(DOMAINE, "images." + DOMAINE, ["images"], 8420)
    hotes = [hote for hote, _ in entrees]
    assert hotes == ["images." + DOMAINE]


def test_ecriture_de_la_configuration(tmp_path):
    chemin = tmp_path / "config.yml"
    ecrire_config(
        chemin,
        "abc-123",
        tmp_path / "abc-123.json",
        construire_ingress(DOMAINE, GENERAL, ["marie"], 8420),
    )
    texte = chemin.read_text(encoding="utf-8")
    assert "tunnel: abc-123" in texte
    assert f"hostname: {GENERAL}" in texte
    assert f"hostname: marie.{DOMAINE}" in texte
    assert "http_status:404" in texte


def test_domaine_deduit_de_la_configuration(tmp_path):
    chemin = tmp_path / "config.yml"
    chemin.write_text(
        "tunnel: abc\n"
        "ingress:\n"
        f"  - hostname: images.{DOMAINE}\n"
        "    service: http://127.0.0.1:8420\n"
        "  - service: http_status:404\n",
        encoding="utf-8",
    )
    assert domaine_depuis_config_tunnel(chemin) == DOMAINE


def test_domaine_absent(tmp_path):
    assert domaine_depuis_config_tunnel(tmp_path / "absent.yml") == ""
