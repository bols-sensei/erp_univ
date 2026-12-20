"""Routeur du module Présence : agrège les sous-routeurs (configuration, professeur, étudiant, section)."""
from fastapi import APIRouter

from app.modules.presence.routes import (annonce_routes, config_routes, etudiant_routes, gestion_routes, planning_routes,
                                          professeur_routes, rapport_routes, section_routes, suivi_routes)

router = APIRouter()
router.include_router(config_routes.router)
router.include_router(gestion_routes.router)
router.include_router(professeur_routes.router)
router.include_router(etudiant_routes.router)
router.include_router(section_routes.router)
router.include_router(planning_routes.router)
router.include_router(rapport_routes.router)
router.include_router(annonce_routes.router)
router.include_router(suivi_routes.router)
