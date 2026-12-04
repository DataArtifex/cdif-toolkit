"""Tests for shared CDIF serialization and DDI-Codebook -> CDIF 2.0 converter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dartfx.cdif import (
    CDIF_CORE_PROFILE_URI,
    CDIF_DATA_DESCRIPTION_PROFILE_URI,
    CDIF_DISCOVERY_PROFILE_URI,
    DdiCodebookCdifConverter,
    serialize_cdif,
)
from dartfx.ddi.ddicodebook import loadxml

AFG_XML_PATH = Path(__file__).parents[2] / "ddi-toolkit" / "tests" / "data" / "codebook" / "AFG_2021_WBCS_v01_M.xml"


def test_afg_xml_to_cdif_discovery_and_data_description() -> None:
    cb = loadxml(str(AFG_XML_PATH))
    converter = DdiCodebookCdifConverter()

    disc = converter.build_discovery(cb, max_variables=10)
    assert isinstance(disc.variable_measured, list)
    assert len(disc.variable_measured) == 10
    assert converter.last_allocation_stats["truncated"] is True
    jsonld = json.loads(serialize_cdif(disc, flavor="json-ld"))
    assert jsonld["schema:name"] == "World Bank Group Country Survey 2021"

    dd = converter.build_data_description(cb, include_stats=True, include_codes=True, max_codes=5, max_variables=5)
    assert isinstance(dd.variable_measured, list)
    assert len(dd.variable_measured) == 5
    ttl = serialize_cdif(dd, flavor="ttl")
    assert "World Bank Group Country Survey 2021" in ttl

    combined = converter.build_combined(cb, max_variables=5)
    conforms = [ref.id for ref in combined.subject_of.conforms_to]  # type: ignore[union-attr]
    assert CDIF_CORE_PROFILE_URI in conforms
    assert CDIF_DISCOVERY_PROFILE_URI in conforms
    assert CDIF_DATA_DESCRIPTION_PROFILE_URI in conforms


def test_non_tabular_fallback_and_422_error() -> None:
    meta_no_vars = {
        "id": "DOC_001",
        "title": "Statistical Yearbook PDF",
        "abstract": "Annual report without microdata variables.",
        "landing_page": "https://nada.example.org/index.php/catalog/99",
        "date_modified": "2025-07-01",
        "variables": [],
        "files": [],
    }
    converter = DdiCodebookCdifConverter()

    combined = converter.build_combined(meta_no_vars)
    conforms = [ref.id for ref in combined.subject_of.conforms_to]  # type: ignore[union-attr]
    assert CDIF_DISCOVERY_PROFILE_URI in conforms
    assert CDIF_DATA_DESCRIPTION_PROFILE_URI not in conforms

    with pytest.raises(ValueError, match="requires variable-level metadata"):
        converter.build_data_description(meta_no_vars)
