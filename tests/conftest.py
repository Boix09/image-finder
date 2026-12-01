from __future__ import annotations

"""Fixtures partagees par les tests."""

import json
import sys
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from PIL import Image  # noqa: E402


def make_image(path: Path, color=(200, 80, 60), size=(800, 600)) -> Path:
    """Cree une petite image JPEG de test."""
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, "JPEG", quality=80)
    return path


@pytest.fixture()
def library_dir(tmp_path: Path) -> Path:
    root = tmp_path / "library"
    root.mkdir()
    make_image(root / "chats" / "01_chat_800x600.jpg", (200, 80, 60))
    make_image(root / "chats" / "02_chat_800x600.jpg", (60, 120, 200))
    make_image(root / "voitures" / "01_voiture_800x600.jpg", (30, 30, 30))
    return root


@pytest.fixture()
def config_path(tmp_path: Path) -> Path:
    return tmp_path / "web_config.json"


@pytest.fixture()
def app(library_dir: Path, config_path: Path):
    from webui.server import create_app

    application = create_app(root=library_dir, config_path=config_path)
    application.config.update(TESTING=True)
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def csrf(client) -> str:
    response = client.get("/api/state")
    return response.get_json()["csrf"]


@pytest.fixture()
def post(client, csrf):
    def _post(path: str, payload: dict):
        return client.post(path, json=payload, headers={"X-CSRF-Token": csrf})

    return _post


@pytest.fixture()
def manifest_writer():
    def _write(directory: Path, payload: dict) -> None:
        (directory / "manifest.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )

    return _write


@pytest.fixture(autouse=True)
def _hash_rapide(monkeypatch):
    """scrypt coute ~0,5 s par essai : on le reduit pour garder les tests vifs."""
    monkeypatch.setattr("webui.users.PARAMS", {"n": 1024, "r": 8, "p": 1})
