"""Vérification d'identité des étudiants (triplet Nom / Post-nom / Prénom).

Le noyau NE connaît PAS la base de référence réelle : il définit un contrat (`FournisseurIdentite`) et une
fonction `verify_student_identity`. Par défaut, un fournisseur SIMULÉ (jeu de données en mémoire) est utilisé.
Un module (ex. Présence, table `presence_etudiants_reference`) pourra enregistrer son propre fournisseur
avec `enregistrer_fournisseur(...)`, sans toucher au noyau.
"""
import re
import unicodedata
from typing import Protocol

from app.core.config import settings


def normaliser(valeur: str | None) -> str:
    """Forme canonique d'un nom : minuscules, sans accents, ponctuation/espaces multiples réduits.

    « Kabongo-Mukendi » et « kabongo  mukendi » donnent la même valeur ; la comparaison reste STRICTE
    sur les lettres (une faute de frappe est une incohérence).
    """
    if not valeur:
        return ""
    sans_accents = "".join(c for c in unicodedata.normalize("NFKD", valeur) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", sans_accents.lower()).strip()


def cle_identite(nom: str, postnom: str | None, prenom: str) -> str:
    """Clé « nom|postnom|prenom » normalisée (même format que la colonne `cle_identite` de la référence)."""
    return "|".join((normaliser(nom), normaliser(postnom), normaliser(prenom)))


class FournisseurIdentite(Protocol):
    async def existe(self, cle: str) -> bool: ...


class FournisseurSimule:
    """Base de référence SIMULÉE (à remplacer par une vraie source : table importée, API de l'université…)."""

    _BASE = {
        cle_identite("Mukendi", "Kabongo", "Jean"),
        cle_identite("Ilunga", "Tshibanda", "Marie"),
        cle_identite("Mbuyi", "Kalala", "Patrick"),
        cle_identite("Nsimba", "Lukau", "Grâce"),
        cle_identite("Bolamba", "Ekofo", "Ruben"),
    }

    async def existe(self, cle: str) -> bool:
        return cle in self._BASE


# La base simulée ne sert qu'au développement ; en production seules les vraies sources enregistrées comptent.
_fournisseurs: list[FournisseurIdentite] = [FournisseurSimule()] if settings.ENVIRONNEMENT != "prod" else []


def enregistrer_fournisseur(fournisseur: FournisseurIdentite, remplacer: bool = False) -> None:
    """Branche une source de référence réelle (remplace le simulé si `remplacer=True`)."""
    if remplacer:
        _fournisseurs.clear()
    _fournisseurs.append(fournisseur)


async def verify_student_identity(nom: str, prenom: str, postnom: str | None = None) -> bool:
    """True si le triplet Nom/Prénom/Post-nom existe dans AU MOINS une base de référence."""
    cle = cle_identite(nom, postnom, prenom)
    for fournisseur in _fournisseurs:
        if await fournisseur.existe(cle):
            return True
    return False
