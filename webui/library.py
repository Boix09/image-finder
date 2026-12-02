from __future__ import annotations

"""Lecture, organisation et suppression securisee des images de la bibliotheque."""

import json
import os
import re
import secrets
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from imagefinder.fileutil import IMAGE_EXTENSIONS, slugify, unique_path
from imagefinder.quality import PIL_AVAILABLE
from imagefinder.textutil import fold

EXCLUDED_DIRS = {
    "__pycache__",
    "node_modules",
    ".git",
    ".webcache",
    ".trash",
    ".staging",
}

FORBIDDEN_CHARS = set('<>:"/\\|?*')


class LibraryError(Exception):
    """Erreur lisible par l'utilisateur (chemin invalide, dossier absent...)."""


class Library:
    def __init__(self, config) -> None:
        self.config = config
        self._dimensions: dict[str, tuple[int, int, int, int]] = {}
        self._dimension_lock = threading.Lock()
        self._folders_cache: tuple[float, list[dict]] | None = None
        self._summary_cache: tuple[float, dict] | None = None
        self._images_cache: dict[str, tuple[float, list[dict]]] = {}

    @property
    def root(self) -> Path:
        return Path(self.config.root)

    def _root_mtime(self) -> float:
        try:
            return self.root.stat().st_mtime
        except OSError:
            return 0.0

    def _folder_mtime(self, folder: str) -> float:
        try:
            return (self.root / folder).stat().st_mtime
        except OSError:
            return 0.0

    def _invalidate(self) -> None:
        """Invalide les caches de niveau racine (appelé après modification)."""
        self._folders_cache = None
        self._summary_cache = None
        self._images_cache.clear()

    def relative(self, path: Path) -> str:
        try:
            return path.resolve(strict=False).relative_to(self.root).as_posix()
        except ValueError as exc:
            raise LibraryError("chemin hors de la bibliotheque") from exc

    def _visible_parts(self, path: Path) -> tuple[str, ...]:
        try:
            parts = path.relative_to(self.root).parts
        except ValueError as exc:
            raise LibraryError("chemin hors de la bibliotheque") from exc
        if any(part.startswith(".") or part in EXCLUDED_DIRS for part in parts):
            raise LibraryError("ce fichier est protege")
        return parts

    def resolve(self, relative: str | Path, *, must_exist: bool = False) -> Path:
        text = str(relative or "").replace("\\", "/").strip()
        if "\x00" in text:
            raise LibraryError("chemin invalide")
        target = (self.root / text).resolve(strict=False)
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise LibraryError("chemin hors de la bibliotheque") from exc
        if must_exist and not target.exists():
            raise LibraryError(f"introuvable : {text or '.'}")
        return target

    def validate_folder_name(self, name: str) -> str:
        cleaned = str(name or "").strip().strip(" .")
        if not cleaned:
            raise LibraryError("indiquez un nom de dossier")
        if cleaned in {".", ".."} or cleaned.startswith("."):
            raise LibraryError("ce nom de dossier est reserve")
        if any(char in FORBIDDEN_CHARS for char in cleaned):
            raise LibraryError('les caracteres / \\ : * ? " < > | sont interdits')
        if any(ord(char) < 32 for char in cleaned):
            raise LibraryError("le nom contient des caracteres invalides")
        if len(cleaned) > 80:
            raise LibraryError("le nom du dossier est trop long (80 caracteres max)")
        return cleaned

    def ensure_folder(self, name: str) -> Path:
        folder = self.validate_folder_name(name)
        target = self.root / folder
        if target.exists() and not target.is_dir():
            raise LibraryError(f"« {folder} » existe deja mais n'est pas un dossier")
        target.mkdir(parents=True, exist_ok=True)
        self._invalidate()
        return target

    def create_folder(self, name: str) -> str:
        folder = self.validate_folder_name(name)
        target = self.root / folder
        if target.exists():
            raise LibraryError(f"le dossier « {folder} » existe deja")
        target.mkdir(parents=True)
        self._invalidate()
        return folder

    def rename_folder(self, old_name: str, new_name: str) -> str:
        old_folder = self.validate_folder_name(old_name)
        new_folder = self.validate_folder_name(new_name)
        old_target = self.root / old_folder
        new_target = self.root / new_folder
        if not old_target.is_dir():
            raise LibraryError(f"dossier introuvable : « {old_folder} »")
        if new_target.exists():
            raise LibraryError(f"le dossier « {new_folder} » existe deja")
        old_target.rename(new_target)
        self._invalidate()
        return new_folder

    def _walk(self, base: Path):
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [
                name
                for name in dirnames
                if not name.startswith(".") and name not in EXCLUDED_DIRS
            ]
            yield Path(dirpath), filenames

    def _scan(self, base: Path) -> tuple[int, int, int, str]:
        count = 0
        total = 0
        latest = 0
        cover = ""
        for directory, filenames in self._walk(base):
            for name in filenames:
                if Path(name).suffix.lower() not in IMAGE_EXTENSIONS:
                    continue
                path = directory / name
                try:
                    stat = path.stat()
                except OSError:
                    continue
                count += 1
                total += stat.st_size
                if stat.st_mtime > latest:
                    latest = stat.st_mtime
                    cover = self.relative(path)
        return count, total, int(latest), cover

    def folders(self) -> list[dict]:
        if not self.root.is_dir():
            return []
        mtime = self._root_mtime()
        if self._folders_cache and self._folders_cache[0] == mtime:
            return self._folders_cache[1]
        result = []
        try:
            entries = sorted(self.root.iterdir(), key=lambda item: item.name.casefold())
        except OSError:
            return []
        for entry in entries:
            if not entry.is_dir():
                continue
            if entry.name.startswith(".") or entry.name in EXCLUDED_DIRS:
                continue
            count, total, updated, cover = self._scan(entry)
            result.append(
                {
                    "name": entry.name,
                    "path": entry.name,
                    "count": count,
                    "bytes": total,
                    "updated": updated,
                    "cover": cover,
                    "query": self._folder_query(entry),
                }
            )
        self._folders_cache = (mtime, result)
        return result

    def _folder_query(self, directory: Path) -> str:
        """Requete d'origine d'un dossier (lue dans son manifest.json)."""
        manifest = directory / "manifest.json"
        if not manifest.is_file():
            return ""
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        if isinstance(payload, dict):
            query = payload.get("query")
            if isinstance(query, str):
                return query.strip()
        return ""

    def summary(self) -> dict:
        mtime = self._root_mtime()
        if self._summary_cache and self._summary_cache[0] == mtime:
            return self._summary_cache[1]
        folders = self.folders()
        images = sum(item["count"] for item in folders)
        total_bytes = sum(item["bytes"] for item in folders)
        try:
            root_entries = list(self.root.iterdir())
        except OSError:
            root_entries = []
        for entry in root_entries:
            if not entry.is_file() or entry.name.startswith("."):
                continue
            if entry.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            try:
                total_bytes += entry.stat().st_size
            except OSError:
                continue
            images += 1
        payload = {"folders": folders, "images": images, "bytes": total_bytes}
        self._summary_cache = (mtime, payload)
        return payload

    def _manifest_map(self, directory: Path, cache: dict[Path, dict]) -> dict:
        if directory in cache:
            return cache[directory]
        mapping: dict = {}
        manifest = directory / "manifest.json"
        if manifest.is_file():
            try:
                payload = json.loads(manifest.read_text(encoding="utf-8"))
                images = payload.get("images") if isinstance(payload, dict) else None
                if isinstance(images, list):
                    for item in images:
                        if isinstance(item, dict) and item.get("file"):
                            mapping[str(item["file"])] = item
            except (OSError, ValueError):
                mapping = {}
        cache[directory] = mapping
        return mapping

    def _probe_dimensions(self, path: Path, stat: os.stat_result) -> tuple[int, int]:
        if not PIL_AVAILABLE:
            return 0, 0
        key = str(path)
        with self._dimension_lock:
            cached = self._dimensions.get(key)
            if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
                return cached[2], cached[3]
        width = height = 0
        try:
            from PIL import Image

            with Image.open(path) as image:
                width, height = image.size
        except Exception:
            width = height = 0
        with self._dimension_lock:
            if len(self._dimensions) > 10_000:
                self._dimensions.clear()
            self._dimensions[key] = (stat.st_mtime_ns, stat.st_size, width, height)
        return width, height

    def images(
        self,
        folder: str = "",
        page: int | None = None,
        page_size: int | None = None,
        query: str = "",
        sort: str = "recent",
    ) -> list[dict]:
        base = self.root if not folder else self.resolve(folder)
        if not base.is_dir():
            raise LibraryError(f"dossier introuvable : {folder}")

        cache_key = folder or "__root__"
        mtime = self._folder_mtime(cache_key) if cache_key != "__root__" else self._root_mtime()
        cached = self._images_cache.get(cache_key)
        if cached and cached[0] == mtime:
            result = cached[1]
        else:
            manifest_cache: dict[Path, dict] = {}
            result = []
            for directory, filenames in self._walk(base):
                manifest = self._manifest_map(directory, manifest_cache)
                for name in filenames:
                    suffix = Path(name).suffix.lower()
                    if suffix not in IMAGE_EXTENSIONS:
                        continue
                    path = directory / name
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    meta = manifest.get(name, {})
                    width = int(meta.get("width") or 0)
                    height = int(meta.get("height") or 0)
                    if not width or not height:
                        width, height = self._probe_dimensions(path, stat)
                    relative = self.relative(path)
                    parts = relative.split("/")
                    result.append(
                        {
                            "path": relative,
                            "name": name,
                            "folder": parts[0] if len(parts) > 1 else "",
                            "size": stat.st_size,
                            "mtime": int(stat.st_mtime),
                            "width": width,
                            "height": height,
                            "title": str(meta.get("title") or Path(name).stem),
                            "provider": str(meta.get("provider") or ""),
                            "source_url": str(meta.get("page_url") or ""),
                            "license": str(meta.get("license") or ""),
                            "creator": str(meta.get("creator") or ""),
                            "score": meta.get("score"),
                        }
                    )
            result.sort(key=lambda item: (item["mtime"], item["name"].casefold()), reverse=True)
            self._images_cache[cache_key] = (mtime, result)

        # Filtre et tri appliques a la liste complete (pas seulement a la page
        # affichee), pour que le champ de filtre cherche dans toute la bibliotheque.
        selected = result
        needle = (query or "").strip()
        if needle:
            folded = fold(needle)
            selected = [
                item
                for item in result
                if folded
                in fold(f"{item['title']} {item['name']} {item['folder']}")
            ]

        if sort == "name":
            selected = sorted(
                selected,
                key=lambda item: str(item["title"] or item["name"]).casefold(),
            )
        elif sort == "size":
            selected = sorted(selected, key=lambda item: item["size"], reverse=True)
        elif sort == "oldest":
            selected = sorted(selected, key=lambda item: item["mtime"])
        # "recent" : deja trie par date decroissante

        if page is not None and page_size is not None:
            start = max(0, page - 1) * page_size
            end = start + page_size
            return selected[start:end]
        return selected

    def images_count(self, folder: str = "", query: str = "") -> int:
        base = self.root if not folder else self.resolve(folder)
        if not base.is_dir():
            raise LibraryError(f"dossier introuvable : {folder}")
        return len(self.images(folder, query=query))

    def cache_stats(self) -> dict:
        """Retourne la taille du cache de miniatures."""
        from .thumbs import _cache_dir
        cache_dir = _cache_dir()
        total = 0
        count = 0
        try:
            entries = list(cache_dir.rglob("*"))
        except Exception:
            entries = []
        for path in entries:
            try:
                if not path.is_file():
                    continue
                try:
                    total += path.stat().st_size
                    count += 1
                except Exception:
                    continue
            except Exception:
                continue
        return {"count": count, "bytes": total, "path": str(cache_dir)}

    def cache_clear(self) -> dict:
        """Vide le cache de miniatures."""
        from .thumbs import _cache_dir
        cache_dir = _cache_dir()
        freed = 0
        count = 0
        try:
            entries = list(cache_dir.rglob("*"))
        except Exception:
            entries = []
        for path in entries:
            try:
                if not path.is_file():
                    continue
                try:
                    freed += path.stat().st_size
                except Exception:
                    pass
                try:
                    path.unlink()
                    count += 1
                except Exception:
                    continue
            except Exception:
                continue
        # Nettoyage des dossiers vides laisses derriere
        try:
            for dirpath in sorted(
                [p for p in cache_dir.rglob("*") if p.is_dir()],
                key=lambda p: len(p.parts),
                reverse=True,
            ):
                try:
                    dirpath.rmdir()
                except Exception:
                    continue
        except Exception:
            pass
        return {"freed": freed, "count": count, "path": str(cache_dir)}

    def image_path(self, relative: str) -> Path:
        path = self.resolve(relative, must_exist=True)
        self._visible_parts(path)
        if not path.is_file():
            raise LibraryError("cette image n'existe pas")
        if path.suffix.lower() not in IMAGE_EXTENSIONS:
            raise LibraryError("ce fichier n'est pas une image")
        return path

    def _drop_manifest_entry(self, directory: Path, filename: str) -> None:
        manifest = directory / "manifest.json"
        if not manifest.is_file():
            return
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("images"), list):
            return
        images = payload["images"]
        kept = [
            item
            for item in images
            if not (isinstance(item, dict) and str(item.get("file")) == filename)
        ]
        if len(kept) == len(images):
            return
        payload["images"] = kept
        payload["count"] = len(kept)
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()
        try:
            manifest.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    # ------------------------------------------------------------------
    # Corbeille : les suppressions passent par .trash/ et sont restaurables
    # ------------------------------------------------------------------

    @property
    def trash_root(self) -> Path:
        return self.root / ".trash"

    def _trash_write_entry(self, entry_id: str, payload: dict) -> None:
        try:
            self.trash_root.mkdir(parents=True, exist_ok=True)
            (self.trash_root / f"{entry_id}.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    def _trash_read_entries(self) -> list[dict]:
        directory = self.trash_root
        if not directory.is_dir():
            return []
        entries: list[dict] = []
        for meta in directory.glob("*.json"):
            try:
                payload = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(payload, dict) and payload.get("id"):
                entries.append(payload)
        entries.sort(key=lambda item: item.get("deleted_at", 0), reverse=True)
        return entries

    def _trash_entry(self, entry_id: str) -> dict:
        for entry in self._trash_read_entries():
            if entry.get("id") == entry_id:
                return entry
        raise LibraryError("element introuvable dans la corbeille")

    def purge_trash(self, days: int = 7) -> int:
        """Supprime definitivement les elements de la corbeille plus vieux que `days`."""
        if days < 0:
            return 0
        limit = time.time() - days * 86400
        removed = 0
        for entry in self._trash_read_entries():
            if float(entry.get("deleted_at") or 0) > limit:
                continue
            try:
                self._trash_delete_files(entry, "id")
                removed += 1
            except OSError:
                continue
        return removed

    def _trash_delete_files(self, entry: dict, key: str) -> None:
        payload = self.trash_root / str(entry[key])
        if payload.is_dir():
            shutil.rmtree(payload, ignore_errors=True)
        elif payload.is_file():
            try:
                payload.unlink()
            except OSError:
                pass
        meta = self.trash_root / f"{entry[key]}.json"
        try:
            meta.unlink(missing_ok=True)
        except OSError:
            pass

    def move_to_trash(self, path: Path, *, kind: str, extra: dict | None = None) -> str:
        """Deplace un fichier ou un dossier vers .trash/ et renvoie l'identifiant."""
        relative = self.relative(path)
        entry_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(3)
        self.trash_root.mkdir(parents=True, exist_ok=True)
        target = self.trash_root / entry_id
        size = 0
        images = 0
        if path.is_dir():
            images, size, _mtime, _cover = self._scan(path)
        else:
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            images = 1
        shutil.move(str(path), str(target))
        payload = {
            "id": entry_id,
            "name": path.name,
            "kind": kind,
            "origin": relative,
            "deleted_at": time.time(),
            "deleted_at_iso": datetime.now(timezone.utc).isoformat(),
            "bytes": size,
            "images": images,
        }
        if extra:
            payload.update(extra)
        self._trash_write_entry(entry_id, payload)
        return entry_id

    def _entry_from_manifest(self, directory: Path, filename: str) -> dict:
        manifest = directory / "manifest.json"
        if not manifest.is_file():
            return {}
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        images = payload.get("images") if isinstance(payload, dict) else None
        if isinstance(images, list):
            for item in images:
                if isinstance(item, dict) and str(item.get("file")) == filename:
                    return dict(item)
        return {}

    def delete_image(self, relative: str) -> dict:
        path = self.image_path(relative)
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        # L'entree de manifest est conservee dans la corbeille pour la restauration
        entry = self._entry_from_manifest(path.parent, path.name)
        entry_id = self.move_to_trash(path, kind="image", extra={"manifest": entry})
        self._drop_manifest_entry(path.parent, path.name)
        with self._dimension_lock:
            self._dimensions.pop(str(path), None)
        self._invalidate()
        return {
            "freed": size,
            "path": relative,
            "trash_id": entry_id,
            "trashed": True,
        }

    def delete_folder(self, relative: str) -> dict:
        path = self.resolve(relative, must_exist=True)
        if path == self.root:
            raise LibraryError("impossible de supprimer la racine de la bibliotheque")
        if not path.is_dir():
            raise LibraryError("ce dossier n'existe pas")
        self._visible_parts(path)
        count, total, _, _ = self._scan(path)
        entry_id = self.move_to_trash(path, kind="folder")
        self._invalidate()
        return {
            "images": count,
            "freed": total,
            "path": relative,
            "trash_id": entry_id,
            "trashed": True,
        }


    # ------------------------------------------------------------------
    # Doublons visuels, titres, renommage, rangement de l'inbox
    # ------------------------------------------------------------------

    # ── cache des empreintes perceptuelles ───────────────────────────
    def _fichier_empreintes(self) -> Path:
        """Cache sur disque : evite 6 s de calcul a chaque demarrage."""
        base = Path(self.config.path).parent / ".state"
        return base / "empreintes.json"

    def _charger_empreintes(self) -> dict:
        cache = getattr(self, "_empreintes", None)
        if cache is not None:
            return cache
        cache = {}
        try:
            import json

            donnees = json.loads(self._fichier_empreintes().read_text(encoding="utf-8"))
            if isinstance(donnees, dict):
                for chemin, valeur in donnees.items():
                    if isinstance(valeur, list) and len(valeur) == 3:
                        cache[chemin] = (valeur[0], valeur[1], valeur[2])
        except (OSError, ValueError):
            cache = {}
        self._empreintes = cache
        return cache

    def _sauver_empreintes(self, cache: dict) -> None:
        try:
            import json

            chemin = self._fichier_empreintes()
            chemin.parent.mkdir(parents=True, exist_ok=True)
            donnees = {
                cle: [valeur[0], valeur[1], valeur[2]]
                for cle, valeur in cache.items()
                if valeur[2] is not None
            }
            temporaire = chemin.with_suffix(".tmp")
            temporaire.write_text(
                json.dumps(donnees, ensure_ascii=False), encoding="utf-8"
            )
            os.replace(temporaire, chemin)
        except OSError:
            pass

    def find_duplicates(self, max_distance: int = 4, limit: int = 60) -> dict:
        """Regroupe les images visuellement identiques (empreinte perceptuelle)."""
        from concurrent.futures import ThreadPoolExecutor

        from imagefinder.quality import hamming, perceptual_hash

        images = self.images("")
        cache = self._charger_empreintes()

        def empreinte(item: dict) -> tuple[dict, int | None]:
            """Empreinte perceptuelle, memoisee sur (mtime, taille).

            Sans ce cache, chaque appel recalculait les 259 empreintes : 15 s
            d'attente a chaque ouverture de la page des doublons.
            """
            chemin = self.root / item["path"]
            try:
                stat = chemin.stat()
            except OSError:
                return item, None
            connu = cache.get(item["path"])
            if connu and connu[0] == stat.st_mtime and connu[1] == stat.st_size:
                return item, connu[2]
            try:
                valeur = perceptual_hash(chemin)
            except Exception:
                valeur = None
            cache[item["path"]] = (stat.st_mtime, stat.st_size, valeur)
            return item, valeur

        # le calcul d'empreinte est domine par les entrees/sorties : quelques
        # fils suffisent a diviser le temps d'attente
        with ThreadPoolExecutor(max_workers=4) as serveur:
            resultats = list(serveur.map(empreinte, images))
        hashes = [(item, valeur) for item, valeur in resultats if valeur is not None]
        self._sauver_empreintes(cache)

        parent = list(range(len(hashes)))

        def find(index: int) -> int:
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for i in range(len(hashes)):
            for j in range(i + 1, len(hashes)):
                if hamming(hashes[i][1], hashes[j][1]) <= max_distance:
                    union(i, j)

        groups: dict[int, list[dict]] = {}
        for index, (item, _value) in enumerate(hashes):
            groups.setdefault(find(index), []).append(item)

        clusters = [
            sorted(members, key=lambda entry: (-int(entry.get("width") or 0) * int(entry.get("height") or 0)))
            for members in groups.values()
            if len(members) > 1
        ]
        clusters.sort(key=lambda members: len(members), reverse=True)
        clusters = clusters[:limit]
        wasted = sum(
            sum(int(entry["size"]) for entry in members[1:]) for members in clusters
        )
        return {
            "groups": clusters,
            "groups_count": len(clusters),
            "duplicates": sum(len(members) - 1 for members in clusters),
            "wasted_bytes": wasted,
            "scanned": len(hashes),
        }

    def set_title(self, relative: str, title: str) -> dict:
        path = self.image_path(relative)
        clean = " ".join(str(title or "").split())[:200]
        self._merge_manifest(path.parent, "edition", [{"file": path.name, "title": clean}])
        self._invalidate()
        return {"path": relative, "title": clean}

    def rename_selection(self, relative_paths: list[str], base: str) -> dict:
        """Renomme les fichiers selectionnes en `<base>-01.ext`, `<base>-02.ext`…"""
        if not relative_paths:
            raise LibraryError("aucune image selectionnee")
        safe_base = re.sub(r'[^\w\- ]+', "", str(base or ""), flags=re.UNICODE).strip()
        if not safe_base:
            raise LibraryError("indiquez un nom de base (lettres et chiffres)")
        safe_base = safe_base[:60].replace(" ", "-")

        renamed: list[str] = []
        errors: list[str] = []
        for index, relative in enumerate(relative_paths, 1):
            try:
                path = self.image_path(relative)
                entry = self._entry_from_manifest(path.parent, path.name)
                suffix = path.suffix.lower() or ".jpg"
                candidate = path.parent / f"{safe_base}-{index:02d}{suffix}"
                destination = unique_path(path.parent, candidate.name)
                path.rename(destination)
                self._drop_manifest_entry(path.parent, path.name)
                entry["file"] = destination.name
                entry.setdefault("title", path.stem)
                self._merge_manifest(path.parent, "renommage", [entry])
                renamed.append(self.relative(destination))
            except Exception as exc:
                errors.append(f"{relative}: {exc}")

        self._invalidate()
        return {"renamed": len(renamed), "files": renamed, "errors": errors}

    def inbox_plan(self) -> dict:
        """Liste les images posees a plat dans inbox/ et le sujet deduit."""
        from imagefinder.fileutil import IMAGE_EXTENSIONS as _EXTS, slugify

        inbox = self.config.inbox_root
        if not inbox.is_dir():
            return {"groups": {}, "files": 0, "inbox": str(inbox)}
        groups: dict[str, list[str]] = {}
        for entry in sorted(inbox.iterdir()):
            if not entry.is_file() or entry.suffix.lower() not in _EXTS:
                continue
            subject = self._subject_from_name(entry.stem) or slugify(entry.stem)
            groups.setdefault(subject, []).append(entry.name)
        return {
            "inbox": self.config.inbox_folder,
            "groups": groups,
            "files": sum(len(names) for names in groups.values()),
        }

    @staticmethod
    def _subject_from_name(stem: str) -> str:
        import re as _re

        from imagefinder.fileutil import slugify

        match = _re.match(
            r"^(?P<rank>\d{1,3})[_\-\s](?P<slug>.+?)[_\-\s]\d+\s*[xX]\s*\d+(?:[_\-\s]\d+)?$",
            stem,
        )
        raw = match.group("slug") if match else None
        if not raw:
            raw = _re.sub(r"^\d{1,3}[_\-\s]+", "", stem)
            raw = _re.sub(r"[_\-\s]\d+\s*[xX]\s*\d+.*$", "", raw)
        return slugify(raw) if raw.strip() else ""

    def tidy_inbox(self) -> dict:
        """Range les images a plat de inbox/ dans inbox/<sujet>/."""
        plan = self.inbox_plan()
        inbox = self.config.inbox_root
        moved = 0
        folders: list[str] = []
        for subject, names in plan["groups"].items():
            target_dir = inbox / subject
            target_dir.mkdir(parents=True, exist_ok=True)
            entries: list[dict] = []
            for name in names:
                source = inbox / name
                if not source.is_file():
                    continue
                entry = self._entry_from_manifest(inbox, name)
                destination = unique_path(target_dir, name)
                shutil.move(str(source), str(destination))
                self._drop_manifest_entry(inbox, name)
                width = int(entry.get("width") or 0)
                height = int(entry.get("height") or 0)
                if not width or not height:
                    try:
                        from imagefinder.quality import PIL_AVAILABLE

                        if PIL_AVAILABLE:
                            from PIL import Image

                            with Image.open(destination) as image:
                                width, height = image.size
                    except Exception:
                        pass
                payload = dict(entry) if entry else {}
                payload.update(
                    {
                        "file": destination.name,
                        "title": payload.get("title") or source.stem,
                        "provider": payload.get("provider") or "",
                        "page_url": payload.get("page_url") or "",
                        "width": width,
                        "height": height,
                    }
                )
                entries.append(payload)
                moved += 1
            self._merge_manifest(target_dir, "inbox", entries)
            folders.append(subject)
        if moved:
            self._prune_empty_inbox()
        self._invalidate()
        return {"moved": moved, "folders": folders}

    def list_trash(self, days: int = 7) -> dict:
        """Liste la corbeille (et purge les elements trop anciens)."""
        purged = self.purge_trash(days)
        items = []
        for entry in self._trash_read_entries():
            item = dict(entry)
            item["size"] = int(entry.get("bytes") or 0)
            item.pop("manifest", None)
            items.append(item)
        total = sum(item["size"] for item in items)
        return {"items": items, "count": len(items), "bytes": total, "purged": purged}

    def restore_trash(self, entry_id: str) -> dict:
        """Remet un element de la corbeille a son emplacement d'origine."""
        entry = self._trash_entry(entry_id)
        origin = str(entry.get("origin") or "")
        if not origin:
            raise LibraryError("emplacement d'origine inconnu")
        target = self.resolve(origin)
        if target.exists():
            raise LibraryError(f"un element existe deja a cet emplacement : {origin}")
        payload = self.trash_root / entry_id
        if not payload.exists():
            raise LibraryError("fichier de corbeille introuvable")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(payload), str(target))
        meta = self.trash_root / f"{entry_id}.json"
        try:
            meta.unlink(missing_ok=True)
        except OSError:
            pass
        if entry.get("kind") == "image" and entry.get("manifest"):
            self._merge_manifest(target.parent, "corbeille", [entry["manifest"]])
        self._invalidate()
        return {"restored": origin, "kind": entry.get("kind")}

    def empty_trash(self) -> dict:
        entries = self._trash_read_entries()
        freed = 0
        for entry in entries:
            freed += int(entry.get("bytes") or 0)
            try:
                self._trash_delete_files(entry, "id")
            except OSError:
                continue
        self._invalidate()
        return {"removed": len(entries), "freed": freed}

    def trash_image_path(self, entry_id: str) -> Path:
        """Chemin du fichier d'une entree de corbeille (pour la miniature)."""
        entry = self._trash_entry(entry_id)
        if entry.get("kind") != "image":
            raise LibraryError("cette entree n'est pas une image")
        path = self.trash_root / entry_id
        if not path.is_file():
            raise LibraryError("fichier introuvable dans la corbeille")
        return path

    def _cleanup_source_dir(self, directory: Path) -> None:
        """Nettoie un dossier source vide apres un deplacement.

        Retire uniquement les fichiers generes par l'outil (galerie + manifest) et
        supprime le dossier s'il ne reste rien. Ne touche jamais aux autres fichiers.
        """
        # Ne jamais supprimer la racine de la bibliotheque ni le dossier inbox lui-meme
        protected = {self.root}
        try:
            protected.add(Path(self.config.inbox_root).resolve(strict=False))
        except (OSError, ValueError):
            pass
        try:
            if Path(directory).resolve(strict=False) in protected:
                return
        except (OSError, ValueError):
            return
        try:
            files = [entry for entry in directory.iterdir() if entry.is_file()]
        except OSError:
            return
        if any(entry.suffix.lower() in IMAGE_EXTENSIONS for entry in files):
            return
        for name in ("manifest.json", "index.html"):
            target = directory / name
            if target.is_file():
                try:
                    target.unlink()
                except OSError:
                    pass
        try:
            if not any(directory.iterdir()):
                directory.rmdir()
        except OSError:
            pass

    def _prune_empty_inbox(self) -> None:
        """Supprime les sous-dossiers vides laisses dans inbox/ apres un rangement.

        Ne touche jamais aux dossiers crees volontairement a la racine.
        """
        inbox = self.config.inbox_root
        try:
            inbox = inbox.resolve(strict=False)
        except OSError:
            return
        if not inbox.is_dir():
            return
        try:
            inbox.relative_to(self.root)
        except ValueError:
            return
        for dirpath, _dirnames, _filenames in os.walk(inbox, topdown=False):
            directory = Path(dirpath)
            if directory == inbox:
                continue
            if directory.name.startswith(".") or directory.name in EXCLUDED_DIRS:
                continue
            try:
                if any(directory.iterdir()):
                    continue
                directory.rmdir()
            except OSError:
                continue

    def _merge_manifest(
        self, target_dir: Path, source_label: str, new_images: list[dict]
    ) -> Path:
        """Ajoute des entrees au manifest.json du dossier sans ecraser l'existant."""
        manifest_path = target_dir / "manifest.json"
        header: dict = {}
        existing: list[dict] = []
        if manifest_path.is_file():
            try:
                payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                payload = None
            if isinstance(payload, dict) and isinstance(payload.get("images"), list):
                header = payload
                existing = [item for item in payload["images"] if isinstance(item, dict)]

        # Les entrees deja presentes sont mises a jour (titre, dimensions...) et
        # les nouvelles sont ajoutees : plus de perte d'information.
        by_name: dict[str, dict] = {str(item.get("file")): dict(item) for item in existing}
        order = [str(item.get("file")) for item in existing]
        for item in new_images:
            name = str(item.get("file"))
            if not name:
                continue
            if name in by_name:
                by_name[name].update({k: v for k, v in item.items() if v not in (None, "")})
            else:
                by_name[name] = dict(item)
                order.append(name)
        merged = [by_name[name] for name in order if name in by_name]

        now = datetime.now(timezone.utc).isoformat()
        header.setdefault("version", 2)
        header["folder"] = target_dir.name
        header.setdefault("created_at", now)
        header.setdefault("source", source_label)
        header["updated_at"] = now
        header["count"] = len(merged)
        header["images"] = merged
        try:
            manifest_path.write_text(
                json.dumps(header, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass
        return manifest_path

    def copy_selection_to_folder(
        self, relative_paths: list[str], folder_name: str | None = None
    ) -> dict:
        """Copie une selection d'images vers un sous-dossier avec nom moderne.

        Nom par défaut : selection-<slug>-<date-heure>
        ex: selection-gta-2026-11-21-14h30
        """
        from imagefinder.textutil import clean_query

        if not relative_paths:
            raise LibraryError("aucune image selectionnee")

        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d-%Hh%M")
        if folder_name:
            # Nom fourni par l'utilisateur : on le conserve tel quel (valide)
            subfolder_name = self.validate_folder_name(folder_name)
        else:
            subfolder_name = f"selection-{timestamp}"
        target_dir = self.root / subfolder_name
        target_dir.mkdir(parents=True, exist_ok=True)

        copied: list[str] = []
        manifest_images: list[dict] = []

        for relative in relative_paths:
            src = self.image_path(relative)
            if not src.is_file():
                continue
            dest = unique_path(target_dir, src.name)
            shutil.copy2(str(src), str(dest))
            copied.append(self.relative(dest))

            # Lecture du manifest source pour recuperer les metadatas
            src_manifest = src.parent / "manifest.json"
            meta: dict = {}
            if src_manifest.is_file():
                try:
                    payload = json.loads(src_manifest.read_text(encoding="utf-8"))
                    images = payload.get("images") if isinstance(payload, dict) else None
                    if isinstance(images, list):
                        for item in images:
                            if isinstance(item, dict) and str(item.get("file")) == src.name:
                                meta = item
                                break
                except (OSError, ValueError):
                    meta = {}

            manifest_images.append(
                {
                    "file": dest.name,
                    "source_file": src.name,
                    "source_path": relative,
                    "width": meta.get("width"),
                    "height": meta.get("height"),
                    "title": meta.get("title") or src.stem,
                    "provider": meta.get("provider") or "",
                    "source_url": meta.get("page_url") or "",
                    "license": meta.get("license") or "",
                    "creator": meta.get("creator") or "",
                    "score": meta.get("score"),
                    "copied_at": datetime.now(timezone.utc).isoformat(),
                }
            )

        # Ecriture (fusion) du manifest du sous-dossier
        manifest_path = self._merge_manifest(target_dir, "selection", manifest_images)

        self._invalidate()
        return {
            "subfolder": subfolder_name,
            "path": self.relative(target_dir),
            "copied": len(copied),
            "files": copied,
            "manifest": str(manifest_path),
        }

    def move_selection_to_folder(
        self, relative_paths: list[str], folder_name: str
    ) -> dict:
        """Deplace une selection d'images depuis l'inbox vers un dossier definitif.

        Le dossier cible est cree sous la racine avec un nom moderne (slug).
        Les fichiers sont deplaces (pas copies) et le manifest est mis a jour.
        """
        if not relative_paths:
            raise LibraryError("aucune image selectionnee")

        target_name = self.validate_folder_name(folder_name)
        target_dir = self.root / target_name
        target_dir.mkdir(parents=True, exist_ok=True)

        moved: list[str] = []
        manifest_images: list[dict] = []
        source_dirs: set[Path] = set()

        for relative in relative_paths:
            src = self.image_path(relative)
            if not src.is_file():
                continue
            dest = unique_path(target_dir, src.name)
            source_dir = src.parent
            shutil.move(str(src), str(dest))
            # L'entree du manifest source ne doit plus pointer vers un fichier deplace
            if source_dir != target_dir:
                self._drop_manifest_entry(source_dir, src.name)
            moved.append(self.relative(dest))
            if source_dir != target_dir:
                source_dirs.add(source_dir)

            # Lecture du manifest source pour recuperer les metadatas
            src_manifest = src.parent / "manifest.json"
            meta: dict = {}
            if src_manifest.is_file():
                try:
                    payload = json.loads(src_manifest.read_text(encoding="utf-8"))
                    images = payload.get("images") if isinstance(payload, dict) else None
                    if isinstance(images, list):
                        for item in images:
                            if isinstance(item, dict) and str(item.get("file")) == src.name:
                                meta = item
                                break
                except (OSError, ValueError):
                    meta = {}

            manifest_images.append(
                {
                    "file": dest.name,
                    "source_file": src.name,
                    "source_path": relative,
                    "width": meta.get("width"),
                    "height": meta.get("height"),
                    "title": meta.get("title") or src.stem,
                    "provider": meta.get("provider") or "",
                    "source_url": meta.get("page_url") or "",
                    "license": meta.get("license") or "",
                    "creator": meta.get("creator") or "",
                    "score": meta.get("score"),
                    "moved_at": datetime.now(timezone.utc).isoformat(),
                }
            )

        # Ecriture (fusion) du manifest du dossier cible
        manifest_path = self._merge_manifest(target_dir, "inbox", manifest_images)

        for source_dir in source_dirs:
            self._cleanup_source_dir(source_dir)
        self._prune_empty_inbox()

        self._invalidate()
        return {
            "folder": target_name,
            "path": self.relative(target_dir),
            "moved": len(moved),
            "files": moved,
            "manifest": str(manifest_path),
        }

    def delete_selection(self, relative_paths: list[str]) -> dict:
        """Supprime plusieurs images d'un coup.

        Retourne le nombre supprime et l'espace libere.
        """
        if not relative_paths:
            raise LibraryError("aucune image selectionnee")

        deleted = 0
        freed = 0
        errors: list[str] = []
        trash_ids: list[str] = []

        for relative in relative_paths:
            try:
                path = self.image_path(relative)
                if not path.is_file():
                    continue
                try:
                    freed += path.stat().st_size
                except OSError:
                    pass
                entry = self._entry_from_manifest(path.parent, path.name)
                trash_ids.append(
                    self.move_to_trash(path, kind="image", extra={"manifest": entry})
                )
                self._drop_manifest_entry(path.parent, path.name)
                with self._dimension_lock:
                    self._dimensions.pop(str(path), None)
                deleted += 1
            except Exception as exc:
                errors.append(f"{relative}: {exc}")

        self._invalidate()
        return {
            "deleted": deleted,
            "freed": freed,
            "errors": errors,
            "trash_ids": trash_ids,
        }
