"""Module Paiements (frais universitaires) — adapté du module Django d'origine.

Rôle apporté : « caissier » (enregistre les paiements, annule un reçu). L'étudiant consulte ses reçus ; la section et
l'administrateur consultent en lecture seule. La classe / le niveau / la section viennent du contrat du noyau
`app.core.academique` (fourni par le module Présence) : ce module n'importe aucun autre module.
"""
from app.core.modules import CarteModule, ModuleErp, RoleDef
from app.modules.paiements.router import router

module = ModuleErp(
    nom="paiements",
    prefixe="/api/paiements",
    router=router,
    modeles="app.modules.paiements.models",
    description="Frais universitaires : paiements, reçus et vérification par QR code",
    roles=(RoleDef("caissier", "Caissier", "Enregistre les paiements et édite les reçus", creable_par_admin=True),),
    cartes=(CarteModule("Paiements", "Frais, reçus et situation de paiement", "billet",
                        routes=(("etudiant", "#/paiements"), ("caissier", "#/caisse"), ("section", "#/caisse-historique"), ("admin", "#/caisse-historique"))),),
)
