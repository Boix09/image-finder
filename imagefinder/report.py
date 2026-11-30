from __future__ import annotations

import html
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .downloader import Downloaded


def _dimensions(item: Downloaded) -> tuple[int, int]:
    if item.quality:
        return item.quality.width, item.quality.height
    return item.width, item.height


def _load_existing_manifest(output_dir: Path) -> dict:
    manifest = output_dir / "manifest.json"
    if not manifest.is_file():
        return {}
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_manifest(
    output_dir: Path,
    query: str,
    request_text: str,
    source: str,
    selected: list[Downloaded],
    downloads: list[Downloaded],
) -> list[dict]:
    """Ecrit (ou met a jour) le manifest sans effacer les recherches precedentes.

    Renvoie la liste complete des entrees presentes dans le dossier.
    """
    previous = _load_existing_manifest(output_dir)
    existing_images = previous.get("images")
    merged: list[dict] = []
    known: set[str] = set()

    # Entrees deja presentes, conservees seulement si le fichier existe encore
    if isinstance(existing_images, list):
        for entry in existing_images:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("file") or "")
            if not name or name in known:
                continue
            if not (output_dir / name).is_file():
                continue
            merged.append(entry)
            known.add(name)

    for item in selected:
        candidate = item.candidate
        width, height = _dimensions(item)
        name = item.path.name if item.path else ""
        if not name:
            continue
        entry = {
            "file": name,
            "title": candidate.title,
            "provider": candidate.provider,
            "page_url": candidate.source_page,
            "image_url": item.used_url,
            "original_image_url": candidate.image_url,
            "thumbnail_used": item.used_thumbnail,
            "width": width,
            "height": height,
            "bytes": item.bytes,
            "score": round(item.final_score, 4),
            "metadata_score": round(candidate.meta_score, 4),
            "resolution_score": round(item.resolution_score, 4),
            "quality": asdict(item.quality) if item.quality else None,
            "license": candidate.license,
            "license_url": candidate.license_url,
            "creator": candidate.creator,
        }
        if name in known:
            merged = [entry if str(e.get("file")) == name else e for e in merged]
            continue
        merged.append(entry)
        known.add(name)

    errors = [
        {
            "url": item.candidate.image_url,
            "title": item.candidate.title,
            "provider": item.candidate.provider,
            "error": item.error,
        }
        for item in downloads
        if item.error
    ]
    previous_errors = previous.get("errors")
    if isinstance(previous_errors, list):
        errors = list(previous_errors) + errors

    now = datetime.now(timezone.utc).isoformat()
    payload = dict(previous)
    payload.update(
        {
            "version": 2,
            "query": query,
            "request": request_text,
            "source": source,
            "generated_at": previous.get("generated_at") or now,
            "updated_at": now,
            "count": len(merged),
            "images": merged,
            "errors": errors[:100],
        }
    )
    # Score global du dossier = moyenne des scores des images (utile pour le tri)
    if merged:
        scores = [float(entry.get("score") or 0) for entry in merged]
        payload["average_score"] = round(sum(scores) / len(scores), 4)

    (output_dir / "manifest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return merged


def write_gallery(
    output_dir: Path,
    query: str,
    selected: list[Downloaded] | None = None,
) -> None:
    """Regenere index.html a partir du manifest (toutes les images du dossier)."""
    entries = _load_existing_manifest(output_dir).get("images")
    cards_source: list[dict] = []

    if isinstance(entries, list) and entries:
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("file") or "")
            if name and (output_dir / name).is_file():
                cards_source.append(entry)

    if not cards_source:
        # Repli : aucune liste exploitable, on rend la selection courante
        for item in selected or []:
            if not item.path or not item.path.is_file():
                continue
            width, height = _dimensions(item)
            cards_source.append(
                {
                    "file": item.path.name,
                    "title": item.candidate.title,
                    "provider": item.candidate.provider,
                    "page_url": item.candidate.source_page,
                    "image_url": item.used_url,
                    "width": width,
                    "height": height,
                    "license": item.candidate.license,
                    "license_url": item.candidate.license_url,
                    "creator": item.candidate.creator,
                }
            )

    cards = []
    for rank, entry in enumerate(cards_source, 1):
        name = str(entry.get("file") or "")
        width = int(entry.get("width") or 0)
        height = int(entry.get("height") or 0)
        title = str(entry.get("title") or name or "Sans titre")
        provider = str(entry.get("provider") or "")
        dimensions = f"{width} x {height}" if width and height else "dimensions inconnues"
        source_url = str(entry.get("page_url") or entry.get("image_url") or "")
        license_name = str(entry.get("license") or "inconnue")
        license_url = str(entry.get("license_url") or "")
        license_text = html.escape(license_name)
        if license_url:
            license_text = (
                f'<a href="{html.escape(license_url, quote=True)}" '
                f'target="_blank" rel="noopener noreferrer">{license_text}</a>'
            )
        creator = str(entry.get("creator") or "")
        creator_html = f"<br>Par {html.escape(creator)}" if creator else ""
        source_html = (
            f'<a href="{html.escape(source_url, quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">Page source</a>'
            if source_url
            else ""
        )
        cards.append(f"""
        <figure>
          <a href="{html.escape(name, quote=True)}" target="_blank">
            <img src="{html.escape(name, quote=True)}" alt="{html.escape(title, quote=True)}" loading="lazy">
          </a>
          <figcaption>
            <strong>{rank}. {html.escape(title)}</strong><br>
            {dimensions} - {html.escape(provider)}<br>
            Licence : {license_text}{creator_html}<br>
            {source_html}
          </figcaption>
        </figure>""")

    document = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Images - {html.escape(query)}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; background: #f4f4f5; color: #18181b; }}
  h1 {{ font-size: 1.4rem; }}
  .warning {{ background: #fef3c7; padding: 10px 14px; border-radius: 8px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }}
  figure {{ margin: 0; background: white; border-radius: 10px; overflow: hidden; box-shadow: 0 1px 4px #0002; }}
  img {{ width: 100%; height: 220px; object-fit: cover; display: block; }}
  figcaption {{ padding: 10px 12px; font-size: 0.82rem; line-height: 1.45; }}
  a {{ color: #1d4ed8; }}
</style>
</head>
<body>
<h1>Images pour « {html.escape(query)} » ({len(cards_source)})</h1>
<p class="warning">Images trouvees sur Internet. Verifiez la licence et les droits avant toute reutilisation.</p>
<div class="grid">{''.join(cards)}
</div>
</body>
</html>
"""
    (output_dir / "index.html").write_text(document, encoding="utf-8")
