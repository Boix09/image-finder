"""Sessions des utilisateurs : qui est connecté, depuis où, et qui est bloqué.

L'authentification HTTP Basic n'a pas de session à détruire : le navigateur
renvoie les identifiants à chaque requête. Ce registre ajoute donc une couche
au-dessus — un cookie de session à durée de vie suivie — et permet de **couper**
un accès (blocage d'une empreinte compte + IP + navigateur) depuis la console.

Le fichier est relu automatiquement quand il change : la console et le serveur
peuvent tourner dans deux processus différents.
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

DUREE_INACTIVITE = 12 * 3600  # une session sans activite expire au bout de 12 h
DUREE_ABSOLUE = 7 * 24 * 3600  # et jamais plus de 7 jours, meme tres active
MAX_SESSIONS = 200


def _instant(valeur: float | None = None) -> str:
    moment = datetime.fromtimestamp(valeur or time.time(), tz=timezone.utc)
    return moment.replace(microsecond=0).isoformat()


def empreinte(compte: str, ip: str, navigateur: str) -> str:
    """Cle d'identification d'un acces : compte + adresse + navigateur."""
    compte = (compte or "").strip().lower()
    navigateur = (navigateur or "")[:120]
    return f"{compte}|{ip or '?'}|{navigateur}"


class Sessions:
    """Registre persistant des sessions et des blocages."""

    def __init__(
        self,
        chemin: str | Path,
        duree_inactivite: float = DUREE_INACTIVITE,
        duree_absolue: float = DUREE_ABSOLUE,
    ) -> None:
        self.chemin = Path(chemin).expanduser()
        self.duree_inactivite = float(duree_inactivite)
        self.duree_absolue = float(duree_absolue)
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
            donnees: dict = {"version": 1, "sessions": [], "blocks": []}
            try:
                texte = self.chemin.read_text(encoding="utf-8")
            except OSError:
                texte = ""
            if texte.strip():
                try:
                    charge = json.loads(texte)
                    if isinstance(charge, dict):
                        donnees["sessions"] = list(charge.get("sessions") or [])
                        donnees["blocks"] = list(charge.get("blocks") or [])
                except json.JSONDecodeError:
                    pass
            self._cache = donnees
            self._signature = signature
            return donnees

    def _enregistrer(self, donnees: dict) -> None:
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        descripteur, temporaire = tempfile.mkstemp(
            prefix=".sessions-", suffix=".tmp", dir=str(self.chemin.parent)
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

    def _nettoyer(self, donnees: dict) -> None:
        maintenant = time.time()
        donnees["sessions"] = [
            session
            for session in donnees.get("sessions", [])
            if maintenant - float(session.get("last_seen", 0)) < self.duree_inactivite
            and maintenant - float(session.get("created", 0)) < self.duree_absolue
            and not session.get("closed")
        ][:MAX_SESSIONS]
        donnees["blocks"] = [
            blocage
            for blocage in donnees.get("blocks", [])
            if blocage.get("until") in (None, 0)
            or float(blocage.get("until") or 0) > maintenant
        ]

    # ── blocages ──────────────────────────────────────────────────────
    def est_bloque(self, compte: str, ip: str, navigateur: str) -> bool:
        cle = empreinte(compte, ip, navigateur)
        maintenant = time.time()
        for blocage in self._charger().get("blocks", []):
            if blocage.get("key") != cle:
                continue
            limite = blocage.get("until")
            if limite in (None, 0) or float(limite) > maintenant:
                return True
        return False

    def bloquer(
        self, compte: str, ip: str, navigateur: str, secondes: float | None = None
    ) -> None:
        cle = empreinte(compte, ip, navigateur)
        donnees = self._charger()
        donnees["blocks"] = [
            blocage for blocage in donnees.get("blocks", []) if blocage.get("key") != cle
        ]
        donnees["blocks"].append(
            {
                "key": cle,
                "account": compte,
                "ip": ip,
                "browser": (navigateur or "")[:120],
                "blocked_at": _instant(),
                "until": (time.time() + secondes) if secondes else None,
            }
        )
        # les sessions de cette empreinte tombent immediatement
        donnees["sessions"] = [
            session
            for session in donnees.get("sessions", [])
            if empreinte(
                session.get("user", ""),
                session.get("ip", ""),
                session.get("browser", ""),
            )
            != cle
        ]
        self._nettoyer(donnees)
        self._enregistrer(donnees)

    def debloquer(self, compte: str, ip: str, navigateur: str) -> None:
        cle = empreinte(compte, ip, navigateur)
        donnees = self._charger()
        donnees["blocks"] = [
            blocage for blocage in donnees.get("blocks", []) if blocage.get("key") != cle
        ]
        self._enregistrer(donnees)

    def lister_blocages(self) -> list[dict]:
        maintenant = time.time()
        return [
            blocage
            for blocage in self._charger().get("blocks", [])
            if blocage.get("until") in (None, 0)
            or float(blocage.get("until") or 0) > maintenant
        ]

    # ── sessions ──────────────────────────────────────────────────────
    def ouvrir(self, compte: str, ip: str, navigateur: str) -> str | None:
        """Cree une session ; renvoie None si l'empreinte est bloquee."""
        if self.est_bloque(compte, ip, navigateur):
            return None
        donnees = self._charger()
        self._nettoyer(donnees)
        identifiant = secrets.token_urlsafe(24)
        maintenant = time.time()
        donnees["sessions"].append(
            {
                "id": identifiant,
                "user": (compte or "").strip(),
                "ip": ip,
                "browser": (navigateur or "")[:120],
                "created": maintenant,
                "last_seen": maintenant,
                "requests": 1,
            }
        )
        self._enregistrer(donnees)
        return identifiant

    def toucher(self, identifiant: str) -> dict | None:
        """Met a jour l'activite ; renvoie la session ou None si invalide."""
        donnees = self._charger()
        maintenant = time.time()
        for session in donnees.get("sessions", []):
            if session.get("id") == identifiant:
                # une session perimee ne doit plus jamais authentifier, meme si
                # son enregistrement traine encore dans le fichier
                if maintenant - float(session.get("last_seen", 0)) >= self.duree_inactivite:
                    return None
                if maintenant - float(session.get("created", 0)) >= self.duree_absolue:
                    return None
                session["last_seen"] = maintenant
                session["requests"] = int(session.get("requests", 0)) + 1
                self._enregistrer(donnees)
                return session
        return None

    def fermer(self, identifiant: str) -> bool:
        donnees = self._charger()
        restantes = [
            session
            for session in donnees.get("sessions", [])
            if session.get("id") != identifiant
        ]
        if len(restantes) == len(donnees.get("sessions", [])):
            return False
        donnees["sessions"] = restantes
        self._enregistrer(donnees)
        return True

    def fermer_tout(self, compte: str | None = None) -> int:
        donnees = self._charger()
        avant = len(donnees.get("sessions", []))
        donnees["sessions"] = [
            session
            for session in donnees.get("sessions", [])
            if compte and session.get("user", "").lower() != compte.strip().lower()
        ]
        self._enregistrer(donnees)
        return avant - len(donnees.get("sessions", []))

    def lister(self) -> list[dict]:
        """Sessions actives, la plus recente en premier."""
        maintenant = time.time()
        actives = [
            session
            for session in self._charger().get("sessions", [])
            if maintenant - float(session.get("last_seen", 0)) < self.duree_inactivite
            and maintenant - float(session.get("created", 0)) < self.duree_absolue
        ]
        actives.sort(key=lambda s: float(s.get("last_seen", 0)), reverse=True)
        return [
            {
                "id": session.get("id", ""),
                "user": session.get("user", ""),
                "ip": session.get("ip", ""),
                "browser": session.get("browser", ""),
                "created": _instant(float(session.get("created", 0))),
                "last_seen": _instant(float(session.get("last_seen", 0))),
                "idle": int(max(0, maintenant - float(session.get("last_seen", 0)))),
                "requests": int(session.get("requests", 0)),
            }
            for session in actives
        ]
