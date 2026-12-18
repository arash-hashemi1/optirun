from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass

EMBEDDING_DIMENSIONS = 384


class Embedder:
    identity: str

    def embed(self, text: str) -> list[float]:
        raise NotImplementedError


class FakeEmbedder(Embedder):
    """Small deterministic signed hash embedding for unit tests and offline checks."""

    identity = "fake"

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        tokens = re.findall(r"[a-z0-9_]+", text.lower())
        for token in tokens:
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % EMBEDDING_DIMENSIONS
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        norm = sum(value * value for value in vector) ** 0.5
        if norm:
            vector = [value / norm for value in vector]
        return vector


class FastEmbedder(Embedder):
    model_name = "BAAI/bge-small-en-v1.5"
    identity = f"fastembed:{model_name}"

    def __init__(self) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name=self.model_name)

    def embed(self, text: str) -> list[float]:
        vector = next(iter(self._model.embed([text])))
        return [float(value) for value in vector]


def make_embedder(name: str | None = None) -> Embedder:
    provider = name or os.environ.get("EMBEDDER", "fastembed")
    if provider == "fake":
        return FakeEmbedder()
    if provider == "fastembed":
        return FastEmbedder()
    raise ValueError(f"Unknown embedder: {provider}")


@dataclass(frozen=True)
class Section:
    heading: str
    content: str

    @property
    def text(self) -> str:
        return f"{self.heading}\n{self.content}"


def split_sections(document: str) -> list[Section]:
    sections: list[Section] = []
    heading: str | None = None
    body: list[str] = []
    for line in document.splitlines():
        if line.startswith("## "):
            if heading is not None:
                sections.append(Section(heading, "\n".join(body).strip()))
            heading = line[3:].strip()
            body = []
        elif heading is not None:
            body.append(line)
    if heading is not None:
        sections.append(Section(heading, "\n".join(body).strip()))
    return sections


def rank_sections(
    query: str, sections: Iterable[Section], embedder: Embedder, limit: int = 4
) -> list[Section]:
    query_vector = embedder.embed(query)
    ranked = [
        (
            sum(a * b for a, b in zip(query_vector, embedder.embed(section.text), strict=True)),
            section,
        )
        for section in sections
    ]
    return [
        section for _, section in sorted(ranked, key=lambda item: item[0], reverse=True)[:limit]
    ]
