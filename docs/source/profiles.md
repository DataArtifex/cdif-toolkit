# CDIF Profiles Catalog

The Cross-Domain Interoperability Framework defines modular metadata profiles designed to address specific aspects of the research data lifecycle. `dartfx-cdif` provides specialized Pydantic v2 models for all **8 official CDIF profiles**.

---

## Profile Summary

| Profile Key | Root Model Class | Conformance URI | Primary Purpose |
| :--- | :--- | :--- | :--- |
| **`core`** | `CdifCoreDataset` | `https://w3id.org/cdif/core/1.1` | Baseline metadata: identity, creators, dates, licenses. |
| **`discovery`** | `CdifDiscoveryDataset` | `https://w3id.org/cdif/discovery/1.0` | Enhanced findability: spatial, temporal, keywords, distributions. |
| **`datadescription`** | `CdifDataDescriptionDataset` | `https://w3id.org/cdif/datadescription/1.0` | Detailed variable semantics, measurement units, statistics. |
| **`datastructure`** | `CdifDataStructureDataset` | `https://w3id.org/cdif/datastructure/1.0` | Structural record layouts, tabular arrays, DDI-CDI models. |
| **`provenance`** | `CdifProvenanceDataset` | `https://w3id.org/cdif/provenance/1.0` | W3C PROV-O activities, entity derivations, agent roles. |
| **`manifest`** | `CdifManifestDataset` | `https://w3id.org/cdif/manifest/1.0` | Distribution manifests, file hierarchies, checksums. |
| **`codelist`** | `CdifCodelist` | `https://w3id.org/cdif/codelist/1.0` | SKOS concept schemes, controlled vocabularies, code values. |
| **`complete`** | `CdifCompleteDataset` | `https://w3id.org/cdif/complete/1.0` | Composite dataset combining all profile capabilities. |

---

## 1. Core Profile (`profile-core`)

The **Core Profile** represents the minimum mandatory metadata required for any dataset to be interoperable across repositories.

* **Class**: `CdifCoreDataset`
* **RDF Type**: `schema:Dataset`
* **Canonical URI**: `https://w3id.org/cdif/core/1.1`

### Key Requirements
* **Identity**: At least one persistent identifier (`schema:identifier`, e.g. DOI, Handle).
* **Naming**: Dataset name (`schema:name`) and description (`schema:description`).
* **Attribution**: At least one author/creator (`schema:creator`).
* **Access/License**: Must declare either `schema:license` or `schema:conditionsOfAccess`.
* **Provenance Record**: Must point to a catalog record via `schema:subjectOf` conforming to CDIF Core.

### Example Usage
```python
from dartfx.cdif.models.profiles.core import CdifCoreDataset
from dartfx.cdif.models.common import Identifier, Person, CatalogRecord, ObjectReference

dataset = CdifCoreDataset(
    id="https://doi.org/10.5281/zenodo.123456",
    name="Atmospheric Methane Concentrations",
    description="Time-series monitoring data of atmospheric CH4 levels.",
    identifier=Identifier(
        property_id="https://registry.identifiers.org/registry/doi",
        value="10.5281/zenodo.123456"
    ),
    license=["https://creativecommons.org/publicdomain/zero/1.0/"],
    creator=[Person(name="Dr. Alex Rivera")],
    date_modified="2026-01-15",
    subject_of=CatalogRecord(
        id="https://doi.org/10.5281/zenodo.123456/record",
        additional_type=[ObjectReference(id="dcat:CatalogRecord")],
        conforms_to=[ObjectReference(id="https://w3id.org/cdif/core/1.1")],
    )
)

report = dataset.validate_conformance()
assert report.is_valid
```

---

## 2. Discovery Profile (`profile-discovery`)

The **Discovery Profile** enhances search and indexing across multi-domain aggregators and catalogs.

* **Class**: `CdifDiscoveryDataset` (and mixin `CdifDiscoveryMixin`)
* **RDF Type**: `schema:Dataset`
* **Canonical URI**: `https://w3id.org/cdif/discovery/1.0`

### Key Extensions
* **Geospatial Extents**: `spatial_coverage` (`schema:spatialCoverage`) with GeoSPARQL coordinates and bounding boxes.
* **Temporal Extents**: `temporal_coverage` (`schema:temporalCoverage`) supporting ISO 8601 intervals.
* **Keywords & Subjects**: `keywords` (`schema:keywords`) using free-text or `DefinedTerm` pointers.
* **Distributions & APIs**: `distribution` (`schema:distribution`) pointing to downloadable files or OpenAPI services.

### Example Usage
```python
from dartfx.cdif.models.profiles.discovery import CdifDiscoveryDataset
from dartfx.cdif.models.common import DataDownload, SpatialCoverage, GeoShape

discovery_ds = CdifDiscoveryDataset(
    id="https://example.org/earth/temp-grid",
    name="Global Sea Surface Temperature Grids",
    description="Monthly satellite-derived SST grids at 0.25-degree resolution.",
    keywords=["sea surface temperature", "oceanography", "satellite remote sensing"],
    temporal_coverage="2020-01-01/2025-12-31",
    distribution=[
        DataDownload(
            name="SST NetCDF Data",
            content_url="https://example.org/files/sst_2020_2025.nc",
            encoding_format="application/x-netcdf"
        )
    ]
)
```

---

## 3. Data Description Profile (`profile-datadescription`)

The **Data Description Profile** documents the measured scientific variables, their physical units, observation parameters, and statistical summaries.

* **Class**: `CdifDataDescriptionDataset` (and mixin `CdifDataDescriptionMixin`)
* **RDF Type**: `schema:Dataset`
* **Canonical URI**: `https://w3id.org/cdif/datadescription/1.0`

### Key Extensions
* **Measured Variables**: `variable_measured` (`schema:variableMeasured`) providing detailed property values, units of measure, and data types.
* **Measurement Units**: Pointers to UCUM, QUDT, or SI unit ontologies via `unit_code` or `unit_text`.
* **Value Statistics**: Minimum, maximum, mean, and missing value definitions.

### Example Usage
```python
from dartfx.cdif.models.profiles.datadescription import CdifDataDescriptionDataset
from dartfx.cdif.models.common import VariableMeasured

data_desc = CdifDataDescriptionDataset(
    id="https://example.org/sensor/station-42",
    name="Station 42 Soil Moisture Observations",
    description="Volumetric soil water content sensors at 10cm depth.",
    variable_measured=[
        VariableMeasured(
            name="Soil Moisture",
            description="Volumetric soil water fraction",
            unit_text="m3/m3",
            property_id="https://vocab.nerc.ac.uk/collection/P07/current/CFSN0333/"
        )
    ]
)
```

---

## 4. Data Structure Profile (`profile-datastructure`)

The **Data Structure Profile** bridges CDIF with **DDI-CDI (Cross-Domain Integration)** to model complex multi-dimensional, tabular, and event-based data structures.

* **Class**: `CdifDataStructureDataset`
* **RDF Type**: `schema:Dataset`
* **Canonical URI**: `https://w3id.org/cdif/datastructure/1.0`

### Key Extensions
* **Logical Records**: Record layouts and schema definitions.
* **Components**: Distinguishes **Identifier Components**, **Measure Components**, and **Attribute Components**.
* **Dimensions**: Ordered coordinate dimensions for multi-dimensional data cubes.

---

## 5. Provenance Profile (`profile-provenance`)

The **Provenance Profile** integrates **W3C PROV-O** and statistical lifecycle models (such as **GSBPM**) to trace how data was gathered, cleaned, transformed, or derived.

* **Class**: `CdifProvenanceDataset` (and mixin `CdifProvenanceMixin`)
* **RDF Type**: `schema:Dataset`
* **Canonical URI**: `https://w3id.org/cdif/provenance/1.0`

### Key Extensions
* **Activities**: `prov:wasGeneratedBy`, `prov:used`, and activity descriptions.
* **Activity Types**: Standard classification using `CdifActivityType` (e.g. `DataCollection`, `DataProcessing`).
* **Agents & Roles**: Organizations or individuals acting as processors, analysts, or custodians.

### Example Usage
```python
from dartfx.cdif.models.profiles.provenance import CdifProvenanceDataset
from dartfx.cdif.models.common import CdifProvActivity, ObjectReference
from dartfx.cdif.models.vocabularies import CdifActivityType

prov_ds = CdifProvenanceDataset(
    id="https://example.org/clean-dataset",
    name="Quality-Controlled Climate Records",
    description="Filtered and outlier-removed temperature series.",
    was_generated_by=CdifProvActivity(
        id="https://example.org/activities/qa-pipeline-v2",
        name="Automated QA Pipeline",
        activity_type=CdifActivityType.DATA_PROCESSING,
        used=[ObjectReference(id="https://example.org/raw-readings")]
    )
)
```

---

## 6. Manifest Profile (`profile-manifest`)

The **Manifest Profile** provides packaging, inventory, and integrity verification for complex multi-file distributions.

* **Class**: `CdifManifestDataset` (and mixin `CdifManifestMixin`)
* **RDF Type**: `schema:Dataset`
* **Canonical URI**: `https://w3id.org/cdif/manifest/1.0`

### Key Extensions
* **Resource Specifications**: Itemized listings of files within an archive.
* **Cryptographic Checksums**: SHA-256 or MD5 hashes via `spdx:checksum`.
* **Byte Sizes & Formats**: Precise media types and storage volumes.

---

## 7. Code List Profile (`profile-codelist`)

The **Code List Profile** provides formal definitions for controlled vocabularies and categorical code lists using **SKOS (Simple Knowledge Organization System)**.

* **Class**: `CdifCodelist`
* **RDF Type**: `skos:ConceptScheme`
* **Canonical URI**: `https://w3id.org/cdif/codelist/1.0`

### Key Extensions
* **Concept Schemes**: Vocabulary title, creator, and version.
* **Concepts**: Individual `CdifCodelistConcept` nodes (`skos:Concept`) with `pref_label`, `notation`, and `definition`.

### Example Usage
```python
from dartfx.cdif.models.profiles.codelist import CdifCodelist, CdifCodelistConcept

voc = CdifCodelist(
    id="https://example.org/vocabs/soil-drainage",
    pref_label="Soil Drainage Classes",
    definition="Classification of agricultural soil drainage characteristics.",
    concepts=[
        CdifCodelistConcept(
            id="https://example.org/vocabs/soil-drainage/well",
            pref_label="Well Drained",
            notation="WD",
            definition="Water is removed from the soil readily but not rapidly."
        ),
        CdifCodelistConcept(
            id="https://example.org/vocabs/soil-drainage/poor",
            pref_label="Poorly Drained",
            notation="PD",
            definition="Water is removed so slowly that the soil remains wet for large periods."
        )
    ]
)
```

---

## 8. Complete Composite Profile (`profile-complete`)

The **Complete Profile** integrates all mixins into a single holistic model (`CdifCompleteDataset`), enabling seamless multi-profile data modeling where a dataset requires discovery extents, variable descriptions, provenance workflows, and manifests simultaneously.

* **Class**: `CdifCompleteDataset`
* **RDF Type**: `schema:Dataset`
* **Canonical URI**: `https://w3id.org/cdif/complete/1.0`
