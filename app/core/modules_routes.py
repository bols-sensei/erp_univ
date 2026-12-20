"""Écran d'accueil « Modules » : les cartes des modules actifs que la personne connectée a le droit d'ouvrir."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.dependencies import get_current_user
from app.core.models import Utilisateur
from app.core.modules import cartes_pour

router = APIRouter(prefix="/modules", tags=["modules"])


class CarteRead(BaseModel):
    module: str
    titre: str
    description: str
    icone: str
    route: str


@router.get("/cartes", response_model=list[CarteRead])
async def mes_cartes(user: Utilisateur = Depends(get_current_user)):
    return cartes_pour(set(user.codes_roles))
