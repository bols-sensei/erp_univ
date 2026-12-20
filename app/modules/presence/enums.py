"""Énumérations métier du module Présence."""
import enum


class Cycle(str, enum.Enum):
    LICENCE = "licence"  # seul cycle géré pour l'instant (Master, etc. : extensible)


class Niveau(str, enum.Enum):
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"


class NumeroSemestre(int, enum.Enum):
    S1 = 1
    S2 = 2


class StatutSeance(str, enum.Enum):
    PLANIFIEE = "planifiee"      # générée depuis l'emploi du temps
    OUVERTE = "ouverte"          # lancée par le professeur (pointage possible)
    CLOTUREE = "cloturee"        # appel terminé, liste validée
    NON_LANCEE = "non_lancee"    # heure de fin dépassée sans lancement → professeur absent
    ANNULEE = "annulee"          # annulée par la Section (n'est jamais comptée comme absence)


class ModeAppel(str, enum.Enum):
    QR_CODE = "qr_code"
    MANUEL = "manuel"


class ModePointage(str, enum.Enum):
    QR_CODE = "qr_code"
    CODE = "code"
    MANUEL = "manuel"            # saisi par le professeur


class StatutPresence(str, enum.Enum):
    PRESENT = "present"
    ABSENT = "absent"
    RETARD = "retard"
    EXCUSE = "excuse"


class TypeAlerte(str, enum.Enum):
    PROFESSEUR_ABSENT = "professeur_absent"
    POINTAGE_HORS_PERIMETRE = "pointage_hors_perimetre"


class StatutImport(str, enum.Enum):
    EN_COURS = "en_cours"
    TERMINE = "termine"
    PARTIEL = "partiel"
    ECHEC = "echec"


class CibleAnnonce(str, enum.Enum):
    ETUDIANTS = "etudiants"
    PROFESSEURS = "professeurs"
    TOUS = "tous"
