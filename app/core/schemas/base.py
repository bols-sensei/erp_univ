"""Briques Pydantic communes."""
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


class LectureBase(BaseModel):
    """Schéma de sortie lisible depuis un objet SQLAlchemy."""
    model_config = ConfigDict(from_attributes=True)


def _verifier_mot_de_passe(valeur: str) -> str:
    """Politique minimale : 8+ caractères, au moins une lettre et un chiffre."""
    if not any(c.isalpha() for c in valeur) or not any(c.isdigit() for c in valeur):
        raise ValueError("Le mot de passe doit contenir au moins une lettre et un chiffre")
    return valeur


MotDePasse = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(_verifier_mot_de_passe)]
