from __future__ import annotations

import os
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from .embeddings import Embedder, Section, make_embedder, split_sections

ROOT = Path(__file__).resolve().parents[2]
SIMULATOR_DOC = ROOT / "docs" / "simulator.md"


def database_url() -> str:
    return os.environ.get(
        "AGENT_DATABASE_URL", "postgresql://optirun:optirun@localhost:5432/optirun"
    )


def load_document_sections(path: Path = SIMULATOR_DOC) -> list[Section]:
    return split_sections(path.read_text())


def index_sections(sections: list[Section], embedder: Embedder, dsn: str | None = None) -> int:
    with psycopg.connect(dsn or database_url()) as connection:
        register_vector(connection)
        connection.execute("LOCK TABLE agent_document_sections IN EXCLUSIVE MODE")
        connection.execute("DELETE FROM agent_document_sections")
        connection.cursor().executemany(
            "INSERT INTO agent_document_sections (heading, content, embedding, embedder) "
            "VALUES (%s, %s, %s, %s)",
            [
                (section.heading, section.content, embedder.embed(section.text), embedder.identity)
                for section in sections
            ],
        )
    return len(sections)


def _matches(connection: psycopg.Connection, embedder: Embedder) -> bool:
    rows = connection.execute("SELECT DISTINCT embedder FROM agent_document_sections")
    return rows.fetchall() == [(embedder.identity,)]


def ensure_index(embedder: Embedder, dsn: str | None = None) -> None:
    with psycopg.connect(dsn or database_url()) as connection:
        if _matches(connection, embedder):
            return
    index_sections(load_document_sections(), embedder, dsn)


def retrieve_sections(
    goal: str, embedder: Embedder, dsn: str | None = None, limit: int = 4
) -> list[Section]:
    ensure_index(embedder, dsn)
    with psycopg.connect(dsn or database_url()) as connection:
        register_vector(connection)
        # Keep the index stable between the identity check and the similarity query.
        connection.execute("LOCK TABLE agent_document_sections IN SHARE MODE")
        if not _matches(connection, embedder):
            raise RuntimeError(
                f"Embedding index mismatch after rebuild: expected {embedder.identity}"
            )
        rows = connection.execute(
            "SELECT heading, content FROM agent_document_sections "
            "ORDER BY embedding <=> %s::vector LIMIT %s",
            (embedder.embed(goal), limit),
        ).fetchall()
    return [Section(heading, content) for heading, content in rows]


def index_document() -> int:
    embedder = make_embedder()
    return index_sections(load_document_sections(), embedder)


if __name__ == "__main__":
    print(f"Indexed {index_document()} simulator documentation sections")
