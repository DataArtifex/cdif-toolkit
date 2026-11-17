"""Tests for generated CDIF Pydantic + RDF profile models."""

from __future__ import annotations

import pytest
from rdflib import RDF, Graph

from dartfx.cdif import (
    CdifActivityType,
    CdifCodelist,
    CdifCodelistConcept,
    CdifCompleteDataset,
    CdifCoreDataset,
    CdifDataDescriptionDataset,
    CdifDiscoveryDataset,
    CdifManifestDataset,
    CdifProvenanceDataset,
    XsdDataType,
    detect_profiles,
    get_profile,
    load_cdif,
)
from dartfx.cdif.models.common import (
    CatalogRecord,
    CdifInstanceVariable,
    CdifProvActivity,
    DataDownload,
    Identifier,
    ManifestPart,
    ObjectReference,
    Person,
)
from dartfx.cdif.namespaces import CDIF, PROV, SCHEMA, SKOS


def _sample_catalog_record(conforms_to_uri: str) -> CatalogRecord:
    return CatalogRecord(
        id="https://example.org/record/1",
        additional_type=[ObjectReference(id="dcat:CatalogRecord")],
        conforms_to=[ObjectReference(id=conforms_to_uri)],
    )


def test_core_dataset_jsonld_and_rdf_roundtrip() -> None:
    ds = CdifCoreDataset(
        id="https://example.org/dataset/1",
        name="Ocean Temperature Observations",
        description="Hourly ocean surface temperature readings.",
        identifier=Identifier(
            property_id="https://registry.identifiers.org/registry/doi",
            value="10.1234/example",
        ),
        date_modified="2026-10-15",
        license=["https://creativecommons.org/licenses/by/4.0/"],
        url="https://example.org/dataset/1/landing",
        creator=[Person(name="Ada Lovelace")],
        subject_of=_sample_catalog_record("https://w3id.org/cdif/core/1.1"),
        jsonld_context=CdifCoreDataset.default_jsonld_context(),
    )

    assert ds.validate_conformance() == []

    # JSON-LD alias serialization & deserialization
    jsonld_dict = ds.to_jsonld_dict(include_context=True)
    assert jsonld_dict["@id"] == "https://example.org/dataset/1"
    assert jsonld_dict["schema:name"] == "Ocean Temperature Observations"
    assert "schema:Dataset" in jsonld_dict["@type"]

    restored_jsonld = CdifCoreDataset.from_jsonld(ds.to_jsonld())
    assert restored_jsonld.id == ds.id
    assert restored_jsonld.name == ds.name

    # RDF Turtle serialization & deserialization via dartfx-rdf
    turtle = ds.to_rdf("turtle")
    g = Graph()
    g.parse(data=turtle, format="turtle")
    assert (None, RDF.type, SCHEMA.Dataset) in g
    assert (None, SCHEMA.name, None) in g

    restored_rdf = CdifCoreDataset.from_rdf(turtle, format="turtle")
    assert restored_rdf.id == "https://example.org/dataset/1"
    assert restored_rdf.name == "Ocean Temperature Observations"


def test_conformance_validation_checks_required_and_anyof() -> None:
    incomplete = CdifCoreDataset(
        id="https://example.org/dataset/incomplete",
        name="Incomplete Dataset",
    )
    violations = incomplete.validate_conformance()
    assert any("schema:identifier" in v for v in violations)
    assert any("schema:license or schema:conditionsOfAccess" in v for v in violations)
    assert any("schema:url or schema:distribution" in v for v in violations)

    with pytest.raises(ValueError, match="Missing required field"):
        incomplete.validate_conformance(strict=True)


def test_provenance_and_manifest_and_complete_models() -> None:
    activity = CdifProvActivity(
        id="https://example.org/activity/1",
        name="GC-MS Calibration",
        additional_type=[str(CdifActivityType.CALIBRATION)],
    )
    prov_ds = CdifProvenanceDataset(
        id="https://example.org/dataset/prov",
        name="Calibrated Spectra",
        identifier="urn:example:prov",
        date_modified="2026-11-10",
        conditions_of_access=["Public access"],
        distribution=[DataDownload(content_url="https://example.org/data.csv", encoding_format=["text/csv"])],
        was_generated_by=[activity],
        subject_of=_sample_catalog_record("https://w3id.org/cdif/provenance/1.1"),
        jsonld_context=CdifProvenanceDataset.default_jsonld_context(),
    )
    assert prov_ds.validate_conformance() == []

    turtle = prov_ds.to_rdf("turtle")
    g = Graph()
    g.parse(data=turtle, format="turtle")
    assert (None, PROV.wasGeneratedBy, None) in g
    assert (None, RDF.type, PROV.Activity) in g
    assert (None, RDF.type, SCHEMA.Action) in g

    manifest_ds = CdifManifestDataset(
        id="https://example.org/dataset/manifest",
        name="Package Dataset",
        identifier="urn:example:manifest",
        date_modified="2026-11-10",
        license=["MIT"],
        url="https://example.org/package",
        has_part=[ManifestPart(id="https://example.org/part/1", name="Data CSV", encoding_format=["text/csv"])],
        subject_of=_sample_catalog_record("https://w3id.org/cdif/manifest/1.1"),
        jsonld_context=CdifManifestDataset.default_jsonld_context(),
    )
    assert manifest_ds.validate_conformance() == []

    complete_ds = CdifCompleteDataset(
        id="https://example.org/dataset/complete",
        name="Full CDIF Dataset",
        identifier="urn:example:complete",
        date_modified="2026-11-14",
        license=["CC-BY-4.0"],
        url="https://example.org/complete",
        variable_measured=[
            CdifInstanceVariable(
                id="https://example.org/var/temp",
                name="temperature",
                intended_data_type=[XsdDataType.FLOAT],
            )
        ],
        was_generated_by=[activity],
        has_part=[ManifestPart(id="https://example.org/part/2", name="Codebook")],
        subject_of=_sample_catalog_record(
            "https://w3id.org/cdif/bbr/metadata/profiles/cdifCompositeProfile/cdifComplete"
        ),
        jsonld_context=CdifCompleteDataset.default_jsonld_context(),
    )
    assert complete_ds.validate_conformance() == []
    detected = detect_profiles(complete_ds)
    assert "complete" in [p.key for p in detected]


def test_discovery_data_description_and_codelist_models() -> None:
    disc = CdifDiscoveryDataset(
        id="https://example.org/dataset/disc",
        name="Discovery Dataset",
        identifier="urn:example:disc",
        date_modified="2026-10-01",
        license=["CC0-1.0"],
        url="https://example.org/disc",
        measurement_technique=["Spectroscopy"],
        subject_of=_sample_catalog_record("https://w3id.org/cdif/discovery/1.1"),
        jsonld_context=CdifDiscoveryDataset.default_jsonld_context(),
    )
    assert disc.validate_conformance() == []
    loaded = load_cdif(disc.to_jsonld())
    assert isinstance(loaded, CdifDiscoveryDataset)

    dd = CdifDataDescriptionDataset(
        id="https://example.org/dataset/dd",
        name="Tabular Dataset",
        identifier="urn:example:dd",
        date_modified="2026-10-01",
        license=["CC0-1.0"],
        url="https://example.org/dd",
        variable_measured=[CdifInstanceVariable(name="salinity", intended_data_type=[XsdDataType.DOUBLE])],
        subject_of=_sample_catalog_record("https://w3id.org/cdif/data_description/1.1"),
        jsonld_context=CdifDataDescriptionDataset.default_jsonld_context(),
    )
    assert dd.validate_conformance() == []
    assert CDIF is not None

    cl = CdifCodelist(
        id="https://example.org/codelist/1",
        identifier="urn:example:cl",
        date_modified="2026-10-01",
        pref_label="Sample Codelist",
        has_top_concept=[
            CdifCodelistConcept(
                id="https://example.org/codelist/1/a",
                pref_label="Concept A",
                notation="A",
            )
        ],
    )
    assert cl.validate_conformance() == []
    cl_turtle = cl.to_rdf("turtle")
    g = Graph()
    g.parse(data=cl_turtle, format="turtle")
    assert (None, RDF.type, SKOS.ConceptScheme) in g
    restored_cl = CdifCodelist.from_rdf(cl_turtle, format="turtle")
    assert restored_cl.pref_label == "Sample Codelist"


def test_registry_lookup() -> None:
    assert get_profile("core").model_class is CdifCoreDataset
    assert get_profile("https://w3id.org/cdif/discovery/1.0").model_class is CdifDiscoveryDataset
    assert get_profile("datadescription").model_class is CdifDataDescriptionDataset
    assert get_profile("data_structure").model_class is None
