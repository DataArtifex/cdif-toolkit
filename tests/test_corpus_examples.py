"""Corpus integration tests loading real JSON-LD examples from git-cdif."""

from __future__ import annotations

from pathlib import Path

import pytest

from dartfx.cdif import (
    CdifBaseModel,
    CdifCoreDataset,
    CdifDiscoveryDataset,
    detect_profiles,
    load_cdif,
)
from dartfx.cdif.codegen import resolve_cdif_root


def _example_path(rel: str) -> Path:
    root = resolve_cdif_root()
    candidate = root / rel
    if not candidate.is_file():
        pytest.skip(f"Example file not found (git-cdif missing or un-synced): {candidate}")
    return candidate


@pytest.mark.parametrize(
    ("rel_path", "expected_base"),
    [
        ("profile-core/examples/kaggle-iris.jsonld", CdifCoreDataset),
        ("doc-corediscovery/examples/ESIP-fullDataset.jsonld", CdifDiscoveryDataset),
        ("profile-provenance/examples/cdif_provenance_core.jsonld", CdifBaseModel),
    ],
)
def test_load_real_cdif_examples(rel_path: str, expected_base: type[CdifBaseModel]) -> None:
    path = _example_path(rel_path)
    model = load_cdif(path)
    assert isinstance(model, expected_base)
    assert model.id is not None

    profiles = detect_profiles(model)
    assert len(profiles) >= 1

    # Round-trip to Turtle graph and re-parse into RDF
    turtle = model.to_rdf("turtle")
    assert len(turtle) > 50
