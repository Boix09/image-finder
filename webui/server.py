from __future__ import annotations

"""Application Flask de l'interface web."""

import gzip
import hmac
import hashlib
import ipaddress
import os
import secrets
import tempfile
import threading
import zipfile
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests

from flask import (
    Flask,
    Response,
    after_this_request,
    g,
    jsonify,
    render_template,
    request,
    send_file,
)

from imagefinder import __version__
from imagefinder.fileutil import IMAGE_EXTENSIONS, slugify
from imagefinder.quality import PIL_AVAILABLE, RESAMPLE
from imagefinder.service import (
    ALLOWED_ORIENTATIONS,
    ALLOWED_SOURCES,
    DEFAULT_LIMIT,
    MAX_LIMIT,
    TOOL_ROOT,
)
from imagefinder.textutil import clean_query, parse_query, split_folder

from .config import WebConfig
from .jobs import JobConflict, JobManager
from .hosts import compte_pour_hote
from .library import Library, LibraryError
from .security import Limiteur
from .sessions import Sessions
from .users import Comptes
from .thumbs import MAX_WIDTH, MIN_WIDTH, Thumbnailer, _cache_dir, cache_report, purge_cache

VERSION = __version__

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36"
)
CHUNK_SIZE = 64 * 1024
CACHE_VERSION = 4
# Les vignettes d'apercu ne doivent pas prendre la place des telechargements :
# on limite les requetes distantes simultanees et la taille lue.
REMOTE_IMAGE_MAX_BYTES = 8 * 1024 * 1024
REMOTE_THUMB_SLOTS = threading.BoundedSemaphore(3)
# Garde-fou : un zip de dossier est prepare en entier sur le disque temporaire.
ZIP_MAX_BYTES = 900 * 1024 * 1024
COOKIE_SESSION = "imagefinder_session"


def _basic_auth_ok(incoming, expected: str, comptes: "Comptes | None" = None) -> bool:
    """Verifie l'authentification HTTP Basic.

    Deux modes :
    - des comptes existent (web_users.json) : nom + mot de passe haches ;
    - sinon, ancien comportement : utilisateur unique "imagefinder" + mot de passe
      fourni au demarrage (--password ou IMAGE_FINDER_WEB_PASSWORD).
    """
    if comptes is not None and comptes.a_des_comptes():
        auth = incoming.authorization
        if auth is None or auth.type != "basic":
            return False
        return comptes.verifier(auth.username or "", auth.password or "")
    if not expected:
        return True
    auth = incoming.authorization
    return bool(
        auth is not None
        and auth.type == "basic"
        and hmac.compare_digest(auth.username or "", "imagefinder")
        and hmac.compare_digest(auth.password or "", expected)
    )


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _as_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _is_public_http_url(url: str) -> bool:
    """Refuse les URL locales/privées (protection basique contre le SSRF)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return False
    host = parts.hostname.strip("[]").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
        or address.is_unspecified
    )


def create_app(
    *,
    root: str | Path | None = None,
    config_path: str | Path | None = None,
    password: str | None = None,
    sessions_path: str | Path | None = None,
    security_path: str | Path | None = None,
) -> Flask:
    config = WebConfig(config_path, root=root)
    library = Library(config)
    thumbnails = Thumbnailer(library)
    jobs = JobManager(journal_dir=TOOL_ROOT / ".state" / "jobs")
    jobs.load_interrupted()
    # Comptes : fichier a cote de la configuration, relu a chaud.
    comptes = Comptes(config.path.parent / "web_users.json")
    # Etat runtime a cote du fichier de configuration : en production c'est
    # TOOL_ROOT/.state, et une application de test reste isolee.
    etat_dir = config.path.parent / ".state"
    sessions = Sessions(
        sessions_path or (etat_dir / "sessions.json"),
        duree_inactivite=float(config.session_minutes) * 60,
        duree_absolue=max(float(config.session_minutes) * 60, 7 * 24 * 3600),
    )
    limiteur = Limiteur(security_path or (etat_dir / "securite.json"))
    if password and not comptes.a_des_comptes():
        try:
            comptes.assurer("imagefinder", password, "owner")
        except ValueError:
            pass
    csrf_token = secrets.token_urlsafe(28)

    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024
    app.config["IMAGE_FINDER_PASSWORD"] = password or ""
    app.config["IMAGE_FINDER_ROOT"] = str(library.root)
    app.config["IMAGE_FINDER_CONFIG_PATH"] = str(config.path)

    def trash_count() -> int:
        try:
            return len(library._trash_read_entries())
        except Exception:
            return 0

    def cache_purge(*, persist: bool = True) -> dict:
        """Vide les plus anciennes miniatures si le cache depasse la limite configuree."""
        limit = max(0, int(config.cache_max_mb)) * 1024 * 1024
        result = purge_cache(limit)
        if persist:
            library._invalidate()
        return result

    last_purge = {"at": 0.0}

    def _maybe_purge_cache() -> None:
        """Purge le cache de vignettes au plus une fois par 5 minutes."""
        now = time.time()
        if now - last_purge["at"] < 300:
            return
        last_purge["at"] = now
        limit = max(0, int(config.cache_max_mb)) * 1024 * 1024
        if limit <= 0:
            return
        report = cache_report()
        if report["bytes"] > limit:
            purge_cache(limit)

    def state_payload() -> dict:
        summary = library.summary()
        _maybe_purge_cache()
        try:
            cache = library.cache_stats()
        except Exception:
            cache = {"count": 0, "bytes": 0, "path": ""}
        return {
            "ok": True,
            "version": VERSION,
            "root": str(library.root),
            "root_name": library.root.name or str(library.root),
            "tool_root": str(TOOL_ROOT),
            "config_path": str(config.path),
            "folders": summary["folders"],
            "totals": {
                "images": summary["images"],
                "bytes": summary["bytes"],
                "folders": len(summary["folders"]),
            },
            "cache": cache,
            "csrf": csrf_token,
            "user": utilisateur_courant(),
            "role": role_courant(),
            "host": request.host,
            "local_password": bool(config.local_password),
            "session_minutes": int(config.session_minutes),
            "security": limiteur.resume(),
            "local_request": requete_locale(),
            "expected_user": compte_impose(),
            "active_job": jobs.active(),
            "password_protected": bool(
                app.config["IMAGE_FINDER_PASSWORD"] or comptes.a_des_comptes()
            ),
            "inbox_mode": library.config.inbox_mode,
            "inbox_folder": library.config.inbox_folder,
            "preview_enabled": library.config.preview_enabled,
            "cache_max_mb": library.config.cache_max_mb,
            "trash_days": library.config.trash_days,
            "trash_count": trash_count(),
            "interrupted_jobs": jobs.interrupted(),
            "api_keys_configured": library.config.api_keys_configured,
            "unsplash_key_configured": bool(library.config.api_keys.get("unsplash", "")),
        }

    def client_ip() -> str:
        return (
            request.headers.get("CF-Connecting-IP")
            or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            or request.remote_addr
            or ""
        )

    def utilisateur_courant() -> str:
        return getattr(g, "utilisateur", "")

    def role_courant() -> str:
        return getattr(g, "role", "")

    def requete_locale() -> bool:
        """Vraie requete depuis ce PC (pas via le tunnel Cloudflare)."""
        if request.headers.get("CF-Connecting-IP") or request.headers.get("CF-Ray"):
            return False
        if request.headers.get("X-Forwarded-For"):
            return False
        return (request.remote_addr or "") in {"127.0.0.1", "::1"}

    def hote_general() -> str:
        domaine = config.tunnel_domain
        return f"images.{domaine}" if domaine else ""

    def compte_impose() -> str:
        """Compte impose par l'adresse appelee (sous-domaine personnel)."""
        return compte_pour_hote(
            request.host,
            [entree["name"] for entree in comptes.lister()],
            config.tunnel_domain,
            hote_general(),
        )

    def refus_hote(nom: str):
        attendu = compte_impose()
        if not attendu:
            return None
        if attendu.startswith("?"):
            return Response(
                "Adresse inconnue : aucun compte ne correspond a ce sous-domaine.",
                status=403,
            )
        if (nom or "").strip().lower() != attendu:
            return Response(
                f"Cette adresse est reservee au compte « {attendu} ».",
                status=403,
            )
        return None

    def exiger_proprietaire() -> None:
        """Les actions destructrices sont reservees au role proprietaire."""
        role = role_courant()
        if role and role != "owner":
            raise ApiError(
                "action reservee au proprietaire du compte (acces en lecture seule)",
                403,
            )

    def json_payload() -> dict:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ApiError("requete JSON invalide")
        return data

    @app.before_request
    def guard():
        if request.path == "/healthz":
            return None

        expected = app.config["IMAGE_FINDER_PASSWORD"]
        protege = comptes.a_des_comptes() or bool(expected)

        # Reglage « mot de passe sur ce PC » : desactive par defaut. Les requetes
        # venant d'Internet (tunnel, proxy) restent protegees dans tous les cas.
        if protege and requete_locale() and not config.local_password:
            g.utilisateur = "local"
            g.role = "owner"
            return _csrf()

        if protege:
            # 1. session deja ouverte (cookie) : rien a redemander
            identifiant = request.cookies.get(COOKIE_SESSION, "")
            if identifiant:
                session = sessions.toucher(identifiant)
                if session:
                    g.utilisateur = session.get("user", "")
                    g.role = comptes.role(g.utilisateur) if comptes.a_des_comptes() else "owner"
                    g.session_id = identifiant
                    refus = refus_hote(g.utilisateur)
                    if refus is not None:
                        return refus
                    return _csrf()

            # 2. identifiants Basic : on ouvre une session suivie
            ip = client_ip()
            libre, attente = limiteur.autorise(ip)
            if not libre:
                return Response(
                    f"Trop de tentatives. Reessayez dans {attente} secondes.",
                    status=429,
                    headers={"Retry-After": str(attente)},
                )

            auth = request.authorization
            nom = (auth.username if auth is not None else "") or "imagefinder"
            if not _basic_auth_ok(request, expected, comptes):
                limiteur.echec(ip, nom)
                return Response(
                    "Authentification requise.",
                    status=401,
                    headers={"WWW-Authenticate": 'Basic realm="Image Finder"'},
                )
            limiteur.succes(ip, nom)
            jeton = sessions.ouvrir(nom, client_ip(), request.headers.get("User-Agent", ""))
            if jeton is None:
                return Response(
                    "Acces coupe depuis la console Image Finder.",
                    status=401,
                    headers={"WWW-Authenticate": 'Basic realm="Image Finder"'},
                )
            g.nouvelle_session = jeton
            g.utilisateur = nom
            g.role = comptes.role(nom) if comptes.a_des_comptes() else "owner"
            g.session_id = jeton
            g.session_ouverte = True
            refus = refus_hote(g.utilisateur)
            if refus is not None:
                return refus
            return _csrf()

        return _csrf()

    def _csrf():
        """Verification du jeton anti-CSRF pour les methodes d'ecriture."""

        if (
            request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and request.path.startswith("/api/")
        ):
            provided = request.headers.get("X-CSRF-Token", "")
            if not hmac.compare_digest(provided, csrf_token):
                return (
                    jsonify(
                        ok=False,
                        error="Jeton de securite invalide. Rechargez la page.",
                    ),
                    403,
                )
        return None

    @app.after_request
    def poser_cookie_session(response):
        jeton = getattr(g, "nouvelle_session", "")
        if jeton:
            securise = request.headers.get("X-Forwarded-Proto", "") == "https" or request.is_secure
            response.set_cookie(
                COOKIE_SESSION,
                jeton,
                max_age=int(config.session_minutes) * 60,
                httponly=True,
                samesite="Lax",
                secure=securise,
                path="/",
            )
        return response

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")

        # Compression gzip pour les réponses JSON/HTML textuelles
        accepts_gzip = "gzip" in (request.headers.get("Accept-Encoding") or "").lower()
        if (
            accepts_gzip
            and response.status_code == 200
            and response.content_type
            and (
                "application/json" in response.content_type
                or "text/html" in response.content_type
                or "text/css" in response.content_type
                or "application/javascript" in response.content_type
            )
            and not response.content_encoding
        ):
            try:
                data = response.get_data()
                if len(data) > 512:
                    compressed = gzip.compress(data, compresslevel=6)
                    response.set_data(compressed)
                    response.headers["Content-Encoding"] = "gzip"
                    response.headers["Content-Length"] = str(len(compressed))
                    response.headers.add("Vary", "Accept-Encoding")
            except Exception:
                pass

        # Les miniatures et les images gardent leur cache long : ces tests passent
        # avant la regle generale /api/ (sinon ils ne seraient jamais atteints).
        path = request.path
        if path == "/" or (path.startswith("/api/") and not path.startswith(("/api/thumb", "/api/image"))):
            response.headers.setdefault("Cache-Control", "no-store")
        elif response.status_code != 200:
            # Jamais de cache long sur une erreur (sinon l'erreur reste collee)
            response.headers.setdefault("Cache-Control", "no-store")
        elif path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        elif path.startswith("/api/thumb"):
            response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        elif path.startswith("/api/image"):
            response.headers.setdefault("Cache-Control", "public, max-age=3600")
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError):
        return jsonify(ok=False, error=str(exc)), exc.status

    @app.errorhandler(LibraryError)
    def handle_library_error(exc: LibraryError):
        return jsonify(ok=False, error=str(exc)), 400

    @app.errorhandler(JobConflict)
    def handle_job_conflict(exc: JobConflict):
        return jsonify(ok=False, error=str(exc)), 409

    @app.errorhandler(FileNotFoundError)
    def handle_missing(exc: FileNotFoundError):
        return jsonify(ok=False, error="fichier introuvable"), 404

    @app.errorhandler(KeyError)
    def handle_key_error(exc: KeyError):
        return jsonify(ok=False, error="tache introuvable"), 404

    @app.errorhandler(404)
    def handle_not_found(_exc):
        if request.path.startswith("/api/"):
            return jsonify(ok=False, error="route inconnue"), 404
        return render_template("index.html", version=VERSION), 404

    @app.errorhandler(413)
    def handle_too_large(_exc):
        return jsonify(ok=False, error="requete trop volumineuse"), 413

    @app.errorhandler(500)
    def handle_server_error(_exc):
        return jsonify(ok=False, error="erreur interne du serveur"), 500

    @app.get("/")
    def index():
        return render_template("index.html", version=VERSION)

    @app.get("/healthz")
    def health():
        # Sonde de sante : doit rester joignable sans mot de passe (Docker,
        # supervision), mais sans divulguer la version a un inconnu quand
        # l'interface est exposee (tunnel, reverse proxy).
        password = app.config["IMAGE_FINDER_PASSWORD"]
        if (password or comptes.a_des_comptes()) and not _basic_auth_ok(
            request, password, comptes
        ):
            return jsonify(ok=True)
        return jsonify(ok=True, app="image-finder", version=VERSION)

    @app.get("/api/videos")
    def api_videos():
        """Recherche de videos courtes (prototype : Wikimedia sans cle)."""
        from imagefinder.video_sources import chercher_videos

        requete = (request.args.get("q") or "").strip()
        vertical = request.args.get("vertical") in {"1", "true", "oui"}
        try:
            nombre = max(1, min(40, int(request.args.get("n") or 15)))
        except ValueError:
            nombre = 15
        rapport = chercher_videos(
            requete, cles=config.api_keys, nombre=nombre, vertical=vertical
        )
        return jsonify(rapport)

    @app.get("/videos")
    def page_videos():
        """Page de jugement du prototype (grille de clips)."""
        from imagefinder.video_sources import chercher_videos

        requete = (request.args.get("q") or "").strip()
        vertical = request.args.get("vertical") in {"1", "true", "oui"}
        rapport = (
            chercher_videos(requete, cles=config.api_keys, nombre=18, vertical=vertical)
            if requete
            else {"videos": [], "total": 0, "sources": [], "sources_sans_cle": [], "termes_utilises": []}
        )
        return render_template(
            "videos.html",
            requete=requete,
            vertical=vertical,
            videos=rapport.get("videos", []),
            total=rapport.get("total", 0),
            sources=rapport.get("sources", []),
            sans_cle=rapport.get("sources_sans_cle", []),
            termes=rapport.get("termes_utilises", []),
        )

    @app.get("/api/state")
    def api_state():
        return jsonify(state_payload())

    @app.get("/api/images")
    def api_images():
        folder = (request.args.get("folder") or "").strip()
        page = _as_int(request.args.get("page"), 1)
        page_size = _as_int(request.args.get("page_size"), 50)
        query = (request.args.get("q") or "").strip()[:200]
        sort = (request.args.get("sort") or "recent").strip().lower()
        if sort not in {"recent", "oldest", "name", "size"}:
            sort = "recent"
        if page < 1:
            page = 1
        if page_size < 1 or page_size > 200:
            page_size = 50

        # Le filtre et le tri portent sur toute la bibliotheque, pas seulement
        # sur la page affichee (sinon le champ de recherche ne voit qu'une page).
        filtered = library.images(folder, query=query, sort=sort)
        total = len(filtered)
        folder_total = library.images_count(folder)
        total_pages = max(1, (total + page_size - 1) // page_size)
        if page > total_pages:
            page = total_pages

        start = (page - 1) * page_size
        images = filtered[start: start + page_size]
        return jsonify(
            ok=True,
            folder=folder,
            query=query,
            sort=sort,
            page=page,
            page_size=page_size,
            total=total,
            folder_total=folder_total,
            total_pages=total_pages,
            has_prev=page > 1,
            has_next=page < total_pages,
            count=len(images),
            bytes=sum(item["size"] for item in images),
            images=images,
        )

    @app.get("/api/cache/stats")
    def api_cache_stats():
        return jsonify(ok=True, **library.cache_stats())

    @app.post("/api/cache/clear")
    def api_cache_clear():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict("attendez la fin de la recherche avant de vider le cache")
        try:
            result = library.cache_clear()
        except Exception as exc:
            raise ApiError(f"impossible de vider le cache : {exc}") from exc
        library._invalidate()
        return jsonify(ok=True, **result)

    @app.get("/api/thumb")
    def api_thumb():
        relative = request.args.get("path") or ""
        width = max(MIN_WIDTH, min(MAX_WIDTH, _as_int(request.args.get("w"), 480)))

        if relative.startswith("http://") or relative.startswith("https://"):
            return _thumb_from_url(relative, width)

        path, mimetype = thumbnails.get(relative, width)
        return send_file(
            path,
            mimetype=mimetype,
            conditional=True,
            max_age=31536000,
        )

    def _thumb_from_url(url: str, width: int) -> Response:
        """Telecharge une image distante, cree une miniature et la sert avec cache."""
        if not _is_public_http_url(url):
            raise ApiError("URL d'image distante invalide", 400)

        width = max(MIN_WIDTH, min(MAX_WIDTH, int(width or 480)))
        digest = hashlib.sha1(f"{url}|{width}|v{CACHE_VERSION}".encode("utf-8")).hexdigest()
        cache_dir = _cache_dir()
        folder = cache_dir / digest[:2]
        target = folder / f"{digest[2:]}.webp"
        if target.is_file():
            return send_file(
                target,
                mimetype="image/webp",
                conditional=True,
                max_age=31536000,
            )

        acquired = REMOTE_THUMB_SLOTS.acquire(timeout=6)
        try:
            if not acquired:
                # Trop de vignettes en cours : on degrade au lieu de bloquer un thread
                raise RuntimeError("trop de vignettes distantes simultanees")
            folder.mkdir(parents=True, exist_ok=True)
            with requests.Session() as session:
                session.headers.update(
                    {
                        "User-Agent": USER_AGENT,
                        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                    }
                )
                with session.get(url, stream=True, timeout=(4, 8)) as response:
                    response.raise_for_status()
                    content_type = (
                        response.headers.get("Content-Type", "").split(";")[0].strip().lower()
                    )
                    if not content_type.startswith("image/"):
                        raise ValueError(f"le contenu n'est pas une image ({content_type})")
                    announced = int(response.headers.get("Content-Length") or 0)
                    if announced > REMOTE_IMAGE_MAX_BYTES:
                        raise ValueError("image distante trop volumineuse")
                    temporary = folder / f".{digest[2:]}.{os.getpid()}.tmp"
                    try:
                        written = 0
                        with temporary.open("wb") as file:
                            for chunk in response.iter_content(CHUNK_SIZE):
                                if not chunk:
                                    continue
                                written += len(chunk)
                                if written > REMOTE_IMAGE_MAX_BYTES:
                                    raise ValueError("image distante trop volumineuse")
                                file.write(chunk)
                        if written == 0:
                            raise ValueError("fichier vide")
                        if not PIL_AVAILABLE:
                            content = temporary.read_bytes()
                            return Response(
                                content,
                                mimetype=content_type or "application/octet-stream",
                                headers={
                                    "Cache-Control": "public, max-age=86400",
                                    "Content-Length": str(len(content)),
                                },
                            )
                        from PIL import Image, ImageOps
                        with Image.open(temporary) as image:
                            try:
                                image.draft("RGB", (width * 2, width * 2))
                            except Exception:
                                pass
                            image = ImageOps.exif_transpose(image)
                            if getattr(image, "is_animated", False):
                                image.seek(0)
                            image.thumbnail((width, width * 2), RESAMPLE or Image.LANCZOS)
                            if image.mode not in {"RGB", "RGBA"}:
                                image = image.convert("RGB")
                            image.save(target, "WEBP", quality=82, method=4)
                    finally:
                        try:
                            temporary.unlink(missing_ok=True)
                        except OSError:
                            pass
            return send_file(
                target,
                mimetype="image/webp",
                conditional=True,
                max_age=31536000,
            )
        except Exception:
            # En cas d'echec, servir une image transparente 1x1 pour ne pas casser l'affichage
            blank = Path(tempfile.gettempdir()) / "image-finder-blank.webp"
            if not blank.is_file() and PIL_AVAILABLE:
                from PIL import Image
                Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(blank, "WEBP")
            if blank.is_file():
                return send_file(
                    blank,
                    mimetype="image/webp",
                    max_age=60,
                )
            return Response("", status=204)
        finally:
            if acquired:
                REMOTE_THUMB_SLOTS.release()


    def _image_response(relative: str, *, attachment: bool):
        path = library.image_path(relative)
        response = send_file(
            path,
            as_attachment=attachment,
            download_name=path.name if attachment else None,
            conditional=True,
            max_age=3600,
        )
        if path.suffix.lower() == ".svg":
            response.headers["Content-Security-Policy"] = (
                "sandbox; default-src 'none'; style-src 'unsafe-inline'"
            )
        return response

    @app.get("/api/image")
    def api_image():
        return _image_response(request.args.get("path") or "", attachment=False)

    @app.get("/api/download")
    def api_download():
        return _image_response(request.args.get("path") or "", attachment=True)

    @app.post("/api/download-selection")
    def api_download_selection():
        if jobs.active():
            raise JobConflict(
                "attendez la fin de la recherche avant de telecharger une selection"
            )
        payload = json_payload()
        paths = payload.get("paths") or []
        destination = payload.get("destination") or "browser"
        folder_name = payload.get("folder_name") or None

        if not isinstance(paths, list) or not paths:
            raise ApiError("aucune image selectionnee")

        if destination == "folder":
            try:
                result = library.copy_selection_to_folder(paths, folder_name)
            except LibraryError as exc:
                raise ApiError(str(exc)) from exc
            return jsonify(
                ok=True,
                destination="folder",
                subfolder=result["subfolder"],
                path=result["path"],
                copied=result["copied"],
                files=result["files"],
                manifest=result["manifest"],
            )
        elif destination == "browser":
            return jsonify(
                ok=True,
                destination="browser",
                count=len(paths),
                urls=[
                    f"/api/download?path={quote(p)}"
                    for p in paths
                ],
            )
        else:
            raise ApiError(f"destination invalide : {destination}")

    # ── Corbeille ────────────────────────────────────────────────
    @app.get("/api/trash")
    def api_trash_list():
        return jsonify(ok=True, **library.list_trash())

    @app.get("/api/trash/thumb")
    def api_trash_thumb():
        entry_id = request.args.get("id") or ""
        path = library.trash_image_path(entry_id)
        return send_file(path, conditional=True, max_age=3600)

    @app.post("/api/trash/restore")
    def api_trash_restore():
        exiger_proprietaire()
        payload = json_payload()
        ids = payload.get("ids")
        if isinstance(ids, list) and ids:
            restored = []
            errors = []
            for entry_id in ids:
                try:
                    restored.append(library.restore_trash(str(entry_id))["restored"])
                except LibraryError as exc:
                    errors.append(f"{entry_id}: {exc}")
            return jsonify(ok=True, restored=restored, errors=errors)
        entry_id = str(payload.get("id") or "")
        if not entry_id:
            raise ApiError("identifiant de corbeille manquant")
        return jsonify(ok=True, **library.restore_trash(entry_id))

    @app.post("/api/trash/empty")
    def api_trash_empty():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict("attendez la fin de la recherche avant de vider la corbeille")
        return jsonify(ok=True, **library.empty_trash())

    # ── Doublons ─────────────────────────────────────────────────
    @app.get("/api/duplicates")
    def api_duplicates():
        return jsonify(ok=True, **library.find_duplicates())

    # ── Titres et renommage ──────────────────────────────────────
    @app.patch("/api/images")
    def api_image_update():
        payload = json_payload()
        path = str(payload.get("path") or "")
        title = payload.get("title")
        if not path or title is None:
            raise ApiError("chemin et titre requis")
        if len(str(title)) > 200:
            raise ApiError("titre trop long (200 caracteres max)")
        return jsonify(ok=True, **library.set_title(path, str(title)))

    @app.post("/api/rename-selection")
    def api_rename_selection():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict("attendez la fin de la recherche avant de renommer une selection")
        payload = json_payload()
        paths = payload.get("paths") or []
        base = payload.get("base") or ""
        if not isinstance(paths, list) or not paths:
            raise ApiError("aucune image selectionnee")
        if not str(base).strip():
            raise ApiError("indiquez un nom de base (ex. : chats)")
        return jsonify(ok=True, **library.rename_selection(paths, str(base)))

    # ── Rangement de l'inbox ─────────────────────────────────────
    @app.get("/api/inbox/plan")
    def api_inbox_plan():
        return jsonify(ok=True, **library.inbox_plan())

    # ── Avis utilisateur (poids des sources) ─────────────────────
    @app.post("/api/feedback")
    def api_feedback():
        payload = json_payload()
        provider = str(payload.get("provider") or "")
        verdict = str(payload.get("verdict") or "")
        try:
            from imagefinder import feedback as _feedback

            result = _feedback.record(provider, verdict)
        except ValueError as exc:
            raise ApiError(str(exc)) from exc
        return jsonify(ok=True, **result)

    @app.get("/api/feedback")
    def api_feedback_get():
        from imagefinder import feedback as _feedback

        return jsonify(ok=True, weights=_feedback.weights(), deltas=_feedback.deltas())

    @app.delete("/api/feedback")
    def api_feedback_reset():
        from imagefinder import feedback as _feedback

        return jsonify(ok=True, **_feedback.reset())

    # ── Reglages (cache, corbeille) ──────────────────────────────
    @app.post("/api/config/limits")
    def api_config_limits():
        exiger_proprietaire()
        payload = json_payload()
        changed = {}
        if "cache_max_mb" in payload:
            try:
                library.config.set_cache_max_mb(int(payload["cache_max_mb"]))
                changed["cache_max_mb"] = library.config.cache_max_mb
            except (TypeError, ValueError) as exc:
                raise ApiError("cache_max_mb invalide") from exc
        if "trash_days" in payload:
            try:
                library.config.set_trash_days(int(payload["trash_days"]))
                changed["trash_days"] = library.config.trash_days
            except (TypeError, ValueError) as exc:
                raise ApiError("trash_days invalide") from exc
        if not changed:
            raise ApiError("aucun reglage fourni")
        return jsonify(ok=True, **changed)

    @app.post("/api/inbox/tidy")
    def api_inbox_tidy():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict("attendez la fin de la recherche avant de ranger l'inbox")
        return jsonify(ok=True, **library.tidy_inbox())

    @app.get("/api/cache/stats/auto")
    def api_cache_auto():
        return jsonify(ok=True, **cache_purge(persist=False))

    @app.post("/api/move-selection")
    def api_move_selection():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict(
                "attendez la fin de la recherche avant de deplacer une selection"
            )
        if not library.config.inbox_mode:
            raise ApiError("le mode inbox n'est pas active")
        payload = json_payload()
        paths = payload.get("paths") or []
        folder_name = payload.get("folder_name") or ""

        if not isinstance(paths, list) or not paths:
            raise ApiError("aucune image selectionnee")
        if not folder_name.strip():
            raise ApiError("indiquez un nom de dossier de destination")

        try:
            result = library.move_selection_to_folder(paths, folder_name)
        except LibraryError as exc:
            raise ApiError(str(exc)) from exc
        return jsonify(
            ok=True,
            destination="folder",
            folder=result["folder"],
            path=result["path"],
            moved=result["moved"],
            files=result["files"],
            manifest=result["manifest"],
        )

    @app.post("/api/delete-selection")
    def api_delete_selection():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict(
                "attendez la fin de la recherche avant de supprimer une selection"
            )
        payload = json_payload()
        paths = payload.get("paths") or []

        if not isinstance(paths, list) or not paths:
            raise ApiError("aucune image selectionnee")

        try:
            result = library.delete_selection(paths)
        except LibraryError as exc:
            raise ApiError(str(exc)) from exc
        return jsonify(
            ok=True,
            destination="delete",
            deleted=result["deleted"],
            freed=result["freed"],
            errors=result["errors"],
        )

    @app.post("/api/config/inbox")
    def api_config_inbox():
        exiger_proprietaire()
        payload = json_payload()
        inbox_mode = payload.get("inbox_mode")
        if not isinstance(inbox_mode, bool):
            raise ApiError("parametre inbox_mode requis (true/false)")
        library.config.set_inbox_mode(inbox_mode)
        return jsonify(
            ok=True,
            inbox_mode=library.config.inbox_mode,
            inbox_folder=library.config.inbox_folder,
        )

    @app.post("/api/config/local-auth")
    def api_config_local_auth():
        exiger_proprietaire()
        payload = json_payload()
        if "enabled" not in payload:
            raise ApiError("parametre « enabled » manquant")
        config.local_password = bool(payload.get("enabled"))
        config.save()
        return jsonify(ok=True, local_password=config.local_password)

    @app.post("/api/shutdown")
    def api_shutdown():
        """Arret demande depuis la console (PC local uniquement).

        La console ne peut pas toujours retrouver le processus (netstat ne liste
        pas les sockets des processus utilisateur sur certains Windows) : le
        serveur s'arrete donc lui-meme, proprement.
        """
        if not requete_locale():
            raise ApiError("l'arret n'est possible que depuis ce PC", 403)
        exiger_proprietaire()

        def sortir() -> None:
            time.sleep(0.3)  # laisse la reponse HTTP partir
            os._exit(0)

        # en test, le processus de test ne doit pas etre tue par ce fil
        if not app.config.get("TESTING"):
            threading.Thread(target=sortir, daemon=True).start()
        return jsonify(ok=True, message="arret en cours")

    @app.post("/api/config/session")
    def api_config_session():
        exiger_proprietaire()
        payload = json_payload()
        minutes = payload.get("minutes")
        if not isinstance(minutes, (int, float)) or isinstance(minutes, bool):
            raise ApiError("parametre « minutes » manquant")
        config.session_minutes = int(minutes)
        config.save()
        # applique tout de suite : les sessions deja plus vieilles que la
        # nouvelle limite sont considerees comme expirees
        sessions.duree_inactivite = float(config.session_minutes) * 60
        sessions.duree_absolue = max(float(config.session_minutes) * 60, 7 * 24 * 3600)
        return jsonify(ok=True, session_minutes=int(config.session_minutes))

    @app.post("/api/config/preview")
    def api_config_preview():
        exiger_proprietaire()
        payload = json_payload()
        preview_enabled = payload.get("preview_enabled")
        if not isinstance(preview_enabled, bool):
            raise ApiError("parametre preview_enabled requis (true/false)")
        library.config.set_preview_enabled(preview_enabled)
        return jsonify(
            ok=True,
            preview_enabled=library.config.preview_enabled,
        )

    @app.get("/api/config/api-key")
    def api_config_api_key_get():
        provider = request.args.get("provider") or ""
        if provider not in library.config.api_keys:
            raise ApiError("source inconnue pour cle API")
        return jsonify(
            ok=True,
            provider=provider,
            configured=bool(library.config.api_keys.get(provider, "")),
        )

    @app.post("/api/config/api-key")
    def api_config_api_key():
        exiger_proprietaire()
        payload = json_payload()
        provider = str(payload.get("provider") or "").strip().lower()
        key = payload.get("key")
        if key is None:
            # compatibilite : ancien client qui envoyait {unsplash_access_key: "..."}
            legacy = payload.get("unsplash_access_key")
            if legacy is not None and not provider:
                provider, key = "unsplash", legacy
        if provider not in library.config.api_keys:
            raise ApiError("source inconnue pour cle API")
        library.config.set_api_key(provider, str(key or ""))
        return jsonify(
            ok=True,
            provider=provider,
            configured=bool(library.config.api_keys.get(provider, "")),
        )

    @app.post("/api/config/unsplash")
    def api_config_unsplash():
        """Alias historique conserve pour les clients deja ouverts."""
        exiger_proprietaire()
        payload = json_payload()
        key = payload.get("unsplash_access_key")
        if key is None:
            key = payload.get("key") or ""
        library.config.set_api_key("unsplash", str(key or ""))
        configured = bool(library.config.api_keys.get("unsplash", ""))
        return jsonify(ok=True, provider="unsplash", configured=configured)

    @app.post("/api/root")
    def api_root():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict(
                "attendez la fin de la recherche avant de changer de repertoire"
            )
        payload = json_payload()
        try:
            library.config.set_root(payload.get("path") or "")
        except ValueError as exc:
            raise ApiError(str(exc)) from exc
        except OSError as exc:
            raise ApiError(f"impossible d'enregistrer la configuration : {exc}") from exc
        library._invalidate()
        return jsonify(state_payload())

    @app.post("/api/folders")
    def api_create_folder():
        exiger_proprietaire()
        payload = json_payload()
        name = library.create_folder(payload.get("name") or "")
        return jsonify(ok=True, folder=name)

    @app.delete("/api/folders")
    def api_delete_folder():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict(
                "attendez la fin de la recherche avant de supprimer un dossier"
            )
        payload = json_payload()
        target = payload.get("path") or payload.get("name") or ""
        if payload.get("confirm") is not True:
            raise ApiError("confirmation manquante")
        result = library.delete_folder(target)
        return jsonify(ok=True, **result)

    @app.post("/api/folders/rename")
    def api_rename_folder():
        exiger_proprietaire()
        if jobs.active():
            raise JobConflict(
                "attendez la fin de la recherche avant de renommer un dossier"
            )
        payload = json_payload()
        old_name = str(payload.get("old_name") or "").strip()
        new_name = str(payload.get("new_name") or "").strip()
        if not old_name or not new_name:
            raise ApiError("noms de dossier manquants")
        result = library.rename_folder(old_name, new_name)
        return jsonify(ok=True, name=result)

    @app.get("/api/folder/zip")
    def api_folder_zip():
        """Archive .zip d'un dossier (images + manifest + galerie)."""
        name = (request.args.get("folder") or "").strip()
        directory = library.resolve(name, must_exist=True) if name else library.root
        if not directory.is_dir():
            raise ApiError("dossier introuvable")
        files = sorted(
            path
            for path in directory.rglob("*")
            if path.is_file()
            and path.suffix.lower() in IMAGE_EXTENSIONS
            and not any(part.startswith(".") for part in path.relative_to(directory).parts)
        )
        if not files:
            raise ApiError("ce dossier ne contient aucune image")
        total = sum(path.stat().st_size for path in files)
        if total > ZIP_MAX_BYTES:
            raise ApiError(
                f"dossier trop volumineux pour un zip ({total / 1e6:.0f} Mo, "
                f"limite {ZIP_MAX_BYTES / 1e6:.0f} Mo) : telechargez les images "
                "en plusieurs fois"
            )
        label = name or "bibliotheque"
        archive = tempfile.NamedTemporaryFile(
            delete=False, suffix=".zip", prefix="imagefinder-"
        )
        archive.close()
        try:
            with zipfile.ZipFile(archive.name, "w", zipfile.ZIP_STORED) as bundle:
                for path in files:
                    bundle.write(path, arcname=path.relative_to(directory).as_posix())
                for extra in ("manifest.json", "index.html"):
                    candidate = directory / extra
                    if candidate.is_file():
                        bundle.write(candidate, arcname=extra)
        except OSError as exc:
            Path(archive.name).unlink(missing_ok=True)
            raise ApiError(f"archive impossible : {exc}") from exc

        @after_this_request
        def _cleanup(response):
            try:
                Path(archive.name).unlink(missing_ok=True)
            except OSError:
                pass
            return response

        return send_file(
            archive.name,
            mimetype="application/zip",
            as_attachment=True,
            download_name=f"{slugify(label) or 'images'}.zip",
            max_age=0,
        )

    @app.delete("/api/images")
    def api_delete_image():
        exiger_proprietaire()
        payload = json_payload()
        if payload.get("confirm") is not True:
            raise ApiError("confirmation manquante")
        result = library.delete_image(payload.get("path") or "")
        return jsonify(ok=True, **result)

    @app.post("/api/search")
    def api_search():
        payload = json_payload()
        query = str(payload.get("query") or "").strip()
        if not query:
            raise ApiError("decrirez ce que vous cherchez")
        if len(query) > 500:
            raise ApiError("la recherche est trop longue (500 caracteres max)")

        if jobs.active():
            raise JobConflict(
                "une recherche est deja en cours, attendez la fin avant d'en lancer une autre"
            )

        raw_source = payload.get("source") or "all"
        if isinstance(raw_source, list):
            sources = [str(s).strip().lower() for s in raw_source if str(s).strip()]
        else:
            sources = [str(raw_source).strip().lower()]
        if not sources:
            sources = ["all"]
        for s in sources:
            if s not in ALLOWED_SOURCES:
                raise ApiError(f"source inconnue : {s}")
        source = sources
        orientation = str(payload.get("orientation") or "any").strip().lower()
        if orientation not in ALLOWED_ORIENTATIONS:
            raise ApiError("orientation inconnue")

        limit = max(1, min(MAX_LIMIT, _as_int(payload.get("limit"), DEFAULT_LIMIT)))
        min_side = max(0, min(10_000, _as_int(payload.get("min_side"), 700)))

        # Les mots exclus ("-logo") doivent survivre au nettoyage du nom de
        # dossier : on garde la demande brute pour le moteur de recherche, qui
        # filtre elle-meme les resultats.
        raw_query = query
        query, excluded_terms = parse_query(query)
        if not query.strip():
            raise ApiError(
                "il ne reste que des exclusions : precisez un sujet "
                "(ex. : chat -logo)"
            )
        text, detected = split_folder(query)
        try:
            cleaned = clean_query(text)
        except ValueError as exc:
            raise ApiError(str(exc)) from exc

        requested_folder = str(payload.get("folder") or "").strip()
        folder = requested_folder or detected or slugify(cleaned)
        folder = library.validate_folder_name(folder)

        # Mode inbox : sans dossier explicite, la recherche tombe dans inbox/<sujet>.
        inbox_folder = library.config.inbox_folder
        inbox_mode = bool(library.config.inbox_mode) and not requested_folder
        target_folder = folder

        if inbox_mode:
            output_dir = str(library.root / inbox_folder / slugify(cleaned))
            target_folder = inbox_folder
        else:
            library.ensure_folder(folder)
            output_dir = str(library.root / folder)

        job = jobs.submit(
            request=raw_query,
            folder=target_folder,
            output_dir=output_dir,
            limit=limit,
            source=source,
            orientation=orientation,
            min_side=min_side,
            inbox_mode=inbox_mode,
            inbox_folder=inbox_folder,
            library_ref=library,
        )
        return jsonify(ok=True, job=job), 202

    @app.get("/api/jobs")
    def api_jobs():
        return jsonify(ok=True, active=jobs.active())

    @app.get("/api/jobs/<job_id>")
    def api_job(job_id: str):
        return jsonify(ok=True, job=jobs.get(job_id))

    @app.post("/api/jobs/<job_id>/cancel")
    def api_job_cancel(job_id: str):
        try:
            jobs.cancel(job_id)
        except KeyError:
            raise ApiError("tache introuvable", 404)
        return jsonify(ok=True, cancelled=True)

    @app.post("/api/jobs/<job_id>/resume")
    def api_job_resume(job_id: str):
        try:
            job = jobs.resume(job_id)
        except KeyError:
            raise ApiError("tache introuvable", 404)
        if job is None:
            raise ApiError("tache deja en cours", 409)
        return jsonify(ok=True, job=job), 202

    # Au demarrage : purge des vieilles miniatures et de la corbeille expiree
    try:
        cache_purge()
        library.list_trash(days=max(0, int(config.trash_days)))
    except Exception:
        pass

    return app
