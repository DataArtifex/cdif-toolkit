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
from dartfx.ddi.ddicodebook import loadxml, loadxmlstring

AFG_XML_PATH = Path(__file__).parents[2] / "ddi-toolkit" / "tests" / "data" / "codebook" / "AFG_2021_WBCS_v01_M.xml"

SAMPLE_AFG_XML = """<?xml version="1.0" encoding="UTF-8"?>
<codeBook version="2.5" ID="AFG_2021_WBCS_v01_M" xml:lang="en" xmlns="ddi:codebook:2_5">
  <stdyDscr>
    <citation>
      <titlStmt><titl>World Bank Group Country Survey 2021</titl><IDNo agency="doi">10.48529/afg-2021</IDNo></titlStmt>
      <distStmt><distDate date="2021-05-27">2021-05-27</distDate></distStmt>
    </citation>
    <stdyInfo>
      <abstract>Afghanistan country survey sample metadata.</abstract>
      <sumDscr><nation abbr="AFG">Afghanistan</nation></sumDscr>
    </stdyInfo>
  </stdyDscr>
  <fileDscr ID="F1"><fileTxt><fileName>afg_2021.csv</fileName></fileTxt></fileDscr>
  <dataDscr>
    <var ID="V1" name="v1" files="F1" dcml="0">
      <labl>Var 1</labl><varFormat type="numeric"/><sumStat type="mean">1.5</sumStat>
    </var>
    <var ID="V2" name="v2" files="F1"><labl>Var 2</labl><catgry><catValu>1</catValu><labl>Yes</labl></catgry></var>
    <var ID="V3" name="v3" files="F1"><labl>Var 3</labl><varFormat type="character"/></var>
    <var ID="V4" name="v4" files="F1"><labl>Var 4</labl><varFormat type="numeric"/></var>
    <var ID="V5" name="v5" files="F1"><labl>Var 5</labl><varFormat type="numeric"/></var>
    <var ID="V6" name="v6" files="F1"><labl>Var 6</labl><varFormat type="numeric"/></var>
    <var ID="V7" name="v7" files="F1"><labl>Var 7</labl><varFormat type="numeric"/></var>
    <var ID="V8" name="v8" files="F1"><labl>Var 8</labl><varFormat type="numeric"/></var>
    <var ID="V9" name="v9" files="F1"><labl>Var 9</labl><varFormat type="numeric"/></var>
    <var ID="V10" name="v10" files="F1"><labl>Var 10</labl><varFormat type="numeric"/></var>
    <var ID="V11" name="v11" files="F1"><labl>Var 11</labl><varFormat type="numeric"/></var>
    <var ID="V12" name="v12" files="F1"><labl>Var 12</labl><varFormat type="numeric"/></var>
  </dataDscr>
</codeBook>
"""


def test_afg_xml_to_cdif_discovery_and_data_description() -> None:
    cb = loadxml(str(AFG_XML_PATH)) if AFG_XML_PATH.exists() else loadxmlstring(SAMPLE_AFG_XML)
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
