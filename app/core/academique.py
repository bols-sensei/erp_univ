"""Contrat « situation académique d'un étudiant » : classe, niveau (L1…), section, année.

Le noyau NE connaît PAS la structure académique (elle appartient au module Présence). Il définit ce contrat ; le module
qui gère les classes l'enregistre avec `enregistrer_fournisseur_academique(...)`. Un module qui en a besoin (ex. Paiements,
pour appliquer le tarif du niveau) appelle `fournisseur_academique()` sans dépendre du module Présence.
"""
import uuid
from dataclasses import dataclass
from typing import Protocol

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class ProfilEtudiant:
    utilisateur_id: uuid.UUID
    nom_complet: str
    email: str | None = None
    classe_nom: str | None = None
    niveau: str | None = None          # « L1 », « L2 », « L3 »
    section_id: uuid.UUID | None = None
    section_code: str | None = None
    annee_libelle: str | None = None   # année académique courante, ex. « 2026-2027 »


class FournisseurAcademique(Protocol):
    async def profil(self, db: AsyncSession, utilisateur_id: uuid.UUID) -> ProfilEtudiant | None: ...

    async def rechercher(self, db: AsyncSession, q: str, limite: int = 20) -> list[ProfilEtudiant]: ...


_fournisseur: FournisseurAcademique | None = None


def enregistrer_fournisseur_academique(f: FournisseurAcademique) -> None:
    global _fournisseur
    _fournisseur = f


def fournisseur_academique() -> FournisseurAcademique:
    if _fournisseur is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Aucune source de données académiques n'est active")
    return _fournisseur
