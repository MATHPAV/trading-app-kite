"""
RAG Retriever — Fast, lightweight in-memory trading knowledge retriever.

Pure Python keyword & BM25-style term frequency matching over knowledge/converted/ markdown files.
Zero Hugging Face, zero PyTorch, zero network calls.
"""

import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_KNOWLEDGE_DIR = _PROJECT_ROOT / "knowledge"
_CONVERTED_DIR = _KNOWLEDGE_DIR / "converted"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_frontmatter(content: str) -> dict[str, str]:
    """Extract YAML frontmatter from a markdown file."""
    meta: dict[str, str] = {}
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].strip().split("\n"):
                if ":" in line:
                    key, val = line.split(":", 1)
                    meta[key.strip()] = val.strip()
    return meta


def _split_into_chunks(content: str, source_path: str) -> list[dict[str, Any]]:
    """Split a markdown file into chunks at ## headings."""
    meta = _parse_frontmatter(content)
    body = content
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            body = parts[2].strip()

    sections = re.split(r"(?m)^## ", body)
    chunks = []

    for i, section in enumerate(sections):
        section = section.strip()
        if not section:
            continue

        if i == 0:
            heading = meta.get("heading", Path(source_path).stem)
            text = section
        else:
            lines = section.split("\n", 1)
            heading = lines[0].strip()
            text = lines[1].strip() if len(lines) > 1 else ""

        if not text:
            continue

        chunks.append({
            "id": f"{source_path}::{i}::{heading}",
            "content": text[:1500],
            "source": source_path,
            "heading": heading,
            "tokens": set(re.findall(r"\w+", (heading + " " + text).lower()))
        })

    return chunks


# ---------------------------------------------------------------------------
# RAGRetriever class
# ---------------------------------------------------------------------------

class RAGRetriever:
    """
    Fast in-memory retriever for trading knowledge.
    Uses pure-Python lexical scoring for instant retrieval without HuggingFace.
    """

    def __init__(
        self,
        knowledge_dir: Optional[Path] = None,
        persist_dir: Optional[Path] = None,
    ) -> None:
        self._knowledge_dir = knowledge_dir or _CONVERTED_DIR
        self._chunks: list[dict[str, Any]] = []
        self._load_chunks()

    def _load_chunks(self) -> None:
        """Load all chunks into memory."""
        if not self._knowledge_dir.exists():
            return
        for md_path in self._knowledge_dir.rglob("*.md"):
            try:
                content = md_path.read_text(encoding="utf-8", errors="ignore")
                rel_path = str(md_path.relative_to(self._knowledge_dir))
                self._chunks.extend(_split_into_chunks(content, rel_path))
            except Exception:
                pass

    def build_index(self) -> dict[str, int]:
        """Re-scan knowledge directory and reload chunks into memory."""
        self._chunks = []
        self._load_chunks()
        return {"chunks_created": len(self._chunks)}

    def update_index(self) -> dict[str, int]:
        return self.build_index()

    def retrieve(
        self,
        stock_indicators: dict[str, Any],
        top_k: int = 3,
    ) -> list[str]:
        """
        Retrieve relevant knowledge chunks matching stock indicators.
        """
        if not self._chunks:
            self._load_chunks()
        if not self._chunks:
            return []

        # Extract indicator keywords
        query_words = set()
        for k, v in stock_indicators.items():
            if not str(k).startswith("_"):
                query_words.update(re.findall(r"\w+", f"{k} {v}".lower()))

        # Score chunks based on term overlap
        scored_chunks = []
        for c in self._chunks:
            score = len(c["tokens"].intersection(query_words))
            if score > 0:
                scored_chunks.append((score, c["content"]))

        scored_chunks.sort(key=lambda x: -x[0])
        return [content for score, content in scored_chunks[:top_k]]
