"""Cours, créneaux d'emploi du temps et journal d'import Excel."""
import uuid
from datetime import time
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, SmallInteger, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, colonne_enum
from app.modules.presence.enums import StatutImport
from app.modules.presence.models.academique import Classe, Section, Semestre
from app.modules.presence.models.acteurs import ProfesseurProfil

if TYPE_CHECKING:
    from app.modules.presence.models.seance import Seance


class Cours(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Un cours est rattaché à une classe ET à un semestre (les cours changent au S2)."""
    __tablename__ = "presence_cours"
    __table_args__ = (UniqueConstraint("classe_id", "semestre_id", "code", name="uq_presence_cours"),)

    classe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_classes.id", ondelete="CASCADE"), index=True)
    semestre_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_semestres.id", ondelete="CASCADE"), index=True)
    professeur_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("presence_professeurs.utilisateur_id", ondelete="SET NULL"), index=True
    )
    code: Mapped[str] = mapped_column(String(30))
    intitule: Mapped[str] = mapped_column(String(200))
    volume_horaire: Mapped[int | None] = mapped_column(Integer)

    classe: Mapped[Classe] = relationship(back_populates="cours", lazy="raise")
    semestre: Mapped[Semestre] = relationship(back_populates="cours", lazy="raise")
    professeur: Mapped[ProfesseurProfil | None] = relationship(lazy="raise")
    creneaux: Mapped[list["CreneauHoraire"]] = relationship(
        back_populates="cours", cascade="all, delete-orphan", lazy="raise"
    )


class CreneauHoraire(UUIDPrimaryKeyMixin, Base):
    """Ligne récurrente de l'emploi du temps (ex. lundi 08h00-10h00)."""
    __tablename__ = "presence_creneaux"
    __table_args__ = (
        UniqueConstraint("cours_id", "jour_semaine", "heure_debut", name="uq_presence_creneau"),
        CheckConstraint("jour_semaine BETWEEN 1 AND 7", name="jour_valide"),  # 1 = lundi
        CheckConstraint("heure_fin > heure_debut", name="heures_coherentes"),
    )

    cours_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_cours.id", ondelete="CASCADE"), index=True)
    jour_semaine: Mapped[int] = mapped_column(SmallInteger)
    heure_debut: Mapped[time] = mapped_column(Time)
    heure_fin: Mapped[time] = mapped_column(Time)
    est_actif: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    cours: Mapped[Cours] = relationship(back_populates="creneaux", lazy="raise")
    seances: Mapped[list["Seance"]] = relationship(back_populates="creneau", lazy="raise")


class ImportPlanning(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Trace d'un import Excel de cours / emplois du temps (voie prioritaire ; sinon saisie manuelle)."""
    __tablename__ = "presence_imports_planning"

    section_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_sections.id", ondelete="CASCADE"), index=True)
    semestre_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_semestres.id", ondelete="CASCADE"))
    importe_par_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="SET NULL"))
    nom_fichier: Mapped[str] = mapped_column(String(255))
    statut: Mapped[StatutImport] = mapped_column(colonne_enum(StatutImport), default=StatutImport.EN_COURS)
    nb_lignes_total: Mapped[int] = mapped_column(Integer, default=0)
    nb_lignes_ok: Mapped[int] = mapped_column(Integer, default=0)
    nb_lignes_erreur: Mapped[int] = mapped_column(Integer, default=0)
    rapport: Mapped[dict[str, Any] | None]  # détail des erreurs ligne par ligne

    section: Mapped[Section] = relationship(lazy="raise")
