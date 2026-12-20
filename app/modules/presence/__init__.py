"""Module Présence — se branche sur le noyau via la variable `module` (voir app/core/modules.py).

Les rôles (étudiant, professeur, section) sont fournis par le NOYAU ; le module n'en déclare pas.
"""
from app.core.academique import enregistrer_fournisseur_academique
from app.core.modules import CarteModule, ModuleErp, TachePeriodique
from app.core.identity import enregistrer_fournisseur
from app.modules.presence.router import router
from app.modules.presence.services.academique import FournisseurAcademiqueBDD
from app.modules.presence.services.references import FournisseurReferenceBDD
from app.modules.presence.services.seances import tache_seances

# La vérification d'identité à l'inscription consulte la base de référence des étudiants de ce module
enregistrer_fournisseur(FournisseurReferenceBDD())
# Les autres modules (ex. Paiements) obtiennent classe / niveau / section d'un étudiant par ce contrat
enregistrer_fournisseur_academique(FournisseurAcademiqueBDD())

module = ModuleErp(
    nom="presence",
    prefixe="/api/presence",
    router=router,
    modeles="app.modules.presence.models",
    description="Gestion de présence des étudiants et des professeurs",
    # Chaque minute : génère les séances du jour et marque absents les professeurs qui n'ont pas lancé leur séance
    taches=(TachePeriodique("seances", 60, tache_seances),),
    cartes=(CarteModule("Présence", "Pointer, consulter son planning et son historique", "qr",
                        routes=(("etudiant", "#/etu"), ("professeur", "#/prof"), ("section", "#/accueil"), ("admin", "#/admin"))),),
)
