"""Console Image Finder : petite fenetre Windows qui pilote tout.

Lancement : pythonw console.py   (ou demarrer-console.bat, sans fenetre noire)

- demarre / arrete l'interface web et le tunnel Cloudflare ;
- affiche les adresses et le journal des deux processus ;
- se reduit dans la barre des taches comme n'importe quelle fenetre.
"""

from __future__ import annotations

import argparse
import secrets
import sys
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from console_controller import (  # noqa: E402
    Controleur,
    mot_de_passe_depuis_environnement,
)

VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
VERT = "#1a7f37"
ROUGE = "#b42318"
GRIS = "#6b7280"


class Console(tk.Tk):
    def __init__(self, port: int, mot_de_passe: str, autostart: bool) -> None:
        super().__init__()
        self.titre = f"Image Finder {VERSION}"
        self.title(self.titre)
        self.geometry("640x620")
        self.minsize(560, 520)
        self.configure(bg="#f5f6f8")

        self.controleur = Controleur(port=port, mot_de_passe=mot_de_passe)
        self._derniere_action = "Prêt."

        self._construire()
        self.protocol("WM_DELETE_WINDOW", self._fermer)
        if autostart:
            self._demarrer_tout()
        self.after(600, self._rafraichir)

    # ── construction de l'interface ───────────────────────────────────
    def _construire(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Titre.TLabel", font=("Segoe UI", 15, "bold"))
        style.configure("Section.TLabel", font=("Segoe UI", 10, "bold"))
        style.configure("Valeur.TLabel", font=("Segoe UI", 9))

        cadre = ttk.Frame(self, padding=14)
        cadre.pack(fill="both", expand=True)

        entete = ttk.Frame(cadre)
        entete.pack(fill="x")
        ttk.Label(entete, text="Image Finder", style="Titre.TLabel").pack(side="left")
        ttk.Label(entete, text=f"v{VERSION}", foreground=GRIS).pack(side="left", padx=8)

        self._bloc_interface(cadre)
        self._bloc_tunnel(cadre)
        self._bloc_journal(cadre)

        self.statut = ttk.Label(cadre, text=self._derniere_action, foreground=GRIS)
        self.statut.pack(fill="x", pady=(8, 0))

    def _bloc_interface(self, parent: ttk.Frame) -> None:
        bloc = ttk.LabelFrame(parent, text=" Interface web ", padding=10)
        bloc.pack(fill="x", pady=(12, 8))

        ligne = ttk.Frame(bloc)
        ligne.pack(fill="x")
        self.etat_interface = ttk.Label(ligne, text="● arrêtée", foreground=ROUGE)
        self.etat_interface.pack(side="left")
        self.adresse_locale = ttk.Label(
            ligne, text=self.controleur.url_locale, style="Valeur.TLabel"
        )
        self.adresse_locale.pack(side="left", padx=10)

        boutons = ttk.Frame(bloc)
        boutons.pack(fill="x", pady=(8, 0))
        ttk.Button(
            boutons, text="Démarrer", command=lambda: self._agir(
                self.controleur.demarrer_interface
            )
        ).pack(side="left")
        ttk.Button(
            boutons, text="Arrêter", command=lambda: self._agir(
                self.controleur.arreter_interface
            )
        ).pack(side="left", padx=6)
        ttk.Button(
            boutons, text="Ouvrir dans le navigateur", command=self._ouvrir
        ).pack(side="left")

        self.mot_de_passe = ttk.Label(
            bloc,
            text="mot de passe : " + self._texte_mot_de_passe(),
            style="Valeur.TLabel",
            foreground=GRIS,
        )
        self.mot_de_passe.pack(fill="x", pady=(6, 0))
        self.bouton_copier_mdp = ttk.Button(
            bloc, text="Copier le mot de passe", command=self._copier_mot_de_passe
        )
        self.bouton_copier_mdp.pack(anchor="w", pady=(4, 0))

    def _texte_mot_de_passe(self) -> str:
        valeur = self.controleur.mot_de_passe_affiche()
        if valeur:
            note = "" if self.controleur.interface.vivant else "  (instance en cours)"
            return valeur + note
        return "inconnu (instance lancée ailleurs)"

    def _bloc_tunnel(self, parent: ttk.Frame) -> None:
        bloc = ttk.LabelFrame(parent, text=" Cloudflare ", padding=10)
        bloc.pack(fill="x", pady=(0, 8))

        ligne = ttk.Frame(bloc)
        ligne.pack(fill="x")
        self.etat_tunnel = ttk.Label(ligne, text="● arrêté", foreground=ROUGE)
        self.etat_tunnel.pack(side="left")
        self.adresse_publique = ttk.Label(
            ligne,
            text=self.controleur.url_publique or "aucune adresse",
            style="Valeur.TLabel",
        )
        self.adresse_publique.pack(side="left", padx=10)

        boutons = ttk.Frame(bloc)
        boutons.pack(fill="x", pady=(8, 0))
        ttk.Button(
            boutons, text="Démarrer", command=lambda: self._agir(
                self.controleur.demarrer_tunnel
            )
        ).pack(side="left")
        ttk.Button(
            boutons, text="Arrêter", command=lambda: self._agir(
                self.controleur.arreter_tunnel
            )
        ).pack(side="left", padx=6)
        ttk.Button(boutons, text="Copier l'adresse", command=self._copier_adresse).pack(
            side="left"
        )
        ttk.Button(
            boutons, text="Tunnel jetable", command=self._tunnel_jetable
        ).pack(side="left", padx=6)

        self.hostname = ttk.Label(
            bloc,
            text=(
                f"sous-domaine : {self.controleur.hostname}"
                if self.controleur.hostname
                else "aucun tunnel nommé configuré"
            ),
            style="Valeur.TLabel",
            foreground=GRIS,
        )
        self.hostname.pack(fill="x", pady=(6, 0))

    def _bloc_journal(self, parent: ttk.Frame) -> None:
        bloc = ttk.LabelFrame(parent, text=" Journal ", padding=8)
        bloc.pack(fill="both", expand=True)

        self.onglets = ttk.Notebook(bloc)
        self.onglets.pack(fill="both", expand=True)
        self.zones: dict[str, tk.Text] = {}
        for nom in ("interface", "tunnel"):
            cadre = ttk.Frame(self.onglets)
            texte = tk.Text(
                cadre,
                height=8,
                wrap="none",
                font=("Consolas", 8),
                background="#101216",
                foreground="#d7dbe0",
                relief="flat",
            )
            barre = ttk.Scrollbar(cadre, orient="vertical", command=texte.yview)
            texte.configure(yscrollcommand=barre.set)
            texte.pack(side="left", fill="both", expand=True)
            barre.pack(side="right", fill="y")
            texte.configure(state="disabled")
            self.onglets.add(cadre, text=nom.capitalize())
            self.zones[nom] = texte

    # ── actions ───────────────────────────────────────────────────────
    def _agir(self, action) -> None:
        try:
            message = action()
        except Exception as exc:  # noqa: BLE001
            message = f"erreur : {exc}"
        self._derniere_action = message
        self.statut.configure(text=message)
        self._rafraichir()

    def _demarrer_tout(self) -> None:
        self._agir(self.controleur.demarrer_interface)
        self.after(2500, lambda: self._agir(self.controleur.demarrer_tunnel))

    def _tunnel_jetable(self) -> None:
        self._agir(lambda: self.controleur.demarrer_tunnel(jetable=True))

    def _ouvrir(self) -> None:
        webbrowser.open(self.controleur.url_locale)

    def _copier(self, texte: str) -> None:
        if not texte:
            return
        self.clipboard_clear()
        self.clipboard_append(texte)
        self.statut.configure(text="Copié : " + texte)

    def _copier_adresse(self) -> None:
        self._copier(self.controleur.url_publique)

    def _copier_mot_de_passe(self) -> None:
        self._copier(self.controleur.mot_de_passe_affiche())

    # ── rafraichissement ──────────────────────────────────────────────
    def _rafraichir(self) -> None:
        etat = self.controleur.etat()

        self.etat_interface.configure(
            text="● en marche" if etat["interface_active"] else "● arrêtée",
            foreground=VERT if etat["interface_active"] else ROUGE,
        )
        if etat["interface_externe"]:
            self.adresse_locale.configure(
                text=f"{etat['url_locale']}  (instance lancée ailleurs)"
            )
        self.etat_tunnel.configure(
            text="● connecté" if etat["tunnel_actif"] else
            ("● démarrage…" if etat["tunnel_lance"] else "● arrêté"),
            foreground=VERT if etat["tunnel_actif"] else
            (GRIS if etat["tunnel_lance"] else ROUGE),
        )
        self.adresse_publique.configure(
            text=etat["url_publique"] or "aucune adresse"
        )
        self.mot_de_passe.configure(
            text="mot de passe : " + self._texte_mot_de_passe()
        )
        self._ecrire("interface", etat["journal_interface"])
        self._ecrire("tunnel", etat["journal_tunnel"])
        self.after(1200, self._rafraichir)

    def _ecrire(self, nom: str, contenu: str) -> None:
        zone = self.zones[nom]
        zone.configure(state="normal")
        zone.delete("1.0", "end")
        zone.insert("1.0", contenu)
        zone.see("end")
        zone.configure(state="disabled")

    # ── fermeture ─────────────────────────────────────────────────────
    def _fermer(self) -> None:
        actif = self.controleur.interface.vivant or self.controleur.tunnel.vivant
        if actif and not messagebox.askokcancel(
            "Image Finder",
            "Arrêter l'interface et le tunnel avant de fermer ?",
        ):
            return
        self.controleur.tout_arreter()
        self.destroy()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Console Image Finder")
    parser.add_argument("--port", type=int, default=8420)
    parser.add_argument("--password", default=mot_de_passe_depuis_environnement())
    parser.add_argument(
        "--no-autostart",
        action="store_true",
        help="ouvrir la console sans demarrer l'interface ni le tunnel",
    )
    args = parser.parse_args(argv)

    mot_de_passe = args.password or secrets.token_urlsafe(9)
    console = Console(args.port, mot_de_passe, autostart=not args.no_autostart)
    console.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
