"""Python toolkit for Cross-Domain Interoperability Framework (CDIF) profiles and metadata."""

from __future__ import annotations

from dartfx.cdif.converters import DdiCodebookCdifConverter
from dartfx.cdif.models import (
    CdifActivityType,
    CdifBaseModel,
    CdifCodelist,
    CdifCodelistConcept,
    CdifCompleteDataset,
    CdifCoreDataset,
    CdifDataDescriptionDataset,
    CdifDataDescriptionMixin,
    CdifDiscoveryDataset,
    CdifDiscoveryMixin,
    CdifManifestDataset,
    CdifManifestMixin,
    CdifProvenanceDataset,
    CdifProvenanceMixin,
    XsdDataType,
)
from dartfx.cdif.registry import (
    DEFAULT_REGISTRY,
    ProfileInfo,
    ProfileRegistry,
    detect_profiles,
    get_profile,
    load_cdif,
)
from dartfx.cdif.serialization import (
    CDIF_COMPLETE_PROFILE_URI,
    CDIF_CORE_PROFILE_URI,
    CDIF_DATA_DESCRIPTION_PROFILE_URI,
    CDIF_DISCOVERY_PROFILE_URI,
    resolve_serialization_flavor,
    serialize_cdif,
    to_jsonld,
    to_rdf_graph,
    typed_model,
)


def hello(name: str = "World") -> str:
    """Return a greeting."""
    return f"Hello, {name}!"


__all__ = [
    "CDIF_COMPLETE_PROFILE_URI",
    "CDIF_CORE_PROFILE_URI",
    "CDIF_DATA_DESCRIPTION_PROFILE_URI",
    "CDIF_DISCOVERY_PROFILE_URI",
    "DEFAULT_REGISTRY",
    "CdifActivityType",
    "CdifBaseModel",
    "CdifCodelist",
    "CdifCodelistConcept",
    "CdifCompleteDataset",
    "CdifCoreDataset",
    "CdifDataDescriptionDataset",
    "CdifDataDescriptionMixin",
    "CdifDiscoveryDataset",
    "CdifDiscoveryMixin",
    "CdifManifestDataset",
    "CdifManifestMixin",
    "CdifProvenanceDataset",
    "CdifProvenanceMixin",
    "DdiCodebookCdifConverter",
    "ProfileInfo",
    "ProfileRegistry",
    "XsdDataType",
    "detect_profiles",
    "get_profile",
    "hello",
    "load_cdif",
    "resolve_serialization_flavor",
    "serialize_cdif",
    "to_jsonld",
    "to_rdf_graph",
    "typed_model",
]
