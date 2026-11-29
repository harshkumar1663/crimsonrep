"""Add index for exercise progress endpoint

Revision ID: f14274515744
Revises: 2f7b3c9a1d84
Create Date: 2026-11-28 19:26:32.607291

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f14274515744'
down_revision: Union[str, Sequence[str], None] = '2f7b3c9a1d84'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        'ix_sessions_exercise_user_created',
        'sessions',
        ['exercise_id', 'user_id', sa.text('created_at DESC')],
    )


def downgrade() -> None:
    op.drop_index('ix_sessions_exercise_user_created', table_name='sessions')
