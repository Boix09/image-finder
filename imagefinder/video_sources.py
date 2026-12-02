"""Recherche de videos courtes pour illustrer une fiche produit.

Trois sources, une seule forme de resultat :

    {
      "id": "...",            identifiant unique (prefixe par la source)
      "source": "pexels",     pexels | pixabay | wikimedia
      "title": "...",
      "poster": "https://…",  image d'apercu (obligatoire pour la grille)
      "url": "https://…",     fichier video a telecharger
      "page": "https://…",    page d'origine (credit / licence)
      "author": "...",
      "duration": 12.4,       secondes (0 si inconnue)
      "width": 1080,
      "height": 1920,
      "vertical": true,
      "bytes": 4200000,       taille du fichier (0 si inconnue)
    }

Wikimedia fonctionne sans cle ; Pexels et Pixabay exigent une cle gratuite.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

AGENT = "ImageFinder/3.21 (recherche de videos; contact: utilisateur local)"
DELAI = 12.0
DUREE_MAX = 30.0          # au-dela, un clip n'illustre plus une fiche produit
TAILLE_MAX = 40 * 1024 * 1024


# Un nom de produit precis (« iphone ») ne renvoie presque rien dans les
# banques de stock : leurs clips sont etiquetes par contenu (« smartphone »,
# « phone in hand »). En dessous de SEUIL_RELANCE resultats, on relance donc
# automatiquement sur des termes plus larges.
SEUIL_RELANCE = 6
TERMES_MAX_RELANCE = 2
SUGGESTIONS = {
    "iphone": ["smartphone", "phone in hand", "unboxing"],
    "ipad": ["tablet", "tablet in hand"],
    "macbook": ["laptop", "laptop on desk"],
    "airpods": ["earbuds", "headphones"],
    "samsung": ["smartphone", "android phone"],
    "galaxy": ["smartphone", "android phone"],
    "pixel": ["smartphone", "android phone"],
    "xbox": ["game console", "controller"],
    "playstation": ["game console", "controller"],
    "ps5": ["game console", "controller"],
    "nintendo": ["game console", "controller"],
    "telephone": ["smartphone", "phone in hand"],
    "portable": ["smartphone", "laptop"],
    "montre": ["watch", "wrist watch"],
    "chaussures": ["shoes", "sneakers"],
    "basket": ["sneakers", "shoes"],
    "ordinateur": ["laptop", "computer"],
    "casque": ["headphones", "earphones"],
    "ecouteurs": ["earbuds", "earphones"],
    "sac": ["handbag", "bag"],
    "cosmetique": ["cosmetics", "makeup product"],
    "parfum": ["perfume", "fragrance"],
    "voiture": ["car", "vehicle"],
    "meuble": ["furniture", "furniture product"],
    "cuisine": ["kitchen", "cooking"],
    "unboxing": ["unboxing product", "opening box"],
    "deballage": ["unboxing product", "opening box"],
}


def sans_accents(texte: str) -> str:
    """« Telephone » accentue -> « telephone » (comparaison des suggestions)."""
    table = str.maketrans("àâäéèêëîïôöùûüç", "aaaeeeeiioouuuc")
    return (texte or "").lower().translate(table)


def suggestions_pour(requete: str) -> list[str]:
    """Termes plus larges a essayer quand la requete exacte ne donne rien."""
    normalisee = sans_accents(requete).strip()
    mots = normalisee.split()
    trouves: list[str] = []
    for cle, termes in SUGGESTIONS.items():
        if cle in normalisee or any(cle in mot for mot in mots):
            for terme in termes:
                if terme not in trouves:
                    trouves.append(terme)
    # Pas de repli generique (« product », « close up ») : il ramenait des
    # clips hors sujet pour « chat » ou « football ». Mieux vaut zero resultat
    # qu une video fausse sur une fiche produit.
    return trouves[:TERMES_MAX_RELANCE]

def _lire_json(url: str, entetes: dict | None = None) -> dict:
    requete = urllib.request.Request(url, headers={"User-Agent": AGENT, **(entetes or {})})
    with urllib.request.urlopen(requete, timeout=DELAI) as reponse:
        return json.loads(reponse.read().decode("utf-8", "replace"))


def _secondes(texte: str) -> float:
    """« PT12.5S » ou « 00:12 » -> secondes."""
    if not texte:
        return 0.0
    trouve = re.fullmatch(r"PT(?:(\d+)M)?(?:([\d.]+)S)?", str(texte).strip())
    if trouve:
        minutes = float(trouve.group(1) or 0)
        return round(minutes * 60 + float(trouve.group(2) or 0), 1)
    morceaux = str(texte).split(":")
    try:
        nombres = [float(morceau) for morceau in morceaux]
    except ValueError:
        return 0.0
    total = 0.0
    for nombre in nombres:
        total = total * 60 + nombre
    return round(total, 1)


def _normaliser(entree: dict) -> dict:
    """Complete et filtre un resultat brut."""
    largeur = int(entree.get("width") or 0)
    hauteur = int(entree.get("height") or 0)
    entree["width"] = largeur
    entree["height"] = hauteur
    entree["vertical"] = hauteur > largeur > 0
    entree["duration"] = float(entree.get("duration") or 0)
    entree["bytes"] = int(entree.get("bytes") or 0)
    return entree


def _acceptable(video: dict) -> bool:
    if not video.get("url") or not video.get("poster"):
        return False
    if video["duration"] and video["duration"] > DUREE_MAX:
        return False
    if video["bytes"] and video["bytes"] > TAILLE_MAX:
        return False
    return True


# ── Pexels ────────────────────────────────────────────────────────────────


def chercher_pexels(requete: str, cle: str, nombre: int = 15) -> list[dict]:
    if not cle:
        return []
    url = "https://api.pexels.com/v1/videos/search?" + urllib.parse.urlencode(
        {"query": requete, "per_page": max(1, min(80, nombre)), "size": "medium"}
    )
    donnees = _lire_json(url, {"Authorization": cle})
    resultats = []
    for item in donnees.get("videos", []):
        fichiers = item.get("video_files") or []
        # on prefere un fichier « hd » raisonnable, sinon le plus petit
        choisi = None
        for fichier in sorted(
            (f for f in fichiers if f.get("link")),
            key=lambda f: (f.get("width") or 0) * (f.get("height") or 0),
        ):
            if (fichier.get("width") or 0) <= 1920:
                choisi = fichier
        if choisi is None and fichiers:
            choisi = min(fichiers, key=lambda f: (f.get("width") or 0))
        if choisi is None:
            continue
        resultats.append(
            _normaliser(
                {
                    "id": f"pexels-{item.get('id')}",
                    "source": "pexels",
                    "title": (item.get("user") or {}).get("name") or "Clip Pexels",
                    "poster": item.get("image") or "",
                    "url": choisi.get("link") or "",
                    "page": item.get("url") or "",
                    "author": (item.get("user") or {}).get("name") or "",
                    "duration": item.get("duration") or 0,
                    "width": choisi.get("width") or item.get("width") or 0,
                    "height": choisi.get("height") or item.get("height") or 0,
                    "bytes": 0,
                }
            )
        )
    return [video for video in resultats if _acceptable(video)]


# ── Pixabay ───────────────────────────────────────────────────────────────


def chercher_pixabay(requete: str, cle: str, nombre: int = 15) -> list[dict]:
    if not cle:
        return []
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
        {"key": cle, "q": requete, "per_page": max(3, min(200, nombre)), "safesearch": "true"}
    )
    donnees = _lire_json(url)
    resultats = []
    for item in donnees.get("hits", []):
        variantes = item.get("videos") or {}
        choisi = None
        for nom in ("medium", "small", "tiny", "large"):
            variante = variantes.get(nom) or {}
            if variante.get("url"):
                choisi = variante
                break
        if choisi is None:
            continue
        resultats.append(
            _normaliser(
                {
                    "id": f"pixabay-{item.get('id')}",
                    "source": "pixabay",
                    "title": item.get("tags") or "Clip Pixabay",
                    "poster": (variantes.get("medium") or variantes.get("small") or {}).get("thumbnail")
                    or item.get("picture_id")
                    and f"https://i.vimeocdn.com/video/{item.get('picture_id')}_295x166.jpg"
                    or "",
                    "url": choisi.get("url") or "",
                    "page": item.get("pageURL") or "",
                    "author": item.get("user") or "",
                    "duration": item.get("duration") or 0,
                    "width": choisi.get("width") or 0,
                    "height": choisi.get("height") or 0,
                    "bytes": choisi.get("size") or 0,
                }
            )
        )
    return [video for video in resultats if _acceptable(video)]


# ── Wikimedia Commons (sans cle) ──────────────────────────────────────────


def chercher_wikimedia(requete: str, nombre: int = 12) -> list[dict]:
    """Videos libres de Commons : utile sans aucune cle API."""
    recherche = urllib.parse.urlencode(
        {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": f"filetype:video {requete}",
            "gsrnamespace": "6",
            "gsrlimit": str(max(1, min(50, nombre))),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": "640",
        }
    )
    donnees = _lire_json("https://commons.wikimedia.org/w/api.php?" + recherche)
    pages = (donnees.get("query") or {}).get("pages") or {}
    resultats = []
    for page in pages.values():
        infos = (page.get("imageinfo") or [{}])[0]
        mime = infos.get("mime") or ""
        if "video" not in mime and not str(infos.get("url", "")).lower().endswith(
            (".webm", ".ogv", ".mp4")
        ):
            continue
        metadonnees = infos.get("extmetadata") or {}
        resultats.append(
            _normaliser(
                {
                    "id": f"wikimedia-{page.get('pageid')}",
                    "source": "wikimedia",
                    "title": page.get("title", "").removeprefix("File:"),
                    "poster": infos.get("thumburl") or "",
                    "url": infos.get("url") or "",
                    "page": infos.get("descriptionurl") or "",
                    "author": (metadonnees.get("Artist") or {}).get("value", "")[:120],
                    "duration": _secondes((metadonnees.get("Duration") or {}).get("value", "")),
                    "width": infos.get("width") or 0,
                    "height": infos.get("height") or 0,
                    "bytes": infos.get("size") or 0,
                }
            )
        )
    return [video for video in resultats if _acceptable(video)]


# ── Internet Archive (sans cle) ───────────────────────────────────
# Pexels suspend les nouvelles cles : Archive.org reste ouvert, sans compte.
# En revanche beaucoup de clips y sont CC BY-NC-ND (non commercial) : on ne
# garde donc QUE les licences utilisables dans une boutique.
IA_LICENCES_OK = (
    "publicdomain/zero",
    "publicdomain/mark",
    "licenses/by/",
    "licenses/by-sa/",
)
IA_LICENCES_KO = ("/by-nc", "/by-nd", "/by-nc-sa", "/by-nc-nd")


def licence_commerciale(url: str) -> bool:
    """Vrai si la licence autorise un usage commercial sans derivatives interdits."""
    bas = (url or "").lower()
    if not bas:
        return False
    if any(motif in bas for motif in IA_LICENCES_KO):
        return False
    return any(motif in bas for motif in IA_LICENCES_OK)


def _fichier_archive(fichiers: list[dict]) -> dict | None:
    """Plus petit mp4 sous le plafond de taille (evite les masters de 2 Go)."""
    candidats = []
    for fichier in fichiers:
        nom = str(fichier.get("name") or "")
        if not nom.lower().endswith((".mp4", ".webm", ".ogv")):
            continue
        taille = int(fichier.get("size") or 0)
        if taille > TAILLE_MAX:
            continue
        candidats.append({"nom": nom, "taille": taille})
    if not candidats:
        return None
    return min(candidats, key=lambda item: item["taille"] or 10 ** 12)


def chercher_internet_archive(requete: str, nombre: int = 10) -> list[dict]:
    """Videos d archive.org, licences commerciales uniquement, sans cle."""
    from concurrent.futures import ThreadPoolExecutor

    parametres = {
        "q": f"({requete}) AND mediatype:movies",
        "fl[]": ["identifier", "title", "licenseurl", "creator"],
        "rows": str(max(20, min(120, nombre * 6))),
        "page": "1",
        "output": "json",
        "sort[]": "downloads desc",
    }
    url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
        parametres, doseq=True
    )
    docs = (_lire_json(url).get("response") or {}).get("docs") or []
    retenus = [
        doc
        for doc in docs
        if licence_commerciale(str(doc.get("licenseurl") or ""))
    ][:nombre]
    if not retenus:
        return []

    def details(doc: dict) -> dict | None:
        identifiant = str(doc.get("identifier") or "")
        if not identifiant:
            return None
        try:
            meta = _lire_json(f"https://archive.org/metadata/{identifiant}")
        except Exception:  # noqa: BLE001 - un element casse ne bloque pas la liste
            return None
        fichier = _fichier_archive(meta.get("files") or [])
        if fichier is None:
            return None
        metadonnees = meta.get("metadata") or {}
        return _normaliser(
            {
                "id": f"archive-{identifiant}",
                "source": "archive",
                "title": doc.get("title") or metadonnees.get("title") or identifiant,
                "poster": f"https://archive.org/services/img/{identifiant}",
                "url": f"https://archive.org/download/{identifiant}/"
                + urllib.parse.quote(fichier["nom"]),
                "page": f"https://archive.org/details/{identifiant}",
                "author": str(doc.get("creator") or metadonnees.get("creator") or ""),
                "duration": _secondes(metadonnees.get("length") or ""),
                "width": int(metadonnees.get("width") or 0),
                "height": int(metadonnees.get("height") or 0),
                "bytes": fichier["taille"],
                "license": str(doc.get("licenseurl") or ""),
            }
        )

    with ThreadPoolExecutor(max_workers=4) as serveur:
        resultats = list(serveur.map(details, retenus))
    return [video for video in resultats if video is not None and _acceptable(video)]

# ── agregateur ────────────────────────────────────────────────────────────


def _interroger(requete: str, cles: dict, nombre: int) -> tuple[list[dict], list[dict], list[str]]:
    """Une passe sur les trois sources : (videos, rapport, sources en panne)."""
    videos: list[dict] = []
    rapport: list[dict] = []
    pannes: list[str] = []
    appels = [
        ("pexels", lambda: chercher_pexels(requete, cles.get("pexels", ""), nombre)),
        ("pixabay", lambda: chercher_pixabay(requete, cles.get("pixabay", ""), nombre)),
        ("wikimedia", lambda: chercher_wikimedia(requete, nombre)),
        ("archive", lambda: chercher_internet_archive(requete, nombre)),
    ]
    for nom, appel in appels:
        try:
            trouvees = appel()
            rapport.append({"source": nom, "nombre": len(trouvees), "erreur": ""})
            videos.extend(trouvees)
        except Exception as erreur:  # noqa: BLE001 - une source en panne ne bloque pas
            rapport.append({"source": nom, "nombre": 0, "erreur": str(erreur)[:160]})
            if nom not in pannes:
                pannes.append(nom)
    return videos, rapport, pannes


def chercher_videos(
    requete: str,
    cles: dict | None = None,
    nombre: int = 15,
    vertical: bool = False,
) -> dict:
    """Interroge toutes les sources, puis relance sur des termes plus larges.

    Un nom de produit precis ne donne presque rien : si la requete exacte
    rend moins de SEUIL_RELANCE clips, on rejoue avec des termes de contenu
    (« iphone » -> « smartphone », « phone in hand ») et on fusionne.
    """
    cles = cles or {}
    requete = (requete or "").strip()[:120]
    if not requete:
        return {"ok": False, "error": "requete vide", "videos": [], "sources": []}

    videos, rapport, pannes = _interroger(requete, cles, nombre)
    termes = [requete]
    supplementaires: list[dict] = []
    if len(videos) < SEUIL_RELANCE:
        for terme in suggestions_pour(requete):
            autres, rapport_autre, pannes_autre = _interroger(terme, cles, nombre)
            termes.append(terme)
            if autres:
                supplementaires.append({"terme": terme, "nombre": len(autres)})
                videos.extend(autres)
            pannes.extend(nom for nom in pannes_autre if nom not in pannes)

    vus: set[str] = set()
    uniques = []
    for video in sorted(videos, key=lambda v: (not v["vertical"], -v["width"])):
        cle = video["url"].split("?")[0]
        if cle in vus:
            continue
        vus.add(cle)
        uniques.append(video)
    if vertical:
        uniques = [video for video in uniques if video["vertical"]]

    sources_absentes = [
        nom for nom in ("pexels", "pixabay") if not cles.get(nom)
    ]
    return {
        "ok": True,
        "query": requete,
        "videos": uniques,
        "total": len(uniques),
        "sources": rapport,
        "sources_sans_cle": sources_absentes,
        "sources_en_panne": pannes,
        "termes_utilises": termes,
        "sources_supplementaires": supplementaires,
    }
