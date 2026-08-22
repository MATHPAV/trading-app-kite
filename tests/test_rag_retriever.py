"""
Tests for scanner/rag_retriever.py.
Verifies fast in-memory knowledge chunk parsing and indicator matching without HuggingFace.
"""

from pathlib import Path
import pytest
from scanner.rag_retriever import RAGRetriever, _split_into_chunks


@pytest.fixture()
def sample_knowledge_dir(tmp_path):
    converted = tmp_path / "converted"
    converted.mkdir(parents=True)

    (converted / "breakout_rules.md").write_text(
        "---\n"
        "heading: Breakout Rules\n"
        "type: swing\n"
        "---\n"
        "# Breakout Strategy\n\n"
        "## Volume Confirmation\n\n"
        "Institutional volume expansion is mandatory for breakout confirmation.\n\n"
        "## Stop Loss Placement\n\n"
        "Place stop loss anchor below broken resistance or EMA support.\n",
        encoding="utf-8",
    )

    (converted / "rsi_rules.md").write_text(
        "---\n"
        "heading: RSI Guide\n"
        "type: momentum\n"
        "---\n"
        "# RSI Guide\n\n"
        "## Bullish Momentum\n\n"
        "RSI above 60 with rising EMA indicates strong institutional momentum.\n",
        encoding="utf-8",
    )

    return converted


def test_chunking_and_parsing():
    content = (
        "---\nheading: Test Heading\n---\n"
        "# Main Title\n\n"
        "## Section 1\n\nContent for section 1.\n\n"
        "## Section 2\n\nContent for section 2.\n"
    )
    chunks = _split_into_chunks(content, "test.md")
    assert len(chunks) == 3
    assert chunks[0]["heading"] == "Test Heading"
    assert chunks[1]["heading"] == "Section 1"
    assert chunks[2]["heading"] == "Section 2"



def test_rag_retriever_in_memory(sample_knowledge_dir):
    retriever = RAGRetriever(knowledge_dir=sample_knowledge_dir)
    res = retriever.build_index()
    assert res["chunks_created"] >= 2

    # Query matching breakout & volume
    chunks = retriever.retrieve({"pattern": "breakout", "volume": "institutional"}, top_k=2)
    assert len(chunks) > 0
    assert any("volume" in c.lower() or "breakout" in c.lower() for c in chunks)
