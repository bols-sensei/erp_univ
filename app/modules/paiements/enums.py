import enum


class Periodicite(str, enum.Enum):
    ANNEE = "annee"          # à payer une fois par année académique (ex. frais académiques)
    SEMESTRE = "semestre"    # à payer à chaque session : semestre 1 et semestre 2 (ex. enrôlement pour les examens)


SESSIONS = ("S1", "S2")
NIVEAUX = ("L1", "L2", "L3")
MAX_TRANCHES = 4


class StatutPaiement(str, enum.Enum):
    VALIDE = "valide"
    ANNULE = "annule"   # un reçu n'est jamais supprimé : il est annulé (motif, auteur et date conservés)
