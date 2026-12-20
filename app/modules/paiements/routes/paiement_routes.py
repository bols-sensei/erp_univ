"""Paiements : catalogue des frais (administration), caisse (caissier), consultation (section, administrateur),
espace de l'étudiant, vérification publique des reçus."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.academique import fournisseur_academique
from app.core.dependencies import get_current_user, get_db, perimetre_de, require_role
from app.core.models import RoleCode, Utilisateur
from app.modules.paiements.enums import StatutPaiement
from app.modules.paiements.models import Paiement
from app.modules.paiements.schemas import (AnnulationPaiement, EtudiantRecherche, FraisCreate, FraisRead, PaiementCreate, PaiementListe,
                                           PaiementRead, SituationEtudiant, VerificationRead)
from app.modules.paiements.services import paiements as svc

CAISSIER = "caissier"
router = APIRouter(prefix="/paiements", tags=["paiements"])
exige_caissier = require_role([CAISSIER])               # enregistre un paiement ET annule un reçu : lui seul
exige_lecture = require_role([CAISSIER, RoleCode.ADMIN, RoleCode.SECTION])
exige_admin = require_role([RoleCode.ADMIN])
exige_etudiant = require_role([RoleCode.ETUDIANT])


async def _scope(db: AsyncSession, user: Utilisateur) -> frozenset[uuid.UUID] | None:
    """None = tous les paiements (caissier, administrateur) ; sinon les sections de la personne (responsable de section)."""
    if {CAISSIER, RoleCode.ADMIN.value} & set(user.codes_roles):
        return None
    return (await perimetre_de(db, user)).ids


# ----------------------------------------------------------------------------- catalogue des frais
@router.get("/frais", response_model=list[FraisRead])
async def lister_frais(tous: bool = False, user: Utilisateur = Depends(exige_lecture), db: AsyncSession = Depends(get_db)):
    """Frais actifs (caissier, section) ; `tous=true` ajoute les frais désactivés (administrateur)."""
    if tous and RoleCode.ADMIN.value not in user.codes_roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Droits insuffisants")
    return await svc.lister_frais(db, seulement_actifs=not tous)


@router.post("/frais", response_model=FraisRead, status_code=status.HTTP_201_CREATED)
async def creer_frais(data: FraisCreate, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    return await svc.creer_frais(db, admin, data)


@router.put("/frais/{frais_id}", response_model=FraisRead)
async def modifier_frais(frais_id: uuid.UUID, data: FraisCreate, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    """Une fois des reçus émis, montants, tranches et périodicité sont verrouillés ; nom, modalités, niveaux, dates limites et activation restent modifiables."""
    return await svc.modifier_frais(db, admin, frais_id, data)


@router.delete("/frais/{frais_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer_frais(frais_id: uuid.UUID, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)) -> Response:
    await svc.supprimer_frais(db, admin, frais_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----------------------------------------------------------------------------- caisse / consultation
@router.get("", response_model=PaiementListe)
async def lister(q: str | None = Query(None, max_length=100), du: date | None = None, au: date | None = None, frais_id: uuid.UUID | None = None,
                 statut: StatutPaiement | None = None, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                 user: Utilisateur = Depends(exige_lecture), db: AsyncSession = Depends(get_db)):
    total, somme, items = await svc.lister(db, await _scope(db, user), q=q, du=du, au=au, frais_id=frais_id, statut_=statut, limite=limit, decalage=offset)
    return PaiementListe(total=total, total_valide=somme, items=items)


@router.get("/export")
async def exporter(q: str | None = Query(None, max_length=100), du: date | None = None, au: date | None = None, frais_id: uuid.UUID | None = None,
                   statut: StatutPaiement | None = None, user: Utilisateur = Depends(exige_lecture), db: AsyncSession = Depends(get_db)):
    _, _, items = await svc.lister(db, await _scope(db, user), q=q, du=du, au=au, frais_id=frais_id, statut_=statut, limite=5000)
    contenu = svc.vers_xlsx(items, "Paiements" + (f" du {du:%d/%m/%Y}" if du else "") + (f" au {au:%d/%m/%Y}" if au else ""))
    return Response(contenu, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="paiements_{svc.aujourdhui()}.xlsx"'})


@router.post("", response_model=PaiementRead, status_code=status.HTTP_201_CREATED)
async def enregistrer(data: PaiementCreate, caissier: Utilisateur = Depends(exige_caissier), db: AsyncSession = Depends(get_db)):
    """Enregistre la PROCHAINE tranche due du frais choisi (le serveur impose l'ordre et le montant)."""
    return await svc.creer(db, data, caissier)


@router.get("/etudiants", response_model=list[EtudiantRecherche])
async def chercher_etudiants(q: str = Query(min_length=2, max_length=100), _: Utilisateur = Depends(exige_caissier), db: AsyncSession = Depends(get_db)):
    profils = await fournisseur_academique().rechercher(db, q, 20)
    return [EtudiantRecherche(utilisateur_id=p.utilisateur_id, nom_complet=p.nom_complet, email=p.email, classe_nom=p.classe_nom, niveau=p.niveau,
                              section_code=p.section_code, annee_academique=p.annee_libelle) for p in profils]


@router.get("/etudiants/{etudiant_id}/situation", response_model=SituationEtudiant)
async def situation_etudiant(etudiant_id: uuid.UUID, _: Utilisateur = Depends(exige_caissier), db: AsyncSession = Depends(get_db)):
    """Frais de l'étudiant, état de chaque tranche et reste à payer (écran de saisie du caissier)."""
    profil = await fournisseur_academique().profil(db, etudiant_id)
    if profil is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Étudiant introuvable")
    return await svc.situation(db, etudiant_id, profil, profil.nom_complet)


# ----------------------------------------------------------------------------- espace de l'étudiant
@router.get("/moi", response_model=SituationEtudiant)
async def ma_situation(user: Utilisateur = Depends(exige_etudiant), db: AsyncSession = Depends(get_db)):
    return await svc.situation(db, user.id, await fournisseur_academique().profil(db, user.id), f"{user.nom} {user.prenom}")


# ----------------------------------------------------------------------------- vérification publique (QR du reçu)
@router.get("/verification/{paiement_id}", response_model=VerificationRead)
async def verifier(paiement_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Sans authentification : celui qui scanne le QR confirme que le reçu existe, sans voir le nom complet de l'étudiant."""
    p = await svc.lire(db, paiement_id)
    return VerificationRead(valide=p.statut == StatutPaiement.VALIDE, statut=p.statut, numero_recu=p.numero_recu, date_paiement=p.date_paiement,
                            montant=p.montant, devise=p.devise, description=p.description, annee_academique=p.annee_academique,
                            etudiant=svc.masquer_nom(p.etudiant_nom), annule_le=p.annule_le)


@router.get("/verification/{paiement_id}/qr.svg")
async def qr(paiement_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await svc.lire(db, paiement_id)  # 404 si le reçu n'existe pas
    return Response(svc.qr_svg(paiement_id), media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


# ----------------------------------------------------------------------------- un reçu
@router.get("/{paiement_id}", response_model=PaiementRead)
async def recu(paiement_id: uuid.UUID, user: Utilisateur = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Le reçu est visible par son étudiant, le caissier, l'administrateur et la section concernée ; sinon 404."""
    p = await svc.lire(db, paiement_id)
    codes = set(user.codes_roles)
    autorise = p.etudiant_id == user.id or bool({CAISSIER, RoleCode.ADMIN.value} & codes)
    if not autorise and RoleCode.SECTION.value in codes:
        ids = (await perimetre_de(db, user)).ids
        sid = await db.scalar(select(Paiement.section_id).where(Paiement.id == paiement_id))
        autorise = sid is not None and sid in ids
    if not autorise:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reçu introuvable")
    return p


@router.post("/{paiement_id}/annuler", response_model=PaiementRead)
async def annuler(paiement_id: uuid.UUID, data: AnnulationPaiement, user: Utilisateur = Depends(exige_caissier), db: AsyncSession = Depends(get_db)):
    """Seul le caissier annule un reçu, avec un motif obligatoire."""
    return await svc.annuler(db, paiement_id, data.motif, user)
