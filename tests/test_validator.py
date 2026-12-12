"""Tests for dartfx.cdif.validator."""

from __future__ import annotations

from dartfx.cdif import validate_cdif
from dartfx.utils.validation import ValidationReport


def test_validate_cdif_minimal_jsonld() -> None:
    payload = {
        "@context": {"schema": "https://schema.org/"},
        "@id": "https://example.org/ds/1",
        "@type": "schema:Dataset",
        "schema:name": "Sample CDIF Dataset",
        "schema:description": "A test dataset.",
        "schema:license": "https://spdx.org/licenses/CC-BY-4.0",
    }
    report = validate_cdif(payload, profile="discovery")
    assert isinstance(report, ValidationReport)
    assert report.spec == "cdif@2.0"
    assert report.summary.score is not None
    assert "Validation Report" in report.to_markdown()


def test_validate_cdif_missing_type_fails_schema() -> None:
    report = validate_cdif({"@context": {"schema": "https://schema.org/"}})
    assert report.summary.valid is False
    assert any(i.code == "cdif.missing_type" for i in report.issues)
