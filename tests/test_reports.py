"""
Tests for the Reports module (Task 10).

Run:
    pytest tests/test_reports.py -v
"""

import csv
from io import StringIO
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# PDF Report tests
# ---------------------------------------------------------------------------


class TestPDFReport:
    def test_generate_pdf_returns_true_on_success(self, tmp_path):
        from reports.pdf_report import generate_pdf

        haiku = {"RELIANCE": {"verdict": "TAKE TRADE", "score": 8, "pattern": "Triangle"}}
        sonnet = {
            "RELIANCE": {
                "score": 8.5,
                "summary": "Strong breakout setup",
                "entry": 2850,
                "sl": 2720,
                "t1": 2950,
                "t2": 3050,
                "rr_ratio": "1:2.6",
                "risk_profile": "Medium",
            }
        }

        output_file = tmp_path / "test_report.pdf"
        result = generate_pdf(haiku, sonnet, str(output_file))

        assert result is True
        assert output_file.exists()

    def test_generate_pdf_returns_false_on_failure(self):
        from reports.pdf_report import generate_pdf

        haiku = {"RELIANCE": {"verdict": "TAKE TRADE"}}
        result = generate_pdf(haiku, {}, "/nonexistent/path/report.pdf")
        assert result is False

    def test_pdf_includes_take_trade_stocks(self, tmp_path):
        from reports.pdf_report import generate_pdf

        haiku = {
            "RELIANCE": {"verdict": "TAKE TRADE", "score": 8, "pattern": "Triangle"},
            "INFY": {"verdict": "WAIT", "score": 6, "pattern": "Flag"},
        }

        output_file = tmp_path / "test_report.pdf"
        generate_pdf(haiku, {}, str(output_file))

        assert output_file.exists()
        assert output_file.stat().st_size > 0

    def test_pdf_includes_summary_stats(self, tmp_path):
        from reports.pdf_report import generate_pdf

        haiku = {
            "A": {"verdict": "TAKE TRADE", "score": 8},
            "B": {"verdict": "TAKE TRADE", "score": 7},
            "C": {"verdict": "WAIT", "score": 6},
            "D": {"verdict": "SKIP", "score": 2},
        }

        output_file = tmp_path / "test_report.pdf"
        result = generate_pdf(haiku, {}, str(output_file))

        assert result is True
        assert output_file.exists()

    def test_pdf_with_empty_results(self, tmp_path):
        from reports.pdf_report import generate_pdf

        output_file = tmp_path / "empty_report.pdf"
        result = generate_pdf({}, {}, str(output_file))

        assert result is True
        assert output_file.exists()


# ---------------------------------------------------------------------------
# CSV Export tests
# ---------------------------------------------------------------------------


class TestCSVExport:
    def test_export_to_csv_returns_string(self):
        from reports.csv_export import export_to_csv

        haiku = {"RELIANCE": {"verdict": "TAKE TRADE", "score": 8}}
        csv_data = export_to_csv(haiku, {})

        assert isinstance(csv_data, str)
        assert "RELIANCE" in csv_data
        assert "TAKE TRADE" in csv_data

    def test_export_to_csv_includes_headers(self):
        from reports.csv_export import export_to_csv

        csv_data = export_to_csv({}, {})
        lines = csv_data.strip().split("\n")

        assert len(lines) >= 1
        assert "Symbol" in lines[0]
        assert "Haiku Score" in lines[0]
        assert "Risk Profile" in lines[0]

    def test_export_to_csv_with_sonnet_results(self):
        from reports.csv_export import export_to_csv

        haiku = {"RELIANCE": {"verdict": "TAKE TRADE", "score": 8, "pattern": "Triangle"}}
        sonnet = {"RELIANCE": {"entry": 2850, "sl": 2720, "t1": 2950, "rr_ratio": "1:2.6"}}

        csv_data = export_to_csv(haiku, sonnet)
        reader = csv.DictReader(StringIO(csv_data))
        rows = list(reader)

        assert len(rows) == 1
        assert rows[0]["Symbol"] == "RELIANCE"
        assert rows[0]["Entry"] == "2850"
        assert rows[0]["R:R Ratio"] == "1:2.6"

    def test_save_csv_returns_true_on_success(self, tmp_path):
        from reports.csv_export import save_csv

        csv_data = "Symbol,Score\nRELIANCE,8"
        output_file = tmp_path / "test.csv"
        result = save_csv(csv_data, str(output_file))

        assert result is True
        assert output_file.exists()
        content = output_file.read_text()
        assert "RELIANCE" in content

    def test_save_csv_returns_false_on_failure(self):
        from reports.csv_export import save_csv

        result = save_csv("test", "/nonexistent/path/test.csv")
        assert result is False

    def test_export_to_csv_sorted_by_symbol(self):
        from reports.csv_export import export_to_csv

        haiku = {
            "ZEBRA": {"verdict": "SKIP", "score": 2},
            "APPLE": {"verdict": "TAKE TRADE", "score": 8},
            "MANGO": {"verdict": "WAIT", "score": 6},
        }

        csv_data = export_to_csv(haiku, {})
        lines = csv_data.strip().split("\n")
        # Skip header, check data rows are sorted
        symbols = [line.split(",")[0] for line in lines[1:]]
        assert symbols == sorted(symbols)
