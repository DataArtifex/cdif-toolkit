"""Python toolkit for Cross-Domain Interoperability Framework (CDIF) profiles and metadata."""

from __future__ import annotations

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


def hello(name: str = "World") -> str:
    """Return a greeting."""
    return f"Hello, {name}!"


__all__ = [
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
    "ProfileInfo",
    "ProfileRegistry",
    "XsdDataType",
    "detect_profiles",
    "get_profile",
    "hello",
    "load_cdif",
]
