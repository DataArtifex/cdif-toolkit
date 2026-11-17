"""Loaders for upstream CDIF JSON Schemas, JSON-LD contexts, and RDF vocabularies."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rdflib import RDF, SKOS, Graph, URIRef

from dartfx.cdif.codegen.config import (
    CONTEXT_PATH,
    DATA_DESCRIPTION_COMPOSITE_SCHEMA_PATH,
    DISCOVERY_COMPOSITE_SCHEMA_PATH,
    PROFILE_SPECS,
    PROVENANCE_ACTIVITIES_TTL_PATH,
    ProfileSpec,
)


@dataclass(frozen=True)
class ActivityConcept:
    """A provenance activity concept extracted from ``CDIF_Activities.ttl``."""

    uri: str
    notation: str
    pref_label: str


@dataclass
class LoadedArtifacts:
    """Container holding all parsed upstream CDIF artifacts."""

    cdif_root: Path
    context: dict[str, Any]
    schemas: dict[str, dict[str, Any]] = field(default_factory=dict)
    composite_schemas: dict[str, dict[str, Any]] = field(default_factory=dict)
    provenance_activities: list[ActivityConcept] = field(default_factory=list)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        msg = f"Missing expected CDIF artifact file: {path}"
        raise FileNotFoundError(msg)
    return json.loads(path.read_text(encoding="utf-8"))


def load_provenance_activities(ttl_path: Path) -> list[ActivityConcept]:
    """Parse ``CDIF_Activities.ttl`` into sorted ``ActivityConcept`` entries."""
    if not ttl_path.is_file():
        return []

    graph = Graph()
    graph.parse(str(ttl_path), format="turtle")

    concepts: list[ActivityConcept] = []
    seen_uris: set[str] = set()
    for subject in graph.subjects(RDF.type, SKOS.Concept):
        if not isinstance(subject, URIRef):
            continue
        uri = str(subject)
        if uri in seen_uris:
            continue
        seen_uris.add(uri)

        notation_obj = graph.value(subject, SKOS.notation)
        pref_obj = graph.value(subject, SKOS.prefLabel)
        local_name = uri.rsplit("/", 1)[-1].rsplit("#", 1)[-1]
        notation = str(notation_obj) if notation_obj is not None else local_name
        pref_label = str(pref_obj) if pref_obj is not None else notation
        concepts.append(ActivityConcept(uri=uri, notation=notation, pref_label=pref_label))

    concepts.sort(key=lambda c: (c.notation.lower(), c.uri))
    return concepts


def load_artifacts(cdif_root: Path, specs: tuple[ProfileSpec, ...] = PROFILE_SPECS) -> LoadedArtifacts:
    """Load all CDIF schemas, context, and vocabularies from ``cdif_root``."""
    context_doc = _read_json(cdif_root / CONTEXT_PATH)
    context = context_doc.get("@context", context_doc)

    schemas: dict[str, dict[str, Any]] = {}
    for spec in specs:
        schemas[spec.key] = _read_json(cdif_root / spec.schema_path)

    composite_schemas: dict[str, dict[str, Any]] = {}
    for key, rel in (
        ("discovery_composite", DISCOVERY_COMPOSITE_SCHEMA_PATH),
        ("data_description_composite", DATA_DESCRIPTION_COMPOSITE_SCHEMA_PATH),
    ):
        path = cdif_root / rel
        if path.is_file():
            composite_schemas[key] = _read_json(path)

    activities = load_provenance_activities(cdif_root / PROVENANCE_ACTIVITIES_TTL_PATH)

    return LoadedArtifacts(
        cdif_root=cdif_root,
        context=context,
        schemas=schemas,
        composite_schemas=composite_schemas,
        provenance_activities=activities,
    )


__all__ = ["ActivityConcept", "LoadedArtifacts", "load_artifacts", "load_provenance_activities"]
