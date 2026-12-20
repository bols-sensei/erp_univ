"""module Paiements : tarifs et paiements (reçus)

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('paiements_tarifs',
    sa.Column('niveau', sa.String(length=10), nullable=False),
    sa.Column('montant', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('niveau', name=op.f('pk_paiements_tarifs'))
    )
    op.create_table('paiements_paiements',
    sa.Column('numero', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('numero_recu', sa.String(length=40), nullable=False),
    sa.Column('etudiant_id', sa.Uuid(), nullable=False),
    sa.Column('etudiant_nom', sa.String(length=300), nullable=False),
    sa.Column('classe_nom', sa.String(length=100), nullable=True),
    sa.Column('niveau', sa.String(length=10), nullable=True),
    sa.Column('section_id', sa.Uuid(), nullable=True),
    sa.Column('section_code', sa.String(length=20), nullable=True),
    sa.Column('annee_academique', sa.String(length=9), nullable=False),
    sa.Column('motif', sa.Enum('frais_academiques', 'frais_enrolement', 'autre_frais', name='motifpaiement', native_enum=False, length=30), nullable=False),
    sa.Column('description', sa.String(length=120), nullable=False),
    sa.Column('montant', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('devise', sa.String(length=5), server_default='USD', nullable=False),
    sa.Column('date_paiement', sa.Date(), nullable=False),
    sa.Column('reference_transaction', sa.String(length=100), nullable=True),
    sa.Column('statut', sa.Enum('valide', 'annule', name='statutpaiement', native_enum=False, length=30), nullable=False),
    sa.Column('motif_annulation', sa.String(length=300), nullable=True),
    sa.Column('annule_le', sa.DateTime(timezone=True), nullable=True),
    sa.Column('annule_par_id', sa.Uuid(), nullable=True),
    sa.Column('enregistre_par_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['etudiant_id'], ['core_utilisateurs.id'], name=op.f('fk_paiements_paiements_etudiant_id_core_utilisateurs'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['annule_par_id'], ['core_utilisateurs.id'], name=op.f('fk_paiements_paiements_annule_par_id_core_utilisateurs'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['enregistre_par_id'], ['core_utilisateurs.id'], name=op.f('fk_paiements_paiements_enregistre_par_id_core_utilisateurs'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_paiements_paiements')),
    sa.UniqueConstraint('numero', name=op.f('uq_paiements_paiements_numero')),
    sa.UniqueConstraint('numero_recu', name=op.f('uq_paiements_paiements_numero_recu'))
    )
    op.create_index('ix_paiements_etudiant_motif_annee', 'paiements_paiements', ['etudiant_id', 'motif', 'annee_academique'], unique=False)
    op.create_index('ix_paiements_date', 'paiements_paiements', ['date_paiement'], unique=False)
    op.create_index('ix_paiements_section', 'paiements_paiements', ['section_id'], unique=False)
    op.create_index('uq_paiements_academique_valide', 'paiements_paiements', ['etudiant_id', 'annee_academique'], unique=True,
                    postgresql_where=sa.text("motif = 'frais_academiques' AND statut = 'valide'"))


def downgrade() -> None:
    op.drop_index('uq_paiements_academique_valide', table_name='paiements_paiements')
    op.drop_index('ix_paiements_section', table_name='paiements_paiements')
    op.drop_index('ix_paiements_date', table_name='paiements_paiements')
    op.drop_index('ix_paiements_etudiant_motif_annee', table_name='paiements_paiements')
    op.drop_table('paiements_paiements')
    op.drop_table('paiements_tarifs')
