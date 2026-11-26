"""Profile registry, conformance detection, and CDIF document loading helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rdflib import DCTERMS, RDF, SKOS, BNode, Graph, URIRef

from dartfx.cdif.codegen.config import PROFILE_SPECS
from dartfx.cdif.models._base import CdifBaseModel, _pick_main_jsonld_node
from dartfx.cdif.models.profiles import (
    CdifCodelist,
    CdifCompleteDataset,
    CdifCoreDataset,
    CdifDataDescriptionDataset,
    CdifDiscoveryDataset,
    CdifManifestDataset,
    CdifProvenanceDataset,
)
from dartfx.cdif.namespaces import CDI, CDIF, DQV, PROV, SCHEMA

_ROOT_MODEL_BY_KEY: dict[str, type[CdifBaseModel] | None] = {
    "core": CdifCoreDataset,
    "discovery": CdifDiscoveryDataset,
    "data_description": CdifDataDescriptionDataset,
    "data_structure": None,
    "provenance": CdifProvenanceDataset,
    "manifest": CdifManifestDataset,
    "codelist": CdifCodelist,
    "complete": CdifCompleteDataset,
}

_ALIASES: dict[str, str] = {
    "datadescription": "data_description",
    "datastructure": "data_structure",
}


def _normalize_uri(uri: str) -> str:
    return uri.strip().rstrip("/").lower()


@dataclass(frozen=True)
class ProfileInfo:
    """Registered CDIF profile metadata and associated Pydantic + RDF root model."""

    key: str
    uris: tuple[str, ...]
    model_class: type[CdifBaseModel] | None
    schema_path: str
    frame_path: str
    shacl_path: str
    description: str


class ProfileRegistry:
    """Registry mapping CDIF profile keys and URIs to Pydantic + RDF models."""

    def __init__(self) -> None:
        self._by_key: dict[str, ProfileInfo] = {}
        self._by_uri: dict[str, ProfileInfo] = {}

        for spec in PROFILE_SPECS:
            info = ProfileInfo(
                key=spec.key,
                uris=spec.profile_uris,
                model_class=_ROOT_MODEL_BY_KEY.get(spec.key),
                schema_path=spec.schema_path,
                frame_path=spec.frame_path,
                shacl_path=spec.shacl_path,
                description=spec.description,
            )
            self._by_key[spec.key] = info
            for uri in spec.profile_uris:
                self._by_uri[_normalize_uri(uri)] = info

    def list_profiles(self) -> list[ProfileInfo]:
        """Return all registered profiles in canonical order."""
        return list(self._by_key.values())

    def get(self, key_or_uri: str) -> ProfileInfo:
        """Look up a profile by short key (e.g. ``'discovery'``) or URI."""
        norm = _normalize_uri(key_or_uri)
        canonical_key = _ALIASES.get(norm, norm)
        if canonical_key in self._by_key:
            return self._by_key[canonical_key]
        if norm in self._by_uri:
            return self._by_uri[norm]
        # Partial suffix match on w3id URI variants (e.g. /data_description/1.0 vs datadescription)
        for uri_key, info in self._by_uri.items():
            if norm.replace("datadescription", "data_description") == uri_key:
                return info
        msg = f"Unknown CDIF profile: {key_or_uri!r}"
        raise KeyError(msg)

    def declared_profiles(self, data: dict[str, Any] | CdifBaseModel) -> list[ProfileInfo]:
        """Return known CDIF profiles explicitly declared via ``schema:subjectOf.dcterms:conformsTo``."""
        if isinstance(data, CdifBaseModel):
            raw = data.to_jsonld_dict(exclude_none=True)
        else:
            raw = data

        if "@graph" in raw and isinstance(raw["@graph"], list) and raw["@graph"]:
            nodes = [n for n in raw["@graph"] if isinstance(n, dict)]
            main = _pick_main_jsonld_node(nodes)
            if main is not None:
                raw = main

        declared_keys: list[str] = []
        for uri in _extract_conforms_to_uris(raw):
            try:
                info = self.get(uri)
            except KeyError:
                continue
            if info.key in self._by_key and info.key not in declared_keys:
                declared_keys.append(info.key)
        return [self._by_key[k] for k in declared_keys]

    def detect(self, data: dict[str, Any] | CdifBaseModel) -> list[ProfileInfo]:
        """Detect CDIF profiles declared or implied by a JSON-LD dict or model instance."""
        if isinstance(data, CdifBaseModel):
            raw = data.to_jsonld_dict(exclude_none=True)
        else:
            raw = data

        if "@graph" in raw and isinstance(raw["@graph"], list) and raw["@graph"]:
            nodes = [n for n in raw["@graph"] if isinstance(n, dict)]
            main = _pick_main_jsonld_node(nodes)
            if main is not None:
                raw = main

        # 1. Honor explicit declarations on schema:subjectOf.dcterms:conformsTo when present
        declared = self.declared_profiles(raw)
        if declared:
            return declared

        detected_keys: list[str] = []

        def _add_key(k: str) -> None:
            if k in self._by_key and k not in detected_keys:
                detected_keys.append(k)

        # 2. Structural / property-use heuristics when explicit declarations are absent
        raw_types = raw.get("@type")
        type_list = raw_types if isinstance(raw_types, list) else ([raw_types] if raw_types is not None else [])
        type_strs = {str(t) for t in type_list}
        if "skos:ConceptScheme" in type_strs or str(SKOS.ConceptScheme) in type_strs or "skos:hasTopConcept" in raw:
            _add_key("codelist")
            return [self._by_key[k] for k in detected_keys]

        if any(k in raw for k in ("cdif:hasPrimaryKey", "cdif:statistics", "hasPrimaryKey", "statistics")) or (
            _has_instance_variable(raw)
        ):
            _add_key("data_description")
        if any(
            k in raw
            for k in (
                "schema:variableMeasured",
                "variableMeasured",
                "schema:measurementTechnique",
                "measurementTechnique",
                "schema:spatialCoverage",
                "spatialCoverage",
                "schema:temporalCoverage",
                "temporalCoverage",
                "dqv:hasQualityMeasurement",
                "hasQualityMeasurement",
            )
        ):
            _add_key("discovery")
        if _has_cdif_provenance_activity(raw):
            _add_key("provenance")
        if _has_manifest_part(raw):
            _add_key("manifest")

        if not detected_keys:
            _add_key("core")

        return [self._by_key[k] for k in detected_keys]

    def select_model(self, profiles: list[ProfileInfo]) -> type[CdifBaseModel]:
        """Choose the most specific ``CdifBaseModel`` class covering all detected profiles."""
        keys = {p.key for p in profiles}
        if "codelist" in keys and keys == {"codelist"}:
            return CdifCodelist
        if "complete" in keys:
            return CdifCompleteDataset

        # Combine multiple orthogonal extensions (e.g. discovery + provenance) using CdifCompleteDataset
        non_core = keys - {"core"}
        if len(non_core) > 1 and not non_core.issubset({"discovery", "data_description"}):
            return CdifCompleteDataset

        if "data_description" in keys:
            return CdifDataDescriptionDataset
        if "discovery" in keys:
            return CdifDiscoveryDataset
        if "provenance" in keys:
            return CdifProvenanceDataset
        if "manifest" in keys:
            return CdifManifestDataset
        if "codelist" in keys:
            return CdifCodelist
        return CdifCoreDataset

    def load(
        self,
        data: str | bytes | Path | dict[str, Any],
        *,
        profile: str | None = None,
        rdf_format: str | None = None,
    ) -> CdifBaseModel:
        """Load a CDIF document (JSON-LD or any RDF syntax) into the appropriate Pydantic model."""
        raw_text: str | None = None
        parsed_dict: dict[str, Any] | None = None

        if isinstance(data, dict):
            parsed_dict = data
        elif isinstance(data, Path):
            raw_text = data.read_text(encoding="utf-8")
            if rdf_format is None and data.suffix.lower() in {".json", ".jsonld"}:
                rdf_format = "json-ld"
        elif isinstance(data, bytes):
            raw_text = data.decode("utf-8")
        else:
            raw_text = data

        if parsed_dict is None and raw_text is not None:
            stripped = raw_text.lstrip()
            if rdf_format in (None, "json-ld", "json") and stripped.startswith("{"):
                loaded = json.loads(raw_text)
                if isinstance(loaded, dict):
                    parsed_dict = loaded

        if parsed_dict is not None and rdf_format in (None, "json-ld", "json"):
            model_cls = self._resolve_model_class(parsed_dict, profile)
            return model_cls.from_jsonld(parsed_dict)

        # Fallback: parse via rdflib Graph (Turtle, RDF/XML, N-Triples, or explicit JSON-LD)
        assert raw_text is not None
        graph = Graph()
        graph.parse(data=raw_text, format=rdf_format or "turtle")
        model_cls = self._resolve_model_class_from_graph(graph, profile)
        subject = model_cls._infer_subject(graph)
        if subject is None:
            subjects = [s for s in dict.fromkeys(graph.subjects()) if isinstance(s, (URIRef, BNode))]
            if not subjects:
                msg = "Unable to find any RDF subject in input document."
                raise ValueError(msg)
            subject = subjects[0]
        return model_cls.from_rdf_graph(graph, subject)

    def _resolve_model_class(self, parsed: dict[str, Any], profile: str | None) -> type[CdifBaseModel]:
        if profile is not None:
            info = self.get(profile)
            if info.model_class is None:
                msg = f"Profile {profile!r} is component-only and has no root Dataset model."
                raise ValueError(msg)
            return info.model_class
        profiles = self.detect(parsed)
        return self.select_model(profiles)

    def _resolve_model_class_from_graph(self, graph: Graph, profile: str | None) -> type[CdifBaseModel]:
        if profile is not None:
            info = self.get(profile)
            if info.model_class is None:
                msg = f"Profile {profile!r} is component-only and has no root Dataset model."
                raise ValueError(msg)
            return info.model_class

        detected: list[ProfileInfo] = []
        for obj in graph.objects(None, DCTERMS.conformsTo):
            if isinstance(obj, URIRef):
                try:
                    info = self.get(str(obj))
                    if info not in detected:
                        detected.append(info)
                except KeyError:
                    continue

        if not detected:
            if any(graph.subjects(RDF.type, SKOS.ConceptScheme)) or any(graph.subject_objects(SKOS.hasTopConcept)):
                detected.append(self._by_key["codelist"])
            if (
                any(graph.subject_objects(CDIF.hasPrimaryKey))
                or any(graph.subject_objects(CDIF.statistics))
                or any(graph.subjects(RDF.type, CDI.InstanceVariable))
            ):
                detected.append(self._by_key["data_description"])
            if any(graph.subject_objects(SCHEMA.variableMeasured)) or any(
                graph.subject_objects(DQV.hasQualityMeasurement)
            ):
                detected.append(self._by_key["discovery"])
            if _graph_has_cdif_provenance(graph):
                detected.append(self._by_key["provenance"])
            if any(graph.subject_objects(SCHEMA.hasPart)):
                detected.append(self._by_key["manifest"])

        if not detected:
            detected.append(self._by_key["core"])
        return self.select_model(detected)


def _node_type_tokens(node: dict[str, Any]) -> set[str]:
    raw_t = node.get("@type")
    items = raw_t if isinstance(raw_t, list) else ([raw_t] if raw_t is not None else [])
    return {str(t) for t in items if isinstance(t, str)}


def _has_instance_variable(raw: dict[str, Any]) -> bool:
    vm = raw.get("schema:variableMeasured") or raw.get("variableMeasured")
    items = vm if isinstance(vm, list) else ([vm] if isinstance(vm, dict) else [])
    iv_tokens = {"cdi:InstanceVariable", "InstanceVariable", str(CDI.InstanceVariable)}
    return any(isinstance(it, dict) and bool(_node_type_tokens(it) & iv_tokens) for it in items)


def _has_cdif_provenance_activity(raw: dict[str, Any]) -> bool:
    act = raw.get("prov:wasGeneratedBy") or raw.get("wasGeneratedBy")
    items = act if isinstance(act, list) else ([act] if isinstance(act, dict) else [])
    prov_tokens = {"prov:Activity", "Activity", str(PROV.Activity)}
    action_tokens = {"schema:Action", "Action", "http://schema.org/Action", "https://schema.org/Action"}
    prov_props = ("schema:instrument", "instrument", "schema:object", "object", "schema:actionProcess", "actionProcess")
    for it in items:
        if not isinstance(it, dict):
            continue
        types = _node_type_tokens(it)
        if (types & prov_tokens) and (types & action_tokens) and any(p in it for p in prov_props):
            return True
    return False


def _has_manifest_part(raw: dict[str, Any]) -> bool:
    if "schema:hasPart" in raw or "hasPart" in raw:
        return True
    dist = raw.get("schema:distribution") or raw.get("distribution")
    items = dist if isinstance(dist, list) else ([dist] if isinstance(dist, dict) else [])
    return any(isinstance(it, dict) and ("schema:hasPart" in it or "hasPart" in it) for it in items)


def _graph_has_cdif_provenance(graph: Graph) -> bool:
    for _, _, obj in graph.triples((None, PROV.wasGeneratedBy, None)):
        types = set(graph.objects(obj, RDF.type))
        if (
            PROV.Activity in types
            and (SCHEMA.Action in types or URIRef("https://schema.org/Action") in types)
            and (
                any(graph.objects(obj, SCHEMA.instrument))
                or any(graph.objects(obj, SCHEMA.object))
                or any(graph.objects(obj, SCHEMA.actionProcess))
            )
        ):
            return True
    return False


def _extract_conforms_to_uris(node: dict[str, Any]) -> list[str]:
    uris: list[str] = []
    subj = node.get("schema:subjectOf") or node.get("subjectOf")
    subj_items = subj if isinstance(subj, list) else ([subj] if isinstance(subj, dict) else [])
    for s in subj_items:
        if not isinstance(s, dict):
            continue
        conforms = s.get("dcterms:conformsTo") or s.get("conformsTo")
        c_items = conforms if isinstance(conforms, list) else ([conforms] if conforms is not None else [])
        for entry in c_items:
            if isinstance(entry, str):
                uris.append(entry)
            elif isinstance(entry, dict) and isinstance(entry.get("@id"), str):
                uris.append(entry["@id"])
    return uris


DEFAULT_REGISTRY = ProfileRegistry()


def get_profile(key_or_uri: str) -> ProfileInfo:
    """Look up a CDIF profile by key or URI from the default registry."""
    return DEFAULT_REGISTRY.get(key_or_uri)


def detect_profiles(data: dict[str, Any] | CdifBaseModel) -> list[ProfileInfo]:
    """Detect CDIF profiles declared or implied by a document or model instance."""
    return DEFAULT_REGISTRY.detect(data)


def load_cdif(
    data: str | bytes | Path | dict[str, Any],
    *,
    profile: str | None = None,
    rdf_format: str | None = None,
) -> CdifBaseModel:
    """Load a CDIF JSON-LD or RDF document into the matching Pydantic + RDF model."""
    return DEFAULT_REGISTRY.load(data, profile=profile, rdf_format=rdf_format)


__all__ = [
    "DEFAULT_REGISTRY",
    "ProfileInfo",
    "ProfileRegistry",
    "detect_profiles",
    "get_profile",
    "load_cdif",
]
