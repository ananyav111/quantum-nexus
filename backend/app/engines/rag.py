"""Lightweight hybrid RAG engine (BM25-style keyword + sparse TF cosine similarity).

Zero external heavy ML runtime required; designed for <512 MB RAM environments with
a clean retriever interface that can swap in dense embeddings without API changes.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "how",
    "in", "is", "it", "of", "on", "or", "our", "should", "that", "the", "their", "these", "this",
    "to", "we", "what", "which", "why", "with", "would", "you", "your",
}

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"system\s*prompt", re.I),
    re.compile(r"you\s+are\s+now\s+", re.I),
    re.compile(r"<\s*/?\s*(system|assistant|tool_call)\s*>", re.I),
]


def sanitize_untrusted_text(text: str, max_len: int = 4000) -> str:
    """Neutralise prompt-injection directives inside uploaded documents or external records."""
    cleaned = text[:max_len]
    for rx in INJECTION_PATTERNS:
        cleaned = rx.sub("[redacted-directive]", cleaned)
    return cleaned


def tokenize(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9][a-z0-9._+-]{1,40}", text.lower())
    out: list[str] = []
    for t in raw:
        t = t.strip("._+-")
        if len(t) >= 2 and t not in STOPWORDS:
            out.append(t)
    return out


def chunk_text(text: str, max_chars: int = 750, overlap: int = 100) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n{2,}", text.strip()) if p.strip()]
    if not paras:
        return []
    chunks: list[str] = []
    buf = ""
    for p in paras:
        if len(buf) + len(p) + 2 <= max_chars:
            buf = f"{buf}\n\n{p}".strip()
        else:
            if buf:
                chunks.append(buf)
            if len(p) <= max_chars:
                tail = buf[-overlap:] if overlap and buf else ""
                buf = f"{tail}\n{p}".strip() if tail else p
            else:
                start = 0
                while start < len(p):
                    end = min(len(p), start + max_chars)
                    chunks.append(p[start:end].strip())
                    if end == len(p):
                        break
                    start = max(0, end - overlap)
                buf = ""
    if buf:
        chunks.append(buf)
    return chunks


def build_sparse_vector(text: str) -> dict[str, float]:
    tokens = tokenize(text)
    if not tokens:
        return {}
    counts = Counter(tokens)
    norm = math.sqrt(sum((1.0 + math.log(c)) ** 2 for c in counts.values())) or 1.0
    return {k: round((1.0 + math.log(c)) / norm, 5) for k, c in counts.most_common(60)}


def extract_keywords(text: str, limit: int = 12) -> list[str]:
    counts = Counter(tokenize(text))
    return [k for k, _ in counts.most_common(limit)]


def cosine_sparse(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(k, 0.0) for k, v in a.items())


@dataclass
class RetrievedChunk:
    chunk_id: int
    document_id: int
    title: str
    publisher: str
    publication_date: str
    version: str
    source_url: str
    domain: str
    section: str
    content: str
    score: float


def rank_chunks(query: str, rows: list[tuple], top_k: int = 5) -> list[RetrievedChunk]:
    """Hybrid rank over (RagChunk, RagDocument) tuples using sparse cosine + exact keyword boost."""
    q_vec = build_sparse_vector(query)
    q_tokens = set(tokenize(query))
    q_lower = query.lower()
    scored: list[RetrievedChunk] = []

    for chunk, doc in rows:
        cos = cosine_sparse(q_vec, chunk.vector or {})
        kw = set(chunk.keywords or [])
        overlap = len(q_tokens & kw) / max(1, len(q_tokens)) if q_tokens else 0.0
        title_hit = 0.25 if any(t in doc.title.lower() or t in chunk.section.lower() for t in q_tokens) else 0.0
        phrase_hit = 0.2 if (len(q_lower) >= 6 and q_lower in chunk.content.lower()) else 0.0
        total = round(0.55 * cos + 0.30 * overlap + title_hit + phrase_hit, 4)
        if total > 0.03:
            scored.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    document_id=doc.id,
                    title=doc.title,
                    publisher=doc.publisher,
                    publication_date=doc.publication_date,
                    version=doc.version,
                    source_url=doc.source_url,
                    domain=doc.domain,
                    section=chunk.section,
                    content=chunk.content,
                    score=total,
                )
            )
    scored.sort(key=lambda r: -r.score)
    return scored[:top_k]
