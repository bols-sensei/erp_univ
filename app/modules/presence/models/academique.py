"""Structure académique : sections, années, semestres, classes (avec quotas)."""
import uuid
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import (Boolean, CheckConstraint, Column, Date, ForeignKey, Index, SmallInteger, String,
                        Table, UniqueConstraint, text)
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, colonne_enum
from app.core.models import ClasseSalle, Utilisateur, perimetres_utilisateur  # seule dépendance autorisée : le noyau
from app.modules.presence.enums import Cycle, Niveau

if TYPE_CHECKING:
    from app.modules.presence.models.acteurs import EtudiantProfil, ProfesseurSection
    from app.modules.presence.models.planning import Cours

class Section(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Filière : « AP » ou « Réseau »."""
    __tablename__ = "presence_sections"

    code: Mapped[str] = mapped_column(String(20), unique=True)  # "AP", "RESEAU"
    nom: Mapped[str] = mapped_column(String(100))
    est_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    # Responsables = utilisateurs dont le périmètre (table du noyau) contient cette section. Lecture seule :
    # l'écriture passe par les routes d'administration.
    responsables: Mapped[list[Utilisateur]] = relationship(
        secondary=perimetres_utilisateur,
        primaryjoin=lambda: Section.id == foreign(perimetres_utilisateur.c.perimetre_id),
        secondaryjoin=lambda: Utilisateur.id == foreign(perimetres_utilisateur.c.utilisateur_id),
        viewonly=True, lazy="raise",
    )
    classes: Mapped[list["Classe"]] = relationship(back_populates="section", lazy="raise")
    # Un professeur peut être affecté à plusieurs sections (couleur propre à chaque affectation)
    affectations_professeurs: Mapped[list["ProfesseurSection"]] = relationship(back_populates="section", lazy="raise")


class AnneeAcademique(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "presence_annees_academiques"
    __table_args__ = (
        # Une seule année « courante » à la fois
        Index("uq_presence_annee_courante", "est_courante", unique=True, postgresql_where=text("est_courante")),
        CheckConstraint("date_fin > date_debut", name="dates_coherentes"),
    )

    libelle: Mapped[str] = mapped_column(String(20), unique=True)  # "2025-2026"
    date_debut: Mapped[date] = mapped_column(Date)
    date_fin: Mapped[date] = mapped_column(Date)
    est_courante: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    semestres: Mapped[list["Semestre"]] = relationship(back_populates="annee", lazy="raise")


class Semestre(UUIDPrimaryKeyMixin, Base):
    """2 semestres par an ; cours et horaires changent au semestre 2."""
    __tablename__ = "presence_semestres"
    __table_args__ = (
        UniqueConstraint("annee_id", "numero", name="uq_presence_semestre_annee_numero"),
        CheckConstraint("numero IN (1, 2)", name="numero_valide"),
        CheckConstraint("date_fin > date_debut", name="dates_coherentes"),
    )

    annee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_annees_academiques.id", ondelete="CASCADE"))
    numero: Mapped[int] = mapped_column(SmallInteger)
    date_debut: Mapped[date] = mapped_column(Date)
    date_fin: Mapped[date] = mapped_column(Date)

    annee: Mapped[AnneeAcademique] = relationship(back_populates="semestres", lazy="raise")
    cours: Mapped[list["Cours"]] = relationship(back_populates="semestre", lazy="raise")


class Classe(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Classe/promotion (ex. L2 Réseau 2025-2026), rattachée à une classe/salle du noyau (quota)."""
    __tablename__ = "presence_classes"
    __table_args__ = (
        UniqueConstraint("section_id", "annee_id", "cycle", "niveau", name="uq_presence_classe"),
    )

    section_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_sections.id", ondelete="CASCADE"), index=True)
    annee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_annees_academiques.id", ondelete="CASCADE"))
    cycle: Mapped[Cycle] = mapped_column(colonne_enum(Cycle), default=Cycle.LICENCE)
    niveau: Mapped[Niveau] = mapped_column(colonne_enum(Niveau))
    nom: Mapped[str] = mapped_column(String(100))

    # Le QUOTA (et son déblocage) vit dans le noyau : core_classes_salles. Une classe de présence = une classe/salle.
    classe_salle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core_classes_salles.id", ondelete="RESTRICT"), unique=True
    )

    classe_salle: Mapped[ClasseSalle] = relationship(lazy="raise")
    section: Mapped[Section] = relationship(back_populates="classes", lazy="raise")
    annee: Mapped[AnneeAcademique] = relationship(lazy="raise")
    etudiants: Mapped[list["EtudiantProfil"]] = relationship(back_populates="classe", lazy="raise")
    cours: Mapped[list["Cours"]] = relationship(back_populates="classe", lazy="raise")
