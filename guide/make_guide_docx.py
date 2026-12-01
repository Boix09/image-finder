"""Genere le guide d'acces au telephone au format .docx (Word).

Usage : python guide/make_guide_docx.py
Sortie : guide/Guide-Acces-Telephone.docx
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent
VERSION = (HERE.parent / "VERSION").read_text(encoding="utf-8").strip()

ACCENT = RGBColor(0x1F, 0x6F, 0xEB)
GREY = RGBColor(0x55, 0x5B, 0x66)
CODE_BG = "F2F4F7"
NOTE_BG = "EAF2FE"


def shade(paragraph, colour: str) -> None:
    element = OxmlElement("w:shd")
    element.set(qn("w:val"), "clear")
    element.set(qn("w:fill"), colour)
    paragraph._p.get_or_add_pPr().append(element)


def left_bar(paragraph, colour: str = "1F6FEB") -> None:
    borders = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), "18")
    left.set(qn("w:space"), "6")
    left.set(qn("w:color"), colour)
    borders.append(left)
    paragraph._p.get_or_add_pPr().append(borders)


def code(doc, lines: str):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.left_indent = Inches(0.12)
    shade(paragraph, CODE_BG)
    left_bar(paragraph, "3C4043")
    for index, line in enumerate(lines.strip("\n").split("\n")):
        run = paragraph.add_run(line)
        run.font.name = "Consolas"
        run.font.size = Pt(9.5)
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
        if index < len(lines.strip("\n").split("\n")) - 1:
            run.add_break()
    return paragraph


def note(doc, text: str, bold_prefix: str = "A savoir") -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(6)
    shade(paragraph, NOTE_BG)
    left_bar(paragraph, "1F6FEB")
    run = paragraph.add_run(f"{bold_prefix} : ")
    run.bold = True
    run.font.size = Pt(10)
    run2 = paragraph.add_run(text)
    run2.font.size = Pt(10)


def bullets(doc, items, numbered: bool = False):
    style = "List Number" if numbered else "List Bullet"
    for item in items:
        paragraph = doc.add_paragraph(style=style)
        paragraph.paragraph_format.space_after = Pt(3)
        if isinstance(item, tuple):
            lead, rest = item
            run = paragraph.add_run(lead)
            run.bold = True
            paragraph.add_run(rest)
        else:
            paragraph.add_run(item)


def small(doc, text: str):
    paragraph = doc.add_paragraph()
    run = paragraph.add_run(text)
    run.font.size = Pt(8.5)
    run.font.color.rgb = GREY
    return paragraph


def build() -> Path:
    doc = Document()

    # Styles de base
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    for name in ("Heading 1", "Heading 2"):
        style = doc.styles[name]
        style.font.color.rgb = ACCENT
        style.font.name = "Calibri"

    section = doc.sections[0]
    section.top_margin = Inches(0.8)
    section.bottom_margin = Inches(0.8)
    section.left_margin = Inches(0.9)
    section.right_margin = Inches(0.9)

    public_url = "https://images.letserver.dpdns.org"

    # ── page de titre ─────────────────────────────────────────────────
    title = doc.add_paragraph()
    title.paragraph_format.space_before = Pt(36)
    run = title.add_run("Image Finder")
    run.font.size = Pt(34)
    run.bold = True
    run.font.color.rgb = ACCENT

    subtitle = doc.add_paragraph()
    run = subtitle.add_run("Guide d'utilisation depuis le téléphone")
    run.font.size = Pt(17)
    run.font.color.rgb = GREY

    doc.add_paragraph()
    info = doc.add_table(rows=5, cols=2)
    info.style = "Light List Accent 1"
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    rows = [
        ("Version de l'application", VERSION),
        ("Méthode choisie", "Tunnel Cloudflare nommé (adresse fixe)"),
        ("Ordinateur", "xuxi — Windows"),
        ("Dernière adresse publique", public_url or "lancer demarrer-tunnel.bat"),
        ("Document généré le", date.today().strftime("%d/%m/%Y")),
    ]
    for index, (label, value) in enumerate(rows):
        info.cell(index, 0).text = label
        info.cell(index, 1).text = value
        for cell in (info.cell(index, 0), info.cell(index, 1)):
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9.5)
        for run in info.cell(index, 0).paragraphs[0].runs:
            run.bold = True
    for run in info.cell(3, 1).paragraphs[0].runs:
        run.font.name = "Consolas"
        run.font.size = Pt(9)

    doc.add_paragraph()
    note(
        doc,
        "l'interface web est la même que sur l'ordinateur : recherche, galerie, "
        "corbeille, doublons, rangement, export .zip. Un mot de passe est "
        "obligatoire dès que l'application est joignable depuis l'extérieur. "
        "Le nom d'utilisateur est toujours imagefinder.",
        "Principe",
    )

    doc.add_page_break()

    # ── en une minute ────────────────────────────────────────────────
    doc.add_heading("En une minute", level=1)
    bullets(
        doc,
        [
            ("Sur le PC, double-cliquer sur ", "demarrer-tunnel.bat."),
            ("Lire l'adresse affichée ", "« Adresse publique : https://…trycloudflare.com »."),
            ("Sur le téléphone, ouvrir cette adresse ", "puis saisir imagefinder et le mot de passe affiché."),
        ],
        numbered=True,
    )
    code(
        doc,
        """
============================================================
  Adresse publique : https://exemple-mots-aleatoires.trycloudflare.com
  Utilisateur      : imagefinder
  Mot de passe     : celui affiche par le script
  Ctrl+C pour fermer le tunnel
============================================================
""",
    )
    doc.add_picture(str(HERE / "poste.png"), width=Inches(6.3))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    small(doc, "L'interface sur l'ordinateur : barre de recherche, dossiers à gauche, galerie à droite.")

    # ── option 1 : cloudflare ───────────────────────────────────────
    doc.add_heading("1. Adresse fixe : images.letserver.dpdns.org", level=1)
    doc.add_paragraph(
        "Le tunnel rend l'interface joignable depuis Internet sans toucher à la box : "
        "aucune redirection de port, aucune adresse IP à retenir, et ça fonctionne "
        "en 4G comme en Wi-Fi."
    )
    code(
        doc,
        """
cd /d D:\\easyshopeht\\image_finder
demarrer-tunnel.bat
""",
    )
    bullets(
        doc,
        [
            ("Étape 1 : ", "le script démarre l'interface locale avec un mot de passe."),
            ("Étape 2 : ", "il ouvre le tunnel et affiche l'adresse publique."),
            ("Sur le téléphone : ", "ouvrir l'adresse, saisir imagefinder + le mot de passe, puis « Ajouter à l'écran d'accueil »."),
        ],
        numbered=True,
    )
    note(
        doc,
        "l'adresse change à chaque lancement (tunnel « rapide », sans compte Cloudflare). "
        "Pour une adresse fixe : cloudflared tunnel login, puis un tunnel nommé dans un "
        "compte Cloudflare avec un domaine.",
        "Adresse changeante",
    )
    note(
        doc,
        "Cloudflare limite parfois la création de tunnels rapides (erreur 429). Le script "
        "bascule alors automatiquement sur serveo (adresse …serveousercontent.com) : même "
        "usage, même mot de passe.",
        "Si Cloudflare refuse",
    )
    doc.add_paragraph("Les mêmes commandes à la main, si besoin :")
    code(
        doc,
        """
REM fenetre 1
python web_app.py --port 8420 --password "mon-secret"

REM fenetre 2
python tunnel.py --port 8420
REM equivalent : cloudflared tunnel --url http://127.0.0.1:8420 --no-autoupdate
""",
    )

    # ── option 2 : tailscale ────────────────────────────────────────
    doc.add_heading("2. Tailscale (adresse fixe, sans tunnel public)", level=1)
    doc.add_paragraph(
        "Tailscale est déjà installé sur l'ordinateur (adresse 100.89.155.125, machine "
        "xuxi). Il crée un réseau privé entre tes appareils : rien n'est exposé sur "
        "Internet et l'adresse ne change jamais."
    )
    bullets(
        doc,
        [
            ("Sur le téléphone : ", "installer Tailscale (App Store / Play Store) et se connecter avec le même compte."),
            ("Sur l'ordinateur : ", "lancer start-telephone.bat."),
            ("Sur le téléphone : ", "ouvrir http://100.89.155.125:8420/."),
        ],
        numbered=True,
    )
    doc.add_picture(str(HERE / "telephone.png"), width=Inches(2.5))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    small(doc, "La même interface à l'écran d'un téléphone (format 414 × 896).")

    # ── option 3 : wifi ─────────────────────────────────────────────
    doc.add_heading("3. Même Wi-Fi (à la maison, sans rien installer)", level=1)
    code(
        doc,
        """
set IMAGE_FINDER_WEB_PASSWORD=mon-secret
python web_app.py --host 0.0.0.0 --port 8420
""",
    )
    doc.add_paragraph(
        "Le démarrage affiche l'adresse locale à ouvrir, par exemple "
        "http://192.168.100.60:8420/. Windows demande d'autoriser Python dans le "
        "pare-feu au premier lancement : cocher « réseaux privés » uniquement."
    )

    # ── sous-domaines par personne ─────────────────────────────────
    doc.add_heading("Un sous-domaine par personne", level=1)
    doc.add_paragraph(
        "Chaque compte peut avoir son adresse personnelle sur le même domaine. Une "
        "seule commande écrit la configuration du tunnel et met le DNS à jour :"
    )
    code(
        doc,
        """
python tunnel_nomme.py --sync-comptes --domaine letserver.dpdns.org --port 8420
""",
    )
    doc.add_paragraph(
        "Résultat : images.letserver.dpdns.org (tous les comptes), puis "
        "marie.letserver.dpdns.org, paul.letserver.dpdns.org… Une adresse "
        "personnelle n'accepte que son compte : si un autre compte l'ouvre, "
        "l'application répond « 403 — cette adresse est réservée au compte marie »."
    )
    note(
        doc,
        "le bouton « Sous-domaines par compte » de la console fait exactement la "
        "même chose, sans taper de commande.",
        "Depuis la console",
    )

    # ── comptes et connexions ──────────────────────────────────────
    doc.add_heading("Comptes, connexions et coupure d'accès", level=1)
    doc.add_paragraph(
        "Onglet « Comptes et connexions » de la console : liste des comptes, ajout "
        "d'un compte avec le mot de passe de ton choix (stocké haché, jamais en "
        "clair), changement d'accès (propriétaire / lecteur), suppression."
    )
    bullets(
        doc,
        [
            ("Connexions actives : ", "compte, adresse IP, navigateur, dernière activité, nombre de requêtes."),
            ("Couper cette connexion : ", "ferme la session et bloque l'empreinte (compte + IP + navigateur) : la personne reste dehors."),
            ("Débloquer : ", "rétablit l'accès ; elle pourra revenir avec son mot de passe."),
            ("Changer le mot de passe : ", "ferme aussi toutes les sessions de ce compte."),
            ("Rôle lecteur : ", "consultation, recherche et téléchargement seulement — pas de suppression, déplacement, renommage ni configuration."),
        ],
    )

    # ── securite ────────────────────────────────────────────────────
    doc.add_heading("Sécurité", level=1)
    bullets(
        doc,
        [
            ("Le tunnel expose l'interface à Internet : ", "mot de passe obligatoire, long et unique — demarrer-tunnel.bat en génère un à chaque lancement."),
            ("--insecure ", "existe pour un test ponctuel, jamais pour un usage réel."),
            ("/healthz ", "reste joignable sans mot de passe mais ne divulgue plus la version."),
            ("Couper l'accès : ", "Ctrl+C dans la fenêtre du tunnel, ou tailscale down pour le mode Tailscale."),
        ],
    )

    doc.add_heading("Dépannage", level=1)
    entries = [
        ("Le téléphone ne charge rien", "L'adresse change à chaque lancement : reprendre celle affichée par le script, puis réessayer après quelques secondes."),
        ("« Authentification requise » en boucle", "Utilisateur imagefinder en minuscules ; mot de passe = celui affiché par demarrer-tunnel.bat."),
        ("Erreur 429 côté Cloudflare", "Le script bascule sur serveo automatiquement ; sinon python tunnel.py --driver serveo."),
        ("Le port est déjà utilisé", "python web_app.py --port 8421 puis python tunnel.py --port 8421."),
        ("Page d'avertissement du tunnel", "Normale sur les tunnels gratuits : un clic sur « continuer » suffit."),
    ]
    table = doc.add_table(rows=len(entries) + 1, cols=2)
    table.style = "Light Grid Accent 1"
    table.cell(0, 0).text = "Symptôme"
    table.cell(0, 1).text = "Solution"
    for index, (symptom, solution) in enumerate(entries, start=1):
        table.cell(index, 0).text = symptom
        table.cell(index, 1).text = solution
    for row in table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9.5)
    for cell in table.rows[0].cells:
        for run in cell.paragraphs[0].runs:
            run.bold = True

    # ── commandes ───────────────────────────────────────────────────
    doc.add_heading("Commandes du quotidien", level=1)
    commands = [
        ("Interface locale", "python web_app.py --open"),
        ("Téléphone (adresse fixe)", "demarrer-tunnel-fixe.bat"),
        ("Téléphone (tunnel jetable)", "demarrer-tunnel.bat"),
        ("Téléphone (Tailscale / Wi-Fi)", "start-telephone.bat"),
        ("Recherche en ligne de commande", 'python image_finder.py "chat -logo" -o chats -n 8'),
        ("Export .zip d'un dossier", "bouton ⤓ sur le dossier, ou /api/folder/zip?folder=nom"),
        ("Sous-domaines par compte", "python tunnel_nomme.py --sync-comptes --domaine …"),
        ("Accès public (autre personne)", "python configurer_cloudflare.py --mode nomme"),
        ("Tests", "python -m pytest"),
    ]
    table = doc.add_table(rows=len(commands), cols=2)
    table.style = "Light List Accent 1"
    for index, (label, value) in enumerate(commands):
        table.cell(index, 0).text = label
        table.cell(index, 1).text = value
    for row in table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(9.5)
        for run in row.cells[1].paragraphs[0].runs:
            run.font.name = "Consolas"
            run.font.size = Pt(9)

    doc.add_paragraph()
    small(
        doc,
        "Guides complets en Markdown : ACCES_TELEPHONE.md (téléphone) et "
        "CLOUDFLARE.md (accès public, sous-domaines, aide à un ami). "
        f"Image Finder {VERSION} — document généré automatiquement par "
        "guide/make_guide_docx.py.",
    )

    footer = doc.sections[0].footer.paragraphs[0]
    footer.text = f"Image Finder {VERSION} — Guide d'accès depuis le téléphone"
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in footer.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = GREY

    out = HERE / "Guide-Acces-Telephone.docx"
    doc.save(out)
    return out


if __name__ == "__main__":
    path = build()
    print(f"ecrit : {path} ({path.stat().st_size / 1024:.0f} Ko)")
