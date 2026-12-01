from __future__ import annotations

"""Fonctions ajoutees en 3.9 : mots exclus et export .zip."""

import io
import zipfile

import pytest

from imagefinder.service import run_download
from imagefinder.sources import Candidate
from imagefinder.textutil import is_excluded, parse_query


def _candidate(**kwargs) -> Candidate:
    base = dict(
        image_url="http://example.test/1.jpg",
        title="Chat mignon",
        provider="yandex",
        width=1200,
        height=800,
        rank=1,
    )
    base.update(kwargs)
    return Candidate(**base)


# ── mots exclus ────────────────────────────────────────────────────────────


def test_parse_query_separe_les_mots_exclus():
    assert parse_query("chat -logo -dessin") == ("chat", ["logo", "dessin"])
    assert parse_query("voiture") == ("voiture", [])
    assert parse_query("-seul") == ("", ["seul"])


def test_parse_query_gere_une_expression_entre_guillemets():
    assert parse_query('sac -"sac a dos"') == ("sac", ["sac a dos"])


def test_is_excluded_travaille_sur_des_mots_entiers():
    assert is_excluded("Un logo de chat", ["logo"]) is True
    assert is_excluded("Un chaton mignon", ["chat"]) is False
    assert is_excluded("Un grand sac a dos rouge", ["sac a dos"]) is True
    assert is_excluded("Un sac a main", ["sac a dos"]) is False


def test_recherche_ecarte_les_resultats_exclus(monkeypatch, tmp_path):
    candidates = [
        _candidate(image_url="http://example.test/1.jpg", title="Chat mignon"),
        _candidate(
            image_url="http://example.test/2.jpg",
            title="Logo de chat vectoriel",
            rank=2,
        ),
    ]
    monkeypatch.setattr(
        "imagefinder.service.search_images", lambda *a, **k: (candidates, [])
    )
    result = run_download(
        "chat -logo",
        output=str(tmp_path / "sortie"),
        limit=5,
        dry_run=True,
        min_side=0,
    )
    titles = [item["title"] for item in result["candidates"]]
    assert titles == ["Chat mignon"]
    assert "Mots exclus" in "".join(result["log"])


def test_exclusions_seules_refusees():
    with pytest.raises(ValueError):
        run_download("-logo -dessin", dry_run=True, min_side=0)


# ── export .zip ────────────────────────────────────────────────────────────


def test_zip_d_un_dossier(client, library_dir):
    response = client.get("/api/folder/zip?folder=chats")
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/zip"
    bundle = zipfile.ZipFile(io.BytesIO(response.data))
    names = bundle.namelist()
    assert "01_chat_800x600.jpg" in names
    assert len(names) == 2


def test_zip_refuse_un_dossier_vide(client, library_dir):
    (library_dir / "vide").mkdir()
    response = client.get("/api/folder/zip?folder=vide")
    assert response.status_code == 400
    assert "aucune image" in response.get_json()["error"]


def test_zip_refuse_un_dossier_inconnu(client):
    assert client.get("/api/folder/zip?folder=inconnu").status_code == 400
