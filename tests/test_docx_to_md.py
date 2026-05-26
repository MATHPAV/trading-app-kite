"""
Tests for knowledge/scripts/docx_to_md.py (Task — Knowledge folder).

All tests use in-memory synthetic .docx files — no real Word files needed.

Run:
    pytest tests/test_docx_to_md.py -v
"""

import json
import sys
from pathlib import Path

import pytest
from docx import Document
from docx.shared import Pt

# ---------------------------------------------------------------------------
# Helpers — build synthetic .docx files in a tmp directory
# ---------------------------------------------------------------------------


def _make_docx(tmp_path: Path, filename: str, content: list[tuple[str, str]]) -> Path:
    """
    Create a .docx file with the given content.

    content: list of (style_name, text) tuples
        style_name: "Heading 1", "Heading 2", "Heading 3", "Normal", "List Bullet"
        text: paragraph text
    """
    doc = Document()
    for style, text in content:
        if style == "bold":
            para = doc.add_paragraph()
            run = para.add_run(text)
            run.bold = True
        else:
            doc.add_paragraph(text, style=style)
    out = tmp_path / filename
    doc.save(str(out))
    return out


def _patch_paths(monkeypatch, tmp_path: Path):
    """
    Redirect all knowledge/ paths to tmp_path so tests don't touch the real filesystem.
    """
    import knowledge.scripts.docx_to_md as m

    source_dir = tmp_path / "source"
    source_dir.mkdir()
    converted_dir = tmp_path / "converted"
    converted_dir.mkdir()
    rag_index = tmp_path / ".rag_index.json"

    monkeypatch.setattr(m, "_SOURCE_DIR", source_dir)
    monkeypatch.setattr(m, "_CONVERTED_DIR", converted_dir)
    monkeypatch.setattr(m, "_RAG_INDEX_PATH", rag_index)
    monkeypatch.setattr(m, "_KNOWLEDGE_DIR", tmp_path)

    return source_dir, converted_dir, rag_index


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestSnakeCase:
    def test_simple_two_words(self):
        from knowledge.scripts.docx_to_md import _to_snake_case
        assert _to_snake_case("Ascending Triangle") == "ascending_triangle"

    def test_acronym(self):
        from knowledge.scripts.docx_to_md import _to_snake_case
        assert _to_snake_case("RSI Rules") == "rsi_rules"

    def test_special_characters_stripped(self):
        from knowledge.scripts.docx_to_md import _to_snake_case
        assert _to_snake_case("Head & Shoulders") == "head_shoulders"

    def test_single_word(self):
        from knowledge.scripts.docx_to_md import _to_snake_case
        assert _to_snake_case("Wedges") == "wedges"

    def test_empty_string_returns_untitled(self):
        from knowledge.scripts.docx_to_md import _to_snake_case
        assert _to_snake_case("") == "untitled"


class TestHeading1CreatesNewChunkFile:
    def test_heading1_creates_new_chunk_file(self, tmp_path, monkeypatch):
        """Each Heading 1 in the docx produces a separate .md file."""
        source_dir, converted_dir, _ = _patch_paths(monkeypatch, tmp_path)

        docx_path = _make_docx(tmp_path / "source", "swing_trading.docx", [
            ("Heading 1", "Ascending Triangle"),
            ("Normal", "This is the body text."),
            ("Heading 1", "Head And Shoulders"),
            ("Normal", "Another pattern."),
        ])

        from knowledge.scripts.docx_to_md import convert_docx
        out_folder = converted_dir / "swing"
        written = convert_docx(docx_path, out_folder, "swing")

        assert len(written) == 2
        names = {p.name for p in written}
        assert "ascending_triangle.md" in names
        assert "head_and_shoulders.md" in names


class TestHeading2BecomesSectionInChunk:
    def test_heading2_becomes_section(self, tmp_path, monkeypatch):
        """Heading 2 inside a Heading 1 block becomes ## in the same chunk."""
        source_dir, converted_dir, _ = _patch_paths(monkeypatch, tmp_path)

        docx_path = _make_docx(tmp_path / "source", "swing_trading.docx", [
            ("Heading 1", "Ascending Triangle"),
            ("Heading 2", "Entry Rules"),
            ("Normal", "Buy on breakout."),
        ])

        from knowledge.scripts.docx_to_md import convert_docx
        out_folder = converted_dir / "swing"
        written = convert_docx(docx_path, out_folder, "swing")

        content = written[0].read_text(encoding="utf-8")
        assert "## Entry Rules" in content
        assert "Buy on breakout." in content


class TestSnakeCaseFilenameGeneration:
    def test_filename_is_snake_case(self, tmp_path, monkeypatch):
        source_dir, converted_dir, _ = _patch_paths(monkeypatch, tmp_path)

        docx_path = _make_docx(tmp_path / "source", "swing_trading.docx", [
            ("Heading 1", "Double Top Bottom"),
        ])

        from knowledge.scripts.docx_to_md import convert_docx
        out_folder = converted_dir / "swing"
        written = convert_docx(docx_path, out_folder, "swing")

        assert written[0].name == "double_top_bottom.md"


class TestBulletsConvertedCorrectly:
    def test_list_bullet_becomes_markdown_bullet(self, tmp_path, monkeypatch):
        source_dir, converted_dir, _ = _patch_paths(monkeypatch, tmp_path)

        doc = Document()
        doc.add_paragraph("Flags", style="Heading 1")
        doc.add_paragraph("First rule", style="List Bullet")
        doc.add_paragraph("Second rule", style="List Bullet")
        docx_path = tmp_path / "source" / "swing_trading.docx"
        doc.save(str(docx_path))

        from knowledge.scripts.docx_to_md import convert_docx
        out_folder = converted_dir / "swing"
        written = convert_docx(docx_path, out_folder, "swing")

        content = written[0].read_text(encoding="utf-8")
        assert "- First rule" in content
        assert "- Second rule" in content


class TestBoldTextConvertedCorrectly:
    def test_bold_run_wrapped_in_double_asterisks(self, tmp_path, monkeypatch):
        source_dir, converted_dir, _ = _patch_paths(monkeypatch, tmp_path)

        doc = Document()
        doc.add_paragraph("MACD Rules", style="Heading 1")
        para = doc.add_paragraph()
        run = para.add_run("Important rule")
        run.bold = True
        docx_path = tmp_path / "source" / "swing_trading.docx"
        doc.save(str(docx_path))

        from knowledge.scripts.docx_to_md import convert_docx
        out_folder = converted_dir / "swing"
        written = convert_docx(docx_path, out_folder, "swing")

        content = written[0].read_text(encoding="utf-8")
        assert "**Important rule**" in content


class TestChecksumSkipsUnchangedFile:
    def test_unchanged_file_is_skipped(self, tmp_path, monkeypatch):
        source_dir, converted_dir, rag_index = _patch_paths(monkeypatch, tmp_path)

        docx_path = _make_docx(source_dir, "swing_trading.docx", [
            ("Heading 1", "Wedges"),
        ])

        from knowledge.scripts.docx_to_md import run, _sha256

        # First run — should process
        result1 = run(force=False)
        assert result1["files_processed"] == 1
        assert result1["files_skipped"] == 0

        # Second run — same file, same checksum → skip
        result2 = run(force=False)
        assert result2["files_processed"] == 0
        assert result2["files_skipped"] == 1


class TestForceFlagReconvertsAll:
    def test_force_reconverts_even_if_unchanged(self, tmp_path, monkeypatch):
        source_dir, converted_dir, rag_index = _patch_paths(monkeypatch, tmp_path)

        _make_docx(source_dir, "swing_trading.docx", [
            ("Heading 1", "Pennants"),
        ])

        from knowledge.scripts.docx_to_md import run

        # First run
        run(force=False)

        # Force run — must process again
        result = run(force=True)
        assert result["files_processed"] == 1
        assert result["files_skipped"] == 0


class TestUnknownDocxDefaultsToSwingFolder:
    def test_unknown_docx_goes_to_swing(self, tmp_path, monkeypatch):
        source_dir, converted_dir, _ = _patch_paths(monkeypatch, tmp_path)

        _make_docx(source_dir, "unknown_file.docx", [
            ("Heading 1", "Mystery Pattern"),
        ])

        from knowledge.scripts.docx_to_md import run, FOLDER_MAP, _DEFAULT_FOLDER

        # Ensure the file is NOT in FOLDER_MAP
        assert "unknown_file.docx" not in FOLDER_MAP

        result = run(force=True)
        assert result["files_processed"] == 1

        # Chunk should land in the default swing folder
        default_out = tmp_path / _DEFAULT_FOLDER
        md_files = list(default_out.glob("*.md"))
        assert len(md_files) == 1
        assert md_files[0].name == "mystery_pattern.md"


class TestFrontmatterIncludedInOutput:
    def test_frontmatter_fields_present(self, tmp_path, monkeypatch):
        source_dir, converted_dir, _ = _patch_paths(monkeypatch, tmp_path)

        docx_path = _make_docx(source_dir, "swing_trading.docx", [
            ("Heading 1", "Volume Breakout"),
            ("Normal", "Body text here."),
        ])

        from knowledge.scripts.docx_to_md import convert_docx
        out_folder = converted_dir / "swing"
        written = convert_docx(docx_path, out_folder, "swing")

        content = written[0].read_text(encoding="utf-8")
        assert "---" in content
        assert "source:" in content
        assert "heading: Volume Breakout" in content
        assert "type: swing" in content
        assert "updated:" in content


class TestEmptySourceFolderHandledGracefully:
    def test_empty_source_returns_zero_counts(self, tmp_path, monkeypatch):
        _patch_paths(monkeypatch, tmp_path)
        # source/ exists but has no .docx files

        from knowledge.scripts.docx_to_md import run

        result = run(force=False)
        assert result["files_processed"] == 0
        assert result["files_skipped"] == 0
        assert result["chunks_created"] == 0

    def test_missing_source_dir_handled_gracefully(self, tmp_path, monkeypatch):
        import knowledge.scripts.docx_to_md as m

        # Point source to a non-existent directory
        monkeypatch.setattr(m, "_SOURCE_DIR", tmp_path / "nonexistent")
        monkeypatch.setattr(m, "_KNOWLEDGE_DIR", tmp_path)
        monkeypatch.setattr(m, "_RAG_INDEX_PATH", tmp_path / ".rag_index.json")

        from knowledge.scripts.docx_to_md import run

        result = run(force=False)
        assert result["files_processed"] == 0
