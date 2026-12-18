"""Mark existing embeddings as unknown so the next retrieval rebuilds them."""

from alembic import op

revision = "0004_section_embedder"
down_revision = "0003_agent_documents"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE agent_document_sections ADD COLUMN embedder TEXT NOT NULL DEFAULT 'unknown'"
    )
    op.execute("ALTER TABLE agent_document_sections ALTER COLUMN embedder DROP DEFAULT")


def downgrade() -> None:
    op.execute("ALTER TABLE agent_document_sections DROP COLUMN embedder")
