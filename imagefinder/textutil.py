from __future__ import annotations

import html
import re
import unicodedata

PROVIDER_WEIGHTS = {
    "Yandex Images": 1.0,
    "Pinterest": 0.95,
    "Behance": 0.90,
    "Dribbble": 0.90,
    "Flickr": 0.85,
    "500px": 0.90,
    "DuckDuckGo": 1.0,
    "Openverse": 0.9,
    "Wikimedia Commons": 0.85,
}

FILLER_WORDS = {
    # articles et petits mots
    "le", "la", "les", "l", "un", "une", "des", "de", "du", "d",
    "au", "aux", "et", "ou", "a", "the", "an", "of", "in", "on", "for", "with",
    "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix",
    "onze", "douze", "treize", "quatorze", "quinze", "seize", "vingt",
    "trente", "cinquante", "cent", "quelques", "plusieurs", "some", "many",
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "10",
    "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "top",
    # demandes
    "je", "j", "tu", "vous", "nous", "il", "elle", "on", "me", "moi", "te", "toi",
    "veux", "voudrais", "aimerais", "souhaite", "peux", "pouvez",
    "telecharge", "telecharges", "telechargez", "telecharger", "telechargement",
    "cherche", "cherches", "cherchez", "chercher", "recherche", "recherches",
    "recherchez", "rechercher", "trouve", "trouves", "trouvez", "trouver",
    "recupere", "recuperes", "recuperez", "recuperer",
    "donne", "donnes", "donnez", "donner", "montre", "montrez", "montrer",
    "affiche", "affichez", "afficher", "genere", "generes", "generez", "generer",
    "cree", "crees", "creez", "creer", "fais", "faites", "faire",
    "download", "downloads", "find", "search", "get", "show", "give",
    # politesse
    "stp", "svp", "please", "plait", "plais", "s",
    # nature de l'image
    "image", "images", "photo", "photos", "picture", "pictures", "pic", "pics",
    # qualificatifs
    "plus", "belle", "belles", "beau", "beaux", "joli", "jolie", "jolies",
    "populaire", "populaires", "meilleur", "meilleure", "meilleurs", "meilleures",
    "adapte", "adaptee", "adaptes", "adaptees",
    "pertinent", "pertinente", "pertinents", "pertinentes",
    "gratuit", "gratuite", "gratuits", "gratuites",
}

STOPWORDS = {
    "de", "du", "des", "la", "le", "les", "un", "une", "et", "and", "the",
    "of", "a", "an", "to", "in", "on", "for", "with", "sur", "dans", "pour",
    "avec", "par", "au", "aux", "image", "images", "photo", "photos",
    "picture", "pictures", "wallpaper", "wallpapers", "best", "top", "new",
    "latest", "high", "quality", "hd",
}

SYNONYMS = {
    "voiture": {"car", "auto", "automobile", "vehicle"},
    "car": {"voiture", "auto", "automobile"},
    "chat": {"cat", "kitten"},
    "chien": {"dog", "puppy"},
    "maison": {"house", "home"},
    "paysage": {"landscape", "scenery"},
    "montagne": {"mountain"},
    "mer": {"sea", "ocean"},
    "plage": {"beach"},
    "fleur": {"flower"},
    "nourriture": {"food"},
    "ville": {"city"},
    "femme": {"woman"},
    "homme": {"man"},
    "enfant": {"child"},
    "oiseau": {"bird"},
    "cheval": {"horse"},
    "moto": {"motorcycle"},
    "avion": {"airplane", "plane"},
    "bateau": {"boat"},
    "espace": {"space"},
}

FOLDER_PATTERN = re.compile(
    r"\s*(?:dans|vers)\s+(?:le\s+|la\s+|un\s+|une\s+)?"
    r"(?:dossier|r[ée]pertoire)\s+[\"']?(.+?)[\"']?\s*$",
    re.IGNORECASE,
)


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = text.encode("ascii", "ignore").decode("ascii")
    return text.lower()


def split_folder(text: str) -> tuple[str, str | None]:
    match = FOLDER_PATTERN.search(text or "")
    if not match:
        return (text or "").strip(), None
    folder = match.group(1).strip(" .,;\"'")
    if not folder:
        return (text or "").strip(), None
    return (text or "")[: match.start()].strip(" ,;"), folder


def clean_query(text: str) -> str:
    text = re.sub(
        r"[,\s]+(?:s['’]?il te plait|stp|svp|please)\s*$", "", text or "",
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\s+(?:sur|on)\s+(?:internet|le net|le web|google)\s*$", "", text,
        flags=re.IGNORECASE,
    )
    words = re.findall(r"[^\W_]+", text, flags=re.UNICODE)
    index = 0
    while index < len(words) and fold(words[index]) in FILLER_WORDS:
        index += 1
    query = " ".join(words[index:]).strip()
    if not query:
        raise ValueError("precisez un sujet, par exemple : voiture de sport")
    return query


def strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _stem(word: str) -> str:
    word = fold(word)
    if len(word) > 3 and word.endswith(("s", "x")):
        word = word[:-1]
    return word


def meaningful_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for word in re.findall(r"[^\W_]+", text or "", flags=re.UNICODE):
        token = _stem(word)
        if len(token) < 3 or token in STOPWORDS:
            continue
        tokens.add(token)
    expanded = set(tokens)
    for token in tokens:
        expanded.update(SYNONYMS.get(token, set()))
    return expanded


# Mots qui signalent un visuel "technique" plutot qu'une photo du sujet demande.
VISUAL_NOISE_TOKENS = {
    "logo", "logos", "icon", "icons", "icone", "icones", "pictogramme", "pictogram",
    "clipart", "svg", "vector", "vectoriel", "vectorielle", "emoji",
    "diagram", "diagramme", "schema", "graphique", "chart", "carte", "map",
    "screenshot", "capture", "captureecran", "plan", "blason", "coat", "arms",
    "drapeau", "flag", "tampon", "stamp", "timbre", "affiche", "poster",
}

WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _title_words(title: str) -> list[str]:
    """Mots significatifs du titre, dans l'ordre (sans doublon)."""
    words: list[str] = []
    for raw in WORD_RE.findall(title or ""):
        token = _stem(raw)
        if len(token) < 3 or token in STOPWORDS or token in words:
            continue
        words.append(token)
    return words


def metadata_score(
    title: str,
    rank: int,
    provider: str,
    query: str,
    weights: dict[str, float] | None = None,
) -> float:
    query_tokens = meaningful_tokens(query)
    words = _title_words(title)
    title_tokens = set(words)

    if query_tokens:
        matched = query_tokens & title_tokens
        # rappel : quelle part de la demande est presente dans le titre
        recall = len(matched) / len(query_tokens)
        # precision : quelle part du titre parle vraiment de la demande
        precision = len(matched) / max(1, min(len(words), 8))
    else:
        recall = precision = 0.5

    # La correspondance exacte doit tenir sur des mots entiers : "chat" ne doit
    # pas compter comme une phrase presente dans "chatoyant" ou "chateau".
    folded_query = fold(query).strip()
    folded_title = fold(title)
    phrase = 0.0
    lead = 0.0
    if folded_query:
        pattern = r"(?<![\w])" + re.escape(folded_query) + r"(?![\w])"
        if re.search(pattern, folded_title):
            phrase = 1.0
            query_words = [_stem(word) for word in folded_query.split()]
            query_words = [word for word in query_words if word]
            if query_words:
                for index, word in enumerate(words[:3]):
                    if word in query_words:
                        # le sujet est annonce des le debut du titre
                        lead = 1.0 if index == 0 else 0.5
                        break

    rank_score = max(0.0, 1.0 - (max(rank, 1) - 1) / 50.0)
    table = weights if weights else PROVIDER_WEIGHTS
    provider_score = table.get(provider, 0.5)

    score = (
        0.40 * rank_score
        + 0.20 * recall
        + 0.12 * precision
        + 0.10 * phrase
        + 0.08 * lead
        + 0.10 * provider_score
    )

    # Un logo ou une icone ne repond presque jamais a une demande de photo
    # (sauf si c'est explicitement demande).
    if query_tokens and any(
        word in VISUAL_NOISE_TOKENS for word in title_tokens
    ) and not (title_tokens & VISUAL_NOISE_TOKENS) & query_tokens:
        score *= 0.85

    return round(score, 6)


def parse_query(query: str) -> tuple[str, list[str]]:
    """Separe une demande en sujet positif et mots exclus.

    "chat -logo" -> ("chat", ["logo"])
    'sac -"sac a dos"' -> ("sac", ["sac a dos"])
    """
    import shlex

    try:
        words = shlex.split(query or "")
    except ValueError:
        words = (query or "").split()
    positive: list[str] = []
    negative: list[str] = []
    for word in words:
        if len(word) > 1 and word.startswith("-"):
            term = word[1:].strip(".,;:!?").strip()
            if len(term) < 2:
                continue
            term = fold(term)
            negative.append(term if " " in term else _stem(term))
            continue
        positive.append(word)
    return " ".join(positive).strip(), negative


def is_excluded(text: str, negative: list[str]) -> bool:
    """Vrai si le texte contient un des mots exclus (mots entiers)."""
    if not negative:
        return False
    folded = fold(text or "")
    words = set(_stem(word) for word in WORD_RE.findall(folded))
    if words & set(negative):
        return True
    # expressions de plusieurs mots : "sac a main"
    for term in negative:
        if " " in term:
            pattern = r"(?<![\w])" + re.escape(term) + r"(?![\w])"
            if re.search(pattern, folded):
                return True
    return False


def matches_orientation(width: int, height: int, orientation: str) -> bool:
    if orientation == "any" or not width or not height:
        return True
    ratio = width / height
    if orientation == "landscape":
        return ratio >= 1.1
    if orientation == "portrait":
        return ratio <= 0.9
    if orientation == "square":
        return 0.9 <= ratio <= 1.1
    return True


def resolution_score(width: int, height: int, min_side: int) -> float:
    if not width or not height:
        return 0.55
    short, long = sorted((width, height))
    target = max(900, min_side)
    size = min(1.0, short / target)
    if min_side and short < min_side:
        size *= 0.35
    ratio = long / short if short else 1.0
    aspect = 1.0 if ratio <= 2.0 else max(0.25, 2.0 / ratio)
    return 0.80 * size + 0.20 * aspect
