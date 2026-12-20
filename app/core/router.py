"""Routeur du noyau : santé, authentification, gestion (classes/quotas, alertes, comptes)."""
from fastapi import APIRouter

from app.core.admin_routes import router as admin_router
from app.core.auth_routes import router as auth_router
from app.core.gestion_routes import router as gestion_router
from app.core.modules_routes import router as modules_router
from app.core.notification_routes import router as notification_router

router = APIRouter(prefix="/api")
router.include_router(auth_router)
router.include_router(admin_router)
router.include_router(gestion_router)
router.include_router(notification_router)
router.include_router(modules_router)


@router.get("/sante", tags=["noyau"])
async def sante() -> dict[str, str]:
    """Sonde de disponibilité (load balancer / monitoring)."""
    return {"statut": "ok"}
