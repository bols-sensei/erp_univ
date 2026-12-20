"""limitation des tentatives de connexion

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('core_tentatives_connexion',
    sa.Column('cle', sa.String(length=320), nullable=False),
    sa.Column('echecs', sa.Integer(), server_default='0', nullable=False),
    sa.Column('debut', sa.DateTime(timezone=True), nullable=False),
    sa.Column('bloque_jusqua', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('cle', name=op.f('pk_core_tentatives_connexion'))
    )


def downgrade() -> None:
    op.drop_table('core_tentatives_connexion')
