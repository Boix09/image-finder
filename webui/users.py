"""Comptes de l'interface web : mots de passe hachés (scrypt) et stockage JSON.

Le fichier est relu automatiquement quand il change sur le disque : ajouter ou
supprimer un compte depuis la console prend effet sans redémarrer le serveur.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

NOM_RE = re.compile(r"^[A-Za-z0-9._-]{2,32}$")
ROLES = ("owner", "lecteur")
LONGUEUR_MIN = 8
# n=65536 => 67 Mo de memoire par essai (~1 s sur un PC de bureau). Couter
# cher est le but : cela ralentit fortement une attaque hors ligne sur le fichier
# des empreintes. Les empreintes plus anciennes (n=16384) restent valides et sont
# rehachees automatiquement a la premiere connexion reussie.
PARAMS = {"n": 65536, "r": 8, "p": 1}
# reference pour les tests : les fixtures alle gent le hachage mais cette copie reste
PARAMS_DEFAUT = dict(PARAMS)
MAXMEM = 192 * 1024 * 1024
TAILLE = 32


def _maintenant() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def hacher(mot_de_passe: str) -> str:
    """Empreinte scrypt : scrypt$n$r$p$sel$hash (base64 URL sans remplissage)."""
    if not mot_de_passe:
        raise ValueError("mot de passe vide")
    sel = secrets.token_bytes(16)
    derive = hashlib.scrypt(
        mot_de_passe.encode("utf-8"),
        salt=sel,
        n=PARAMS["n"],
        r=PARAMS["r"],
        p=PARAMS["p"],
        dklen=TAILLE,
        maxmem=MAXMEM,
    )
    return "scrypt${n}${r}${p}${sel}${hash}".format(
        n=PARAMS["n"],
        r=PARAMS["r"],
        p=PARAMS["p"],
        sel=base64.urlsafe_b64encode(sel).decode().rstrip("="),
        hash=base64.urlsafe_b64encode(derive).decode().rstrip("="),
    )


def verifier_mot_de_passe(mot_de_passe: str, empreinte: str) -> bool:
    """Compare un mot de passe à une empreinte, en temps constant."""
    if not mot_de_passe or not empreinte:
        return False
    try:
        algorithme, n, r, p, sel_b64, hash_b64 = empreinte.split("$")
    except ValueError:
        return False
    if algorithme != "scrypt":
        return False
    try:
        sel = base64.urlsafe_b64decode(sel_b64 + "=" * (-len(sel_b64) % 4))
        attendu = base64.urlsafe_b64decode(hash_b64 + "=" * (-len(hash_b64) % 4))
        derive = hashlib.scrypt(
            mot_de_passe.encode("utf-8"),
            salt=sel,
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(attendu),
            maxmem=MAXMEM,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derive, attendu)


def a_rehacher(empreinte: str) -> bool:
    """Vrai si l'empreinte utilise des parametres plus faibles qu'aujourd'hui."""
    try:
        algorithme, n, r, p, _sel, _hash = empreinte.split("$")
    except ValueError:
        return True
    if algorithme != "scrypt":
        return True
    return (int(n), int(r), int(p)) != (PARAMS["n"], PARAMS["r"], PARAMS["p"])


def valider_nom(nom: str) -> str:
    nom = (nom or "").strip()
    if not NOM_RE.match(nom):
        raise ValueError(
            "nom de compte invalide : 2 a 32 caracteres, lettres, chiffres, "
            "point, tiret ou souligne"
        )
    return nom


def valider_mot_de_passe(mot_de_passe: str) -> str:
    if len(mot_de_passe or "") < LONGUEUR_MIN:
        raise ValueError(f"mot de passe trop court ({LONGUEUR_MIN} caracteres minimum)")
    return mot_de_passe


class Comptes:
    """Registre des comptes, stocke dans un fichier JSON."""

    def __init__(self, chemin: str | Path) -> None:
        self.chemin = Path(chemin).expanduser()
        self._verrou = threading.RLock()
        self._cache: dict | None = None
        self._signature: tuple[float, int] | None = None

    # ── lecture / ecriture ────────────────────────────────────────────
    def _signature_disque(self) -> tuple[float, int]:
        try:
            stat = self.chemin.stat()
        except OSError:
            return (0.0, 0)
        return (stat.st_mtime, stat.st_size)

    def _charger(self) -> dict:
        with self._verrou:
            signature = self._signature_disque()
            if self._cache is not None and signature == self._signature:
                return self._cache
            donnees: dict = {"version": 1, "users": []}
            try:
                texte = self.chemin.read_text(encoding="utf-8")
            except OSError:
                texte = ""
            if texte.strip():
                try:
                    charge = json.loads(texte)
                    if isinstance(charge, dict) and isinstance(
                        charge.get("users"), list
                    ):
                        donnees = charge
                except json.JSONDecodeError:
                    donnees = {"version": 1, "users": []}
            self._cache = donnees
            self._signature = signature
            return donnees

    def _enregistrer(self, donnees: dict) -> None:
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        descripteur, temporaire = tempfile.mkstemp(
            prefix=".users-", suffix=".tmp", dir=str(self.chemin.parent)
        )
        try:
            with os.fdopen(descripteur, "w", encoding="utf-8") as poignee:
                json.dump(donnees, poignee, ensure_ascii=False, indent=2)
                poignee.write("\n")
            os.replace(temporaire, self.chemin)
        finally:
            try:
                os.unlink(temporaire)
            except OSError:
                pass
        self._cache = donnees
        self._signature = self._signature_disque()

    # ── consultation ──────────────────────────────────────────────────
    def a_des_comptes(self) -> bool:
        return bool(self._charger().get("users"))

    def lister(self) -> list[dict]:
        """Comptes sans les empreintes (affichage)."""
        return [
            {
                "name": entree.get("name", ""),
                "role": entree.get("role", "lecteur"),
                "created": entree.get("created", ""),
                "updated": entree.get("updated", ""),
            }
            for entree in self._charger().get("users", [])
        ]

    def existe(self, nom: str) -> bool:
        nom = (nom or "").strip().lower()
        return any(
            entree.get("name", "").lower() == nom
            for entree in self._charger().get("users", [])
        )

    def role(self, nom: str) -> str:
        nom = (nom or "").strip().lower()
        for entree in self._charger().get("users", []):
            if entree.get("name", "").lower() == nom:
                return entree.get("role", "lecteur")
        return ""

    def verifier(self, nom: str, mot_de_passe: str) -> bool:
        nom = (nom or "").strip().lower()
        for entree in self._charger().get("users", []):
            if entree.get("name", "").lower() == nom:
                empreinte = entree.get("hash", "")
                if not verifier_mot_de_passe(mot_de_passe, empreinte):
                    return False
                if a_rehacher(empreinte):
                    # parametres renforces : on rehache avec le mot de passe en
                    # clair dont on dispose ici meme
                    try:
                        self.definir_mot_de_passe(entree.get("name", nom), mot_de_passe)
                    except ValueError:
                        pass
                return True
        # Comparaison factice : evite de reveler qu'un compte n'existe pas.
        verifier_mot_de_passe(mot_de_passe or "-", hacher("-"))
        return False

    # ── modifications ─────────────────────────────────────────────────
    def ajouter(self, nom: str, mot_de_passe: str, role: str = "lecteur") -> dict:
        nom = valider_nom(nom)
        valider_mot_de_passe(mot_de_passe)
        if role not in ROLES:
            raise ValueError(f"role inconnu : {role} (valeurs : {', '.join(ROLES)})")
        donnees = self._charger()
        if any(
            entree.get("name", "").lower() == nom.lower()
            for entree in donnees.get("users", [])
        ):
            raise ValueError(f"le compte « {nom} » existe deja")
        donnees.setdefault("users", []).append(
            {
                "name": nom,
                "role": role,
                "hash": hacher(mot_de_passe),
                "created": _maintenant(),
                "updated": _maintenant(),
            }
        )
        self._enregistrer(donnees)
        return {"name": nom, "role": role}

    def definir_mot_de_passe(self, nom: str, mot_de_passe: str) -> None:
        nom = valider_nom(nom)
        valider_mot_de_passe(mot_de_passe)
        donnees = self._charger()
        for entree in donnees.get("users", []):
            if entree.get("name", "").lower() == nom.lower():
                entree["hash"] = hacher(mot_de_passe)
                entree["updated"] = _maintenant()
                self._enregistrer(donnees)
                return
        raise ValueError(f"compte inconnu : {nom}")

    def definir_role(self, nom: str, role: str) -> None:
        if role not in ROLES:
            raise ValueError(f"role inconnu : {role}")
        donnees = self._charger()
        for entree in donnees.get("users", []):
            if entree.get("name", "").lower() == nom.strip().lower():
                entree["role"] = role
                entree["updated"] = _maintenant()
                self._enregistrer(donnees)
                return
        raise ValueError(f"compte inconnu : {nom}")

    def supprimer(self, nom: str) -> None:
        nom = nom.strip().lower()
        donnees = self._charger()
        restants = [
            entree
            for entree in donnees.get("users", [])
            if entree.get("name", "").lower() != nom
        ]
        if len(restants) == len(donnees.get("users", [])):
            raise ValueError(f"compte inconnu : {nom}")
        donnees["users"] = restants
        self._enregistrer(donnees)

    def assurer(self, nom: str, mot_de_passe: str, role: str = "owner") -> bool:
        """Cree le compte s'il n'existe pas encore (amorcage)."""
        if self.existe(nom):
            return False
        self.ajouter(nom, mot_de_passe, role)
        return True
