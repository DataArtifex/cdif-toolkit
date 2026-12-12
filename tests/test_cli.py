"""Tests for the Typer CLI."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from dartfx.cdif import CdifCoreDataset
from dartfx.cdif.cli import app
from dartfx.cdif.codegen import resolve_cdif_root
from dartfx.cdif.models.common import CatalogRecord, ObjectReference

runner = CliRunner()


def test_cli_profiles() -> None:
    result = runner.invoke(app, ["profiles"])
    assert result.exit_code == 0
    assert "core: CdifCoreDataset" in result.stdout
    assert "complete: CdifCompleteDataset" in result.stdout


def test_cli_validate_success_and_failure(tmp_path: Path) -> None:
    valid_ds = CdifCoreDataset(
        id="https://example.org/ds/1",
        name="Valid Dataset",
        identifier="doi:10.1234/valid",
        date_modified="2026-11-16",
        license=["https://creativecommons.org/licenses/by/4.0/"],
        url="https://example.org/ds/1",
        subject_of=CatalogRecord(
            id="https://example.org/cat/1",
            conforms_to=[ObjectReference(id="https://w3id.org/cdif/core/1.1")],
        ),
        jsonld_context=CdifCoreDataset.default_jsonld_context(),
    )
    valid_file = tmp_path / "valid.jsonld"
    valid_file.write_text(valid_ds.to_jsonld(), encoding="utf-8")

    ok = runner.invoke(app, ["validate", str(valid_file)])
    assert ok.exit_code == 0
    assert "# Validation Report:" in ok.stdout
    assert "**Schema Valid (Level 1):** `Yes`" in ok.stdout
    assert "**Profile Conforms (Level 2):** `Yes`" in ok.stdout

    invalid_file = tmp_path / "invalid.jsonld"
    invalid_file.write_text('{"@id": "urn:ex:2", "@type": ["schema:Dataset"]}', encoding="utf-8")
    bad = runner.invoke(app, ["validate", str(invalid_file)])
    assert bad.exit_code == 1
    assert "cdif.conformance_required" in bad.stdout


def test_cli_codegen(tmp_path: Path) -> None:
    root = resolve_cdif_root()
    if not (root / "profile-core/cdifCoreStructuredSchema.json").is_file():
        return
    result = runner.invoke(app, ["codegen", "--cdif-root", str(root), "--output-dir", str(tmp_path)])
    assert result.exit_code == 0
    assert "Generated 12 files:" in result.stdout
