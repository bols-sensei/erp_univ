"""Rapports d'absences (étudiants au-dessus d'un seuil) et exports Excel / PDF ; suivi en direct des séances."""
import uuid
from datetime import date
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.dependencies import Perimetre
from app.core.models import Role, RoleCode, Utilisateur
from app.modules.presence.enums import StatutPresence, StatutSeance
from app.modules.presence.models import Classe, Cours, PresenceEtudiant, Seance, Section
from app.modules.presence.schemas import LigneAbsences, RapportAbsences, SeanceDirect, SuiviDirect
from app.modules.presence.services.contexte import maintenant_local
from app.modules.presence.services.seances import PRESENTS

ENTETES = ["Étudiant", "Classe", "Section", "Séances", "Présent", "Absent", "Excusé", "Taux de présence"]


# ----------------------------------------------------------------------------- données
async def absences(db: AsyncSession, p: Perimetre, du: date, au: date, seuil: int, classe_id: uuid.UUID | None = None,
                   section_id: uuid.UUID | None = None) -> RapportAbsences:
    """Étudiants ayant au moins `seuil` absences sur les séances CLÔTURÉES de la période (excusés non comptés)."""
    PE = PresenceEtudiant
    compte = lambda *statuts: func.count(case((PE.statut.in_(statuts), 1)))  # noqa: E731
    q = (select(Utilisateur.id, Utilisateur.prenom, Utilisateur.nom, Utilisateur.postnom, Classe.nom, Section.code, func.count(),
                compte(*PRESENTS), compte(StatutPresence.ABSENT), compte(StatutPresence.EXCUSE))
         .select_from(PE).join(Seance, Seance.id == PE.seance_id).join(Cours, Cours.id == Seance.cours_id)
         .join(Classe, Classe.id == Cours.classe_id).join(Section, Section.id == Classe.section_id)
         .join(Utilisateur, Utilisateur.id == PE.etudiant_id)
         .where(Seance.statut == StatutSeance.CLOTUREE, Seance.date_seance.between(du, au), p.condition(Classe.section_id))
         .group_by(Utilisateur.id, Utilisateur.prenom, Utilisateur.nom, Utilisateur.postnom, Classe.id, Classe.nom, Section.code))
    if classe_id:
        q = q.where(Classe.id == classe_id)
    if section_id:
        q = q.where(Section.id == section_id)
    lignes = (await db.execute(q)).all()
    res = []
    for uid, prenom, nom, postnom, classe, section, total, pres, abs_, exc in lignes:
        if abs_ < seuil:
            continue
        comptees = pres + abs_
        res.append(LigneAbsences(etudiant_id=uid, nom_complet=" ".join(x for x in (nom, postnom, prenom) if x), classe_nom=classe,
                                 section_code=section, seances=total, presents=pres, absents=abs_, excuses=exc,
                                 taux_presence=round(100 * pres / comptees, 1) if comptees else None))
    res.sort(key=lambda l: (-l.absents, l.nom_complet))
    return RapportAbsences(du=du, au=au, seuil=seuil, total_etudiants=len(lignes), lignes=res)


async def suivi_direct(db: AsyncSession, p: Perimetre) -> SuiviDirect:
    maint = maintenant_local()
    PE, Prof = PresenceEtudiant, aliased(Utilisateur)  # alias : « Utilisateur » sert aussi dans le sous-total des attendus
    nb = lambda *statuts: (select(func.count()).where(PE.seance_id == Seance.id, PE.statut.in_(statuts)).scalar_subquery())  # noqa: E731
    attendus = (select(func.count()).select_from(Utilisateur).where(
        Utilisateur.classe_salle_id == Classe.classe_salle_id, Utilisateur.est_actif.is_(True),
        Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value)).scalar_subquery())
    base = (select(Seance, Cours.code, Cours.intitule, Classe.nom, Section.code, Prof.prenom, Prof.nom,
                   nb(*PRESENTS), attendus)
            .join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id).join(Section, Section.id == Classe.section_id)
            .outerjoin(Prof, Prof.id == Seance.professeur_id).where(p.condition(Classe.section_id)))

    def fiche(l) -> SeanceDirect:
        s, code, intitule, classe, section, pp, pn, pres, att = l
        return SeanceDirect(id=s.id, code_cours=code, intitule=intitule, classe_nom=classe, section_code=section,
                            professeur_nom=" ".join(x for x in (pp, pn) if x) or None, heure_debut_prevue=s.heure_debut_prevue,
                            heure_fin_prevue=s.heure_fin_prevue, statut=s.statut, ouverte_le=s.ouverte_le, presents=pres or 0, attendus=att or 0)

    en_cours = (await db.execute(base.where(Seance.statut == StatutSeance.OUVERTE).order_by(Seance.heure_debut_prevue).limit(100))).all()
    jour = (await db.execute(base.where(Seance.statut == StatutSeance.PLANIFIEE, Seance.date_seance == maint.date())
                             .order_by(Seance.heure_debut_prevue).limit(200))).all()
    return SuiviDirect(maintenant=maint, en_cours=[fiche(l) for l in en_cours],
                       a_venir=[fiche(l) for l in jour if l[0].heure_debut_prevue > maint.time()],
                       non_lancees=[fiche(l) for l in jour if l[0].heure_debut_prevue <= maint.time()])


# ----------------------------------------------------------------------------- exports
def _lignes_export(r) -> list[list]:
    return [[l.nom_complet, l.classe_nom, l.section_code, l.seances, l.presents, l.absents, l.excuses,
             f"{l.taux_presence:g} %" if l.taux_presence is not None else "—"] for l in r.lignes]


def _periode(r) -> str:
    return f"du {r.du:%d/%m/%Y} au {r.au:%d/%m/%Y}"


def vers_xlsx(r) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Absences"
    ws["A1"] = "Rapport d'absences"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Période {_periode(r)} — étudiants avec au moins {r.seuil} absence(s) — {len(r.lignes)} sur {r.total_etudiants} étudiants"
    ws.append([])
    ws.append(ENTETES)
    for c in ws[4]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2563EB")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for ligne in _lignes_export(r):
        ws.append(ligne)
    for i, largeur in enumerate([34, 22, 12, 10, 10, 10, 10, 10, 16], start=1):
        ws.column_dimensions[get_column_letter(i)].width = largeur
    if r.lignes:
        ws.auto_filter.ref = f"A4:{get_column_letter(len(ENTETES))}{4 + len(r.lignes)}"
    ws.freeze_panes = "A5"
    sortie = BytesIO()
    wb.save(sortie)
    return sortie.getvalue()


def vers_pdf(r) -> bytes:
    sortie = BytesIO()
    doc = SimpleDocTemplate(sortie, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title="Rapport d'absences")
    styles = getSampleStyleSheet()
    elements = [Paragraph("Rapport d'absences", styles["Title"]),
                Paragraph(f"Période {_periode(r)} — au moins {r.seuil} absence(s) — {len(r.lignes)} étudiant(s) sur {r.total_etudiants}", styles["Normal"]),
                Spacer(1, 0.5 * cm)]
    donnees = [ENTETES] + _lignes_export(r) if r.lignes else [ENTETES, ["Aucun étudiant au-dessus du seuil"] + [""] * 8]
    table = Table(donnees, repeatRows=1, colWidths=[7 * cm, 4.5 * cm, 2.2 * cm, 2 * cm, 2 * cm, 2 * cm, 2 * cm, 2 * cm, 3 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (3, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    elements.append(table)
    doc.build(elements)
    return sortie.getvalue()
