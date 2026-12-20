"""Console d'administration (ADMIN uniquement) : paramètres, journal d'audit, sessions actives, aperçu du système."""
import time
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import parametres as params
from app.core.audit import auditer
from app.core.base import maintenant
from app.core.dependencies import get_db, require_role
from app.core.models import AlerteInscription, JournalAudit, RefreshToken, Role, RoleCode, StatutAlerte, Utilisateur
from app.core.modules import ETAT_TACHES
from app.core.schemas.base import LectureBase

router = APIRouter(prefix="/admin", tags=["administration"])
exige_admin = require_role([RoleCode.ADMIN])


# ---------------------------------------------------------------- Paramètres (dont le périmètre GPS)
class ParametresRead(BaseModel):
    gps_latitude: float
    gps_longitude: float
    gps_rayon_metres: int
    ouverture_avant_minutes: int


@router.get("/parametres", response_model=ParametresRead)
async def lire_parametres(_: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    params.invalider()  # lecture fraîche pour l'écran d'édition
    return params.en_dict(await params.charger(db))


@router.put("/parametres", response_model=ParametresRead)
async def modifier_parametres(data: params.ParametresUpdate, request: Request, admin: Utilisateur = Depends(exige_admin),
                              db: AsyncSession = Depends(get_db)):
    """Modifie le périmètre GPS (centre + rayon) et les délais ; pris en compte partout en moins de 20 secondes."""
    changements = data.model_dump(exclude_none=True)
    if not changements:
        raise HTTPException(422, "Aucun paramètre à modifier")
    nouveaux = await params.enregistrer(db, data, admin)
    auditer(db, admin, "parametres.modifies", cible_type="parametres", details=changements, ip=request.client.host if request.client else None)
    await db.commit()
    params.invalider()
    return params.en_dict(nouveaux)


# ---------------------------------------------------------------- Journal d'audit
class JournalItem(LectureBase):
    id: uuid.UUID
    acteur_id: uuid.UUID | None = None
    acteur_nom: str | None = None
    action: str
    cible_type: str | None = None
    cible_id: str | None = None
    details: dict | None = None
    adresse_ip: str | None = None
    created_at: datetime


class JournalPage(BaseModel):
    items: list[JournalItem]
    total: int


@router.get("/journal", response_model=JournalPage)
async def journal(action: str | None = Query(default=None, max_length=60, description="Préfixe d'action, ex. « compte. »"),
                  limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
                  _: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    conditions = [JournalAudit.action.like(f"{action}%")] if action else []
    total = await db.scalar(select(func.count()).select_from(JournalAudit).where(*conditions)) or 0
    lignes = (await db.execute(select(JournalAudit).where(*conditions).order_by(JournalAudit.created_at.desc()).limit(limit).offset(offset))).scalars().all()
    return JournalPage(items=[JournalItem.model_validate(l) for l in lignes], total=total)


# ---------------------------------------------------------------- Sessions actives
class SessionItem(BaseModel):
    id: uuid.UUID
    utilisateur_id: uuid.UUID
    nom: str
    email: str
    roles: list[str]
    user_agent: str | None = None
    adresse_ip: str | None = None
    cree_le: datetime
    expire_le: datetime


@router.get("/sessions", response_model=list[SessionItem])
async def sessions(limit: int = Query(default=100, ge=1, le=200), _: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    """Refresh tokens non révoqués et non expirés = appareils connectés."""
    lignes = (await db.execute(
        select(RefreshToken, Utilisateur).join(Utilisateur, Utilisateur.id == RefreshToken.utilisateur_id)
        .where(RefreshToken.est_revoque.is_(False), RefreshToken.expire_le > maintenant())
        .order_by(RefreshToken.cree_le.desc()).limit(limit))).all()
    return [SessionItem(id=t.id, utilisateur_id=u.id, nom=f"{u.prenom} {u.nom}", email=u.email, roles=u.codes_roles, user_agent=t.user_agent,
                        adresse_ip=t.adresse_ip, cree_le=t.cree_le, expire_le=t.expire_le) for t, u in lignes]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoquer_session(session_id: uuid.UUID, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)) -> Response:
    """Déconnecte un appareil (son refresh token est révoqué ; l'access token expire en 15 min au plus)."""
    t = await db.get(RefreshToken, session_id)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable")
    t.est_revoque, t.revoque_le = True, maintenant()
    auditer(db, admin, "session.revoquee", cible_type="utilisateur", cible_id=t.utilisateur_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- Aperçu du système
class Apercu(BaseModel):
    comptes: dict[str, int]
    sessions_actives: int
    alertes_inscription_en_attente: int
    base_ms: float
    taches: dict[str, dict]


@router.get("/apercu", response_model=Apercu)
async def apercu(_: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    debut = time.perf_counter()
    await db.execute(text("select 1"))
    base_ms = round((time.perf_counter() - debut) * 1000, 1)
    par_role = dict((await db.execute(
        select(Role.code, func.count(Utilisateur.id)).select_from(Role).outerjoin(Role.utilisateurs).group_by(Role.code))).all())
    sessions = await db.scalar(select(func.count()).select_from(RefreshToken).where(RefreshToken.est_revoque.is_(False), RefreshToken.expire_le > maintenant())) or 0
    alertes = await db.scalar(select(func.count()).select_from(AlerteInscription).where(AlerteInscription.statut == StatutAlerte.EN_ATTENTE)) or 0
    return Apercu(comptes={k: int(v) for k, v in par_role.items()}, sessions_actives=sessions, alertes_inscription_en_attente=alertes,
                  base_ms=base_ms, taches=ETAT_TACHES)
