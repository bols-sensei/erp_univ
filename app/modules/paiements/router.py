from fastapi import APIRouter

from app.modules.paiements.routes import paiement_routes

router = APIRouter()
router.include_router(paiement_routes.router)
