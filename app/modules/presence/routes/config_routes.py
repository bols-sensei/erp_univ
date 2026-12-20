"""Configuration académique et planning.
  - ADMIN   : années académiques et semestres (structure de l'établissement).
  - SECTION : classes, import du planning et séances de SES sections uniquement.
"""
import asyncio
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import auditer
from app.core.dependencies import Perimetre, get_db, get_perimetre, get_perimetre_section, require_role
from app.core.models import ClasseSalle, RoleCode, Utilisateur
from app.modules.presence.models import AnneeAcademique, Classe, Semestre
from app.modules.presence.schemas import (AnneeCreate, AnneeDetail, ClasseCreate, ClasseRead, GenerationSeances,
                                          ImportPlanningRead)
from app.modules.presence.services import planning_import, seances
from app.modules.presence.services.contexte import annee_courante, classe_de_salle

router = APIRouter()
exige_admin = require_role([RoleCode.ADMIN])
exige_section = require_role([RoleCode.SECTION])
TAILLE_MAX = 5 * 1024 * 1024


# ---------------------------------------------------------------- Années et semestres
@router.get("/annees", response_model=list[AnneeDetail])
async def lister_annees(_: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    """Lecture ouverte à la section et à l'administrateur (le calendrier est commun)."""
    res = await db.execute(select(AnneeAcademique).options(selectinload(AnneeAcademique.semestres)).order_by(AnneeAcademique.date_debut.desc()))
    return res.scalars().all()


@router.post("/annees", response_model=AnneeDetail, status_code=status.HTTP_201_CREATED)
async def creer_annee(data: AnneeCreate, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    if data.est_courante:  # une seule année courante (index unique partiel)
        await db.execute(update(AnneeAcademique).where(AnneeAcademique.est_courante.is_(True)).values(est_courante=False))
    annee = AnneeAcademique(libelle=data.libelle, date_debut=data.date_debut, date_fin=data.date_fin, est_courante=data.est_courante)
    annee.semestres = [Semestre(numero=s.numero, date_debut=s.date_debut, date_fin=s.date_fin) for s in data.semestres]
    db.add(annee)
    try:
        await db.flush()
        auditer(db, admin, "annee.creee", cible_type="annee", cible_id=annee.id, details={"libelle": data.libelle, "courante": data.est_courante})
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Cette année académique existe déjà")
    return annee


# ---------------------------------------------------------------- Classes de présence (cloisonnées par section)
def _classe_read(c: Classe, s: ClasseSalle) -> ClasseRead:
    return ClasseRead(id=c.id, section_id=c.section_id, annee_id=c.annee_id, classe_salle_id=c.classe_salle_id, cycle=c.cycle, niveau=c.niveau,
                      nom=c.nom, quota_max=s.quota_max, quota_actuel=s.quota_actuel, quota_debloque=s.quota_debloque,
                      quota_debloque_le=s.quota_debloque_le)


@router.get("/classes", response_model=list[ClasseRead])
async def lister_classes(p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    """Classes de l'année courante avec leur quota : celles de MES sections (l'administrateur voit tout)."""
    annee = await annee_courante(db)
    if annee is None:
        return []
    lignes = (await db.execute(select(Classe, ClasseSalle).join(ClasseSalle, ClasseSalle.id == Classe.classe_salle_id)
                               .where(Classe.annee_id == annee.id, p.condition(Classe.section_id)).order_by(Classe.nom))).all()
    return [_classe_read(c, s) for c, s in lignes]


@router.post("/classes", response_model=ClasseRead, status_code=status.HTTP_201_CREATED)
async def creer_classe(data: ClasseCreate, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    """Crée une classe (avec son quota) dans UNE DE MES sections, ou rattache une classe/salle existante non attribuée."""
    if not p.autorise(data.section_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section introuvable")
    annee_id = data.annee_id or getattr(await annee_courante(db), "id", None)
    if annee_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucune année académique courante")
    if data.classe_salle_id:
        salle = await db.get(ClasseSalle, data.classe_salle_id, with_for_update=True)
        if salle is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Classe/salle introuvable")
        if salle.perimetre_id not in (None, data.section_id):
            raise HTTPException(status.HTTP_409_CONFLICT, "Cette classe appartient à une autre section")
        salle.perimetre_id = data.section_id
    else:
        salle = ClasseSalle(nom=data.nom.strip(), quota_max=data.quota_max, perimetre_id=data.section_id)
        db.add(salle)
    try:
        await db.flush()
        classe = Classe(section_id=data.section_id, annee_id=annee_id, classe_salle_id=salle.id, cycle=data.cycle, niveau=data.niveau,
                        nom=(data.nom or salle.nom).strip())
        db.add(classe)
        await db.flush()
        auditer(db, p.user, "classe.creee", cible_type="classe", cible_id=classe.id, details={"nom": classe.nom, "quota_max": salle.quota_max})
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Une classe de ce nom ou de ce niveau existe déjà pour cette année")
    return _classe_read(classe, salle)


# ---------------------------------------------------------------- Import Excel du planning
@router.get("/import-planning/modele")
async def telecharger_modele(_: Utilisateur = Depends(exige_section)):
    return Response(planning_import.modele_xlsx(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="modele-planning.xlsx"'})


@router.post("/import-planning", response_model=ImportPlanningRead)
async def importer(
    classe_salle_id: uuid.UUID = Form(...),
    semestre: int = Form(..., ge=1, le=2),
    fichier: UploadFile = File(...),
    p: Perimetre = Depends(get_perimetre_section),
    db: AsyncSession = Depends(get_db),
):
    """Importe cours et créneaux d'une de MES classes pour un semestre de l'année courante (ré-import idempotent)."""
    annee = await annee_courante(db)
    if annee is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucune année académique courante")
    sem = (await db.execute(select(Semestre).where(Semestre.annee_id == annee.id, Semestre.numero == semestre))).scalar_one_or_none()
    classe = await classe_de_salle(db, classe_salle_id, annee.id)
    if classe is None or not p.autorise(classe.section_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Classe introuvable ou non configurée pour la présence")
    if sem is None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Le semestre {semestre} n'est pas défini pour l'année courante")
    contenu = await fichier.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Le fichier dépasse 5 Mo")
    try:
        lignes = await asyncio.to_thread(planning_import.lire_classeur, contenu)
    except planning_import.ErreurFichier as e:
        raise HTTPException(422, str(e))
    return await planning_import.importer_planning(db, lignes=lignes, classe=classe, semestre=sem,
                                                   nom_fichier=fichier.filename or "planning.xlsx", par=p.user)


# ---------------------------------------------------------------- Séances
@router.post("/seances/generer")
async def generer(data: GenerationSeances, p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    """Crée les séances de l'emploi du temps sur une plage de dates (idempotent). Une section : ses classes seulement."""
    crees = await seances.generer_seances(db, data.date_debut, data.date_fin, None if p.tous else set(p.ids))
    await db.commit()
    return {"seances_creees": crees}
