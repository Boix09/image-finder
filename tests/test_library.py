"""Corbeille, doublons, titres, renommage et rangement de l'inbox."""

import json
from pathlib import Path

from conftest import make_image
from webui.config import WebConfig
from webui.library import Library


def build(root: Path, tmp_path: Path) -> Library:
    config = WebConfig(tmp_path / "cfg.json", root=root)
    return Library(config)


def test_suppression_passe_par_la_corbeille(library_dir: Path, tmp_path: Path):
    library = build(library_dir, tmp_path)
    result = library.delete_image("chats/01_chat_800x600.jpg")
    assert result["trashed"] is True
    assert not (library_dir / "chats/01_chat_800x600.jpg").exists()
    trash = library.list_trash()
    assert trash["count"] == 1
    assert trash["items"][0]["origin"] == "chats/01_chat_800x600.jpg"


def test_restauration_remet_le_fichier(library_dir: Path, tmp_path: Path):
    library = build(library_dir, tmp_path)
    entry_id = library.delete_image("chats/01_chat_800x600.jpg")["trash_id"]
    library.restore_trash(entry_id)
    assert (library_dir / "chats/01_chat_800x600.jpg").is_file()
    assert library.list_trash()["count"] == 0


def test_vider_la_corbeille(library_dir: Path, tmp_path: Path):
    library = build(library_dir, tmp_path)
    library.delete_image("chats/01_chat_800x600.jpg")
    result = library.empty_trash()
    assert result["removed"] == 1
    assert not (library_dir / ".trash").exists() or library.list_trash()["count"] == 0


def test_dossier_supprime_puis_restaure(library_dir: Path, tmp_path: Path):
    library = build(library_dir, tmp_path)
    entry_id = library.delete_folder("voitures")["trash_id"]
    assert not (library_dir / "voitures").exists()
    library.restore_trash(entry_id)
    assert (library_dir / "voitures/01_voiture_800x600.jpg").is_file()


def test_titre_persiste_dans_le_manifest(library_dir: Path, tmp_path: Path):
    library = build(library_dir, tmp_path)
    library.set_title("chats/01_chat_800x600.jpg", "Mon chat préféré")
    payload = json.loads((library_dir / "chats/manifest.json").read_text(encoding="utf-8"))
    assert payload["images"][0]["title"] == "Mon chat préféré"
    # une seconde edition met a jour l'entree existante
    library.set_title("chats/01_chat_800x600.jpg", "Autre titre")
    payload = json.loads((library_dir / "chats/manifest.json").read_text(encoding="utf-8"))
    assert payload["images"][0]["title"] == "Autre titre"
    assert payload["count"] == 1


def test_renommage_de_selection(library_dir: Path, tmp_path: Path):
    library = build(library_dir, tmp_path)
    result = library.rename_selection(
        ["chats/01_chat_800x600.jpg", "chats/02_chat_800x600.jpg"], "mes-chats"
    )
    assert result["renamed"] == 2
    assert (library_dir / "chats/mes-chats-01.jpg").is_file()
    assert (library_dir / "chats/mes-chats-02.jpg").is_file()


def test_doublons_detectes(library_dir: Path, tmp_path: Path):
    # copie identique -> doit etre signalee
    source = library_dir / "chats/01_chat_800x600.jpg"
    (library_dir / "chats/copie.jpg").write_bytes(source.read_bytes())
    library = build(library_dir, tmp_path)
    result = library.find_duplicates()
    assert result["groups_count"] >= 1
    noms = {item["name"] for group in result["groups"] for item in group}
    assert "copie.jpg" in noms


def test_rangement_de_l_inbox(library_dir: Path, tmp_path: Path):
    make_image(library_dir / "inbox" / "01_chat_800x600.jpg")
    make_image(library_dir / "inbox" / "02_chien_640x480.jpg", (10, 200, 10))
    library = build(library_dir, tmp_path)
    plan = library.inbox_plan()
    assert plan["files"] == 2
    assert set(plan["groups"]) == {"chat", "chien"}

    result = library.tidy_inbox()
    assert result["moved"] == 2
    assert (library_dir / "inbox/chat/01_chat_800x600.jpg").is_file()
    assert (library_dir / "inbox/chien/02_chien_640x480.jpg").is_file()
    assert not any(
        entry.is_file() and entry.suffix.lower() == ".jpg"
        for entry in (library_dir / "inbox").iterdir()
    )
