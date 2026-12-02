from __future__ import annotations

"""Recherche de videos : normalisation, filtres, agregations, routes."""

import pytest

from imagefinder import video_sources as vs


# ── analyse des durees ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "texte, attendu",
    [
        ("PT12.5S", 12.5),
        ("PT1M30S", 90.0),
        ("00:12", 12.0),
        ("1:05:30", 3930.0),
        ("", 0.0),
        ("n'importe quoi", 0.0),
    ],
)
def test_duree_convertie(texte, attendu):
    assert vs._secondes(texte) == attendu


# ── filtres ───────────────────────────────────────────────────────────────


def test_clip_trop_long_refuse():
    video = vs._normaliser(
        {"url": "https://x/1.mp4", "poster": "https://x/1.jpg", "duration": 120, "width": 10, "height": 20}
    )
    assert vs._acceptable(video) is False


def test_clip_trop_lourd_refuse():
    video = vs._normaliser(
        {"url": "https://x/1.mp4", "poster": "https://x/1.jpg", "bytes": 200 * 1024 * 1024}
    )
    assert vs._acceptable(video) is False


def test_clip_sans_apercu_refuse():
    video = vs._normaliser({"url": "https://x/1.mp4", "poster": ""})
    assert vs._acceptable(video) is False


def test_orientation_verticale_deduite():
    assert vs._normaliser({"width": 1080, "height": 1920})["vertical"] is True
    assert vs._normaliser({"width": 1920, "height": 1080})["vertical"] is False


# ── pexels ────────────────────────────────────────────────────────────────


def test_pexels_normalise_et_choisit_un_fichier_raisonnable(monkeypatch):
    charge = {
        "videos": [
            {
                "id": 123,
                "image": "https://images.pexels.com/a.jpg",
                "url": "https://www.pexels.com/video/123/",
                "duration": 8,
                "user": {"name": "Alice"},
                "video_files": [
                    {"link": "https://v/4k.mp4", "width": 3840, "height": 2160},
                    {"link": "https://v/hd.mp4", "width": 1920, "height": 1080},
                    {"link": "https://v/sd.mp4", "width": 640, "height": 360},
                ],
            }
        ]
    }
    monkeypatch.setattr(vs, "_lire_json", lambda *a, **k: charge)
    videos = vs.chercher_pexels("iphone", "cle")
    assert len(videos) == 1
    video = videos[0]
    assert video["source"] == "pexels"
    assert video["url"] == "https://v/hd.mp4"  # le plus proche de 1920, pas le 4K
    assert video["author"] == "Alice"
    assert video["vertical"] is False


def test_pexels_sans_cle_ne_fait_aucun_appel(monkeypatch):
    appels = []
    monkeypatch.setattr(vs, "_lire_json", lambda *a, **k: appels.append(1) or {})
    assert vs.chercher_pexels("iphone", "") == []
    assert appels == []


# ── pixabay ───────────────────────────────────────────────────────────────


def test_pixabay_normalise(monkeypatch):
    charge = {
        "hits": [
            {
                "id": 7,
                "tags": "phone, hand",
                "pageURL": "https://pixabay.com/videos/7/",
                "user": "Bob",
                "duration": 11,
                "videos": {
                    "medium": {
                        "url": "https://cdn/medium.mp4",
                        "thumbnail": "https://cdn/medium.jpg",
                        "width": 1280,
                        "height": 720,
                        "size": 3_000_000,
                    }
                },
            }
        ]
    }
    monkeypatch.setattr(vs, "_lire_json", lambda *a, **k: charge)
    videos = vs.chercher_pixabay("iphone", "cle")
    assert len(videos) == 1
    assert videos[0]["poster"] == "https://cdn/medium.jpg"
    assert videos[0]["bytes"] == 3_000_000


# ── wikimedia ─────────────────────────────────────────────────────────────


def test_wikimedia_garde_les_videos_et_ecarte_le_reste(monkeypatch):
    charge = {
        "query": {
            "pages": {
                "1": {
                    "pageid": 11,
                    "title": "File:Demo.webm",
                    "imageinfo": [
                        {
                            "mime": "video/webm",
                            "url": "https://upload/Demo.webm",
                            "thumburl": "https://upload/Demo.jpg",
                            "descriptionurl": "https://commons/Demo",
                            "width": 1080,
                            "height": 1920,
                            "size": 2_000_000,
                            "extmetadata": {"Duration": {"value": "PT6S"}},
                        }
                    ],
                },
                "2": {
                    "pageid": 12,
                    "title": "File:Photo.jpg",
                    "imageinfo": [
                        {"mime": "image/jpeg", "url": "https://upload/Photo.jpg", "thumburl": "https://upload/P.jpg"}
                    ],
                },
            }
        }
    }
    monkeypatch.setattr(vs, "_lire_json", lambda *a, **k: charge)
    videos = vs.chercher_wikimedia("demo")
    assert len(videos) == 1
    assert videos[0]["id"] == "wikimedia-11"
    assert videos[0]["vertical"] is True
    assert videos[0]["duration"] == 6.0


# ── agregateur ────────────────────────────────────────────────────────────


def test_agregation_signale_les_sources_sans_cle(monkeypatch):
    monkeypatch.setattr(vs, "chercher_wikimedia", lambda *a, **k: [])
    rapport = vs.chercher_videos("iphone", cles={}, nombre=5)
    assert rapport["ok"] is True
    assert set(rapport["sources_sans_cle"]) == {"pexels", "pixabay"}


def test_une_source_en_panne_ne_bloque_pas_les_autres(monkeypatch):
    def casse(*args, **kwargs):
        raise RuntimeError("reseau indisponible")

    monkeypatch.setattr(vs, "chercher_pexels", casse)
    monkeypatch.setattr(vs, "chercher_pixabay", lambda *a, **k: [])
    monkeypatch.setattr(
        vs,
        "chercher_wikimedia",
        lambda *a, **k: [
            vs._normaliser(
                {
                    "id": "wikimedia-1",
                    "source": "wikimedia",
                    "title": "Clip",
                    "poster": "https://p/1.jpg",
                    "url": "https://p/1.webm",
                }
            )
        ],
    )
    rapport = vs.chercher_videos("test", cles={"pexels": "cle"})
    assert rapport["total"] == 1
    assert rapport["sources_en_panne"] == ["pexels"]


def test_doublons_ecartes(monkeypatch):
    video = {
        "id": "x",
        "source": "wikimedia",
        "title": "Clip",
        "poster": "https://p/1.jpg",
        "url": "https://p/1.webm",
    }
    monkeypatch.setattr(vs, "chercher_pexels", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_pixabay", lambda *a, **k: [])
    monkeypatch.setattr(
        vs, "chercher_wikimedia", lambda *a, **k: [vs._normaliser(dict(video)), vs._normaliser(dict(video))]
    )
    assert vs.chercher_videos("test", cles={})["total"] == 1


def test_filtre_vertical(monkeypatch):
    horizontal = vs._normaliser(
        {
            "id": "h",
            "source": "wiki",
            "title": "H",
            "poster": "https://p/h.jpg",
            "url": "https://p/h.webm",
            "width": 1920,
            "height": 1080,
        }
    )
    vertical = vs._normaliser(
        {
            "id": "v",
            "source": "wiki",
            "title": "V",
            "poster": "https://p/v.jpg",
            "url": "https://p/v.webm",
            "width": 1080,
            "height": 1920,
        }
    )
    monkeypatch.setattr(vs, "chercher_pexels", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_pixabay", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_wikimedia", lambda *a, **k: [horizontal, vertical])
    rapport = vs.chercher_videos("test", cles={}, vertical=True)
    assert rapport["total"] == 1
    assert rapport["videos"][0]["id"] == "v"


def test_requete_vide_refusee():
    assert vs.chercher_videos("   ", cles={})["ok"] is False


# ── routes ────────────────────────────────────────────────────────────────


def test_api_videos_repond(client, monkeypatch):
    monkeypatch.setattr(
        "imagefinder.video_sources.chercher_videos",
        lambda *a, **k: {
            "ok": True,
            "query": "iphone",
            "videos": [],
            "total": 0,
            "sources": [],
            "sources_sans_cle": ["pexels"],
        },
    )
    reponse = client.get("/api/videos?q=iphone")
    assert reponse.status_code == 200
    assert reponse.get_json()["ok"] is True


def test_page_videos_repond(client, monkeypatch):
    monkeypatch.setattr(
        "imagefinder.video_sources.chercher_videos",
        lambda *a, **k: {
            "ok": True,
            "videos": [
                {
                    "id": "v1",
                    "source": "wikimedia",
                    "title": "Clip de test",
                    "poster": "https://p/1.jpg",
                    "url": "https://p/1.webm",
                    "page": "https://p/1",
                    "duration": 6.0,
                    "width": 1080,
                    "height": 1920,
                    "vertical": True,
                    "bytes": 2_000_000,
                }
            ],
            "total": 1,
            "sources": [{"source": "wikimedia", "nombre": 1, "erreur": ""}],
            "sources_sans_cle": [],
        },
    )
    page = client.get("/videos?q=demo")
    assert page.status_code == 200
    texte = page.get_data(as_text=True)
    assert "Clip de test" in texte and "Vidéos produit" in texte


def test_page_videos_sans_requete(client):
    page = client.get("/videos")
    assert page.status_code == 200
    assert "Chercher" in page.get_data(as_text=True)
