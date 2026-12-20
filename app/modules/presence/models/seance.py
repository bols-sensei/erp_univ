"""Séances, présences des étudiants et présence automatique des professeurs."""
import uuid
from datetime import date, datetime, time

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, colonne_enum
from app.modules.presence.enums import ModeAppel, ModePointage, StatutPresence, StatutSeance, TypeAlerte
from app.modules.presence.models.academique import Section
from app.modules.presence.models.acteurs import EtudiantProfil, ProfesseurProfil
from app.modules.presence.models.planning import Cours, CreneauHoraire


class Seance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Occurrence datée d'un créneau. Générée à l'avance (PLANIFIEE), lancée par le professeur."""
    __tablename__ = "presence_seances"
    __table_args__ = (
        UniqueConstraint("creneau_id", "date_seance", name="uq_presence_seance_creneau_date"),
        Index("ix_presence_seance_date_statut", "date_seance", "statut"),  # tâche de marquage des profs absents
    )

    creneau_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("presence_creneaux.id", ondelete="SET NULL"))
    cours_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_cours.id", ondelete="CASCADE"), index=True)
    professeur_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("presence_professeurs.utilisateur_id", ondelete="SET NULL"), index=True
    )
    date_seance: Mapped[date]
    heure_debut_prevue: Mapped[time] = mapped_column(Time)
    heure_fin_prevue: Mapped[time] = mapped_column(Time)

    statut: Mapped[StatutSeance] = mapped_column(colonne_enum(StatutSeance), default=StatutSeance.PLANIFIEE)
    mode_appel: Mapped[ModeAppel | None] = mapped_column(colonne_enum(ModeAppel))
    code_pointage: Mapped[str | None] = mapped_column(String(12), index=True)  # code saisissable à la main
    qr_secret: Mapped[str | None] = mapped_column(String(64))  # secret signant le QR (rotation possible)
    ouverte_le: Mapped[datetime | None]
    cloturee_le: Mapped[datetime | None]
    liste_validee: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    validee_le: Mapped[datetime | None]

    # --- Planning avancé : annulation, remplacement, rattrapage
    motif_annulation: Mapped[str | None] = mapped_column(String(300))
    annulee_le: Mapped[datetime | None]
    professeur_titulaire_id: Mapped[uuid.UUID | None] = mapped_column(  # renseigné si un remplaçant a été désigné
        ForeignKey("presence_professeurs.utilisateur_id", ondelete="SET NULL"))
    est_rattrapage: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    seance_origine_id: Mapped[uuid.UUID | None] = mapped_column(  # séance annulée que ce rattrapage remplace
        ForeignKey("presence_seances.id", ondelete="SET NULL"))

    creneau: Mapped[CreneauHoraire | None] = relationship(back_populates="seances", lazy="raise")
    cours: Mapped[Cours] = relationship(lazy="raise")
    professeur: Mapped[ProfesseurProfil | None] = relationship(
        foreign_keys=[professeur_id], lazy="raise"
    )
    presences: Mapped[list["PresenceEtudiant"]] = relationship(
        back_populates="seance", cascade="all, delete-orphan", lazy="raise"
    )
    presence_professeur: Mapped["PresenceProfesseur | None"] = relationship(
        back_populates="seance", uselist=False, cascade="all, delete-orphan", lazy="raise"
    )


class PresenceEtudiant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Pointage d'un étudiant pour une séance (unique par couple séance/étudiant → anti-doublon sous forte charge)."""
    __tablename__ = "presence_presences_etudiants"
    __table_args__ = (
        UniqueConstraint("seance_id", "etudiant_id", name="uq_presence_seance_etudiant"),
        Index("ix_presence_etudiant_statut", "etudiant_id", "statut"),
    )

    seance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_seances.id", ondelete="CASCADE"), index=True)
    etudiant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("presence_etudiants.utilisateur_id", ondelete="CASCADE")
    )
    statut: Mapped[StatutPresence] = mapped_column(colonne_enum(StatutPresence), default=StatutPresence.PRESENT)
    mode_pointage: Mapped[ModePointage] = mapped_column(colonne_enum(ModePointage))
    pointe_le: Mapped[datetime]  # heure serveur (le client peut synchroniser plus tard en offline-first)
    pointe_hors_ligne: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    distance_metres: Mapped[float | None] = mapped_column(Float)  # distance au centre du périmètre
    gps_valide: Mapped[bool | None] = mapped_column(Boolean)

    seance: Mapped[Seance] = relationship(back_populates="presences", lazy="raise")
    etudiant: Mapped[EtudiantProfil] = relationship(lazy="raise")


class PresenceProfesseur(UUIDPrimaryKeyMixin, Base):
    """Présence du professeur, CALCULÉE automatiquement : séance non lancée à la fin de l'heure → ABSENT."""
    __tablename__ = "presence_presences_professeurs"

    seance_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("presence_seances.id", ondelete="CASCADE"), unique=True
    )
    professeur_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("presence_professeurs.utilisateur_id", ondelete="SET NULL"), index=True
    )
    statut: Mapped[StatutPresence] = mapped_column(colonne_enum(StatutPresence))
    calcule_automatiquement: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    calcule_le: Mapped[datetime]

    seance: Mapped[Seance] = relationship(back_populates="presence_professeur", lazy="raise")


class AlerteSection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Alertes destinées à la section (incohérence d'identité, quota, professeur absent…)."""
    __tablename__ = "presence_alertes"
    __table_args__ = (Index("ix_presence_alerte_section_lue", "section_id", "lue"),)

    section_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_sections.id", ondelete="CASCADE"))
    type: Mapped[TypeAlerte] = mapped_column(colonne_enum(TypeAlerte))
    message: Mapped[str] = mapped_column(String(500))
    etudiant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("presence_etudiants.utilisateur_id", ondelete="SET NULL")
    )
    seance_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("presence_seances.id", ondelete="SET NULL"))
    lue: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    lue_le: Mapped[datetime | None]

    section: Mapped[Section] = relationship(lazy="raise")
