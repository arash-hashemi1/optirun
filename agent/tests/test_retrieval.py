from uuid import uuid4

import psycopg
import pytest
from agent.app import retrieval
from agent.app.embeddings import FakeEmbedder, Section
from psycopg import sql
from psycopg.conninfo import make_conninfo


class OtherEmbedder(FakeEmbedder):
    identity = "other"


def test_rebuild_and_refuse_mismatched_index(monkeypatch: pytest.MonkeyPatch) -> None:
    schema = f"test_index_{uuid4().hex}"
    dsn = make_conninfo(retrieval.database_url(), options=f"-c search_path={schema},public")
    with psycopg.connect(dsn, autocommit=True) as connection:
        identifier = sql.Identifier(schema)
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        try:
            connection.execute(
                sql.SQL(
                    "CREATE TABLE {}.agent_document_sections "
                    "(LIKE public.agent_document_sections INCLUDING ALL)"
                ).format(identifier)
            )
            retrieval.index_sections([Section("Stale", "old")], FakeEmbedder(), dsn)
            other = OtherEmbedder()
            retrieval.ensure_index(other, dsn)
            rows = connection.execute(
                "SELECT heading, embedder FROM agent_document_sections"
            ).fetchall()
            assert set(rows) == {
                (section.heading, other.identity) for section in retrieval.load_document_sections()
            }
            monkeypatch.setattr(retrieval, "index_sections", lambda *_: 0)
            with pytest.raises(RuntimeError, match="mismatch after rebuild: expected fake"):
                retrieval.retrieve_sections("minimize overshoot", FakeEmbedder(), dsn)
        finally:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))
