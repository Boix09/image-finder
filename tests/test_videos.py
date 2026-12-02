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
    monkeypatch.setattr(vs, "chercher_internet_archive", lambda *a, **k: [])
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
    monkeypatch.setattr(vs, "chercher_internet_archive", lambda *a, **k: [])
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
    monkeypatch.setattr(vs, "chercher_internet_archive", lambda *a, **k: [])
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


# ── suggestions et relance automatique ───────────────────────────────────


def test_suggestions_pour_une_marque_connue():
    assert "smartphone" in vs.suggestions_pour("iphone")
    assert "sneakers" in vs.suggestions_pour("chaussures de sport")


def test_suggestions_ignorent_les_accents_et_la_casse():
    assert vs.suggestions_pour("TÉLÉPHONE") == vs.suggestions_pour("telephone")


def test_aucun_repli_generique():
    """« chat » ne doit pas ramener des clips « product » hors sujet."""
    assert vs.suggestions_pour("chat") == []
    assert vs.suggestions_pour("football") == []


def test_relance_automatique_quand_peu_de_resultats(monkeypatch):
    appels = []

    def faux_wikimedia(requete, nombre=12):
        appels.append(requete)
        if requete != "iphone":
            return [
                vs._normaliser(
                    {
                        "id": f"w-{requete}",
                        "source": "wikimedia",
                        "title": f"Clip {requete}",
                        "poster": f"https://p/{requete}.jpg",
                        "url": f"https://p/{requete}.webm",
                        "width": 1080,
                        "height": 1920,
                    }
                )
            ]
        return []

    monkeypatch.setattr(vs, "chercher_pexels", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_pixabay", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_internet_archive", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_wikimedia", faux_wikimedia)

    rapport = vs.chercher_videos("iphone", cles={}, nombre=5)
    assert rapport["total"] >= 1
    assert "smartphone" in appels  # la relance a bien eu lieu
    assert rapport["termes_utilises"][0] == "iphone"
    assert rapport["sources_supplementaires"], "les termes de relance doivent etre signales"


def test_pas_de_relance_quand_assez_de_resultats(monkeypatch):
    def garni(requete, nombre=12):
        return [
            vs._normaliser(
                {
                    "id": f"w-{index}",
                    "source": "wikimedia",
                    "title": f"Clip {index}",
                    "poster": f"https://p/{index}.jpg",
                    "url": f"https://p/{index}.webm",
                    "width": 1080,
                    "height": 1920,
                }
            )
            for index in range(vs.SEUIL_RELANCE + 1)
        ]

    monkeypatch.setattr(vs, "chercher_pexels", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_pixabay", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_internet_archive", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_wikimedia", garni)

    rapport = vs.chercher_videos("iphone", cles={}, nombre=10)
    assert rapport["termes_utilises"] == ["iphone"]
    assert rapport["sources_supplementaires"] == []


def test_relance_dedoublonne(monkeypatch):
    """Le meme clip trouve par deux termes ne doit compter qu une fois."""
    meme = {
        "id": "w-1",
        "source": "wikimedia",
        "title": "Meme clip",
        "poster": "https://p/1.jpg",
        "url": "https://p/1.webm",
        "width": 1080,
        "height": 1920,
    }
    monkeypatch.setattr(vs, "chercher_pexels", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_pixabay", lambda *a, **k: [])
    monkeypatch.setattr(vs, "chercher_internet_archive", lambda *a, **k: [])
    monkeypatch.setattr(
        vs, "chercher_wikimedia", lambda *a, **k: [vs._normaliser(dict(meme))]
    )
    rapport = vs.chercher_videos("iphone", cles={}, nombre=5)
    assert rapport["total"] == 1


# ── Internet Archive (sans cle, licences filtrees) ───────────────────────


@pytest.mark.parametrize(
    "licence, attendu",
    [
        ("http://creativecommons.org/licenses/by/3.0/", True),
        ("https://creativecommons.org/licenses/by-sa/4.0/", True),
        ("http://creativecommons.org/publicdomain/zero/1.0/", True),
        ("http://creativecommons.org/publicdomain/mark/1.0/", True),
        ("http://creativecommons.org/licenses/by-nc-nd/3.0/", False),
        ("http://creativecommons.org/licenses/by-nc/4.0/", False),
        ("http://creativecommons.org/licenses/by-nd/4.0/", False),
        ("", False),
        ("copyright", False),
    ],
)
def test_licence_commerciale(licence, attendu):
    """BY-NC-ND est interdit dans une boutique : c'est le cas des deballages IA."""
    assert vs.licence_commerciale(licence) is attendu


def test_fichier_archive_choisit_le_plus_leger():
    fichiers = [
        {"name": "master.mkv", "size": 2 * 1024 * 1024 * 1024},
        {"name": "film 4k.mp4", "size": 45 * 1024 * 1024},
        {"name": "film 1080p.mp4", "size": 8 * 1024 * 1024},
        {"name": "pochette.jpg", "size": 10_000},
    ]
    choisi = vs._fichier_archive(fichiers)
    assert choisi["nom"] == "film 1080p.mp4"


def test_fichier_archive_refuse_tout_trop_lourd():
    assert vs._fichier_archive([{"name": "a.mp4", "size": vs.TAILLE_MAX + 1}]) is None


def test_archive_normalise_et_filtre_les_licences(monkeypatch):
    def faux_json(url, entetes=None):
        if "advancedsearch" in url:
            return {
                "response": {
                    "docs": [
                        {
                            "identifier": "libre",
                            "title": "Deballage libre",
                            "licenseurl": "https://creativecommons.org/licenses/by/4.0/",
                            "creator": "Alice",
                        },
                        {
                            "identifier": "ferme",
                            "title": "Deballage non commercial",
                            "licenseurl": "https://creativecommons.org/licenses/by-nc-nd/3.0/",
                        },
                    ]
                }
            }
        return {
            "files": [{"name": "video 1080p.mp4", "size": 5_000_000}],
            "metadata": {"title": "Deballage libre", "length": "00:12", "width": 1920, "height": 1080},
        }

    monkeypatch.setattr(vs, "_lire_json", faux_json)
    videos = vs.chercher_internet_archive("deballage", nombre=5)
    assert len(videos) == 1
    video = videos[0]
    assert video["id"] == "archive-libre"
    assert video["poster"] == "https://archive.org/services/img/libre"
    assert video["duration"] == 12.0
    assert video["vertical"] is False
    assert "video%201080p.mp4" in video["url"]
