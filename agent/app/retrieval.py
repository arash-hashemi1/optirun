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
        connection.cursor().executemany(
            "INSERT INTO agent_document_sections (heading, content, embedding) VALUES (%s, %s, %s) "
            "ON CONFLICT (heading) DO UPDATE SET content = EXCLUDED.content, "
            "embedding = EXCLUDED.embedding",
            [
                (section.heading, section.content, embedder.embed(section.text))
                for section in sections
            ],
        )
    return len(sections)


def ensure_index(embedder: Embedder) -> None:
    with psycopg.connect(database_url()) as connection:
        row = connection.execute("SELECT count(*) FROM agent_document_sections").fetchone()
    count = row[0] if row else 0
    if count == 0:
        index_sections(load_document_sections(), embedder)


def retrieve_sections(
    goal: str, embedder: Embedder, dsn: str | None = None, limit: int = 4
) -> list[Section]:
    ensure_index(embedder)
    with psycopg.connect(dsn or database_url()) as connection:
        register_vector(connection)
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
