"""Envoi de notifications internes (cloche). Utilisable par tous les modules : `await notifier(db, [ids], …)`.
N'appelle pas commit : la notification partage la transaction de l'action qui la déclenche."""
import uuid
from collections.abc import Iterable

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import maintenant
from app.core.models import Notification


async def notifier(db: AsyncSession, destinataires: Iterable[uuid.UUID | None], type_: str, titre: str, message: str,
                   lien: str | None = None) -> int:
    ids = list(dict.fromkeys(i for i in destinataires if i))
    if not ids:
        return 0
    maint = maintenant()
    for i in range(0, len(ids), 500):
        await db.execute(insert(Notification).values([
            dict(id=uuid.uuid4(), utilisateur_id=u, type=type_, titre=titre[:150], message=message[:500], lien=lien,
                 created_at=maint, updated_at=maint) for u in ids[i:i + 500]]))
    return len(ids)
