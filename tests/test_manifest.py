"""Fusion du manifest et galerie : rien ne doit etre perdu."""

from pathlib import Path

from imagefinder.downloader import Downloaded
from imagefinder.report import write_gallery, write_manifest
from imagefinder.sources import Candidate


def make_downloaded(directory: Path, name: str, title: str) -> Downloaded:
    path = directory / name
    path.write_bytes(b"\xff\xd8\xff\xe0donnees")
    item = Downloaded(
        candidate=Candidate(
            image_url=f"https://exemple.test/{name}", title=title, provider="Test"
        ),
        path=path,
    )
    item.bytes = 12
    item.width = 800
    item.height = 600
    item.final_score = 0.9
    return item


def test_deux_recherches_conservent_les_entrees(tmp_path: Path):
    first = make_downloaded(tmp_path, "01_chat.jpg", "Premier chat")
    write_manifest(tmp_path, "chat", "chat", "test", [first], [first])
    second = make_downloaded(tmp_path, "01_chien.jpg", "Un chien")
    merged = write_manifest(tmp_path, "chien", "chien", "test", [second], [second])

    assert len(merged) == 2
    manifest = (tmp_path / "manifest.json").read_text(encoding="utf-8")
    assert "Premier chat" in manifest
    assert "Un chien" in manifest


def test_entree_disparue_du_disque_est_retiree(tmp_path: Path):
    first = make_downloaded(tmp_path, "01_chat.jpg", "Chat")
    write_manifest(tmp_path, "chat", "chat", "test", [first], [first])
    (tmp_path / "01_chat.jpg").unlink()
    second = make_downloaded(tmp_path, "01_chien.jpg", "Chien")
    merged = write_manifest(tmp_path, "chien", "chien", "test", [second], [second])
    assert [item["file"] for item in merged] == ["01_chien.jpg"]


def test_galerie_liste_toutes_les_images(tmp_path: Path):
    first = make_downloaded(tmp_path, "01_chat.jpg", "Chat")
    write_manifest(tmp_path, "chat", "chat", "test", [first], [first])
    second = make_downloaded(tmp_path, "01_chien.jpg", "Chien")
    write_manifest(tmp_path, "chien", "chien", "test", [second], [second])
    write_gallery(tmp_path, "animaux")

    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert html.count("<figure>") == 2
    assert "Chat" in html and "Chien" in html
