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
from webui.users import ROLES, Comptes  # noqa: E402

FICHIER_COMPTES = HERE / "web_users.json"

VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
VERT = "#1a7f37"
ROUGE = "#b42318"
GRIS = "#6b7280"


class Console(tk.Tk):
    def __init__(self, port: int, mot_de_passe: str, autostart: bool) -> None:
        super().__init__()
        self.titre = f"Image Finder {VERSION}"
        self.title(self.titre)
        self.geometry("660x780")
        self.minsize(600, 640)
        self.configure(bg="#f5f6f8")

        self.controleur = Controleur(port=port, mot_de_passe=mot_de_passe)
        self.comptes = Comptes(FICHIER_COMPTES)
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
        self._bloc_comptes(cadre)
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

    def _bloc_comptes(self, parent: ttk.Frame) -> None:
        bloc = ttk.LabelFrame(parent, text=" Comptes ", padding=10)
        bloc.pack(fill="x", pady=(0, 8))

        self.tableau_comptes = ttk.Treeview(
            bloc, columns=("compte", "role"), show="headings", height=4
        )
        self.tableau_comptes.heading("compte", text="Compte")
        self.tableau_comptes.heading("role", text="Accès")
        self.tableau_comptes.column("compte", width=220, anchor="w")
        self.tableau_comptes.column("role", width=120, anchor="w")
        self.tableau_comptes.pack(fill="x")
        self.tableau_comptes.bind("<<TreeviewSelect>>", lambda _e: self._maj_boutons())

        boutons = ttk.Frame(bloc)
        boutons.pack(fill="x", pady=(8, 0))
        ttk.Button(boutons, text="Ajouter un compte", command=self._ajouter_compte).pack(
            side="left"
        )
        self.bouton_mdp = ttk.Button(
            boutons, text="Changer le mot de passe", command=self._changer_mdp
        )
        self.bouton_mdp.pack(side="left", padx=6)
        self.bouton_suppr = ttk.Button(
            boutons, text="Supprimer", command=self._supprimer_compte
        )
        self.bouton_suppr.pack(side="left")
        self.info_comptes = ttk.Label(
            bloc,
            text=f"fichier : {FICHIER_COMPTES.name} (mots de passe hachés)",
            style="Valeur.TLabel",
            foreground=GRIS,
        )
        self.info_comptes.pack(fill="x", pady=(6, 0))
        self._recharger_comptes()

    def _recharger_comptes(self) -> None:
        self.tableau_comptes.delete(*self.tableau_comptes.get_children())
        for entree in self.comptes.lister():
            self.tableau_comptes.insert(
                "", "end", values=(entree["name"], entree["role"])
            )
        self._maj_boutons()

    def _maj_boutons(self) -> None:
        selection = bool(self.tableau_comptes.selection())
        etat = "normal" if selection else "disabled"
        self.bouton_mdp.configure(state=etat)
        self.bouton_suppr.configure(state=etat)

    def _compte_selectionne(self) -> str:
        selection = self.tableau_comptes.selection()
        if not selection:
            return ""
        return str(self.tableau_comptes.item(selection[0], "values")[0])

    def _ajouter_compte(self) -> None:
        DialogueCompte(self, mode="ajout", apres=self._recharger_comptes)

    def _changer_mdp(self) -> None:
        nom = self._compte_selectionne()
        if nom:
            DialogueCompte(self, mode="mot_de_passe", nom=nom, apres=self._recharger_comptes)

    def _supprimer_compte(self) -> None:
        nom = self._compte_selectionne()
        if not nom:
            return
        if not messagebox.askyesno(
            "Supprimer le compte", f"Supprimer définitivement le compte « {nom} » ?"
        ):
            return
        try:
            self.comptes.supprimer(nom)
        except ValueError as exc:
            messagebox.showerror("Comptes", str(exc))
            return
        self._recharger_comptes()
        self.statut.configure(text=f"Compte supprimé : {nom}")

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


class DialogueCompte(tk.Toplevel):
    """Petit formulaire : nouveau compte ou nouveau mot de passe."""

    def __init__(self, parent: "Console", mode: str, nom: str = "", apres=None) -> None:
        super().__init__(parent)
        self.parent = parent
        self.mode = mode
        self.apres = apres
        self.title("Nouveau compte" if mode == "ajout" else f"Mot de passe — {nom}")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        cadre = ttk.Frame(self, padding=14)
        cadre.pack(fill="both", expand=True)

        ttk.Label(cadre, text="Compte").grid(row=0, column=0, sticky="w", pady=4)
        self.champ_nom = ttk.Entry(cadre, width=28)
        self.champ_nom.grid(row=0, column=1, pady=4)
        if mode == "ajout":
            self.champ_nom.focus_set()
        else:
            self.champ_nom.insert(0, nom)
            self.champ_nom.configure(state="disabled")

        ttk.Label(cadre, text="Mot de passe").grid(row=1, column=0, sticky="w", pady=4)
        self.champ_mdp = ttk.Entry(cadre, width=28, show="*")
        self.champ_mdp.grid(row=1, column=1, pady=4)
        if mode != "ajout":
            self.champ_mdp.focus_set()

        ttk.Label(cadre, text="Confirmer").grid(row=2, column=0, sticky="w", pady=4)
        self.champ_conf = ttk.Entry(cadre, width=28, show="*")
        self.champ_conf.grid(row=2, column=1, pady=4)

        self.champ_role = ttk.Combobox(
            cadre, values=list(ROLES), state="readonly", width=26
        )
        if mode == "ajout":
            self.champ_role.set("lecteur")
            ttk.Label(cadre, text="Accès").grid(row=3, column=0, sticky="w", pady=4)
            self.champ_role.grid(row=3, column=1, pady=4)

        ttk.Label(
            cadre,
            text=(
                "8 caractères minimum. Le mot de passe est haché : il "
                "n'est jamais écrit en clair sur le disque."
            ),
            foreground=GRIS,
            justify="left",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))

        boutons = ttk.Frame(cadre)
        boutons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(boutons, text="Annuler", command=self.destroy).pack(side="right")
        ttk.Button(boutons, text="Enregistrer", command=self._valider).pack(
            side="right", padx=6
        )
        self.bind("<Return>", lambda _e: self._valider())
        self.bind("<Escape>", lambda _e: self.destroy())

    def _valider(self) -> None:
        nom = self.champ_nom.get().strip()
        mdp = self.champ_mdp.get()
        if mdp != self.champ_conf.get():
            messagebox.showerror("Comptes", "Les deux mots de passe ne sont pas identiques.")
            return
        try:
            if self.mode == "ajout":
                self.parent.comptes.ajouter(nom, mdp, self.champ_role.get() or "lecteur")
            else:
                self.parent.comptes.definir_mot_de_passe(nom, mdp)
        except ValueError as exc:
            messagebox.showerror("Comptes", str(exc))
            return
        if self.apres:
            self.apres()
        self.parent.statut.configure(
            text=f"Compte {'ajouté' if self.mode == 'ajout' else 'mis à jour'} : {nom}"
        )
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
