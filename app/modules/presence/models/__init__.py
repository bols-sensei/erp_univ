"""Tous les modèles du module Présence (préfixe de tables : `presence_`)."""
from app.modules.presence.models.academique import AnneeAcademique, Classe, Section, Semestre
from app.modules.presence.models.acteurs import (EtudiantProfil, EtudiantReference, ProfesseurProfil,
                                                 ProfesseurSection)
from app.modules.presence.models.annonce import Annonce
from app.modules.presence.models.planning import Cours, CreneauHoraire, ImportPlanning
from app.modules.presence.models.seance import AlerteSection, PresenceEtudiant, PresenceProfesseur, Seance

__all__ = [
    "AlerteSection", "Annonce", "AnneeAcademique", "Classe", "Cours", "CreneauHoraire", "EtudiantProfil",
    "EtudiantReference", "ImportPlanning", "PresenceEtudiant", "PresenceProfesseur", "ProfesseurProfil",
    "ProfesseurSection", "Seance", "Section", "Semestre",
]
