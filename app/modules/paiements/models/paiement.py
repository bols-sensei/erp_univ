import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, Identity, Index, Integer, Numeric, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, colonne_enum
from app.modules.paiements.enums import Periodicite, StatutPaiement


class Frais(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Un frais du catalogue, créé par l'administration : nom, modalités (texte libre), niveaux concernés,
    périodicité (par année ou à chaque semestre) et tranches de montant fixé. `montant_libre` : montant saisi par le caissier."""
    __tablename__ = "paiements_frais"

    nom: Mapped[str] = mapped_column(String(100), unique=True)
    modalites: Mapped[str] = mapped_column(String(2000), default="", server_default="")
    niveaux: Mapped[str] = mapped_column(String(20), default="", server_default="")  # « L1,L2 » ; vide = tous les niveaux
    periodicite: Mapped[Periodicite] = mapped_column(colonne_enum(Periodicite), default=Periodicite.ANNEE)
    montant_libre: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    est_actif: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    tranches: Mapped[list["Tranche"]] = relationship(order_by="Tranche.numero", cascade="all, delete-orphan", lazy="selectin")


class Tranche(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "paiements_frais_tranches"
    __table_args__ = (UniqueConstraint("frais_id", "numero", name="uq_paiements_tranche_numero"),)

    frais_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("paiements_frais.id", ondelete="CASCADE"))
    numero: Mapped[int] = mapped_column(Integer)
    montant: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    date_limite: Mapped[date | None] = mapped_column(Date)


class Paiement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Un paiement (une tranche d'un frais) et son reçu. Immuable : on l'ANNULE, on ne le modifie ni ne le supprime.
    La situation de l'étudiant et le libellé du frais sont copiés : le reçu reste exact si la classe ou le catalogue changent.
    Son `id` (UUID non devinable) sert de jeton de vérification du reçu (QR code)."""
    __tablename__ = "paiements_paiements"
    __table_args__ = (Index("ix_paiements_etudiant_frais", "etudiant_id", "frais_id", "annee_academique"),
                      Index("ix_paiements_date", "date_paiement"), Index("ix_paiements_section", "section_id"),
                      # Garde-fou en base : une tranche d'un frais ne se règle qu'une fois (par étudiant, année et session)
                      Index("uq_paiements_tranche_valide", "etudiant_id", "frais_id", "annee_academique", "session_code", "tranche_numero",
                            unique=True, postgresql_where=text("statut = 'valide' AND tranche_numero IS NOT NULL")))

    numero: Mapped[int] = mapped_column(BigInteger, Identity(always=False), unique=True)
    numero_recu: Mapped[str] = mapped_column(String(40), unique=True)  # REC-2026-000123

    etudiant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="RESTRICT"))
    etudiant_nom: Mapped[str] = mapped_column(String(300))
    classe_nom: Mapped[str | None] = mapped_column(String(100))
    niveau: Mapped[str | None] = mapped_column(String(10))
    section_id: Mapped[uuid.UUID | None]            # pas de clé étrangère : le module ne dépend pas des tables de Présence
    section_code: Mapped[str | None] = mapped_column(String(20))
    annee_academique: Mapped[str] = mapped_column(String(9))

    frais_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("paiements_frais.id", ondelete="RESTRICT"))  # NULL : reçus d'avant le catalogue
    frais_nom: Mapped[str | None] = mapped_column(String(100))
    session_code: Mapped[str] = mapped_column(String(2), default="", server_default="")  # « S1 » / « S2 » ; vide si le frais est annuel
    tranche_numero: Mapped[int | None] = mapped_column(Integer)                           # NULL : frais à montant libre
    nb_tranches: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(String(160))                                 # ex. « Frais académiques L2, tranche 1/2 »
    montant: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    devise: Mapped[str] = mapped_column(String(5), default="USD", server_default="USD")
    date_paiement: Mapped[date] = mapped_column(Date)
    reference_transaction: Mapped[str | None] = mapped_column(String(100))

    statut: Mapped[StatutPaiement] = mapped_column(colonne_enum(StatutPaiement), default=StatutPaiement.VALIDE)
    motif_annulation: Mapped[str | None] = mapped_column(String(300))
    annule_le: Mapped[datetime | None]
    annule_par_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="SET NULL"))
    enregistre_par_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="SET NULL"))
