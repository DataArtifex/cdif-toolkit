"""Shared CDIF 2.0 JSON-LD and RDF serialization utilities."""

from __future__ import annotations

import json
from collections.abc import Sequence

from rdflib import Graph, URIRef

from dartfx.cdif.models._base import CdifBaseModel, _compact_curie
from dartfx.cdif.models.profiles.discovery import CdifDiscoveryDataset
from dartfx.cdif.namespaces import CDIF_PREFIXES

CDIF_CORE_PROFILE_URI = "https://w3id.org/cdif/core/2.0"
CDIF_DISCOVERY_PROFILE_URI = "https://w3id.org/cdif/discovery/2.0"
CDIF_DATA_DESCRIPTION_PROFILE_URI = "https://w3id.org/cdif/data_description/2.0"
CDIF_COMPLETE_PROFILE_URI = "https://w3id.org/cdif/complete/2.0"

_FLAVOR_MAP: dict[str, tuple[str, str]] = {
    "json": ("json", "json"),
    "json-ld": ("json-ld", "jsonld"),
    "jsonld": ("json-ld", "jsonld"),
    "ttl": ("turtle", "ttl"),
    "turtle": ("turtle", "ttl"),
    "xml": ("pretty-xml", "xml"),
    "rdf": ("pretty-xml", "xml"),
    "pretty-xml": ("pretty-xml", "xml"),
    "n3": ("n3", "n3"),
    "nt": ("nt", "nt"),
    "ntriples": ("nt", "nt"),
    "trig": ("trig", "trig"),
}


def typed_model[M: CdifBaseModel](model: M) -> M:
    """Populate ``rdf_types_jsonld`` from ``model.rdf_type`` so nested JSON-LD blocks emit ``@type``."""
    raw_type = model.rdf_type
    if raw_type is not None and model.rdf_types_jsonld is None:
        if isinstance(raw_type, (list, tuple, set)):
            model.rdf_types_jsonld = [_compact_curie(t) for t in raw_type]
        elif isinstance(raw_type, (str, URIRef)):
            model.rdf_types_jsonld = [_compact_curie(raw_type)]
    return model


def resolve_serialization_flavor(flavor: str | None, default: str = "json-ld") -> tuple[str, str]:
    """Normalize a CLI/API serialization flavor into ``(target_format, file_extension)``."""
    key = (flavor or default).strip().lower()
    if key not in _FLAVOR_MAP:
        supported = ", ".join(["json", "json-ld", "ttl", "xml", "n3", "nt", "trig"])
        raise ValueError(f"Unsupported serialization flavor '{flavor}'. Supported: {supported}")
    return _FLAVOR_MAP[key]


def to_jsonld(
    models: CdifBaseModel | Sequence[CdifBaseModel],
    indent: int = 2,
) -> str:
    """Serialize one or multiple CDIF models to a framed JSON-LD string."""
    if isinstance(models, CdifBaseModel):
        return models.to_jsonld(indent=indent, include_context=True)

    model_list = list(models)
    if len(model_list) == 1:
        return model_list[0].to_jsonld(indent=indent, include_context=True)

    envelope = {
        "@context": CdifDiscoveryDataset.default_jsonld_context(),
        "@graph": [m.to_jsonld_dict(include_context=False) for m in model_list],
    }
    return json.dumps(envelope, indent=indent)


def to_rdf_graph(models: CdifBaseModel | Sequence[CdifBaseModel]) -> Graph:
    """Convert one or multiple CDIF models into a unified ``rdflib.Graph``."""
    graph = Graph()
    for prefix, ns in CDIF_PREFIXES.items():
        graph.bind(prefix, ns, override=True, replace=True)
    jsonld_str = to_jsonld(models)
    if jsonld_str:
        graph.parse(data=jsonld_str, format="json-ld")
    for prefix, ns in CDIF_PREFIXES.items():
        graph.bind(prefix, ns, override=True, replace=True)
    return graph


def serialize_cdif(
    models: CdifBaseModel | Sequence[CdifBaseModel],
    flavor: str = "json-ld",
    indent: int = 2,
) -> str:
    """Serialize one or multiple CDIF models using the requested serialization flavor."""
    target_format, _ = resolve_serialization_flavor(flavor, default="json-ld")
    if target_format in ("json", "json-ld"):
        return to_jsonld(models, indent=indent)

    graph = to_rdf_graph(models)
    raw = graph.serialize(format=target_format)
    return raw.decode("utf-8") if isinstance(raw, bytes) else raw
