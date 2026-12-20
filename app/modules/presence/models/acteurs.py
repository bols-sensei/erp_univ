"""Profils métier greffés sur la table Utilisateurs du noyau (étudiant, professeur) + base de référence."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.core.models import Utilisateur
from app.modules.presence.models.academique import Classe, Section


class ProfesseurProfil(TimestampMixin, Base):
    """Extension 1-1 de Utilisateur pour les professeurs (la clé primaire EST l'id utilisateur)."""
    __tablename__ = "presence_professeurs"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core_utilisateurs.id", ondelete="CASCADE"), primary_key=True
    )
    matricule: Mapped[str | None] = mapped_column(String(50), unique=True)
    grade: Mapped[str | None] = mapped_column(String(100))

    utilisateur: Mapped[Utilisateur] = relationship(lazy="joined")
    affectations: Mapped[list["ProfesseurSection"]] = relationship(back_populates="professeur", lazy="raise")


class ProfesseurSection(Base):
    """Affectation Professeur <-> Section (Many-to-Many AVEC attribut : la couleur d'affichage)."""
    __tablename__ = "presence_professeur_sections"

    professeur_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("presence_professeurs.utilisateur_id", ondelete="CASCADE"), primary_key=True
    )
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("presence_sections.id", ondelete="CASCADE"), primary_key=True
    )
    couleur: Mapped[str] = mapped_column(String(7), default="#3B82F6")  # code couleur dans l'emploi du temps
    est_actif: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    professeur: Mapped[ProfesseurProfil] = relationship(back_populates="affectations", lazy="raise")
    section: Mapped[Section] = relationship(back_populates="affectations_professeurs", lazy="raise")


class EtudiantReference(UUIDPrimaryKeyMixin, Base):
    """Base EXISTANTE des étudiants (importée) servant à vérifier l'identité à l'inscription."""
    __tablename__ = "presence_etudiants_reference"
    __table_args__ = (Index("ix_presence_reference_cle", "cle_identite"),)

    matricule: Mapped[str | None] = mapped_column(String(50), unique=True)
    nom: Mapped[str] = mapped_column(String(100))
    postnom: Mapped[str | None] = mapped_column(String(100))
    prenom: Mapped[str] = mapped_column(String(100))
    # Clé normalisée (minuscules, sans accents/espaces multiples) : "nom|postnom|prenom" → comparaison stricte rapide
    cle_identite: Mapped[str] = mapped_column(String(320))
    classe_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("presence_classes.id", ondelete="SET NULL"))
    # Section qui a saisi l'étudiant (cloisonnement). NULL = base globale gérée par l'administrateur.
    section_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("presence_sections.id", ondelete="SET NULL"), index=True)

    classe: Mapped[Classe | None] = relationship(lazy="raise")


class EtudiantProfil(TimestampMixin, Base):
    """Extension 1-1 de Utilisateur pour les étudiants."""
    __tablename__ = "presence_etudiants"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core_utilisateurs.id", ondelete="CASCADE"), primary_key=True
    )
    classe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_classes.id", ondelete="RESTRICT"), index=True)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("presence_etudiants_reference.id", ondelete="SET NULL"), unique=True
    )
    matricule: Mapped[str | None] = mapped_column(String(50))
    # False = incohérence Nom/Post-nom/Prénom : le compte est créé MAIS une alerte part vers la section
    identite_conforme: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    utilisateur: Mapped[Utilisateur] = relationship(lazy="joined")
    classe: Mapped[Classe] = relationship(back_populates="etudiants", lazy="raise")
    reference: Mapped[EtudiantReference | None] = relationship(lazy="raise")
