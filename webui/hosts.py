"""Correspondance entre les adresses (sous-domaines) et les comptes.

Chaque personne peut avoir sa propre adresse — `marie.letserver.dpdns.org` — et
cette adresse n'accepte que le compte correspondant. L'adresse generale
(`images.letserver.dpdns.org`) reste ouverte a tous les comptes autorises.
"""

from __future__ import annotations

import re
from pathlib import Path

HOSTNAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$")
NOM_COMPTE_RE = re.compile(r"^[a-z0-9._-]{2,32}$")


def normaliser_hote(brut: str) -> str:
    """Retire le port, l'eventuel www et met en minuscules."""
    hote = (brut or "").strip().lower()
    hote = hote.split(":")[0]
    if hote.startswith("["):  # IPv6
        return ""
    return hote


def domaine_valide(domaine: str) -> bool:
    return bool(HOSTNAME_RE.match((domaine or "").strip().lower()))


def hote_pour_compte(compte: str, domaine: str) -> str:
    """marie + letserver.dpdns.org -> marie.letserver.dpdns.org"""
    nom = (compte or "").strip().lower()
    domaine = (domaine or "").strip().lower()
    if not nom or not domaine:
        return ""
    if not NOM_COMPTE_RE.match(nom):
        return ""
    return f"{nom}.{domaine}"


def compte_pour_hote(
    hote: str,
    comptes: list[str],
    domaine: str,
    hote_general: str = "",
) -> str:
    """Compte impose par une adresse, ou chaine vide si l'adresse est generale.

    - `marie.domaine`  -> "marie" (seul ce compte peut entrer) ;
    - `images.domaine` -> ""      (tous les comptes autorises) ;
    - autre adresse    -> ""      (aucune restriction supplementaire).
    """
    hote = normaliser_hote(hote)
    domaine = (domaine or "").strip().lower()
    if not hote or not domaine or not hote.endswith("." + domaine):
        return ""
    prefixe = hote[: -(len(domaine) + 1)]
    if not prefixe or "." in prefixe:
        return ""
    if hote_general and hote == normaliser_hote(hote_general):
        return ""
    for compte in comptes:
        if compte.strip().lower() == prefixe:
            return compte.strip().lower()
    # adresse personnelle qui ne correspond a aucun compte : on refuse tout
    return f"?{prefixe}"


def domaine_depuis_config_tunnel(chemin: Path) -> str:
    """Deduit le domaine de base a partir du premier hostname configure."""
    try:
        texte = chemin.read_text(encoding="utf-8")
    except OSError:
        return ""
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        if ligne.startswith("- hostname:"):
            hote = ligne.split(":", 1)[1].strip().strip("\"'").lower()
            if hote.startswith("*."):
                hote = hote[2:]
            parties = hote.split(".")
            if len(parties) >= 2:
                return ".".join(parties[-3:]) if len(parties) >= 3 else hote
    return ""


def construire_ingress(
    domaine: str, general: str, comptes: list[str], port: int, service: str = ""
) -> list[tuple[str, str]]:
    """Liste (hostname, service) pour la configuration cloudflared."""
    cible = service or f"http://127.0.0.1:{port}"
    entrees: list[tuple[str, str]] = []
    if general:
        entrees.append((general, cible))
    vus = {general.lower()} if general else set()
    for compte in comptes:
        hote = hote_pour_compte(compte, domaine)
        if hote and hote not in vus:
            entrees.append((hote, cible))
            vus.add(hote)
    return entrees


def ecrire_config(
    chemin: Path, identifiant: str, identifiants: Path, entrees: list[tuple[str, str]]
) -> Path:
    """Ecrit un config.yml cloudflared avec une regle par adresse."""
    lignes = [
        f"tunnel: {identifiant}",
        f"credentials-file: {identifiants}",
        "",
        "ingress:",
    ]
    for hote, service in entrees:
        lignes.append(f"  - hostname: {hote}")
        lignes.append(f"    service: {service}")
    lignes.append("  - service: http_status:404")
    lignes.append("")
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("\n".join(lignes), encoding="utf-8")
    return chemin
