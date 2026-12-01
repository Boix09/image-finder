"""Routes HTTP de l'interface web."""

import json


def test_state_expose_les_nouveaux_champs(client):
    data = client.get("/api/state").get_json()
    for key in ("folders", "csrf", "trash_count", "interrupted_jobs", "cache_max_mb"):
        assert key in data


def test_csrf_obligatoire_pour_les_ecritures(client):
    response = client.post("/api/folders", json={"name": "test"})
    assert response.status_code == 403


def test_filtre_et_tri_cote_serveur(client):
    data = client.get("/api/images?q=chat&page_size=50").get_json()
    assert data["total"] == 2
    assert data["folder_total"] == 3
    assert all("chat" in item["name"].lower() for item in data["images"])

    tri = client.get("/api/images?sort=size&page_size=50").get_json()
    tailles = [item["size"] for item in tri["images"]]
    assert tailles == sorted(tailles, reverse=True)


def test_suppression_puis_restauration_par_api(client, post):
    data = client.get("/api/images?page_size=50").get_json()
    path = data["images"][0]["path"]
    deleted = client.delete(
        "/api/images",
        json={"path": path, "confirm": True},
        headers={"X-CSRF-Token": client.get("/api/state").get_json()["csrf"]},
    ).get_json()
    assert deleted["trashed"] is True

    trash = client.get("/api/trash").get_json()
    assert trash["count"] == 1
    restored = post("/api/trash/restore", {"ids": [deleted["trash_id"]]}).get_json()
    assert restored["restored"]
    assert client.get("/api/trash").get_json()["count"] == 0


def test_edition_du_titre(client, csrf):
    data = client.get("/api/images?page_size=50").get_json()
    path = data["images"][0]["path"]
    response = client.patch(
        "/api/images", json={"path": path, "title": "Nouveau titre"}, headers={"X-CSRF-Token": csrf}
    )
    assert response.status_code == 200
    apres = client.get("/api/images?page_size=50").get_json()
    assert any(item["title"] == "Nouveau titre" for item in apres["images"])


def test_renommage_de_selection(client, post):
    data = client.get("/api/images?folder=chats&page_size=50").get_json()
    paths = [item["path"] for item in data["images"]]
    result = post("/api/rename-selection", {"paths": paths, "base": "serie"}).get_json()
    assert result["renamed"] == len(paths)
    assert all("serie-" in name for name in result["files"])


def test_doublons_et_rangement_inbox(client, post, library_dir):
    from conftest import make_image

    make_image(library_dir / "inbox" / "01_chat_800x600.jpg")
    plan = client.get("/api/inbox/plan").get_json()
    assert plan["files"] == 1
    result = post("/api/inbox/tidy", {}).get_json()
    assert result["moved"] == 1
    assert (library_dir / "inbox/chat/01_chat_800x600.jpg").is_file()


def test_feedback_modifie_les_poids(client, post):
    client.delete("/api/feedback", headers={"X-CSRF-Token": client.get("/api/state").get_json()["csrf"]})
    result = post("/api/feedback", {"provider": "Yandex Images", "verdict": "up"}).get_json()
    assert result["delta"] > 0
    weights = client.get("/api/feedback").get_json()["weights"]
    assert weights["Yandex Images"] > 1.0 or weights["Yandex Images"] == 1.0


def test_endpoints_inconnus_et_erreurs(client):
    assert client.get("/api/inconnu").status_code == 404
    assert client.get("/api/images?folder=absent").status_code == 400
    assert client.get("/api/trash/restore").status_code == 405


def test_journal_des_jobs_recharge_apres_redemarrage(tmp_path, library_dir):
    from webui.jobs import JobManager

    journal = tmp_path / "jobs"
    manager = JobManager(journal_dir=journal)
    payload = {
        "id": "abc123",
        "request": "chat",
        "folder": "chats",
        "output_dir": str(library_dir / "chats"),
        "limit": 2,
        "source": "yandex",
        "orientation": "any",
        "min_side": 700,
        "created_at": 1.0,
    }
    (journal / "abc123.json").write_text(json.dumps(payload), encoding="utf-8")

    reloaded = JobManager(journal_dir=journal)
    items = reloaded.load_interrupted()
    assert items and items[0]["status"] == "interrupted"
    assert reloaded.interrupted()[0]["id"] == "abc123"


def test_soumission_d_un_job(monkeypatch, tmp_path):
    """Un job doit pouvoir demarrer sans erreur interne (regression)."""
    import time as _time

    from webui import jobs as jobs_module
    from webui.jobs import JobManager

    monkeypatch.setattr(
        jobs_module,
        "run_download",
        lambda *a, **k: {"ok": True, "count": 0, "files": [], "images": [], "log": []},
    )
    manager = JobManager(journal_dir=tmp_path / "jobs")
    job = manager.submit(
        request="chat",
        folder="chats",
        output_dir=str(tmp_path),
        limit=1,
        source="yandex",
        orientation="any",
        min_side=0,
    )
    assert job["status"] in {"queued", "running"}
    for _ in range(40):
        _time.sleep(0.05)
        status = manager.get(job["id"])["status"]
        if status in {"done", "error"}:
            break
    assert manager.get(job["id"])["status"] == "done"
    assert not (tmp_path / "jobs" / f"{job['id']}.json").exists()
