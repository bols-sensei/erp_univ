"""Endpoints d'authentification : login, refresh, logout, inscription étudiant, invitation/activation professeur."""
from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import auth_service
from app.core.config import settings
from app.core.dependencies import get_current_user, get_db, require_role
from app.core.models import RoleCode, Utilisateur
from app.core.schemas import (ActivationProfesseur, InscriptionEtudiant, InscriptionReponse, InvitationCreate,
                              InvitationCreee, RefreshRequest, TokenPair, UtilisateurRead)

router = APIRouter(prefix="/auth", tags=["authentification"])


def _client(request: Request) -> tuple[str | None, str | None]:
    return request.headers.get("user-agent"), (request.client.host if request.client else None)


@router.post("/login", response_model=TokenPair)
async def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    """OAuth2 « password » : `username` = email. Renvoie access token (15 min) + refresh token (7 jours)."""
    ua, ip = _client(request)
    return await auth_service.connecter(db, form.username, form.password, ua, ip)


@router.post("/refresh", response_model=TokenPair)
async def refresh(request: Request, corps: RefreshRequest, db: AsyncSession = Depends(get_db)):
    """Échange un refresh token valide (non révoqué en base) contre un nouveau couple de tokens."""
    ua, ip = _client(request)
    return await auth_service.rafraichir(db, corps.refresh_token, ua, ip)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(corps: RefreshRequest, db: AsyncSession = Depends(get_db)) -> Response:
    """Révoque le refresh token en base. L'access token expire naturellement (15 min)."""
    await auth_service.deconnecter(db, corps.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/moi", response_model=UtilisateurRead)
async def moi(user: Utilisateur = Depends(get_current_user)):
    return user


@router.post("/inscription-etudiant", response_model=InscriptionReponse, status_code=status.HTTP_201_CREATED)
async def inscription_etudiant(data: InscriptionEtudiant, db: AsyncSession = Depends(get_db)):
    """Auto-inscription : vérification d'identité + quota (403 si complet). Une incohérence de nom ne bloque pas."""
    user, identite_ok = await auth_service.inscrire_etudiant(db, data)
    message = ("Inscription réussie." if identite_ok else
               "Compte créé, mais votre identité n'a pas été reconnue : la section va la vérifier.")
    return InscriptionReponse(utilisateur=UtilisateurRead.model_validate(user), identite_verifiee=identite_ok,
                              message=message)


@router.post("/invitations", response_model=InvitationCreee, status_code=status.HTTP_201_CREATED)
async def inviter_professeur(
    data: InvitationCreate,
    section: Utilisateur = Depends(require_role([RoleCode.ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """L'administrateur invite un professeur (une section le fait via /presence/professeurs). Le jeton n'est retourné qu'une fois."""
    invitation, jeton = await auth_service.creer_invitation(db, data, section)
    return auth_service.construire_invitation_creee(invitation, jeton)


@router.post("/activation-professeur", response_model=UtilisateurRead)
async def activation_professeur(data: ActivationProfesseur, db: AsyncSession = Depends(get_db)):
    """Le professeur soumet le jeton du lien + son mot de passe : le compte devient actif."""
    return await auth_service.activer_professeur(db, data)
