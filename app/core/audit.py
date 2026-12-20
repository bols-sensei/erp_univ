"""Journal d'audit : trace des actions sensibles (ajouté à la transaction en cours, validé par l'appelant)."""
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import JournalAudit, Utilisateur


def auditer(db: AsyncSession, acteur: Utilisateur | None, action: str, *, cible_type: str | None = None,
            cible_id: Any = None, details: dict[str, Any] | None = None, ip: str | None = None) -> None:
    db.add(JournalAudit(
        acteur_id=acteur.id if acteur else None,
        acteur_nom=f"{acteur.prenom} {acteur.nom}" if acteur else None,
        action=action, cible_type=cible_type, cible_id=str(cible_id) if isinstance(cible_id, uuid.UUID) else cible_id,
        details=details, adresse_ip=ip,
    ))
