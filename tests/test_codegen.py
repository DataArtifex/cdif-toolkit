"""Tests for the CDIF-to-Pydantic RDF model code generator."""

from __future__ import annotations

from pathlib import Path

import pytest

from dartfx.cdif.codegen import generate_all, load_artifacts, resolve_cdif_root, resolve_modules


def _require_cdif_root() -> Path:
    root = resolve_cdif_root()
    if not (root / "profile-core/cdifCoreStructuredSchema.json").is_file():
        pytest.skip(f"git-cdif repository checkout not available at {root}")
    return root


def test_load_and_resolve_artifacts() -> None:
    cdif_root = _require_cdif_root()
    artifacts = load_artifacts(cdif_root)

    assert "schema" in artifacts.context
    assert "core" in artifacts.schemas
    assert "complete" in artifacts.schemas
    assert len(artifacts.provenance_activities) > 0

    modules = resolve_modules(artifacts)
    rel_paths = {m.rel_path for m in modules}
    assert {
        "vocabularies.py",
        "common.py",
        "profiles/core.py",
        "profiles/discovery.py",
        "profiles/datadescription.py",
        "profiles/datastructure.py",
        "profiles/provenance.py",
        "profiles/manifest.py",
        "profiles/codelist.py",
        "profiles/complete.py",
    } <= rel_paths


def test_generate_all_to_tmp_dir(tmp_path: Path) -> None:
    cdif_root = _require_cdif_root()
    written = generate_all(cdif_root=cdif_root, output_dir=tmp_path)

    assert len(written) == 12
    assert all(p.is_file() for p in written)
    # Deterministic second run produces identical contents
    first_pass = {p.name: p.read_text(encoding="utf-8") for p in written}
    generate_all(cdif_root=cdif_root, output_dir=tmp_path)
    second_pass = {p.name: p.read_text(encoding="utf-8") for p in written}
    assert first_pass == second_pass


def test_codegen_preserves_xsd_datatype_and_allof_ref_fields() -> None:
    cdif_root = _require_cdif_root()
    artifacts = load_artifacts(cdif_root)
    modules = {m.rel_path: m for m in resolve_modules(artifacts)}

    vocab_enums = {e.name: e for e in modules["vocabularies.py"].enums}
    assert "XsdDataType" in vocab_enums

    common_classes = {c.name: c for c in modules["common.py"].classes}
    for comp_name in ("AttributeComponent", "MeasureComponent"):
        field_names = {f.python_name for f in common_classes[comp_name].fields}
        assert {"identifier", "is_defined_by_variable", "semantic"} <= field_names
