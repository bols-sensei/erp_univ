"""planning avancé (annulation, remplacement, rattrapage), annonces, notifications

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Séances : le statut « annulee » est un simple VARCHAR (pas d'ENUM natif) → rien à modifier pour lui
    op.add_column('presence_seances', sa.Column('motif_annulation', sa.String(length=300), nullable=True))
    op.add_column('presence_seances', sa.Column('annulee_le', sa.DateTime(timezone=True), nullable=True))
    op.add_column('presence_seances', sa.Column('professeur_titulaire_id', sa.Uuid(), nullable=True))
    op.add_column('presence_seances', sa.Column('est_rattrapage', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('presence_seances', sa.Column('seance_origine_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f('fk_presence_seances_professeur_titulaire_id_presence_professeurs'), 'presence_seances',
                          'presence_professeurs', ['professeur_titulaire_id'], ['utilisateur_id'], ondelete='SET NULL')
    op.create_foreign_key(op.f('fk_presence_seances_seance_origine_id_presence_seances'), 'presence_seances',
                          'presence_seances', ['seance_origine_id'], ['id'], ondelete='SET NULL')

    op.create_table('presence_annonces',
    sa.Column('section_id', sa.Uuid(), nullable=False),
    sa.Column('classe_id', sa.Uuid(), nullable=True),
    sa.Column('auteur_id', sa.Uuid(), nullable=True),
    sa.Column('cible', sa.Enum('etudiants', 'professeurs', 'tous', name='cibleannonce', native_enum=False, length=30), nullable=False),
    sa.Column('titre', sa.String(length=150), nullable=False),
    sa.Column('message', sa.String(length=2000), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['section_id'], ['presence_sections.id'], name=op.f('fk_presence_annonces_section_id_presence_sections'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['classe_id'], ['presence_classes.id'], name=op.f('fk_presence_annonces_classe_id_presence_classes'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['auteur_id'], ['core_utilisateurs.id'], name=op.f('fk_presence_annonces_auteur_id_core_utilisateurs'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_presence_annonces'))
    )
    op.create_index('ix_presence_annonce_section_date', 'presence_annonces', ['section_id', 'created_at'], unique=False)

    op.create_table('core_notifications',
    sa.Column('utilisateur_id', sa.Uuid(), nullable=False),
    sa.Column('type', sa.String(length=30), nullable=False),
    sa.Column('titre', sa.String(length=150), nullable=False),
    sa.Column('message', sa.String(length=500), nullable=False),
    sa.Column('lien', sa.String(length=200), nullable=True),
    sa.Column('lue_le', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['core_utilisateurs.id'], name=op.f('fk_core_notifications_utilisateur_id_core_utilisateurs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_core_notifications'))
    )
    op.create_index('ix_core_notification_user_lue', 'core_notifications', ['utilisateur_id', 'lue_le', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_core_notification_user_lue', table_name='core_notifications')
    op.drop_table('core_notifications')
    op.drop_index('ix_presence_annonce_section_date', table_name='presence_annonces')
    op.drop_table('presence_annonces')
    op.drop_constraint(op.f('fk_presence_seances_seance_origine_id_presence_seances'), 'presence_seances', type_='foreignkey')
    op.drop_constraint(op.f('fk_presence_seances_professeur_titulaire_id_presence_professeurs'), 'presence_seances', type_='foreignkey')
    for col in ('seance_origine_id', 'est_rattrapage', 'professeur_titulaire_id', 'annulee_le', 'motif_annulation'):
        op.drop_column('presence_seances', col)
