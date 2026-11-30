#!/usr/bin/env python3
"""Rangement de l'inbox : deplace les images posees a plat dans inbox/ vers
un sous-dossier par sujet, en deduisant le sujet du nom de fichier.

Exemple : inbox/03_carte-de-voeux_1080x1080.jpg  ->  inbox/carte-de-voeux/

Utilisation :
  python trier_inbox.py            # simulation (rien n'est deplace)
  python trier_inbox.py --apply    # deplace reellement les fichiers
  python trier_inbox.py --root D:/images --inbox inbox --apply

Le script ne supprime jamais rien : il deplace des images et met a jour les
manifest.json / index.html concernes.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from imagefinder.fileutil import IMAGE_EXTENSIONS, unique_path  # noqa: E402
from imagefinder.quality import PIL_AVAILABLE  # noqa: E402
from imagefinder.report import write_gallery  # noqa: E402
from webui.config import WebConfig  # noqa: E402
from webui.library import Library  # noqa: E402

NAME_PATTERN = re.compile(
    r"^(?P<rank>\d{1,3})[_\-\s](?P<slug>.+?)[_\-\s]\d+\s*[xX]\s*\d+(?:[_\-\s]\d+)?$"
)
INBOX_ARTIFACTS = ("manifest.json", "index.html")


def _slug(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return text[:80] or "images"


def _subject_from_name(stem: str) -> str:
    match = NAME_PATTERN.match(stem)
    raw = match.group("slug") if match else None
    if not raw:
        # repli : retire le prefixe numerique et un eventuel suffixe de dimensions
        raw = re.sub(r"^\d{1,3}[_\-\s]+", "", stem)
        raw = re.sub(r"[_\-\s]\d+\s*[xX]\s*\d+.*$", "", raw)
    return _slug(raw) if raw.strip() else ""


def _image_files(directory: Path) -> list[Path]:
    try:
        entries = list(directory.iterdir())
    except OSError:
        return []
    return sorted(
        entry
        for entry in entries
        if entry.is_file()
        and entry.suffix.lower() in IMAGE_EXTENSIONS
        and not entry.name.startswith(".")
    )


def _entry_from_manifest(manifest: dict, filename: str) -> dict:
    images = manifest.get("images")
    if isinstance(images, list):
        for item in images:
            if isinstance(item, dict) and str(item.get("file")) == filename:
                return dict(item)
    return {}


def _probe_size(path: Path) -> tuple[int, int]:
    if not PIL_AVAILABLE:
        return 0, 0
    try:
        from PIL import Image

        with Image.open(path) as image:
            return image.size
    except Exception:
        return 0, 0


def _read_manifest(directory: Path) -> dict:
    manifest_file = directory / "manifest.json"
    if not manifest_file.is_file():
        return {}
    try:
        payload = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(
        description="Range les images posees a plat dans inbox/ en sous-dossiers par sujet."
    )
    parser.add_argument("--root", help="racine de la bibliotheque (defaut : web_config.json)")
    parser.add_argument("--inbox", help="nom du dossier inbox (defaut : web_config.json)")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="deplace reellement les fichiers (sinon simulation)",
    )
    parser.add_argument(
        "--config", help="fichier de configuration (defaut : web_config.json)"
    )
    args = parser.parse_args(argv)

    try:
        config = WebConfig(args.config, root=args.root)
    except Exception as exc:
        print(f"Erreur de configuration : {exc}")
        return 1

    library = Library(config)
    inbox_name = (args.inbox or config.inbox_folder or "inbox").strip()
    inbox = library.root / inbox_name
    if not inbox.is_dir():
        print(f"Aucun dossier inbox : {inbox}")
        return 1

    files = _image_files(inbox)
    if not files:
        print(f"Aucune image a plat dans {inbox} (les sous-dossiers ne sont pas touches).")
        return 0

    manifest = _read_manifest(inbox)
    groups: dict[str, list[Path]] = {}
    unclassified: list[Path] = []
    for path in files:
        subject = _subject_from_name(path.stem)
        if not subject:
            unclassified.append(path)
            continue
        groups.setdefault(subject, []).append(path)

    print(f"Bibliotheque : {library.root}")
    print(f"Inbox        : {inbox}")
    print(f"Images a plat: {len(files)}")
    print()
    for subject in sorted(groups):
        target = inbox / subject
        existing = " (dossier existant)" if target.is_dir() else ""
        print(f"  {subject:30} {len(groups[subject]):>3} image(s) -> {target.name}/{existing}")
    if unclassified:
        print(f"  {'(sans sujet reconnu)':30} {len(unclassified):>3} fichier(s) laisse(s) en place")

    if not args.apply:
        print("\nSimulation uniquement. Relancez avec --apply pour deplacer les fichiers.")
        return 0

    moved_total = 0
    for subject, paths in sorted(groups.items()):
        target_dir = inbox / subject
        target_dir.mkdir(parents=True, exist_ok=True)
        entries: list[dict] = []
        for source in paths:
            destination = unique_path(target_dir, source.name)
            meta = _entry_from_manifest(manifest, source.name)
            shutil.move(str(source), str(destination))
            library._drop_manifest_entry(inbox, source.name)

            width = int(meta.get("width") or 0)
            height = int(meta.get("height") or 0)
            if not width or not height:
                width, height = _probe_size(destination)
            entry = dict(meta) if meta else {}
            entry.update(
                {
                    "file": destination.name,
                    "title": entry.get("title") or source.stem,
                    "provider": entry.get("provider") or "",
                    "page_url": entry.get("page_url") or "",
                    "width": width,
                    "height": height,
                    "sorted_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            entries.append(entry)
            moved_total += 1

        library._merge_manifest(target_dir, "inbox", entries)
        write_gallery(target_dir, subject)
        print(f"  {subject}: {len(paths)} image(s) deplacee(s)")

    # Regenerer la galerie de l'inbox avec ce qui reste
    remaining = _image_files(inbox)
    if remaining:
        write_gallery(inbox, inbox_name)
    elif (inbox / "index.html").is_file():
        try:
            (inbox / "index.html").unlink()
        except OSError:
            pass

    library._invalidate()
    print(f"\nTermine : {moved_total} image(s) rangee(s) dans {len(groups)} sous-dossier(s).")
    if unclassified:
        print(f"{len(unclassified)} fichier(s) non reconnu(s) laisse(s) dans {inbox.name}/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
