"""Console Image Finder : fenetre unique de pilotage (Tkinter, sans dependance).

Onglets :
  - Controle : interface web, tunnel Cloudflare, mot de passe de la session ;
  - Comptes : creation des comptes, changement de mot de passe, connexions
    actives et coupure d'acces ;
  - Journal : sortie des deux processus.

Lancement : pythonw console.py   (ou demarrer-console.bat)
"""

from __future__ import annotations

import argparse
import secrets
import sys
import threading
import time
import queue
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from console_controller import (  # noqa: E402
    Controleur,
    mot_de_passe_console,
    mot_de_passe_depuis_environnement,
)
from webui.security import Limiteur  # noqa: E402
from webui.sessions import Sessions  # noqa: E402
from webui.users import ROLES, Comptes  # noqa: E402

VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()
FICHIER_COMPTES = HERE / "web_users.json"
FICHIER_SESSIONS = HERE / ".state" / "sessions.json"
FICHIER_SECURITE = HERE / ".state" / "securite.json"

VERT = "#1a7f37"
ROUGE = "#b42318"
GRIS = "#6b7280"


def duree(secondes: int) -> str:
    if secondes < 60:
        return f"{secondes} s"
    if secondes < 3600:
        return f"{secondes // 60} min"
    return f"{secondes // 3600} h"


class Console(tk.Tk):
    def __init__(self, port: int, mot_de_passe: str, autostart: bool) -> None:
        super().__init__()
        self.title(f"Image Finder {VERSION}")
        self.geometry("760x720")
        self.minsize(680, 600)
        self.configure(bg="#f5f6f8")

        self.controleur = Controleur(port=port, mot_de_passe=mot_de_passe)
        self.comptes = Comptes(FICHIER_COMPTES)
        self.sessions = Sessions(FICHIER_SESSIONS)
        self.limiteur = Limiteur(FICHIER_SECURITE)
        self._derniere_action = "Prêt."
        self._file = queue.Queue()
        self._occupe = False
        self._derniere_erreur = ""

        self._construire()
        self.protocol("WM_DELETE_WINDOW", self._fermer)
        # La fenetre doit se voir tout de suite, meme si un navigateur est
        # au premier plan au moment du lancement.
        self.after(120, self._premier_plan)
        if autostart:
            self._demarrer_tout()
        self.after(600, self._rafraichir)
        self.after(5000, self._surveiller)
        # une erreur dans un rappel Tk ne doit pas disparaitre
        self.report_callback_exception = self._erreur_tk

    def _premier_plan(self) -> None:
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.focus_force()
            self.after(900, lambda: self.attributes("-topmost", False))
        except tk.TclError:
            pass

    # ── structure ─────────────────────────────────────────────────────
    def _construire(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Titre.TLabel", font=("Segoe UI", 15, "bold"))
        style.configure("Valeur.TLabel", font=("Segoe UI", 9))
        style.configure("Info.TLabel", foreground=GRIS)
        style.configure("Treeview", rowheight=22)

        cadre = ttk.Frame(self, padding=12)
        cadre.pack(fill="both", expand=True)

        entete = ttk.Frame(cadre)
        entete.pack(fill="x", pady=(0, 8))
        ttk.Label(entete, text="Image Finder", style="Titre.TLabel").pack(side="left")
        ttk.Label(entete, text=f"v{VERSION}", style="Info.TLabel").pack(
            side="left", padx=8
        )
        self.etiquette_user = ttk.Label(entete, text="", style="Info.TLabel")
        self.etiquette_user.pack(side="right")

        self.onglets = ttk.Notebook(cadre)
        self.onglets.pack(fill="both", expand=True)
        onglet_controle = ttk.Frame(self.onglets, padding=10)
        onglet_comptes = ttk.Frame(self.onglets, padding=10)
        onglet_journal = ttk.Frame(self.onglets, padding=10)
        self.onglets.add(onglet_controle, text="Contrôle")
        self.onglets.add(onglet_comptes, text="Comptes et connexions")
        self.onglets.add(onglet_journal, text="Journal")

        self._bloc_interface(onglet_controle)
        self._bloc_tunnel(onglet_controle)
        self._bloc_comptes(onglet_comptes)
        self._bloc_connexions(onglet_comptes)
        self._bloc_journal(onglet_journal)

        bas = ttk.Frame(cadre)
        bas.pack(fill="x", pady=(8, 0))
        self.statut = ttk.Label(bas, text=self._derniere_action, style="Info.TLabel")
        self.statut.pack(side="left", fill="x", expand=True)
        self.progression = ttk.Progressbar(bas, mode="indeterminate", length=150)
        self.progression.pack(side="right", padx=(10, 0))
        self.progression.pack_forget()  # invisible au repos
        self._action_en_cours = False
        self._bouton_actif = None

    # ── onglet controle ───────────────────────────────────────────────
    def _bloc_interface(self, parent: ttk.Frame) -> None:
        bloc = ttk.LabelFrame(parent, text=" Interface web ", padding=10)
        bloc.pack(fill="x", pady=(0, 10))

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
        demarrer_interface = ttk.Button(boutons, text="Démarrer")
        demarrer_interface.configure(
            command=lambda: self._agir(
                self.controleur.demarrer_interface, demarrer_interface, "Démarrage du serveur"
            )
        )
        demarrer_interface.pack(side="left")
        arreter_interface = ttk.Button(boutons, text="Arrêter")
        arreter_interface.configure(
            command=lambda: self._agir(
                self.controleur.arreter_interface, arreter_interface, "Arrêt du serveur"
            )
        )
        arreter_interface.pack(side="left", padx=6)
        ttk.Button(boutons, text="Ouvrir dans le navigateur", command=self._ouvrir).pack(
            side="left"
        )

        self.mot_de_passe = ttk.Label(bloc, text="", style="Valeur.TLabel")
        self.mot_de_passe.pack(fill="x", pady=(8, 0))
        ttk.Button(
            bloc, text="Copier le mot de passe", command=self._copier_mot_de_passe
        ).pack(anchor="w", pady=(4, 0))

    def _bloc_tunnel(self, parent: ttk.Frame) -> None:
        bloc = ttk.LabelFrame(parent, text=" Cloudflare ", padding=10)
        bloc.pack(fill="x")

        ligne = ttk.Frame(bloc)
        ligne.pack(fill="x")
        self.etat_tunnel = ttk.Label(ligne, text="● arrêté", foreground=ROUGE)
        self.etat_tunnel.pack(side="left")
        self.adresse_publique = ttk.Label(ligne, text="", style="Valeur.TLabel")
        self.adresse_publique.pack(side="left", padx=10)

        boutons = ttk.Frame(bloc)
        boutons.pack(fill="x", pady=(8, 0))
        demarrer_tunnel = ttk.Button(boutons, text="Démarrer")
        demarrer_tunnel.configure(
            command=lambda: self._agir(
                self.controleur.demarrer_tunnel, demarrer_tunnel, "Démarrage du tunnel"
            )
        )
        demarrer_tunnel.pack(side="left")
        arreter_tunnel = ttk.Button(boutons, text="Arrêter")
        arreter_tunnel.configure(
            command=lambda: self._agir(
                self.controleur.arreter_tunnel, arreter_tunnel, "Arrêt du tunnel"
            )
        )
        arreter_tunnel.pack(side="left", padx=6)
        ttk.Button(boutons, text="Copier l'adresse", command=self._copier_adresse).pack(
            side="left"
        )
        ttk.Button(boutons, text="Tunnel jetable", command=self._tunnel_jetable).pack(
            side="left", padx=6
        )
        ttk.Button(
            boutons,
            text="Sous-domaines par compte",
            command=self._sous_domaines,
        ).pack(side="left", padx=6)

        self.info_tunnel = ttk.Label(bloc, text="", style="Info.TLabel")
        self.info_tunnel.pack(fill="x", pady=(8, 0))

    # ── onglet comptes ────────────────────────────────────────────────
    def _bloc_comptes(self, parent: ttk.Frame) -> None:
        bloc = ttk.LabelFrame(parent, text=" Comptes ", padding=10)
        bloc.pack(fill="x", pady=(0, 10))

        self.tableau_comptes = ttk.Treeview(
            bloc, columns=("compte", "role", "cree"), show="headings", height=4
        )
        for colonne, titre, largeur in (
            ("compte", "Compte", 180),
            ("role", "Accès", 110),
            ("cree", "Créé le", 150),
        ):
            self.tableau_comptes.heading(colonne, text=titre)
            self.tableau_comptes.column(colonne, width=largeur, anchor="w")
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
        self.bouton_role = ttk.Button(
            boutons, text="Changer l'accès", command=self._changer_role
        )
        self.bouton_role.pack(side="left")
        self.bouton_suppr = ttk.Button(
            boutons, text="Supprimer", command=self._supprimer_compte
        )
        self.bouton_suppr.pack(side="left", padx=6)

        ttk.Label(
            bloc,
            text=f"{FICHIER_COMPTES.name} — mots de passe hachés (scrypt)",
            style="Info.TLabel",
        ).pack(fill="x", pady=(6, 0))
        self._recharger_comptes()

    def _bloc_connexions(self, parent: ttk.Frame) -> None:
        bloc = ttk.LabelFrame(parent, text=" Connexions actives ", padding=10)
        bloc.pack(fill="both", expand=True)

        self.tableau_connexions = ttk.Treeview(
            bloc,
            columns=("compte", "adresse", "navigateur", "activite", "requetes"),
            show="headings",
            height=6,
        )
        for colonne, titre, largeur in (
            ("compte", "Compte", 130),
            ("adresse", "Adresse", 140),
            ("navigateur", "Navigateur", 190),
            ("activite", "Dernière activité", 130),
            ("requetes", "Requêtes", 80),
        ):
            self.tableau_connexions.heading(colonne, text=titre)
            self.tableau_connexions.column(colonne, width=largeur, anchor="w")
        self.tableau_connexions.pack(fill="both", expand=True)
        self.tableau_connexions.bind(
            "<<TreeviewSelect>>", lambda _e: self._maj_boutons()
        )

        boutons = ttk.Frame(bloc)
        boutons.pack(fill="x", pady=(8, 0))
        ttk.Button(boutons, text="Couper cette connexion", command=self._couper).pack(
            side="left"
        )
        ttk.Button(boutons, text="Débloquer", command=self._debloquer).pack(
            side="left", padx=6
        )
        ttk.Button(
            boutons, text="Tout déconnecter", command=self._tout_deconnecter
        ).pack(side="left")

        self.liste_blocages = ttk.Treeview(
            bloc, columns=("compte", "adresse"), show="headings", height=2
        )
        self.liste_blocages.heading("compte", text="Accès coupés")
        self.liste_blocages.heading("adresse", text="Adresse")
        self.liste_blocages.column("compte", width=180)
        self.liste_blocages.column("adresse", width=200)
        self.liste_blocages.pack(fill="x", pady=(10, 0))

        self.info_connexions = ttk.Label(bloc, text="", style="Info.TLabel")
        self.info_connexions.pack(fill="x", pady=(6, 0))

    # ── onglet journal ────────────────────────────────────────────────
    def _bloc_journal(self, parent: ttk.Frame) -> None:
        onglets = ttk.Notebook(parent)
        onglets.pack(fill="both", expand=True)
        self.zones: dict[str, tk.Text] = {}
        for nom in ("interface", "tunnel"):
            cadre = ttk.Frame(onglets)
            texte = tk.Text(
                cadre,
                height=10,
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
            onglets.add(cadre, text=nom.capitalize())
            self.zones[nom] = texte

    # ── actions ───────────────────────────────────────────────────────
    def _agir(self, action, bouton=None, libelle: str = "Action") -> None:
        """Lance une action (demarrage, arret) hors du fil d'affichage.

        Une barre de progression tourne pendant l'operation (l'arret dure de 1 a
        8 secondes), le bouton concerne est desactive pour eviter un double clic,
        et la duree mesuree est affichee a la fin.
        """
        if self._action_en_cours:
            return
        self._action_en_cours = True
        self._bouton_actif = bouton
        if bouton is not None:
            bouton.state(["disabled"])
        self.statut.configure(text=f"{libelle} en cours...")
        self.progression.pack(side="right", padx=(10, 0))
        self.progression.start(12)
        depart = time.perf_counter()

        def tache() -> None:
            try:
                message = action()
            except Exception as exc:  # noqa: BLE001
                message = f"erreur : {exc}"
            self._file.put(("message", message, time.perf_counter() - depart))

        threading.Thread(target=tache, daemon=True).start()

    def _erreur_tk(self, exc, valeur, trace) -> None:
        """Trace les erreurs des rappels Tk (sinon elles sont muettes)."""
        try:
            journal = HERE / ".state" / "console-erreur.log"
            journal.parent.mkdir(parents=True, exist_ok=True)
            with journal.open("a", encoding="utf-8") as poignee:
                poignee.write(
                    time.strftime("%Y-%m-%d %H:%M:%S ")
                    + "".join(traceback.format_exception(exc, valeur, trace))
                    + chr(10)
                )
        except OSError:
            pass
        self.statut.configure(text=f"erreur : {valeur}")

    def _surveiller(self) -> None:
        """Relance l'interface ou le tunnel s'ils sont tombes tout seuls."""

        def tache() -> None:
            try:
                message = self.controleur.surveiller()
            except Exception as exc:  # noqa: BLE001
                message = f"erreur de surveillance : {exc}"
            if message:
                self._file.put(("message", message))

        threading.Thread(target=tache, daemon=True).start()
        self.after(5000, self._surveiller)

    def _fin_action(self) -> None:
        self.progression.stop()
        self.progression.pack_forget()
        self._action_en_cours = False
        if self._bouton_actif is not None:
            try:
                self._bouton_actif.state(["!disabled"])
            except tk.TclError:
                pass  # bouton detruit (fermeture de la fenetre)
            self._bouton_actif = None

    def _demarrer_tout(self) -> None:
        def tout() -> str:
            premier = self.controleur.demarrer_interface()
            second = self.controleur.demarrer_tunnel()
            return f"{premier} · {second}"

        self._agir(tout, None, "Demarrage complet")

    def _sous_domaines(self) -> None:
        """Un sous-domaine par compte, sur le domaine du tunnel nomme."""
        hote = self.controleur.hostname
        if not hote or "." not in hote:
            messagebox.showinfo(
                "Sous-domaines",
                "Aucun tunnel nomme configure : lancez d'abord Cloudflare "
                "(ou renseignez un domaine).",
            )
            return
        domaine = hote.split(".", 1)[1]
        message = (
            f"Creer une adresse par compte sur « {domaine} » ?" + chr(10) * 2
            + f"General : {hote}" + chr(10)
            + f"Chaque compte recevra « nom.{domaine} »."
        )
        if not messagebox.askyesno("Sous-domaines par compte", message):
            return
        self.statut.configure(text="Configuration des sous-domaines...")

        def tache() -> None:
            try:
                from tunnel_nomme import synchroniser_comptes

                rapport = synchroniser_comptes(domaine, hote, self.controleur.port)
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda: self._fin_sous_domaines(None, exc))
                return
            self.after(0, lambda: self._fin_sous_domaines(rapport, None))

        threading.Thread(target=tache, daemon=True).start()

    def _fin_sous_domaines(self, rapport, erreur) -> None:
        if erreur is not None:
            messagebox.showerror("Sous-domaines", f"Echec : {erreur}")
            self.statut.configure(text=f"Echec : {erreur}")
            return
        details = (chr(10)).join(f"{hote} -> {etat}" for hote, etat in rapport["entrees"])
        messagebox.showinfo(
            "Sous-domaines",
            "Configuration ecrite et DNS mis a jour :" + chr(10) * 2 + details
            + chr(10) * 2 + "Le tunnel redemarre pour appliquer les nouvelles adresses.",
        )
        def jetable() -> str:
            self.controleur.arreter_tunnel()
            return self.controleur.demarrer_tunnel(jetable=True)

        self._agir(jetable, None, "Ouverture d'un tunnel jetable")


    def _tunnel_jetable(self) -> None:
        self._agir(
            lambda: self.controleur.demarrer_tunnel(jetable=True),
            None,
            "Ouverture d'un tunnel jetable",
        )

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

    def _texte_mot_de_passe(self) -> str:
        valeur = self.controleur.mot_de_passe_affiche()
        if valeur:
            note = "" if self.controleur.interface.vivant else "  (instance en cours)"
            return valeur + note
        return "inconnu (instance lancée ailleurs)"

    # ── comptes ───────────────────────────────────────────────────────
    def _recharger_comptes(self) -> None:
        self.tableau_comptes.delete(*self.tableau_comptes.get_children())
        for entree in self.comptes.lister():
            cree = (entree.get("created") or "")[:10]
            self.tableau_comptes.insert(
                "", "end", values=(entree["name"], entree["role"], cree)
            )
        self._maj_boutons()

    def _compte_selectionne(self) -> str:
        selection = self.tableau_comptes.selection()
        if not selection:
            return ""
        return str(self.tableau_comptes.item(selection[0], "values")[0])

    def _maj_boutons(self) -> None:
        etat = "normal" if self._compte_selectionne() else "disabled"
        for bouton in (self.bouton_mdp, self.bouton_role, self.bouton_suppr):
            bouton.configure(state=etat)

    def _ajouter_compte(self) -> None:
        DialogueCompte(self, mode="ajout", apres=self._recharger_comptes)

    def _changer_mdp(self) -> None:
        nom = self._compte_selectionne()
        if nom:
            DialogueCompte(
                self, mode="mot_de_passe", nom=nom, apres=self._recharger_comptes
            )

    def _changer_role(self) -> None:
        nom = self._compte_selectionne()
        if not nom:
            return
        actuel = self.comptes.role(nom)
        nouveau = "lecteur" if actuel == "owner" else "owner"
        try:
            self.comptes.definir_role(nom, nouveau)
        except ValueError as exc:
            messagebox.showerror("Comptes", str(exc))
            return
        self._recharger_comptes()
        self.statut.configure(text=f"{nom} : accès « {nouveau} »")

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
            self.sessions.fermer_tout(nom)
        except ValueError as exc:
            messagebox.showerror("Comptes", str(exc))
            return
        self._recharger_comptes()
        self.statut.configure(text=f"Compte supprimé : {nom}")

    # ── connexions ────────────────────────────────────────────────────
    def _connexion_selectionnee(self) -> dict:
        selection = self.tableau_connexions.selection()
        if not selection:
            return {}
        valeurs = self.tableau_connexions.item(selection[0], "values")
        return {
            "user": valeurs[0],
            "ip": valeurs[1],
            "browser": valeurs[2],
            "id": self.tableau_connexions.item(selection[0], "tags")[0]
            if self.tableau_connexions.item(selection[0], "tags")
            else "",
        }

    def _couper(self) -> None:
        connexion = self._connexion_selectionnee()
        if not connexion:
            messagebox.showinfo("Connexions", "Sélectionne d'abord une ligne.")
            return
        if not messagebox.askyesno(
            "Couper l'accès",
            f"Couper « {connexion['user']} » depuis {connexion['ip']} ?\n\n"
            "La personne est déconnectée et ne pourra pas revenir avant que tu "
            "cliques « Débloquer ».",
        ):
            return
        self.sessions.bloquer(connexion["user"], connexion["ip"], connexion["browser"])
        self.statut.configure(
            text=f"Accès coupé : {connexion['user']} ({connexion['ip']})"
        )
        self._rafraichir_connexions()

    def _debloquer(self) -> None:
        selection = self.liste_blocages.selection()
        if not selection:
            messagebox.showinfo("Connexions", "Sélectionne un accès coupé dans la liste.")
            return
        valeurs = self.liste_blocages.item(selection[0], "values")
        self.sessions.debloquer(str(valeurs[0]), str(valeurs[2]), str(valeurs[3]))
        self.statut.configure(text=f"Accès rétabli : {valeurs[0]}")
        self._rafraichir_connexions()

    def _tout_deconnecter(self) -> None:
        if not messagebox.askyesno(
            "Tout déconnecter", "Fermer toutes les sessions en cours ?"
        ):
            return
        nombre = self.sessions.fermer_tout()
        self.statut.configure(text=f"{nombre} session(s) fermée(s)")
        self._rafraichir_connexions()

    def _rafraichir_connexions(self) -> None:
        """Redessine immediatement (apres une action de l'utilisateur)."""
        self._dessiner_connexions(self.sessions.lister(), self.sessions.lister_blocages())

    def _dessiner_connexions(self, connexions, blocages) -> None:
        selection = ""
        choisies = self.tableau_connexions.selection()
        if choisies:
            tags = self.tableau_connexions.item(choisies[0], "tags")
            selection = tags[0] if tags else ""

        self.tableau_connexions.delete(*self.tableau_connexions.get_children())
        for session in connexions:
            self.tableau_connexions.insert(
                "",
                "end",
                values=(
                    session["user"],
                    session["ip"],
                    session["browser"][:38],
                    f"il y a {duree(session['idle'])}",
                    session["requests"],
                ),
                tags=(session["id"],),
            )
        self.liste_blocages.delete(*self.liste_blocages.get_children())
        for blocage in blocages:
            self.liste_blocages.insert(
                "",
                "end",
                values=(
                    blocage.get("account", ""),
                    blocage.get("ip", ""),
                    blocage.get("ip", ""),
                    blocage.get("browser", ""),
                ),
            )
        securite = self.limiteur.resume()
        self.info_connexions.configure(
            text=f"{len(connexions)} connexion(s) active(s) · "
            f"{len(blocages)} accès coupé(s) · "
            f"{securite['ips_bloquees']} adresse(s) bloquée(s) pour trop d'essais"
        )
        if selection:
            for element in self.tableau_connexions.get_children():
                tags = self.tableau_connexions.item(element, "tags")
                if tags and tags[0] == selection:
                    self.tableau_connexions.selection_set(element)
                    break

    # ── rafraichissement ──────────────────────────────────────────────
    def _rafraichir(self) -> None:
        """Recolte l'etat dans un fil separe : l'affichage ne se fige jamais."""
        if not self._occupe:
            self._occupe = True

            def recolter() -> None:
                try:
                    etat = self.controleur.etat()
                    mot_de_passe = self.controleur.mot_de_passe_affiche()
                    connexions = self.sessions.lister()
                    blocages = self.sessions.lister_blocages()
                except Exception as exc:  # noqa: BLE001
                    self._file.put(("erreur", str(exc)))
                    return
                self._file.put(("etat", etat, mot_de_passe, connexions, blocages))

            threading.Thread(target=recolter, daemon=True).start()

        self._vider_file()
        self.after(1500, self._rafraichir)

    def _vider_file(self) -> None:
        try:
            while True:
                message = self._file.get_nowait()
                if message[0] == "etat":
                    self._appliquer_etat(*message[1:])
                elif message[0] == "message":
                    self._fin_action()
                    duree = message[2] if len(message) > 2 else None
                    texte = message[1]
                    if isinstance(duree, (int, float)):
                        texte = f"{texte}  ({duree:.1f} s)"
                    self.statut.configure(text=texte)
                elif message[0] == "erreur":
                    self.statut.configure(text=f"erreur : {message[1]}")
        except queue.Empty:
            return

    def _appliquer_etat(self, etat, mot_de_passe, connexions, blocages) -> None:
        self._occupe = False
        self.etat_interface.configure(
            text="en marche" if etat["interface_active"] else "arretee",
            foreground=VERT if etat["interface_active"] else ROUGE,
        )
        self.adresse_locale.configure(
            text=etat["url_locale"]
            + ("  (instance lancee ailleurs)" if etat["interface_externe"] else "")
        )
        self.etat_tunnel.configure(
            text="connecte"
            if etat["tunnel_actif"]
            else ("demarrage..." if etat["tunnel_lance"] else "arrete"),
            foreground=VERT
            if etat["tunnel_actif"]
            else (GRIS if etat["tunnel_lance"] else ROUGE),
        )
        self.adresse_publique.configure(text=etat["url_publique"] or "aucune adresse")
        self.info_tunnel.configure(
            text=(
                f"sous-domaine : {etat['hostname']}"
                if etat["hostname"]
                else "aucun tunnel nomme configure"
            )
            + ("" if etat["tunnel_disponible"] else " · cloudflared introuvable")
        )
        self.mot_de_passe.configure(
            text="mot de passe : " + (mot_de_passe or "inconnu (instance lancee ailleurs)")
        )
        self._dessiner_connexions(connexions, blocages)
        self._ecrire("interface", etat["journal_interface"])
        self._ecrire("tunnel", etat["journal_tunnel"])

    def _ecrire(self, nom: str, contenu: str) -> None:
        zone = self.zones[nom]
        zone.configure(state="normal")
        zone.delete("1.0", "end")
        zone.insert("1.0", contenu)
        zone.see("end")
        zone.configure(state="disabled")

    # ── fermeture ─────────────────────────────────────────────────────
    def _fermer(self) -> None:
        """Trois choix : tout arreter, fermer en laissant tourner, annuler."""
        actif = self.controleur.interface.vivant or self.controleur.tunnel.vivant
        if not actif:
            self.destroy()
            return
        choix = DialogueFermeture(self).resultat
        if choix == "arreter":
            self.statut.configure(text="Arret en cours...")

            def arreter() -> None:
                self.controleur.tout_arreter()
                self._file.put(("ferme",))

            threading.Thread(target=arreter, daemon=True).start()
            self._attendre_fermeture()
        elif choix == "laisser":
            self.destroy()

    def _attendre_fermeture(self) -> None:
        try:
            message = self._file.get_nowait()
            if message[0] == "ferme":
                self.destroy()
                return
        except queue.Empty:
            pass
        self.after(200, self._attendre_fermeture)

class DialogueFermeture(tk.Toplevel):
    """Demande quoi faire des processus avant de fermer la console."""

    def __init__(self, parent: "Console") -> None:
        super().__init__(parent)
        self.resultat = ""
        self.title("Fermer la console")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        cadre = ttk.Frame(self, padding=16)
        cadre.pack(fill="both", expand=True)
        ttk.Label(
            cadre,
            text="L'interface et/ou le tunnel sont en marche." + chr(10)
            + "Que faire en fermant cette fenetre ?",
            justify="left",
        ).pack(anchor="w")

        boutons = ttk.Frame(cadre)
        boutons.pack(fill="x", pady=(14, 0))
        ttk.Button(
            boutons, text="Tout arreter et fermer", command=lambda: self._choisir("arreter")
        ).pack(side="left")
        ttk.Button(
            boutons,
            text="Fermer en laissant tourner",
            command=lambda: self._choisir("laisser"),
        ).pack(side="left", padx=8)
        ttk.Button(boutons, text="Annuler", command=self.destroy).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.wait_window(self)

    def _choisir(self, choix: str) -> None:
        self.resultat = choix
        self.destroy()


class DialogueCompte(tk.Toplevel):
    """Formulaire : nouveau compte ou nouveau mot de passe."""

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
        self.champ_nom = ttk.Entry(cadre, width=30)
        self.champ_nom.grid(row=0, column=1, pady=4)
        if mode == "ajout":
            self.champ_nom.focus_set()
        else:
            self.champ_nom.insert(0, nom)
            self.champ_nom.configure(state="disabled")

        ttk.Label(cadre, text="Mot de passe").grid(row=1, column=0, sticky="w", pady=4)
        self.champ_mdp = ttk.Entry(cadre, width=30, show="*")
        self.champ_mdp.grid(row=1, column=1, pady=4)
        if mode != "ajout":
            self.champ_mdp.focus_set()

        ttk.Label(cadre, text="Confirmer").grid(row=2, column=0, sticky="w", pady=4)
        self.champ_conf = ttk.Entry(cadre, width=30, show="*")
        self.champ_conf.grid(row=2, column=1, pady=4)

        self.champ_role = ttk.Combobox(
            cadre, values=list(ROLES), state="readonly", width=28
        )
        if mode == "ajout":
            self.champ_role.set("lecteur")
            ttk.Label(cadre, text="Accès").grid(row=3, column=0, sticky="w", pady=4)
            self.champ_role.grid(row=3, column=1, pady=4)

        ttk.Label(
            cadre,
            text=(
                "8 caractères minimum. Le mot de passe est haché : il n'est "
                "jamais écrit en clair sur le disque."
            ),
            style="Info.TLabel",
            justify="left",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))

        boutons = ttk.Frame(cadre)
        boutons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
        self.bouton_annuler = ttk.Button(boutons, text="Annuler", command=self.destroy)
        self.bouton_annuler.pack(side="right")
        self.bouton_ok = ttk.Button(boutons, text="Enregistrer", command=self._valider)
        self.bouton_ok.pack(side="right", padx=6)
        # le calcul scrypt prend ~0,5 s : la fenetre ne doit pas sembler figee
        self.barre = ttk.Progressbar(boutons, mode="indeterminate", length=90)
        self._resultat: tuple[bool, str] | None = None
        self.bind("<Return>", lambda _e: self._valider())
        self.bind("<Escape>", lambda _e: self.destroy())

    def _valider(self) -> None:
        nom = self.champ_nom.get().strip()
        mot_de_passe = self.champ_mdp.get()
        if mot_de_passe != self.champ_conf.get():
            messagebox.showerror(
                "Comptes", "Les deux mots de passe ne sont pas identiques."
            )
            return

        # le hachage scrypt dure ~0,5 s : on l'execute hors du fil d'affichage
        self._resultat = None
        self.bouton_ok.state(["disabled"])
        self.bouton_annuler.state(["disabled"])
        self.barre.pack(side="right", padx=6)
        self.barre.start(12)
        role = self.champ_role.get() or "lecteur"
        ajout = self.mode == "ajout"

        def travail() -> None:
            try:
                if ajout:
                    self.parent.comptes.ajouter(nom, mot_de_passe, role)
                    texte = f"Compte ajoute : {nom}"
                else:
                    self.parent.comptes.definir_mot_de_passe(nom, mot_de_passe)
                    self.parent.sessions.fermer_tout(nom)
                    texte = f"Mot de passe change : {nom} (sessions fermees)"
                self._resultat = (True, texte)
            except ValueError as exc:
                self._resultat = (False, str(exc))
            except Exception as exc:  # noqa: BLE001
                self._resultat = (False, f"erreur inattendue : {exc}")

        threading.Thread(target=travail, daemon=True).start()
        self.after(150, self._verifier)

    def _verifier(self) -> None:
        if self._resultat is None:
            self.after(150, self._verifier)
            return
        ok, message = self._resultat
        self.barre.stop()
        self.barre.pack_forget()
        self.bouton_ok.state(["!disabled"])
        self.bouton_annuler.state(["!disabled"])
        if not ok:
            messagebox.showerror("Comptes", message)
            return
        if self.apres:
            self.apres()
        self.parent.statut.configure(text=message)
        self.destroy()


def journaliser_erreur(exc: BaseException) -> Path:
    """Trace l'erreur sur disque et previent l'utilisateur (fenetre pythonw)."""
    import traceback

    dossier = HERE / ".state"
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / "console-erreur.log"
    try:
        with chemin.open("a", encoding="utf-8") as poignee:
            poignee.write(chr(10) + "=" * 60 + chr(10))
            poignee.write(traceback.format_exc())
    except OSError:
        pass
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            0,
            f"La console n'a pas pu demarrer :{chr(10)}{exc}{chr(10)}{chr(10)}"
            f"Details : {chemin}",
            "Image Finder",
            0x10,
        )
    except Exception:  # noqa: BLE001
        pass
    return chemin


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

    mot_de_passe = args.password or mot_de_passe_console()
    try:
        console = Console(args.port, mot_de_passe, autostart=not args.no_autostart)
    except Exception as exc:  # noqa: BLE001
        journaliser_erreur(exc)
        return 1
    console.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
