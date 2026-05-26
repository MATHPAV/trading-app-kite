"""
Tests for scanner/rag_retriever.py (Task 4 — RAG Store).

All tests use mocked ChromaDB and sentence-transformers so they run
without those heavy dependencies installed.

Run:
    pytest tests/test_rag_retriever.py -v
"""

from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def knowledge_dir(tmp_path):
    """Create a temporary knowledge/converted/ directory with sample .md files."""
    converted = tmp_path / "converted"
    swing = converted / "swing"
    swing.mkdir(parents=True)

    # Sample chunk files
    (swing / "ascending_triangle.md").write_text(
        "---\n"
        "source: source/swing_trading.docx\n"
        "heading: Ascending Triangle\n"
        "type: swing\n"
        "updated: 2026-05-26\n"
        "---\n"
        "# Ascending Triangle\n\n"
        "A bullish continuation pattern with flat resistance and rising support.\n\n"
        "## Entry Rules\n\n"
        "Buy on breakout above resistance with volume confirmation.\n\n"
        "## Stop Loss\n\n"
        "Place SL below the last higher low.\n",
        encoding="utf-8",
    )

    (swing / "head_and_shoulders.md").write_text(
        "---\n"
        "source: source/swing_trading.docx\n"
        "heading: Head And Shoulders\n"
        "type: swing\n"
        "updated: 2026-05-26\n"
        "---\n"
        "# Head And Shoulders\n\n"
        "A bearish reversal pattern with three peaks.\n\n"
        "## Confirmation\n\n"
        "Neckline break with volume confirms the pattern.\n",
        encoding="utf-8",
    )

    indicators = converted / "swing" / "indicators"
    indicators.mkdir(parents=True, exist_ok=True)

    (indicators / "volume_rules.md").write_text(
        "---\n"
        "source: source/swing_trading.docx\n"
        "heading: Volume Rules\n"
        "type: indicators\n"
        "updated: 2026-05-26\n"
        "---\n"
        "# Volume Rules\n\n"
        "Volume confirms price action. Breakouts need 1.5x average volume.\n",
        encoding="utf-8",
    )

    # Create checksum file
    (tmp_path / ".rag_index.json").write_text("{}", encoding="utf-8")

    return tmp_path


@pytest.fixture()
def mock_chromadb():
    """Mock chromadb module and return a mock collection."""
    mock_collection = MagicMock()
    mock_collection.get.return_value = {"ids": [], "documents": [], "metadatas": []}
    mock_collection.query.return_value = {
        "ids": [["id1", "id2", "id3"]],
        "documents": [["chunk1 text", "chunk2 text", "chunk3 text"]],
        "distances": [[0.1, 0.2, 0.3]],
    }

    mock_client = MagicMock()
    mock_client.get_or_create_collection.return_value = mock_collection

    yield mock_collection, mock_client


@pytest.fixture()
def mock_embeddings():
    """Mock sentence-transformers to return dummy embeddings."""
    mock_model = MagicMock()
    # Return a list-of-lists (no numpy dependency needed in fixture)
    mock_model.encode.return_value = [[0.1] * 384 for _ in range(10)]

    yield mock_model


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRAGRetriever:
    def _make_retriever(self, knowledge_dir, mock_chromadb, mock_embeddings):
        """Build a RAGRetriever with mocked dependencies."""
        from scanner.rag_retriever import RAGRetriever

        mock_collection, mock_client = mock_chromadb

        retriever = RAGRetriever(
            knowledge_dir=knowledge_dir / "converted",
            persist_dir=knowledge_dir / ".chromadb",
        )
        # Inject mocked collection directly
        retriever._collection = mock_collection
        retriever._client = mock_client
        retriever._model = mock_embeddings

        # Patch _embed to use the mock model directly (avoids import)
        def _mock_embed(texts):
            return [[0.1] * 384 for _ in texts]

        retriever._embed = _mock_embed

        return retriever, mock_collection

    def test_index_builds_from_md_files(self, knowledge_dir, mock_chromadb, mock_embeddings, monkeypatch):
        """build_index() reads .md files and adds chunks to ChromaDB."""
        import scanner.rag_retriever as rag_mod
        monkeypatch.setattr(rag_mod, "_CHECKSUM_PATH", knowledge_dir / ".rag_index.json")

        retriever, mock_collection = self._make_retriever(
            knowledge_dir, mock_chromadb, mock_embeddings
        )

        result = retriever.build_index()

        assert result["files_indexed"] == 3
        assert result["chunks_created"] > 0
        mock_collection.add.assert_called_once()

    def test_retrieval_returns_top_k_chunks(self, knowledge_dir, mock_chromadb, mock_embeddings, monkeypatch):
        """retrieve() returns the requested number of chunks."""
        import scanner.rag_retriever as rag_mod
        monkeypatch.setattr(rag_mod, "_CHECKSUM_PATH", knowledge_dir / ".rag_index.json")

        retriever, mock_collection = self._make_retriever(
            knowledge_dir, mock_chromadb, mock_embeddings
        )

        results = retriever.retrieve(
            {"pattern": "ascending triangle", "rsi": 55},
            top_k=3,
        )

        assert len(results) == 3
        mock_collection.query.assert_called_once()

    def test_changed_file_reindexed(self, knowledge_dir, mock_chromadb, mock_embeddings, monkeypatch):
        """update_index() re-indexes files whose checksum changed."""
        import scanner.rag_retriever as rag_mod
        from scanner.rag_retriever import _save_checksums, _sha256

        monkeypatch.setattr(rag_mod, "_CHECKSUM_PATH", knowledge_dir / ".rag_index.json")

        retriever, mock_collection = self._make_retriever(
            knowledge_dir, mock_chromadb, mock_embeddings
        )

        # Pre-populate checksums with a stale value for one file
        checksums = {}
        for f in (knowledge_dir / "converted").rglob("*.md"):
            rel = str(f.relative_to(knowledge_dir / "converted"))
            checksums[rel] = _sha256(f)
        # Make one file "stale"
        stale_key = list(checksums.keys())[0]
        checksums[stale_key] = "stale_checksum_value"
        _save_checksums(checksums)

        # Mock get() to return existing IDs for the changed file
        mock_collection.get.return_value = {"ids": ["old_id_1"], "documents": [], "metadatas": []}

        result = retriever.update_index()

        assert result["files_updated"] >= 1
        mock_collection.delete.assert_called()

    def test_unchanged_file_skipped(self, knowledge_dir, mock_chromadb, mock_embeddings, monkeypatch):
        """update_index() skips files whose checksum hasn't changed."""
        import scanner.rag_retriever as rag_mod
        from scanner.rag_retriever import _save_checksums, _sha256

        monkeypatch.setattr(rag_mod, "_CHECKSUM_PATH", knowledge_dir / ".rag_index.json")

        retriever, mock_collection = self._make_retriever(
            knowledge_dir, mock_chromadb, mock_embeddings
        )

        # Pre-populate checksums with correct values for all files
        checksums = {}
        for f in (knowledge_dir / "converted").rglob("*.md"):
            rel = str(f.relative_to(knowledge_dir / "converted"))
            checksums[rel] = _sha256(f)
        _save_checksums(checksums)

        mock_collection.get.return_value = {"ids": [], "documents": [], "metadatas": []}

        result = retriever.update_index()

        assert result["files_skipped"] == 3
        assert result["files_updated"] == 0
        mock_collection.add.assert_not_called()

    def test_deleted_file_chunks_removed(self, knowledge_dir, mock_chromadb, mock_embeddings, monkeypatch):
        """update_index() removes chunks for files that no longer exist."""
        import scanner.rag_retriever as rag_mod
        from scanner.rag_retriever import _save_checksums, _sha256

        monkeypatch.setattr(rag_mod, "_CHECKSUM_PATH", knowledge_dir / ".rag_index.json")

        retriever, mock_collection = self._make_retriever(
            knowledge_dir, mock_chromadb, mock_embeddings
        )

        # Pretend a file "swing/old_pattern.md" used to exist
        checksums = {"swing/old_pattern.md": "some_old_checksum"}
        for f in (knowledge_dir / "converted").rglob("*.md"):
            rel = str(f.relative_to(knowledge_dir / "converted"))
            checksums[rel] = _sha256(f)
        _save_checksums(checksums)

        # Mock get() to return IDs for the deleted file
        def mock_get(**kwargs):
            if kwargs.get("where", {}).get("source") == "swing/old_pattern.md":
                return {"ids": ["deleted_chunk_1", "deleted_chunk_2"], "documents": [], "metadatas": []}
            return {"ids": [], "documents": [], "metadatas": []}

        mock_collection.get.side_effect = mock_get

        result = retriever.update_index()

        assert result["files_removed"] == 1
        mock_collection.delete.assert_called()

    def test_empty_knowledge_dir_handled(self, tmp_path, mock_chromadb, mock_embeddings):
        """build_index() handles an empty knowledge directory gracefully."""
        from scanner.rag_retriever import RAGRetriever

        empty_dir = tmp_path / "empty_converted"
        empty_dir.mkdir()

        mock_collection, mock_client = mock_chromadb

        retriever = RAGRetriever(
            knowledge_dir=empty_dir,
            persist_dir=tmp_path / ".chromadb",
        )
        retriever._collection = mock_collection
        retriever._client = mock_client
        retriever._model = mock_embeddings
        retriever._embed = lambda texts: [[0.1] * 384 for _ in texts]

        result = retriever.build_index()

        assert result["files_indexed"] == 0
        assert result["chunks_created"] == 0
        mock_collection.add.assert_not_called()

    def test_chunk_ids_are_unique(self, tmp_path, mock_chromadb, mock_embeddings, monkeypatch):
        """
        Two files both containing '## Entry Rules' must produce unique chunk IDs.
        The index in the ID (source::i::heading) prevents collisions.
        """
        import scanner.rag_retriever as rag_mod

        converted = tmp_path / "converted"
        swing = converted / "swing"
        swing.mkdir(parents=True)

        # Two files with the same ## heading
        (swing / "ascending_triangle.md").write_text(
            "---\nheading: Ascending Triangle\ntype: swing\nupdated: 2026-05-27\n---\n"
            "# Ascending Triangle\n\nIntro text.\n\n## Entry Rules\n\nBuy on breakout.\n",
            encoding="utf-8",
        )
        (swing / "flags.md").write_text(
            "---\nheading: Flags\ntype: swing\nupdated: 2026-05-27\n---\n"
            "# Flags\n\nFlag pattern.\n\n## Entry Rules\n\nBuy on flag breakout.\n",
            encoding="utf-8",
        )

        (tmp_path / ".rag_index.json").write_text("{}", encoding="utf-8")
        monkeypatch.setattr(rag_mod, "_CHECKSUM_PATH", tmp_path / ".rag_index.json")

        from scanner.rag_retriever import RAGRetriever

        mock_collection, mock_client = mock_chromadb

        retriever = RAGRetriever(
            knowledge_dir=converted,
            persist_dir=tmp_path / ".chromadb",
        )
        retriever._collection = mock_collection
        retriever._client = mock_client
        retriever._embed = lambda texts: [[0.1] * 384 for _ in texts]

        retriever.build_index()

        # Extract the IDs passed to collection.add()
        call_kwargs = mock_collection.add.call_args
        ids = call_kwargs.kwargs.get("ids") or call_kwargs[1].get("ids")

        # All IDs must be unique — no duplicates
        assert len(ids) == len(set(ids)), f"Duplicate IDs found: {ids}"
        # Both files have "Entry Rules" but IDs differ due to source path + index
        entry_ids = [i for i in ids if "Entry Rules" in i]
        assert len(entry_ids) == 2, f"Expected 2 'Entry Rules' chunks, got {entry_ids}"
        assert entry_ids[0] != entry_ids[1]
