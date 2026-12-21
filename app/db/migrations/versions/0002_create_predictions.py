"""Create predictions table.

Revision ID: 0002_create_predictions
Revises: 0001_create_users
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_create_predictions"
down_revision = "0001_create_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "predictions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("client_id", sa.String(length=64), nullable=True),
        sa.Column("uplift", sa.Float(), nullable=False),
        sa.Column("recommend_treatment", sa.Boolean(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_predictions_client_id", "predictions", ["client_id"])


def downgrade() -> None:
    op.drop_index("ix_predictions_client_id", table_name="predictions")
    op.drop_table("predictions")
