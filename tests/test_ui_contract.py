from __future__ import annotations

"""Contrat entre l'interface et le serveur.

Ces tests attrapent les erreurs qui ne se voient qu'au navigateur :
identifiant HTML absent, route appelee mais inexistante, source proposee
mais inconnue du backend, javascript qui ne compile pas.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from imagefinder.service import ALLOWED_SOURCES

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC = BASE_DIR / "webui" / "static" / "app.js"
TEMPLATE = BASE_DIR / "webui" / "templates" / "index.html"

# Elements crees par app.js a l'execution (pas dans le HTML de depart).
DYNAMIC_IDS = {
    "toasts",  # conteneur de notifications construit a la volee
    "virtualSentinel",  # sentinelle du defilement infini
}


def _js() -> str:
    return STATIC.read_text(encoding="utf-8")


def _html() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def test_javascript_compile():
    node = shutil.which("node")
    if not node:
        pytest.skip("node absent : verification de syntaxe impossible")
    result = subprocess.run(
        [node, "--check", str(STATIC)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_identifiants_utilises_existent_dans_le_html():
    """Chaque $("#x") du script doit exister dans le modele."""
    html = _html()
    present = set(re.findall(r'id="([^"]+)"', html))
    used = set(re.findall(r'\$\("#([A-Za-z0-9_-]+)"\)', _js()))
    missing = sorted(used - present - DYNAMIC_IDS)
    assert not missing, f"identifiants absents du HTML : {missing}"


def test_routes_appelees_par_le_script_existent(app):
    """Chaque /api/... du script doit correspondre a une route Flask."""
    rules = []
    for rule in app.url_map.iter_rules():
        rules.append(str(rule))

    def known(path: str) -> bool:
        for rule in rules:
            pattern = re.sub(r"<[^>]+>", "[^/]+", rule).rstrip("/")
            if re.fullmatch(pattern, path.rstrip("/")):
                return True
        return False

    candidates = set(re.findall(r'["`](/api/[A-Za-z0-9_/-]*)', _js()))
    unknown = sorted(
        path for path in candidates if not known(path.replace("${", "").split("?")[0])
    )
    assert not unknown, f"routes inconnues du serveur : {unknown}"


def test_sources_de_la_liste_deroulante_connues_du_backend():
    html = _html()
    block = html.split('id="sourceList"', 1)[1].split("</div>", 1)[0]
    offered = set(re.findall(r'type="checkbox" value="([a-z0-9]+)"', block))
    assert offered, "aucune source dans la liste deroulante"
    unknown = sorted(offered - set(ALLOWED_SOURCES))
    assert not unknown, f"sources proposees mais inconnues : {unknown}"


def test_actions_des_dossiers_ont_un_gestionnaire():
    """Chaque bouton de dossier rendu par le script est traite au clic."""
    script = _js()
    buttons = set(
        re.findall(r'class="(folder-[a-z]+)" type="button"', script)
    )
    assert buttons, "aucun bouton de dossier rendu"
    for name in sorted(buttons):
        assert f'closest(".{name}")' in script, f"pas de gestionnaire pour .{name}"


def test_champs_de_cles_videos():
    """Sans champ dedie, aucune source video payante ne peut etre activee."""
    html = TEMPLATE.read_text(encoding="utf-8")
    for identifiant in ("videosKeysField", "pexelsKey", "pixabayKey", "pexelsKeySave"):
        assert identifiant in html, identifiant
    script = STATIC.read_text(encoding="utf-8")
    assert "/api/config/api-key" in script
