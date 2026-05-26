"""
docx_to_md.py — Convert Word .docx files to Markdown chunk files.

Each Word Heading 1 becomes a new .md chunk file.
Chunks are written to knowledge/converted/<subfolder>/ based on FOLDER_MAP.

Usage:
    python scripts/docx_to_md.py                         # convert all changed files
    python scripts/docx_to_md.py --force                 # reconvert all files
    python scripts/docx_to_md.py --file swing_trading.docx  # convert one file
    python scripts/docx_to_md.py --help                  # show help

Dependencies:
    pip install python-docx
"""

import argparse
import hashlib
import json
import logging
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

# ---------------------------------------------------------------------------
# Paths (relative to the knowledge/ directory)
# ---------------------------------------------------------------------------

# Resolve knowledge/ directory regardless of where the script is called from
_SCRIPT_DIR = Path(__file__).resolve().parent          # knowledge/scripts/
_KNOWLEDGE_DIR = _SCRIPT_DIR.parent                    # knowledge/
_SOURCE_DIR = _KNOWLEDGE_DIR / "source"
_CONVERTED_DIR = _KNOWLEDGE_DIR / "converted"
_RAG_INDEX_PATH = _KNOWLEDGE_DIR / ".rag_index.json"

# ---------------------------------------------------------------------------
# Folder mapping: docx filename → converted subfolder
# ---------------------------------------------------------------------------

FOLDER_MAP: dict[str, str] = {
    "swing_trading.docx":      "converted/swing/",
    "options_knowledge.docx":  "converted/options/",
    "fundamental.docx":        "converted/fundamental/",
    "sector_rules.docx":       "converted/sectors/",
}

_DEFAULT_FOLDER = "converted/swing/"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _to_snake_case(text: str) -> str:
    """
    Convert heading text to a snake_case filename.

    Examples:
        "Ascending Triangle"  → "ascending_triangle"
        "RSI Rules"           → "rsi_rules"
        "Head & Shoulders"    → "head_shoulders"
    """
    # Lowercase
    text = text.lower()
    # Replace non-alphanumeric characters (except spaces) with space
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    # Collapse whitespace and replace with underscore
    text = re.sub(r"\s+", "_", text.strip())
    # Remove leading/trailing underscores
    text = text.strip("_")
    return text or "untitled"


def _sha256(path: Path) -> str:
    """Compute SHA256 checksum of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_rag_index() -> dict[str, str]:
    """Load the checksum index from .rag_index.json."""
    if _RAG_INDEX_PATH.exists():
        try:
            with open(_RAG_INDEX_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_rag_index(index: dict[str, str]) -> None:
    """Save the checksum index to .rag_index.json."""
    with open(_RAG_INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2)


def _paragraph_to_md(para: Paragraph) -> str:
    """
    Convert a docx Paragraph to a Markdown string.

    Handles:
    - Heading 1/2/3 → # / ## / ###
    - List paragraphs → - item
    - Body text with bold runs → **bold**
    """
    style_name = para.style.name if para.style else ""

    # Headings
    if style_name == "Heading 1":
        return f"# {para.text}"
    if style_name == "Heading 2":
        return f"## {para.text}"
    if style_name == "Heading 3":
        return f"### {para.text}"

    # List / bullet
    if "List" in style_name or para.style.name.startswith("List"):
        text = _runs_to_md(para)
        return f"- {text}"

    # Normal paragraph — process runs for bold
    return _runs_to_md(para)


def _runs_to_md(para: Paragraph) -> str:
    """Convert paragraph runs to Markdown, wrapping bold runs in **."""
    parts = []
    for run in para.runs:
        text = run.text
        if not text:
            continue
        if run.bold:
            text = f"**{text}**"
        parts.append(text)
    return "".join(parts)


def _table_to_md(table: Table) -> str:
    """Convert a docx Table to a Markdown table string."""
    rows = []
    for i, row in enumerate(table.rows):
        cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
        rows.append("| " + " | ".join(cells) + " |")
        if i == 0:
            # Header separator
            rows.append("| " + " | ".join(["---"] * len(cells)) + " |")
    return "\n".join(rows)


def _make_frontmatter(
    source_path: Path,
    heading: str,
    doc_type: str,
) -> str:
    """Build YAML frontmatter for a chunk file."""
    today = date.today().isoformat()
    rel_source = source_path.relative_to(_KNOWLEDGE_DIR)
    return (
        "---\n"
        f"source: knowledge/{rel_source.as_posix()}\n"
        f"heading: {heading}\n"
        f"type: {doc_type}\n"
        f"updated: {today}\n"
        "---\n"
    )


def _infer_type(folder: str) -> str:
    """Infer the 'type' field from the output folder path."""
    folder = folder.rstrip("/")
    parts = folder.split("/")
    # e.g. "converted/swing/" → "swing"
    for part in reversed(parts):
        if part and part != "converted":
            return part
    return "swing"


# ---------------------------------------------------------------------------
# Core conversion
# ---------------------------------------------------------------------------


def convert_docx(
    docx_path: Path,
    output_folder: Path,
    doc_type: str,
) -> list[Path]:
    """
    Convert a single .docx file into one .md chunk file per Heading 1.

    Returns:
        List of Path objects for the chunk files written.
    """
    doc = Document(str(docx_path))
    output_folder.mkdir(parents=True, exist_ok=True)

    chunks_written: list[Path] = []
    current_heading: Optional[str] = None
    current_lines: list[str] = []

    def _flush_chunk() -> None:
        """Write the current chunk to disk."""
        if current_heading is None:
            return
        filename = _to_snake_case(current_heading) + ".md"
        out_path = output_folder / filename
        frontmatter = _make_frontmatter(docx_path, current_heading, doc_type)
        content = frontmatter + "\n".join(current_lines).strip() + "\n"
        out_path.write_text(content, encoding="utf-8")
        chunks_written.append(out_path)

    # Iterate over document body elements in order (paragraphs + tables)
    for block in doc.element.body:
        tag = block.tag.split("}")[-1] if "}" in block.tag else block.tag

        if tag == "p":
            para = Paragraph(block, doc)
            style_name = para.style.name if para.style else ""

            if style_name == "Heading 1":
                # Flush previous chunk, start new one
                _flush_chunk()
                current_heading = para.text.strip()
                current_lines = [f"# {current_heading}\n"]
            elif current_heading is not None:
                md_line = _paragraph_to_md(para)
                if md_line.strip():
                    current_lines.append(md_line)
                else:
                    # Preserve blank lines between paragraphs
                    if current_lines and current_lines[-1] != "":
                        current_lines.append("")

        elif tag == "tbl" and current_heading is not None:
            table = Table(block, doc)
            current_lines.append("")
            current_lines.append(_table_to_md(table))
            current_lines.append("")

    # Flush the last chunk
    _flush_chunk()

    return chunks_written


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def run(
    force: bool = False,
    target_file: Optional[str] = None,
) -> dict:
    """
    Run the conversion pipeline.

    Args:
        force:       If True, reconvert all files regardless of checksum.
        target_file: If set, convert only this filename from source/.

    Returns:
        Summary dict: files_processed, files_skipped, chunks_created.
    """
    if not _SOURCE_DIR.exists():
        logger.info("Source directory not found: %s", _SOURCE_DIR)
        return {"files_processed": 0, "files_skipped": 0, "chunks_created": 0}

    # Collect .docx files to process
    if target_file:
        candidates = [_SOURCE_DIR / target_file]
        candidates = [p for p in candidates if p.exists()]
        if not candidates:
            logger.info("File not found in source/: %s", target_file)
            return {"files_processed": 0, "files_skipped": 0, "chunks_created": 0}
    else:
        candidates = sorted(_SOURCE_DIR.glob("*.docx"))

    if not candidates:
        logger.info("No .docx files found in %s", _SOURCE_DIR)
        return {"files_processed": 0, "files_skipped": 0, "chunks_created": 0}

    index = _load_rag_index()
    files_processed = 0
    files_skipped = 0
    chunks_created = 0

    for docx_path in candidates:
        filename = docx_path.name
        checksum = _sha256(docx_path)

        # Change detection
        if not force and index.get(filename) == checksum:
            logger.info("  SKIP  %s (unchanged)", filename)
            files_skipped += 1
            continue

        # Resolve output folder
        rel_folder = FOLDER_MAP.get(filename, _DEFAULT_FOLDER)
        output_folder = _KNOWLEDGE_DIR / rel_folder
        doc_type = _infer_type(rel_folder)

        logger.info("  CONVERT  %s → %s", filename, rel_folder)

        try:
            written = convert_docx(docx_path, output_folder, doc_type)
            chunks_created += len(written)
            for p in written:
                logger.info("    ✓ %s", p.relative_to(_KNOWLEDGE_DIR))
        except Exception as exc:
            logger.error("  ERROR converting %s: %s", filename, exc)
            continue

        # Update checksum only on success
        index[filename] = checksum
        files_processed += 1

    _save_rag_index(index)

    logger.info(
        "\nDone — %d converted, %d skipped, %d chunks created",
        files_processed,
        files_skipped,
        chunks_created,
    )

    return {
        "files_processed": files_processed,
        "files_skipped": files_skipped,
        "chunks_created": chunks_created,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docx_to_md.py",
        description=(
            "Convert Word .docx files in knowledge/source/ into Markdown "
            "chunk files in knowledge/converted/.\n\n"
            "Each Word Heading 1 becomes a separate .md file.\n"
            "Change detection via SHA256 — unchanged files are skipped."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reconvert all files, ignoring checksums.",
    )
    parser.add_argument(
        "--file",
        metavar="FILENAME",
        help="Convert a single file from knowledge/source/ (e.g. swing_trading.docx).",
    )
    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    run(force=args.force, target_file=args.file)


if __name__ == "__main__":
    main()
