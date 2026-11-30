"""Score de pertinence et choix de la vignette d'apercu."""

from imagefinder.service import preview_url
from imagefinder.sources import Candidate
from imagefinder.textutil import clean_query, metadata_score, split_folder


def candidate(image_url: str, thumbnail: str = "") -> Candidate:
    return Candidate(image_url=image_url, title="t", provider="p", thumbnail=thumbnail)


def test_phrase_exacte_ne_matche_pas_un_mot_plus_long():
    # "chat" ne doit pas etre considere comme present dans "chatoyant"
    dans_mot = metadata_score("Papier chatoyant 1.jpg", 1, "Yandex Images", "chat")
    mot_entier = metadata_score("Chat noir 2.jpg", 1, "Yandex Images", "chat")
    assert mot_entier > dans_mot


def test_icon_declassee_par_rapport_a_une_photo():
    # a rang egal, une icone doit passer derriere une photo du sujet
    icone = metadata_score("Circle-icons-chat.svg", 1, "Yandex Images", "chat")
    photo = metadata_score("Chat roux assis.jpg", 1, "Yandex Images", "chat")
    assert photo > icone


def test_icon_demandee_explicitement_n_est_pas_penalisee():
    icone = metadata_score("chat icon", 1, "Yandex Images", "chat icon")
    assert icone > 0.5


def test_fournisseur_fiable_mieux_classe():
    yandex = metadata_score("Chat", 5, "Yandex Images", "chat")
    inconnu = metadata_score("Chat", 5, "Source inconnue", "chat")
    assert yandex > inconnu


def test_poids_personnalises():
    baseline = metadata_score("Chat", 3, "Yandex Images", "chat")
    boost = metadata_score("Chat", 3, "Yandex Images", "chat", {"Yandex Images": 1.0})
    assert baseline == boost


def test_preview_url_utilise_la_miniature():
    c = candidate("https://exemple.test/full.jpg", "https://exemple.test/thumb.jpg")
    assert preview_url(c) == "https://exemple.test/thumb.jpg"


def test_preview_url_reduit_wikimedia():
    c = candidate(
        "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Photo.jpg/1920px-Photo.jpg"
    )
    assert "/260px-" in preview_url(c)


def test_preview_url_sans_miniature():
    c = candidate("https://exemple.test/full.jpg")
    assert preview_url(c) == "https://exemple.test/full.jpg"


def test_nettoyage_de_la_demande_et_dossier():
    texte, dossier = split_folder("telecharge 5 belles images de chat dans le dossier chats")
    assert clean_query(texte) == "chat"
    assert dossier == "chats"
