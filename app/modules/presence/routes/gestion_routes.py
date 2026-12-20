"""Gestion des données du module, cloisonnée :
  - ADMIN   : sections, responsables, année courante ;
  - SECTION : professeurs, cours et base des étudiants de SES sections uniquement.
"""
import asyncio
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import auth_service
from app.core.audit import auditer
from app.core.dependencies import Perimetre, get_db, get_perimetre, get_perimetre_section, require_role
from app.core.models import Invitation, Role, RoleCode, Utilisateur, perimetres_utilisateur
from app.core.schemas import CompteItem, ComptePage, InvitationCreate, InvitationCreee
from app.modules.presence.models import (AnneeAcademique, Classe, Cours, CreneauHoraire, EtudiantReference, ProfesseurSection, Section,
                                         Semestre)
from app.modules.presence.schemas import (AffectationRead, AffectationUpsert, AnneeDetail, CoursCreate, CoursDetail,
                                          ImportReferenceResultat, ProfesseurInvitation, ReferenceCreate, ReferencePage, ReferenceRead,
                                          SectionCreate, SectionDetail)
from app.modules.presence.services import references
from app.modules.presence.services.contexte import annee_courante
from app.modules.presence.services.planning_import import ErreurFichier
from app.modules.presence.services.profils import affecter_professeur

router = APIRouter()
exige_admin = require_role([RoleCode.ADMIN])
TAILLE_MAX = 5 * 1024 * 1024


def _introuvable(message: str = "Introuvable") -> HTTPException:
    """404 plutôt que 403 hors périmètre : on ne révèle pas l'existence des données d'une autre section."""
    return HTTPException(status.HTTP_404_NOT_FOUND, message)


# ---------------------------------------------------------------- Sections et responsables
@router.get("/sections", response_model=list[SectionDetail])
async def lister_sections(p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    """Mes sections (l'administrateur les voit toutes)."""
    res = await db.execute(select(Section).options(selectinload(Section.responsables)).where(p.condition(Section.id)).order_by(Section.code))
    return res.scalars().all()


@router.post("/sections", response_model=SectionDetail, status_code=status.HTTP_201_CREATED)
async def creer_section(data: SectionCreate, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    section = Section(code=data.code.strip().upper(), nom=data.nom.strip())
    db.add(section)
    try:
        await db.flush()
        auditer(db, admin, "section.creee", cible_type="section", cible_id=section.id, details={"code": section.code})
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Une section porte déjà ce code")
    return (await db.execute(select(Section).where(Section.id == section.id).options(selectinload(Section.responsables))
                             .execution_options(populate_existing=True))).scalar_one()


@router.put("/sections/{section_id}/responsables/{utilisateur_id}", status_code=status.HTTP_204_NO_CONTENT)
async def ajouter_responsable(section_id: uuid.UUID, utilisateur_id: uuid.UUID, admin: Utilisateur = Depends(exige_admin),
                              db: AsyncSession = Depends(get_db)) -> Response:
    user = await db.get(Utilisateur, utilisateur_id)
    if await db.get(Section, section_id) is None or user is None:
        raise _introuvable("Section ou compte introuvable")
    if RoleCode.SECTION.value not in user.codes_roles:
        raise HTTPException(422, "Ce compte n'a pas le rôle section")
    await db.execute(insert(perimetres_utilisateur).values(utilisateur_id=utilisateur_id, perimetre_id=section_id).on_conflict_do_nothing())
    auditer(db, admin, "responsable.ajoute", cible_type="section", cible_id=section_id, details={"utilisateur_id": str(utilisateur_id)})
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/sections/{section_id}/responsables/{utilisateur_id}", status_code=status.HTTP_204_NO_CONTENT)
async def retirer_responsable(section_id: uuid.UUID, utilisateur_id: uuid.UUID, admin: Utilisateur = Depends(exige_admin),
                              db: AsyncSession = Depends(get_db)) -> Response:
    await db.execute(delete(perimetres_utilisateur).where(perimetres_utilisateur.c.perimetre_id == section_id,
                                                          perimetres_utilisateur.c.utilisateur_id == utilisateur_id))
    auditer(db, admin, "responsable.retire", cible_type="section", cible_id=section_id, details={"utilisateur_id": str(utilisateur_id)})
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/annees/{annee_id}/courante", response_model=AnneeDetail)
async def definir_courante(annee_id: uuid.UUID, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    if await db.get(AnneeAcademique, annee_id) is None:
        raise _introuvable("Année introuvable")
    await db.execute(update(AnneeAcademique).where(AnneeAcademique.est_courante.is_(True)).values(est_courante=False))
    await db.execute(update(AnneeAcademique).where(AnneeAcademique.id == annee_id).values(est_courante=True))
    auditer(db, admin, "annee.courante", cible_type="annee", cible_id=annee_id)
    await db.commit()
    return (await db.execute(select(AnneeAcademique).where(AnneeAcademique.id == annee_id)
                             .options(selectinload(AnneeAcademique.semestres)).execution_options(populate_existing=True))).scalar_one()


# ---------------------------------------------------------------- Professeurs (visibles : ceux de mes sections ou invités par moi)
def _prof_visible(p: Perimetre):
    base = Utilisateur.roles.any(Role.code == RoleCode.PROFESSEUR.value)
    if p.tous:
        return base
    affectes = select(ProfesseurSection.professeur_id).where(ProfesseurSection.section_id.in_(list(p.ids)))
    invites = select(Invitation.utilisateur_id).where(Invitation.invite_par_id == p.user.id, Invitation.utilisateur_id.is_not(None))
    return and_(base, or_(Utilisateur.id.in_(affectes), Utilisateur.id.in_(invites)))


async def _prof_ou_404(db: AsyncSession, p: Perimetre, prof_id: uuid.UUID) -> Utilisateur:
    user = (await db.execute(select(Utilisateur).where(Utilisateur.id == prof_id, _prof_visible(p)))).scalar_one_or_none()
    if user is None:
        raise _introuvable("Professeur introuvable")
    return user


def _compte(u: Utilisateur, expire=None) -> CompteItem:
    statut = "en_attente" if u.mot_de_passe_hash is None else ("actif" if u.est_actif else "desactive")
    return CompteItem(id=u.id, nom=u.nom, postnom=u.postnom, prenom=u.prenom, email=u.email, telephone=u.telephone, roles=u.codes_roles,
                      statut=statut, est_actif=u.est_actif, invitation_expire_le=expire if u.mot_de_passe_hash is None else None,
                      derniere_connexion=u.derniere_connexion, created_at=u.created_at)


@router.get("/professeurs", response_model=ComptePage)
async def lister_professeurs(q: str | None = Query(default=None, max_length=100), statut: str | None = Query(default=None, pattern="^(actif|en_attente|desactive)$"),
                             limit: int = Query(default=200, ge=1, le=200), offset: int = Query(default=0, ge=0),
                             p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    conditions = [_prof_visible(p)]
    if q and q.strip():
        m = f"%{q.strip()}%"
        conditions.append(or_(Utilisateur.nom.ilike(m), Utilisateur.postnom.ilike(m), Utilisateur.prenom.ilike(m), Utilisateur.email.ilike(m)))
    if statut == "actif":
        conditions.append(Utilisateur.est_actif.is_(True))
    elif statut == "en_attente":
        conditions.append(Utilisateur.mot_de_passe_hash.is_(None))
    elif statut == "desactive":
        conditions += [Utilisateur.est_actif.is_(False), Utilisateur.mot_de_passe_hash.is_not(None)]
    expire = (select(func.max(Invitation.expire_le)).where(Invitation.utilisateur_id == Utilisateur.id, Invitation.utilise_le.is_(None)).scalar_subquery())
    total = await db.scalar(select(func.count()).select_from(Utilisateur).where(*conditions)) or 0
    lignes = (await db.execute(select(Utilisateur, expire).where(*conditions).order_by(Utilisateur.nom, Utilisateur.prenom).limit(limit).offset(offset))).all()
    return ComptePage(items=[_compte(u, e) for u, e in lignes], total=total)


@router.post("/professeurs", response_model=InvitationCreee, status_code=status.HTTP_201_CREATED)
async def inviter_professeur(data: ProfesseurInvitation, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    """La section invite un professeur : compte inactif + lien d'activation, et affectation immédiate à SA section."""
    if not p.autorise(data.section_id):
        raise _introuvable("Section introuvable")
    invitation, jeton = await auth_service.creer_invitation(
        db, InvitationCreate(email=data.email, nom=data.nom, prenom=data.prenom, postnom=data.postnom, contexte={"section_id": str(data.section_id)}), p.user)
    await affecter_professeur(db, invitation.utilisateur_id, data.section_id)
    auditer(db, p.user, "professeur.invite", cible_type="utilisateur", cible_id=invitation.utilisateur_id, details={"section_id": str(data.section_id)})
    await db.commit()
    return auth_service.construire_invitation_creee(invitation, jeton)


@router.post("/professeurs/{prof_id}/renvoyer-invitation", response_model=InvitationCreee, status_code=status.HTTP_201_CREATED)
async def renvoyer_invitation(prof_id: uuid.UUID, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    await _prof_ou_404(db, p, prof_id)
    invitation, jeton = await auth_service.renouveler_invitation(db, prof_id, p.user)
    auditer(db, p.user, "invitation.renvoyee", cible_type="utilisateur", cible_id=prof_id)
    await db.commit()
    return auth_service.construire_invitation_creee(invitation, jeton)


@router.get("/professeurs/affectations", response_model=list[AffectationRead])
async def lister_affectations(p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    lignes = (await db.execute(select(ProfesseurSection, Section.code).join(Section, Section.id == ProfesseurSection.section_id)
                               .where(p.condition(ProfesseurSection.section_id)).order_by(Section.code))).all()
    return [AffectationRead(professeur_id=a.professeur_id, section_id=a.section_id, section_code=code, couleur=a.couleur, est_actif=a.est_actif) for a, code in lignes]


@router.put("/professeurs/{prof_id}/sections/{section_id}", response_model=AffectationRead)
async def affecter(prof_id: uuid.UUID, section_id: uuid.UUID, data: AffectationUpsert | None = None,
                   p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    """Affecte un professeur à une de MES sections (couleur choisie ou attribuée automatiquement)."""
    if not p.autorise(section_id):
        raise _introuvable("Section introuvable")
    await _prof_ou_404(db, p, prof_id)
    section = await db.get(Section, section_id)
    if section is None:
        raise _introuvable("Section introuvable")
    couleur = await affecter_professeur(db, prof_id, section_id, data.couleur.upper() if data and data.couleur else None)
    auditer(db, p.user, "professeur.affecte", cible_type="utilisateur", cible_id=prof_id, details={"section": section.code})
    await db.commit()
    return AffectationRead(professeur_id=prof_id, section_id=section_id, section_code=section.code, couleur=couleur, est_actif=True)


@router.delete("/professeurs/{prof_id}/sections/{section_id}", status_code=status.HTTP_204_NO_CONTENT)
async def desaffecter(prof_id: uuid.UUID, section_id: uuid.UUID, p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)) -> Response:
    if not p.autorise(section_id):
        raise _introuvable("Section introuvable")
    await db.execute(delete(ProfesseurSection).where(ProfesseurSection.professeur_id == prof_id, ProfesseurSection.section_id == section_id))
    auditer(db, p.user, "professeur.desaffecte", cible_type="utilisateur", cible_id=prof_id, details={"section_id": str(section_id)})
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- Cours (saisie manuelle, cloisonnée)
def _requete_cours():
    return (select(Cours, Classe.nom, Section.code, Semestre.numero, Utilisateur.prenom, Utilisateur.nom)
            .join(Classe, Classe.id == Cours.classe_id).join(Section, Section.id == Classe.section_id)
            .join(Semestre, Semestre.id == Cours.semestre_id).outerjoin(Utilisateur, Utilisateur.id == Cours.professeur_id)
            .options(selectinload(Cours.creneaux)))


def _detail(ligne) -> CoursDetail:
    c, classe, sec, num, pp, pn = ligne
    return CoursDetail(id=c.id, code=c.code, intitule=c.intitule, volume_horaire=c.volume_horaire, classe_id=c.classe_id, classe_nom=classe,
                       section_code=sec, semestre_id=c.semestre_id, semestre_numero=num, professeur_id=c.professeur_id,
                       professeur_nom=" ".join(filter(None, [pp, pn])) or None,
                       creneaux=sorted(c.creneaux, key=lambda x: (x.jour_semaine, x.heure_debut)))


@router.get("/cours", response_model=list[CoursDetail])
async def lister_cours(classe_id: uuid.UUID | None = None, p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    q = _requete_cours().where(p.condition(Classe.section_id)).order_by(Classe.nom, Semestre.numero, Cours.code)
    if classe_id:
        q = q.where(Cours.classe_id == classe_id)
    else:
        annee = await annee_courante(db)
        if annee is None:
            return []
        q = q.where(Classe.annee_id == annee.id)
    return [_detail(l) for l in (await db.execute(q)).all()]


@router.post("/cours", response_model=CoursDetail, status_code=status.HTTP_201_CREATED)
async def creer_cours(data: CoursCreate, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    classe = await db.get(Classe, data.classe_id)
    if classe is None or not p.autorise(classe.section_id):
        raise _introuvable("Classe introuvable")
    semestre = await db.get(Semestre, data.semestre_id)
    if semestre is None or semestre.annee_id != classe.annee_id:
        raise HTTPException(422, "Semestre invalide (il doit appartenir à la même année que la classe)")
    if data.professeur_id:
        await _prof_ou_404(db, p, data.professeur_id)
        await affecter_professeur(db, data.professeur_id, classe.section_id)
    cours = Cours(classe_id=classe.id, semestre_id=semestre.id, professeur_id=data.professeur_id, code=data.code.strip().upper(),
                  intitule=data.intitule.strip(), volume_horaire=data.volume_horaire)
    cours.creneaux = [CreneauHoraire(jour_semaine=c.jour_semaine, heure_debut=c.heure_debut, heure_fin=c.heure_fin) for c in data.creneaux]
    db.add(cours)
    try:
        await db.flush()
        auditer(db, p.user, "cours.cree", cible_type="cours", cible_id=cours.id, details={"code": cours.code})
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce code de cours existe déjà pour cette classe et ce semestre")
    return _detail((await db.execute(_requete_cours().where(Cours.id == cours.id).execution_options(populate_existing=True))).one())


@router.delete("/cours/{cours_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_cours(cours_id: uuid.UUID, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)) -> Response:
    section_id = await db.scalar(select(Classe.section_id).join(Cours, Cours.classe_id == Classe.id).where(Cours.id == cours_id))
    if section_id is None or not p.autorise(section_id):
        raise _introuvable("Cours introuvable")
    await db.execute(delete(Cours).where(Cours.id == cours_id))
    auditer(db, p.user, "cours.supprime", cible_type="cours", cible_id=cours_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- Base de référence des étudiants (cloisonnée)
def _section_pour_ecriture(p: Perimetre, section_id: uuid.UUID | None) -> uuid.UUID | None:
    """Une section écrit dans SA section (obligatoire) ; l'administrateur peut aussi alimenter la base globale (NULL)."""
    if p.tous:
        return section_id
    if section_id is None or not p.autorise(section_id):
        raise HTTPException(422, "Indiquez l'une de vos sections")
    return section_id


@router.get("/references", response_model=ReferencePage)
async def lister_references(q: str | None = Query(default=None, max_length=100), section_id: uuid.UUID | None = None,
                            limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                            p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    conditions = [p.condition(EtudiantReference.section_id)]
    if section_id:
        conditions.append(EtudiantReference.section_id == section_id)
    if q and q.strip():
        m = f"%{q.strip()}%"
        conditions.append(or_(EtudiantReference.nom.ilike(m), EtudiantReference.postnom.ilike(m), EtudiantReference.prenom.ilike(m), EtudiantReference.matricule.ilike(m)))
    total = await db.scalar(select(func.count()).select_from(EtudiantReference).where(*conditions)) or 0
    items = (await db.execute(select(EtudiantReference).where(*conditions).order_by(EtudiantReference.nom, EtudiantReference.prenom).limit(limit).offset(offset))).scalars().all()
    return ReferencePage(items=[ReferenceRead.model_validate(i) for i in items], total=total)


@router.post("/references", response_model=ImportReferenceResultat, status_code=status.HTTP_201_CREATED)
async def ajouter_reference(data: ReferenceCreate, p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    section = _section_pour_ecriture(p, data.section_id)
    r = await references.ajouter(db, [{"nom": data.nom, "postnom": data.postnom, "prenom": data.prenom, "matricule": data.matricule, "_ligne": 1}], section)
    if r["ajoutes"] == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cet étudiant (ou ce matricule) existe déjà dans la base")
    return r


@router.post("/references/import", response_model=ImportReferenceResultat)
async def importer_references(section_id: uuid.UUID | None = Form(default=None), fichier: UploadFile = File(...),
                              p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    section = _section_pour_ecriture(p, section_id)
    contenu = await fichier.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Le fichier dépasse 5 Mo")
    try:
        lignes = await asyncio.to_thread(references.lire_classeur, contenu)
    except ErreurFichier as e:
        raise HTTPException(422, str(e))
    return await references.ajouter(db, lignes, section)


@router.get("/references/modele")
async def modele_references(_: Perimetre = Depends(get_perimetre)):
    return Response(references.modele_xlsx(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="modele-etudiants.xlsx"'})


@router.delete("/references/{reference_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_reference(reference_id: uuid.UUID, p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)) -> Response:
    ref = await db.get(EtudiantReference, reference_id)
    if ref is None or not (p.tous or p.autorise(ref.section_id)):
        raise _introuvable("Étudiant introuvable")
    await db.delete(ref)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
