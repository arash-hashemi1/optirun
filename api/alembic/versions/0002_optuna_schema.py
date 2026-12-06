from alembic import op

revision = "0002_optuna_schema"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS optuna")


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS optuna CASCADE")
