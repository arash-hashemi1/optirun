"""Store simulator documentation embeddings for the drafting agent."""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_agent_documents"
down_revision: str | None = "0002_optuna_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        "CREATE TABLE agent_document_sections ("
        "heading TEXT PRIMARY KEY, content TEXT NOT NULL, embedding vector(384) NOT NULL)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE agent_document_sections")
