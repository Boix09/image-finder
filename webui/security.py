"""Protection contre les tentatives de mot de passe répétées.

Compteur par adresse IP, conservé sur disque pour survivre à un redémarrage :
au-delà de `MAX_ECHECS` échecs dans une fenêtre de `FENETRE` secondes, l'adresse
est refusée pendant `BLOCAGE` secondes (réponse 429). Un succès remet le
compteur à zéro.

L'état est écrit dans `.state/securite.json` ; chaque tentative est aussi
journalisée dans `.state/securite.log` (rotation simple à 1 Mo).
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

MAX_ECHECS = 10
FENETRE = 300  # 5 minutes
BLOCAGE = 900  # 15 minutes
TAILLE_JOURNAL = 1024 * 1024


class Limiteur:
    """Compteur d'échecs par IP, avec blocage temporaire."""

    def __init__(self, chemin: str | Path, journal: str | Path | None = None) -> None:
        self.chemin = Path(chemin).expanduser()
        self.journal = Path(journal).expanduser() if journal else self.chemin.with_suffix(".log")
        self._verrou = threading.RLock()
        self._etat: dict[str, dict] = {}
        self._charger()

    # ── persistance ───────────────────────────────────────────────────
    def _charger(self) -> None:
        try:
            donnees = json.loads(self.chemin.read_text(encoding="utf-8"))
            if isinstance(donnees, dict):
                self._etat = {
                    cle: valeur
                    for cle, valeur in donnees.items()
                    if isinstance(valeur, dict)
                }
        except (OSError, json.JSONDecodeError):
            self._etat = {}

    def _enregistrer(self) -> None:
        try:
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
            descripteur, temporaire = tempfile.mkstemp(
                prefix=".securite-", suffix=".tmp", dir=str(self.chemin.parent)
            )
            with os.fdopen(descripteur, "w", encoding="utf-8") as poignee:
                json.dump(self._etat, poignee, ensure_ascii=False, indent=2)
                poignee.write("\n")
            os.replace(temporaire, self.chemin)
        except OSError:
            try:
                os.unlink(temporaire)  # type: ignore[possibly-undefined]
            except (OSError, UnboundLocalError):
                pass

    def _noter(self, ligne: str) -> None:
        try:
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            if self.journal.exists() and self.journal.stat().st_size > TAILLE_JOURNAL:
                self.journal.replace(self.journal.with_suffix(".log.1"))
            horodatage = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
            with self.journal.open("a", encoding="utf-8") as poignee:
                poignee.write(f"{horodatage} {ligne}\n")
        except OSError:
            pass

    # ── regles ────────────────────────────────────────────────────────
    def _entree(self, ip: str) -> dict:
        maintenant = time.time()
        entree = self._etat.get(ip)
        if not isinstance(entree, dict):
            entree = {"echecs": 0, "depuis": maintenant, "bloque_jusqua": 0.0}
            self._etat[ip] = entree
        if maintenant - float(entree.get("depuis", 0)) > FENETRE:
            entree["echecs"] = 0
            entree["depuis"] = maintenant
        return entree

    def autorise(self, ip: str) -> tuple[bool, int]:
        """(autorise, secondes d'attente si bloquee)."""
        with self._verrou:
            entree = self._entree(ip)
            reste = float(entree.get("bloque_jusqua", 0)) - time.time()
            if reste > 0:
                return False, int(reste) + 1
            return True, 0

    def echec(self, ip: str, utilisateur: str = "") -> None:
        with self._verrou:
            entree = self._entree(ip)
            entree["echecs"] = int(entree.get("echecs", 0)) + 1
            bloque = False
            if entree["echecs"] >= MAX_ECHECS:
                entree["bloque_jusqua"] = time.time() + BLOCAGE
                entree["echecs"] = 0
                entree["depuis"] = time.time()
                bloque = True
            self._enregistrer()
            self._noter(
                f"ECHEC ip={ip} utilisateur={utilisateur or '?'}"
                + (f" BLOCAGE={BLOCAGE}s" if bloque else "")
            )

    def succes(self, ip: str, utilisateur: str = "") -> None:
        with self._verrou:
            entree = self._etat.get(ip)
            if isinstance(entree, dict) and int(entree.get("echecs", 0)):
                self._noter(f"CONNEXION ip={ip} utilisateur={utilisateur or '?'}")
                entree["echecs"] = 0
                entree["depuis"] = time.time()
                self._enregistrer()

    # ── etat (console / diagnostic) ───────────────────────────────────
    def resume(self) -> dict:
        with self._verrou:
            maintenant = time.time()
            bloques = [
                ip
                for ip, entree in self._etat.items()
                if float(entree.get("bloque_jusqua", 0)) > maintenant
            ]
            return {
                "ips_suivies": len(self._etat),
                "ips_bloquees": len(bloques),
                "detail": bloques,
            }
