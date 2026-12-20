"""Cloche de notifications : chacun ne voit que les siennes."""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import maintenant
from app.core.dependencies import get_current_user, get_db
from app.core.models import Notification, Utilisateur
from app.core.schemas.base import LectureBase

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationRead(LectureBase):
    id: uuid.UUID
    type: str
    titre: str
    message: str
    lien: str | None = None
    lue_le: datetime | None = None
    created_at: datetime


class NotificationListe(LectureBase):
    non_lues: int
    items: list[NotificationRead]


async def _non_lues(db: AsyncSession, user: Utilisateur) -> int:
    return await db.scalar(select(func.count()).select_from(Notification)
                           .where(Notification.utilisateur_id == user.id, Notification.lue_le.is_(None))) or 0


@router.get("", response_model=NotificationListe)
async def lister(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0), user: Utilisateur = Depends(get_current_user),
                 db: AsyncSession = Depends(get_db)):
    lignes = (await db.execute(select(Notification).where(Notification.utilisateur_id == user.id)
                               .order_by(Notification.created_at.desc()).limit(limit).offset(offset))).scalars().all()
    return NotificationListe(non_lues=await _non_lues(db, user), items=lignes)


@router.get("/compte")
async def compte(user: Utilisateur = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, int]:
    return {"non_lues": await _non_lues(db, user)}


@router.post("/lues", status_code=status.HTTP_204_NO_CONTENT)
async def tout_marquer_lu(user: Utilisateur = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> None:
    await db.execute(update(Notification).where(Notification.utilisateur_id == user.id, Notification.lue_le.is_(None))
                     .values(lue_le=maintenant()))
    await db.commit()


@router.post("/{notification_id}/lue", response_model=NotificationRead)
async def marquer_lue(notification_id: uuid.UUID, user: Utilisateur = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    n = await db.get(Notification, notification_id)
    if n is None or n.utilisateur_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification introuvable")
    if n.lue_le is None:
        n.lue_le = maintenant()
        await db.commit()
    return n
