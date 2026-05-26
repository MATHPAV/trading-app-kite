"""
RAG Retriever — vector store for trading knowledge chunks.

Indexes .md files from knowledge/converted/ into ChromaDB.
Retrieves relevant chunks for a given stock's indicator profile.

Dependencies:
    pip install chromadb sentence-transformers

Usage:
    from scanner.rag_retriever import RAGRetriever

    rag = RAGRetriever()
    rag.build_index()
    chunks = rag.retrieve({"rsi": 65, "pattern": "ascending triangle"}, top_k=3)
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
_CHECKSUM_PATH = _KNOWLEDGE_DIR / ".rag_index.json"
_CHROMA_DIR = _KNOWLEDGE_DIR / ".chromadb"

_COLLECTION_NAME = "trading_knowledge"
_EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# Max tokens per chunk (approximate — split at ## headings)
_MAX_CHUNK_TOKENS = 500


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    """Compute SHA256 of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _load_checksums() -> dict[str, str]:
    """Load stored checksums from .rag_index.json."""
    if _CHECKSUM_PATH.exists():
        try:
            with open(_CHECKSUM_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_checksums(checksums: dict[str, str]) -> None:
    """Save checksums to .rag_index.json."""
    with open(_CHECKSUM_PATH, "w", encoding="utf-8") as f:
        json.dump(checksums, f, indent=2)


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
    """
    Split a markdown file into chunks at ## headings.

    Each chunk gets metadata: source, heading, type, content.
    If no ## headings exist, the entire file is one chunk.
    """
    meta = _parse_frontmatter(content)

    # Remove frontmatter from content
    body = content
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            body = parts[2].strip()

    # Split at ## headings
    sections = re.split(r"(?m)^## ", body)
    chunks = []

    for i, section in enumerate(sections):
        section = section.strip()
        if not section:
            continue

        if i == 0:
            # First section (before any ##) — use the # heading or file heading
            heading = meta.get("heading", Path(source_path).stem)
            text = section
        else:
            # Section starts with the heading text (## was split off)
            lines = section.split("\n", 1)
            heading = lines[0].strip()
            text = lines[1].strip() if len(lines) > 1 else ""

        if not text:
            continue

        chunks.append({
            "id": f"{source_path}::{i}::{heading}",
            "content": text[:2000],  # cap at ~500 tokens
            "metadata": {
                "source": source_path,
                "heading": heading,
                "type": meta.get("type", "swing"),
                "updated": meta.get("updated", ""),
            },
        })

    return chunks


# ---------------------------------------------------------------------------
# RAGRetriever class
# ---------------------------------------------------------------------------


class RAGRetriever:
    """
    Vector store retriever for trading knowledge.

    Indexes .md files from knowledge/converted/ into ChromaDB.
    Retrieves relevant chunks based on stock indicator queries.
    """

    def __init__(
        self,
        knowledge_dir: Optional[Path] = None,
        persist_dir: Optional[Path] = None,
    ) -> None:
        self._knowledge_dir = knowledge_dir or _CONVERTED_DIR
        self._persist_dir = persist_dir or _CHROMA_DIR
        self._collection = None
        self._client = None

    def _get_collection(self):
        """Lazy-load ChromaDB client and collection."""
        if self._collection is not None:
            return self._collection

        try:
            import chromadb
            from chromadb.config import Settings
        except ImportError:
            raise ImportError(
                "chromadb is not installed. Run: pip install chromadb sentence-transformers"
            )

        self._persist_dir.mkdir(parents=True, exist_ok=True)

        self._client = chromadb.PersistentClient(
            path=str(self._persist_dir),
        )

        self._collection = self._client.get_or_create_collection(
            name=_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

        return self._collection

    def _get_embedding_fn(self):
        """Lazy-load the sentence-transformers embedding function."""
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise ImportError(
                "sentence-transformers is not installed. Run: pip install sentence-transformers"
            )
        if not hasattr(self, "_model"):
            self._model = SentenceTransformer(_EMBEDDING_MODEL)
        return self._model

    def _embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of texts using sentence-transformers."""
        model = self._get_embedding_fn()
        embeddings = model.encode(texts, show_progress_bar=False)
        return embeddings.tolist()

    def _scan_md_files(self) -> list[Path]:
        """Find all .md files in the knowledge converted directory."""
        if not self._knowledge_dir.exists():
            return []
        return sorted(self._knowledge_dir.rglob("*.md"))

    def build_index(self) -> dict[str, int]:
        """
        Build or rebuild the full index from all .md files.

        Returns:
            Summary dict: files_indexed, chunks_created.
        """
        collection = self._get_collection()
        md_files = self._scan_md_files()

        if not md_files:
            logger.info("No .md files found in %s", self._knowledge_dir)
            return {"files_indexed": 0, "chunks_created": 0}

        checksums: dict[str, str] = {}
        all_chunks: list[dict] = []

        for md_path in md_files:
            rel_path = str(md_path.relative_to(self._knowledge_dir))
            content = md_path.read_text(encoding="utf-8")
            checksums[rel_path] = _sha256(md_path)
            chunks = _split_into_chunks(content, rel_path)
            all_chunks.extend(chunks)

        if not all_chunks:
            logger.info("No chunks extracted from %d files", len(md_files))
            return {"files_indexed": len(md_files), "chunks_created": 0}

        # Clear existing collection and re-add
        # Get existing IDs and delete them
        existing = collection.get()
        if existing["ids"]:
            collection.delete(ids=existing["ids"])

        # Embed and add
        texts = [c["content"] for c in all_chunks]
        ids = [c["id"] for c in all_chunks]
        metadatas = [c["metadata"] for c in all_chunks]
        embeddings = self._embed(texts)

        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

        _save_checksums(checksums)

        logger.info(
            "RAG index built: %d files, %d chunks",
            len(md_files),
            len(all_chunks),
        )

        return {"files_indexed": len(md_files), "chunks_created": len(all_chunks)}

    def update_index(self) -> dict[str, int]:
        """
        Incremental update — only re-index changed or new files.
        Remove chunks from deleted files.

        Returns:
            Summary dict: files_updated, files_skipped, files_removed, chunks_created.
        """
        collection = self._get_collection()
        md_files = self._scan_md_files()
        old_checksums = _load_checksums()
        new_checksums: dict[str, str] = {}

        files_updated = 0
        files_skipped = 0
        chunks_created = 0

        current_paths: set[str] = set()

        for md_path in md_files:
            rel_path = str(md_path.relative_to(self._knowledge_dir))
            current_paths.add(rel_path)
            checksum = _sha256(md_path)
            new_checksums[rel_path] = checksum

            if old_checksums.get(rel_path) == checksum:
                files_skipped += 1
                continue

            # File is new or changed — re-index it
            content = md_path.read_text(encoding="utf-8")
            chunks = _split_into_chunks(content, rel_path)

            if not chunks:
                continue

            # Remove old chunks for this file
            existing = collection.get(where={"source": rel_path})
            if existing["ids"]:
                collection.delete(ids=existing["ids"])

            # Add new chunks
            texts = [c["content"] for c in chunks]
            ids = [c["id"] for c in chunks]
            metadatas = [c["metadata"] for c in chunks]
            embeddings = self._embed(texts)

            collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metadatas,
            )

            files_updated += 1
            chunks_created += len(chunks)

        # Remove chunks from deleted files
        files_removed = 0
        for old_path in set(old_checksums.keys()) - current_paths:
            existing = collection.get(where={"source": old_path})
            if existing["ids"]:
                collection.delete(ids=existing["ids"])
            files_removed += 1

        _save_checksums(new_checksums)

        logger.info(
            "RAG update: %d updated, %d skipped, %d removed, %d chunks",
            files_updated,
            files_skipped,
            files_removed,
            chunks_created,
        )

        return {
            "files_updated": files_updated,
            "files_skipped": files_skipped,
            "files_removed": files_removed,
            "chunks_created": chunks_created,
        }

    def retrieve(
        self,
        stock_indicators: dict[str, Any],
        top_k: int = 3,
    ) -> list[str]:
        """
        Retrieve relevant knowledge chunks for a stock's indicator profile.

        Args:
            stock_indicators: Dict describing the stock, e.g.
                {"rsi": 65, "pattern": "ascending triangle", "volume": "2x avg"}
            top_k: Number of chunks to return (default 3).

        Returns:
            List of chunk text strings (300-500 tokens each).
        """
        collection = self._get_collection()

        # Build a natural language query from the indicators
        query_parts = []
        for key, value in stock_indicators.items():
            query_parts.append(f"{key}: {value}")
        query_text = " | ".join(query_parts)

        if not query_text:
            return []

        # Embed the query
        query_embedding = self._embed([query_text])[0]

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
        )

        documents = results.get("documents", [[]])[0]
        return documents
