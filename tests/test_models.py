"""Tests for generated CDIF Pydantic + RDF profile models."""

from __future__ import annotations

import pytest
from rdflib import DCTERMS, RDF, BNode, Graph, Literal, URIRef
from rdflib.collection import Collection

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
    AttributeComponent,
    CatalogRecord,
    CdifInstanceVariable,
    CdifProvActivity,
    Concept,
    DataDownload,
    DataStructure,
    DefinedTerm,
    Identifier,
    ManifestPart,
    MeasureComponent,
    ObjectReference,
    Organization,
    Person,
    Role,
    WebAPI,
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


def test_union_discrimination_organization_and_blank_node_rdf() -> None:
    """Regression test for issue #1: Organization in agent unions and blank-node RDF serialization."""
    ctx = {
        "schema": "http://schema.org/",
        "dcterms": "http://purl.org/dc/terms/",
        "prov": "http://www.w3.org/ns/prov#",
    }
    base = {
        "@context": ctx,
        "@id": "https://example.org/ds/1",
        "@type": ["schema:Dataset"],
        "schema:name": "x",
    }
    m = CdifCoreDataset.from_jsonld(
        {
            **base,
            "schema:publisher": {"@type": "schema:Organization", "schema:name": "Example Org"},
        }
    )
    assert isinstance(m.publisher, Organization)
    assert m.publisher.name == "Example Org"

    # RDF serialization uses schema:Organization and a deterministic blank node (no urn:uuid)
    ttl1 = m.to_rdf("turtle")
    ttl2 = m.to_rdf("turtle")
    assert ttl1 == ttl2
    assert "urn:uuid:" not in ttl1

    g = Graph()
    g.parse(data=ttl1, format="turtle")
    pub_nodes = list(g.objects(None, SCHEMA.publisher))
    assert len(pub_nodes) == 1
    assert isinstance(pub_nodes[0], BNode)
    assert (pub_nodes[0], RDF.type, SCHEMA.Organization) in g
    assert (pub_nodes[0], RDF.type, SCHEMA.Person) not in g

    # Blank-node round-trip from RDF preserves fields and leaves id=None
    restored = CdifCoreDataset.from_rdf(ttl1, format="turtle")
    assert isinstance(restored.publisher, Organization)
    assert restored.publisher.name == "Example Org"
    assert restored.publisher.id is None


def test_union_discrimination_across_typed_nodes() -> None:
    """Typed unions resolve by @type across agents, roles, distributions, terms, and references."""
    payload = {
        "@id": "https://example.org/ds/2",
        "@type": ["schema:Dataset"],
        "schema:name": "Multi-union Dataset",
        "schema:creator": [
            {"@type": "schema:Person", "schema:name": "Ada"},
            {"@type": "schema:Organization", "schema:name": "Org CURIE"},
            {"@type": "https://schema.org/Organization", "schema:name": "Org HTTPS"},
            {"@type": "Organization", "schema:name": "Org Bare"},
            {"@id": "https://example.org/agents/ref1"},
        ],
        "schema:contributor": [
            {
                "@type": "schema:Role",
                "schema:roleName": "curator",
                "schema:contributor": {"@type": "schema:Organization", "schema:name": "Nested Org"},
            }
        ],
        "schema:distribution": [
            {"@type": "schema:WebAPI", "schema:name": "SPARQL Endpoint"},
            {"@type": "schema:DataDownload", "schema:contentUrl": "https://example.org/data.csv"},
            {"@type": "cr:FileObject", "schema:name": "Open-world Fallback"},
        ],
        "schema:keywords": [
            {"@type": "skos:Concept", "skos:prefLabel": "Oceanography"},
            {"@type": "schema:DefinedTerm", "schema:name": "Salinity"},
            "plain keyword",
        ],
    }

    ds = CdifCoreDataset.from_jsonld(payload)
    assert isinstance(ds.creator, list)
    assert isinstance(ds.creator[0], Person)
    assert isinstance(ds.creator[1], Organization)
    assert isinstance(ds.creator[2], Organization)
    assert isinstance(ds.creator[3], Organization)
    assert isinstance(ds.creator[4], ObjectReference)
    assert ds.creator[4].id == "https://example.org/agents/ref1"

    assert isinstance(ds.contributor, list)
    assert isinstance(ds.contributor[0], Role)
    assert isinstance(ds.contributor[0].contributor, Organization)
    assert ds.contributor[0].contributor.name == "Nested Org"

    assert isinstance(ds.distribution, list)
    assert isinstance(ds.distribution[0], WebAPI)
    assert isinstance(ds.distribution[1], DataDownload)
    # Unknown @type falls back gracefully without ValidationError
    assert isinstance(ds.distribution[2], DataDownload)

    assert isinstance(ds.keywords, list)
    assert isinstance(ds.keywords[0], Concept)
    assert isinstance(ds.keywords[1], DefinedTerm)
    assert ds.keywords[2] == "plain keyword"


def test_union_discrimination_specific_component_and_explicit_bnode() -> None:
    """Multi-typed nodes prefer the more specific subclass; explicit _:bnode IDs become BNodes."""
    ds = DataStructure.from_jsonld(
        {
            "@id": "_:ds1",
            "@type": ["cdi:DataStructure"],
            "cdi:has_DataStructureComponent": [
                {"@type": ["cdi:DataStructureComponent", "cdi:MeasureComponent"]},
                {"@type": "cdi:AttributeComponent"},
            ],
        }
    )
    assert isinstance(ds.has_data_structure_component, list)
    assert isinstance(ds.has_data_structure_component[0], MeasureComponent)
    assert isinstance(ds.has_data_structure_component[1], AttributeComponent)

    dd = DataDownload.from_jsonld({"@id": "_:dist1", "@type": ["schema:DataDownload"]})
    g = dd.to_rdf_graph()
    assert (BNode("dist1"), RDF.type, SCHEMA.DataDownload) in g


def test_extra_properties_and_id_references_serialized_to_rdf() -> None:
    """Regression test for issue #2: model_extra properties and @id dicts serialize properly to RDF."""
    ctx = {
        "schema": "http://schema.org/",
        "dcterms": "http://purl.org/dc/terms/",
        "prov": "http://www.w3.org/ns/prov#",
        "ex": "https://example.org/ns/",
    }
    base = {
        "@context": ctx,
        "@id": "https://example.org/ds/1",
        "@type": ["schema:Dataset", "ex:CustomDataset"],
        "schema:name": "x",
    }
    m = CdifCoreDataset.from_jsonld(
        {
            **base,
            "schema:alternateName": "ex",
            "ex:customNote": {"@value": "bonjour", "@language": "fr"},
            "schema:creator": {
                "@list": [
                    {"@type": "schema:Person", "schema:name": "First"},
                    {"@type": "schema:Organization", "schema:name": "Second Org"},
                ]
            },
            "schema:subjectOf": {
                "@id": "https://example.org/rec/1",
                "@type": ["schema:Dataset"],
                "schema:name": "Record for x",
                "schema:dateModified": "2026-01-01",
                "dcterms:conformsTo": [{"@id": "https://w3id.org/cdif/core/1.1"}],
            },
        }
    )

    ttl = m.to_rdf("turtle")
    assert "'@id'" not in ttl

    g = Graph()
    g.parse(data=ttl, format="turtle")

    ds_uri = URIRef("https://example.org/ds/1")
    rec_uri = URIRef("https://example.org/rec/1")
    assert (ds_uri, RDF.type, SCHEMA.Dataset) in g
    assert (ds_uri, RDF.type, URIRef("https://example.org/ns/CustomDataset")) in g
    assert (ds_uri, SCHEMA.alternateName, Literal("ex")) in g
    assert (ds_uri, URIRef("https://example.org/ns/customNote"), Literal("bonjour", lang="fr")) in g
    assert (rec_uri, SCHEMA.name, Literal("Record for x")) in g
    assert (rec_uri, SCHEMA.dateModified, Literal("2026-01-01")) in g
    assert (rec_uri, DCTERMS.conformsTo, URIRef("https://w3id.org/cdif/core/1.1")) in g

    # @list on schema:creator serializes as an RDF Collection preserving order and types
    creator_heads = list(g.objects(ds_uri, SCHEMA.creator))
    assert len(creator_heads) == 1
    members = list(Collection(g, creator_heads[0]))
    assert len(members) == 2
    assert (members[0], RDF.type, SCHEMA.Person) in g
    assert (members[1], RDF.type, SCHEMA.Organization) in g


def test_unresolvable_extra_property_warns_during_rdf_serialization() -> None:
    """Extra properties whose keys cannot be resolved to a URI emit a UserWarning."""
    m = CdifCoreDataset.from_jsonld(
        {
            "@id": "https://example.org/ds/warn",
            "@type": ["schema:Dataset"],
            "schema:name": "Warn Test",
            "unmapped_local_key": "value",
        }
    )
    with pytest.warns(UserWarning, match="unmapped_local_key"):
        m.to_rdf("turtle")


def test_colon_text_stays_literal_in_turtle_serialization() -> None:
    """Regression test for issue #3: plain strings with colons serialize as Literals, not invalid URIRefs."""
    ctx = {
        "schema": "http://schema.org/",
        "dcterms": "http://purl.org/dc/terms/",
        "prov": "http://www.w3.org/ns/prov#",
        "url": {"@id": "schema:url", "@type": "@id"},
    }
    m = CdifCoreDataset.from_jsonld(
        {
            "@context": ctx,
            "@id": "https://example.org/ds/1",
            "@type": ["schema:Dataset"],
            "schema:name": "x",
            "schema:url": "https://example.org/ds/1/landing",
            "schema:conditionsOfAccess": [
                "access: license",
                "dcterms:accessRights: http://purl.org/coar/access_right/c_abf2",
                "pod:accessLevel: public",
                {"@id": "https://example.org/policy/open"},
            ],
        }
    )

    ttl = m.to_rdf("turtle")
    g = Graph()
    g.parse(data=ttl, format="turtle")

    ds_uri = URIRef("https://example.org/ds/1")
    # Plain strings remain RDF Literals even when containing colons
    assert (ds_uri, SCHEMA.conditionsOfAccess, Literal("access: license")) in g
    assert (
        ds_uri,
        SCHEMA.conditionsOfAccess,
        Literal("dcterms:accessRights: http://purl.org/coar/access_right/c_abf2"),
    ) in g
    assert (ds_uri, SCHEMA.conditionsOfAccess, Literal("pod:accessLevel: public")) in g
    # Explicit @id object references remain URIRefs
    assert (ds_uri, SCHEMA.conditionsOfAccess, URIRef("https://example.org/policy/open")) in g
    # Context-declared @type: @id predicates coerce valid IRI strings to URIRefs
    assert (ds_uri, SCHEMA.url, URIRef("https://example.org/ds/1/landing")) in g


def test_declared_profiles_and_2_0_conformance() -> None:
    """Regression tests for issue #4 and CDIF 2.0 profile URI support."""
    # 1. Registry resolves 2.0, 1.1, and 1.0 URIs; model classes default to 2.0
    assert CdifCoreDataset.cdif_profile_uri == "https://w3id.org/cdif/core/2.0"
    for key in ("core", "discovery", "data_description", "provenance", "manifest", "codelist", "complete"):
        assert get_profile(f"https://w3id.org/cdif/{key}/2.0").key == key
        assert get_profile(f"https://w3id.org/cdif/{key}/1.1").key == key
        assert get_profile(f"https://w3id.org/cdif/{key}/1.0").key == key

    base_record = {
        "@context": CdifCoreDataset.default_jsonld_context(),
        "@id": "https://example.org/ds/issue4",
        "@type": ["schema:Dataset"],
        "schema:name": "Issue 4 Dataset",
        "schema:identifier": "doi:10.1234/issue4",
        "schema:dateModified": "2026-11-26",
        "schema:license": ["https://creativecommons.org/licenses/by/4.0/"],
        "schema:url": "https://example.org/ds/issue4/landing",
        "prov:wasGeneratedBy": [{"@type": ["prov:Activity"], "schema:name": "Core activity"}],
    }

    # 2. Record declaring core/1.1 + discovery/1.1 with core prov:wasGeneratedBy stays Discovery
    rec_disc = {
        **base_record,
        "schema:subjectOf": {
            "@id": "https://example.org/rec/disc",
            "@type": ["schema:Dataset"],
            "schema:additionalType": [{"@id": "dcat:CatalogRecord"}],
            "dcterms:conformsTo": [
                {"@id": "https://w3id.org/cdif/core/1.1"},
                {"@id": "https://w3id.org/cdif/discovery/1.1"},
            ],
        },
    }
    m_disc = load_cdif(rec_disc)
    assert type(m_disc) is CdifDiscoveryDataset
    assert [p.key for p in detect_profiles(rec_disc)] == ["core", "discovery"]
    assert m_disc.validate_conformance() == []

    # 3. Record declaring core/2.0 + discovery/2.0 + provenance/2.0 (loaded as CdifCompleteDataset)
    #    must NOT require schema:variableMeasured (which belongs to data_description)
    rec_disc_prov = {
        **base_record,
        "schema:subjectOf": {
            "@id": "https://example.org/rec/dp",
            "@type": ["schema:Dataset"],
            "schema:additionalType": [{"@id": "dcat:CatalogRecord"}],
            "dcterms:conformsTo": [
                {"@id": "https://w3id.org/cdif/core/2.0"},
                {"@id": "https://w3id.org/cdif/discovery/2.0"},
                {"@id": "https://w3id.org/cdif/provenance/2.0"},
            ],
        },
    }
    m_dp = load_cdif(rec_disc_prov)
    assert type(m_dp) is CdifCompleteDataset
    assert [p.key for p in detect_profiles(rec_disc_prov)] == ["core", "discovery", "provenance"]
    assert m_dp.validate_conformance() == []

    # 4. Record declaring data_description/2.0 without schema:variableMeasured DOES report it missing
    rec_dd = {
        **base_record,
        "schema:subjectOf": {
            "@id": "https://example.org/rec/dd",
            "@type": ["schema:Dataset"],
            "schema:additionalType": [{"@id": "dcat:CatalogRecord"}],
            "dcterms:conformsTo": [
                {"@id": "https://w3id.org/cdif/core/2.0"},
                {"@id": "https://w3id.org/cdif/data_description/2.0"},
            ],
        },
    }
    m_dd = load_cdif(rec_dd)
    assert "Missing required field: schema:variableMeasured" in m_dd.validate_conformance()

    # 5. Fallback heuristics (no conformsTo): bare prov:wasGeneratedBy is core; dual-typed + instrument is provenance
    assert [p.key for p in detect_profiles(base_record)] == ["core"]
    with_prov = {
        **base_record,
        "prov:wasGeneratedBy": [
            {
                "@type": ["prov:Activity", "schema:Action"],
                "schema:instrument": {"@type": "schema:Product", "schema:name": "Spectrometer"},
            }
        ],
    }
    assert [p.key for p in detect_profiles(with_prov)] == ["provenance"]


def test_inline_instrument_and_software_in_provenance_activity() -> None:
    """Regression test for issue #5: schema:instrument accepts inline Product, SoftwareApplication, and @id refs."""
    from dartfx.cdif.models.common import InstrumentProduct, SoftwareApplication

    ctx = {"schema": "http://schema.org/", "prov": "http://www.w3.org/ns/prov#"}

    # Exact issue #5 reproducer
    m = load_cdif(
        {
            "@context": ctx,
            "@id": "https://example.org/ds/1",
            "@type": ["schema:Dataset"],
            "schema:name": "x",
            "prov:wasGeneratedBy": [
                {
                    "@type": ["schema:Action", "prov:Activity"],
                    "schema:name": "survey",
                    "schema:instrument": [
                        {"@type": ["schema:Product"], "schema:name": "RV Example"},
                        {
                            "@type": ["schema:SoftwareApplication"],
                            "schema:name": "Acquisition SW",
                            "schema:softwareVersion": "2.1",
                        },
                        {"@id": "https://example.org/inst/1"},
                        {
                            "@type": ["schema:ChemicalSubstance"],
                            "schema:additionalType": ["https://www.wikidata.org/entity/Q2356542"],
                            "schema:name": "NIST SRM 610",
                        },
                    ],
                }
            ],
        }
    )

    assert hasattr(m, "was_generated_by")
    activities = m.was_generated_by  # type: ignore[attr-defined]
    assert isinstance(activities, list)
    assert len(activities) == 1
    instruments = activities[0].instrument
    assert isinstance(instruments, list)
    assert len(instruments) == 4
    assert isinstance(instruments[0], InstrumentProduct)
    assert instruments[0].name == "RV Example"
    assert isinstance(instruments[1], SoftwareApplication)
    assert instruments[1].software_version == "2.1"
    assert isinstance(instruments[2], ObjectReference)
    assert instruments[2].id == "https://example.org/inst/1"
    assert isinstance(instruments[3], (InstrumentProduct, dict))

    ttl = m.to_rdf("turtle")
    g = Graph()
    g.parse(data=ttl, format="turtle")
    assert (None, RDF.type, SCHEMA.Product) in g
    assert (None, SCHEMA.name, Literal("RV Example")) in g
    assert (None, RDF.type, SCHEMA.SoftwareApplication) in g
    assert (None, SCHEMA.instrument, URIRef("https://example.org/inst/1")) in g
    assert (None, RDF.type, SCHEMA.ChemicalSubstance) in g


def test_variable_types_and_place_description() -> None:
    """Verify VariableMeasured/PropertyValue and CdifInstanceVariable @type and Place.description."""
    from dartfx.cdif.models.common import Place, PropertyValue

    pv = PropertyValue(name="temp")
    pv_dict = pv.to_jsonld_dict()
    assert pv_dict["@type"] == ["schema:PropertyValue"]

    iv = CdifInstanceVariable(name="temp", physical_data_type=[XsdDataType.FLOAT])
    iv_dict = iv.to_jsonld_dict()
    assert set(iv_dict["@type"]) == {"schema:PropertyValue", "cdi:InstanceVariable"}

    place = Place(name="New York City, New York, USA", description="portal-level value")
    place_dict = place.to_jsonld_dict()
    assert place_dict["schema:description"] == "portal-level value"

    disc = CdifDiscoveryDataset(
        id="https://example.org/ds/vars",
        name="Vars Dataset",
        identifier="urn:example:vars",
        date_modified="2026-11-28T00:00:00Z",
        license=["CC0-1.0"],
        url="https://example.org/ds/vars",
        spatial_coverage=[place],
        variable_measured=[iv, pv],
        subject_of=_sample_catalog_record("https://w3id.org/cdif/discovery/2.0"),
        jsonld_context=CdifDiscoveryDataset.default_jsonld_context(),
    )
    ttl = disc.to_rdf("turtle")
    restored = CdifDiscoveryDataset.from_rdf(ttl, format="turtle")
    assert restored.spatial_coverage is not None
    restored_place = (
        restored.spatial_coverage[0] if isinstance(restored.spatial_coverage, list) else restored.spatial_coverage
    )
    assert restored_place.description == "portal-level value"
    assert isinstance(restored.variable_measured, list)
    assert len(restored.variable_measured) == 2
    types_seen = {type(v) for v in restored.variable_measured}
    assert types_seen == {CdifInstanceVariable, PropertyValue}
