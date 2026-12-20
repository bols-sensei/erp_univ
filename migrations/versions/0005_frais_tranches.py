"""paiements : catalogue des frais créés par l'administration, tranches, sessions

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('paiements_frais',
    sa.Column('nom', sa.String(length=100), nullable=False),
    sa.Column('modalites', sa.String(length=2000), server_default='', nullable=False),
    sa.Column('niveaux', sa.String(length=20), server_default='', nullable=False),
    sa.Column('periodicite', sa.Enum('annee', 'semestre', name='periodicite', native_enum=False, length=30), nullable=False),
    sa.Column('montant_libre', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('est_actif', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_paiements_frais')),
    sa.UniqueConstraint('nom', name=op.f('uq_paiements_frais_nom'))
    )
    op.create_table('paiements_frais_tranches',
    sa.Column('frais_id', sa.Uuid(), nullable=False),
    sa.Column('numero', sa.Integer(), nullable=False),
    sa.Column('montant', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('date_limite', sa.Date(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['frais_id'], ['paiements_frais.id'], name=op.f('fk_paiements_frais_tranches_frais_id_paiements_frais'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_paiements_frais_tranches')),
    sa.UniqueConstraint('frais_id', 'numero', name='uq_paiements_tranche_numero')
    )

    # Paiements : plus de « motif » fixe ; chaque reçu référence un frais, une tranche et une session
    op.drop_index('uq_paiements_academique_valide', table_name='paiements_paiements')
    op.drop_index('ix_paiements_etudiant_motif_annee', table_name='paiements_paiements')
    op.add_column('paiements_paiements', sa.Column('frais_id', sa.Uuid(), nullable=True))
    op.add_column('paiements_paiements', sa.Column('frais_nom', sa.String(length=100), nullable=True))
    op.add_column('paiements_paiements', sa.Column('session_code', sa.String(length=2), server_default='', nullable=False))
    op.add_column('paiements_paiements', sa.Column('tranche_numero', sa.Integer(), nullable=True))
    op.add_column('paiements_paiements', sa.Column('nb_tranches', sa.Integer(), nullable=True))
    op.alter_column('paiements_paiements', 'description', existing_type=sa.String(length=120), type_=sa.String(length=160), existing_nullable=False)
    op.execute("UPDATE paiements_paiements SET frais_nom = description")   # reçus d'avant le catalogue : le libellé d'origine est conservé
    op.drop_column('paiements_paiements', 'motif')
    op.create_foreign_key(op.f('fk_paiements_paiements_frais_id_paiements_frais'), 'paiements_paiements', 'paiements_frais', ['frais_id'], ['id'], ondelete='RESTRICT')
    op.create_index('ix_paiements_etudiant_frais', 'paiements_paiements', ['etudiant_id', 'frais_id', 'annee_academique'], unique=False)
    op.create_index('uq_paiements_tranche_valide', 'paiements_paiements',
                    ['etudiant_id', 'frais_id', 'annee_academique', 'session_code', 'tranche_numero'], unique=True,
                    postgresql_where=sa.text("statut = 'valide' AND tranche_numero IS NOT NULL"))
    op.drop_table('paiements_tarifs')   # remplacé par le catalogue des frais


def downgrade() -> None:
    op.create_table('paiements_tarifs',
    sa.Column('niveau', sa.String(length=10), nullable=False),
    sa.Column('montant', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('niveau', name=op.f('pk_paiements_tarifs')))
    op.drop_index('uq_paiements_tranche_valide', table_name='paiements_paiements')
    op.drop_index('ix_paiements_etudiant_frais', table_name='paiements_paiements')
    op.drop_constraint(op.f('fk_paiements_paiements_frais_id_paiements_frais'), 'paiements_paiements', type_='foreignkey')
    op.add_column('paiements_paiements', sa.Column('motif', sa.Enum('frais_academiques', 'frais_enrolement', 'autre_frais', name='motifpaiement', native_enum=False, length=30),
                                                   server_default='autre_frais', nullable=False))
    for col in ('nb_tranches', 'tranche_numero', 'session_code', 'frais_nom', 'frais_id'):
        op.drop_column('paiements_paiements', col)
    op.create_index('ix_paiements_etudiant_motif_annee', 'paiements_paiements', ['etudiant_id', 'motif', 'annee_academique'], unique=False)
    op.drop_table('paiements_frais_tranches')
    op.drop_table('paiements_frais')
