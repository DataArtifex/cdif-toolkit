"""Base Pydantic RDF model for CDIF profile classes."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any, ClassVar, Self, cast

from pydantic import ConfigDict, Field, model_validator
from rdflib import DCAT, RDF, BNode, Graph, URIRef

from dartfx.cdif.namespaces import CDIF_PREFIXES, SCHEMA
from dartfx.rdf.pydantic import RdfBaseModel

_CATALOG_RECORD_TOKENS = frozenset({"dcat:CatalogRecord", str(DCAT.CatalogRecord)})


def _compact_curie(uri: str | URIRef) -> str:
    """Shorten a URI into a CDIF CURIE when a known prefix matches."""
    uri_str = str(uri)
    for prefix, ns in CDIF_PREFIXES.items():
        ns_str = str(ns)
        if uri_str.startswith(ns_str):
            local = uri_str[len(ns_str) :]
            if local:
                return f"{prefix}:{local}"
    return uri_str


def _is_non_empty(value: Any) -> bool:
    """Return True if a field value is populated (not None or empty collection)."""
    if value is None:
        return False
    if isinstance(value, (list, tuple, set, dict, str)):
        return len(value) > 0
    return True


class CdifBaseModel(RdfBaseModel):
    """Base class for all generated CDIF Pydantic + RDF models.

    Supports both:

    * Direct framed JSON-LD validation/serialization via Pydantic aliases
      (``from_jsonld`` / ``to_jsonld_dict``).
    * Full RDF graph round-tripping (Turtle, JSON-LD, RDF/XML, N-Triples) via
      ``dartfx.rdf.pydantic.RdfBaseModel`` (``to_rdf`` / ``from_rdf``).
    """

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True,
        extra="allow",
    )

    rdf_prefixes: ClassVar[Any] = dict(CDIF_PREFIXES)
    rdf_id_field: ClassVar[str | None] = "id"

    # Profile conformance metadata populated by codegen on root/profile classes
    cdif_profile_uri: ClassVar[str | None] = None
    cdif_required_fields: ClassVar[tuple[str, ...]] = ()
    cdif_any_of_required: ClassVar[tuple[tuple[str, ...], ...]] = ()
    cdif_forbid_extra: ClassVar[bool] = False

    id: str | None = Field(default=None, alias="@id", description="JSON-LD / RDF subject URI identifier.")
    rdf_types_jsonld: str | list[str] | None = Field(
        default=None,
        alias="@type",
        description="Explicit JSON-LD @type declaration(s).",
    )
    jsonld_context: dict[str, Any] | list[Any] | str | None = Field(
        default=None,
        alias="@context",
        description="JSON-LD @context declaration.",
    )

    @model_validator(mode="after")
    def _enforce_forbid_extra(self) -> Self:
        if type(self).cdif_forbid_extra and self.model_extra:
            extra_keys = ", ".join(sorted(self.model_extra))
            msg = f"Extra inputs are not permitted for {type(self).__name__}: {extra_keys}"
            raise ValueError(msg)
        return self

    @classmethod
    def default_jsonld_context(cls) -> dict[str, str]:
        """Return the standard prefix dictionary for CDIF JSON-LD serialization."""
        return {
            prefix: str(ns)
            for prefix, ns in CDIF_PREFIXES.items()
            if prefix not in {"rdf", "rdfs", "owl", "xsd", "foaf"}
        }

    def _has_field_value(self, field_or_alias: str) -> bool:
        """Check whether a field (by Python name or JSON-LD alias) has a non-empty value."""
        if field_or_alias == "@id":
            return _is_non_empty(self.id)
        if field_or_alias == "@type":
            return _is_non_empty(self.rdf_types_jsonld) or bool(self.rdf_type)
        if field_or_alias == "@context":
            return _is_non_empty(self.jsonld_context)

        for name, field_info in type(self).model_fields.items():
            if name == field_or_alias or field_info.alias == field_or_alias:
                return _is_non_empty(getattr(self, name))

        extra = self.model_extra or {}
        return _is_non_empty(extra.get(field_or_alias))

    def validate_conformance(self, strict: bool = False) -> list[str]:
        """Validate profile-level required and conditional (``anyOf``) constraints.

        Parameters
        ----------
        strict:
            When True, raises ``ValueError`` if any conformance violation is found.

        Returns
        -------
        list[str]
            Human-readable list of missing required or conditional field messages.
        """
        violations: list[str] = []
        for req in self.cdif_required_fields:
            if not self._has_field_value(req):
                violations.append(f"Missing required field: {req}")

        for group in self.cdif_any_of_required:
            if group and not any(self._has_field_value(opt) for opt in group):
                joined = " or ".join(group)
                violations.append(f"At least one of [{joined}] is required")

        if strict and violations:
            raise ValueError("; ".join(violations))
        return violations

    def to_jsonld_dict(
        self,
        *,
        exclude_none: bool = True,
        include_context: bool = False,
    ) -> dict[str, Any]:
        """Serialize this model into a framed JSON-LD dictionary using JSON-LD aliases."""
        data = self.model_dump(by_alias=True, exclude_none=exclude_none, exclude={"rdf_uri_generator"})

        # Ensure @type is populated from class rdf_type when not explicitly set
        if "@type" not in data and self.rdf_type is not None:
            raw_types = self.rdf_type
            if isinstance(raw_types, (list, tuple, set)):
                data["@type"] = [_compact_curie(t) for t in raw_types]
            else:
                data["@type"] = [_compact_curie(cast(str | URIRef, raw_types))]

        if include_context and "@context" not in data:
            data["@context"] = self.default_jsonld_context()

        return data

    def to_jsonld(self, *, indent: int | None = 2, include_context: bool = True) -> str:
        """Serialize this model to a framed JSON-LD string."""
        return json.dumps(self.to_jsonld_dict(include_context=include_context), indent=indent)

    @classmethod
    def from_jsonld(cls, data: str | bytes | dict[str, Any]) -> Self:
        """Deserialize a framed JSON-LD document (string, bytes, or dict) into this model."""
        if isinstance(data, (str, bytes)):
            parsed: Any = json.loads(data)
        else:
            parsed = data

        if not isinstance(parsed, dict):
            msg = f"Expected JSON-LD object dict, got {type(parsed).__name__}"
            raise ValueError(msg)

        # Unwrap framed @graph envelope if present
        if "@graph" in parsed and isinstance(parsed["@graph"], list) and parsed["@graph"]:
            graph_nodes = [n for n in parsed["@graph"] if isinstance(n, dict)]
            chosen = _pick_main_jsonld_node(graph_nodes)
            if chosen is not None:
                merged = dict(chosen)
                if "@context" in parsed and "@context" not in merged:
                    merged["@context"] = parsed["@context"]
                parsed = merged

        return cls.model_validate(parsed)

    @classmethod
    def _infer_subject(cls, graph: Graph) -> URIRef | BNode | None:
        """Disambiguate the main CDIF subject when a graph holds multiple typed nodes.

        Real CDIF graphs routinely contain both the main ``schema:Dataset`` and
        its ``schema:subjectOf`` catalog record (also typed ``schema:Dataset``),
        as well as ``schema:hasPart`` child datasets.
        """
        raw_type = cls.rdf_type
        if raw_type is None:
            return super()._infer_subject(graph)

        types: list[URIRef] = []
        seq: Sequence[str | URIRef] = (
            list(raw_type) if isinstance(raw_type, (list, tuple, set)) else [cast(str | URIRef, raw_type)]
        )
        for t in seq:
            uri = t if isinstance(t, URIRef) else URIRef(str(t))
            if uri not in types:
                types.append(uri)

        if len(types) == 1:
            candidates = list(dict.fromkeys(graph.subjects(RDF.type, types[0])))
        else:
            sets = [set(graph.subjects(RDF.type, t)) for t in types]
            candidates = list(set.intersection(*sets)) if sets else []

        if len(candidates) <= 1:
            return cast(URIRef | BNode, candidates[0]) if candidates else None

        # 1. Exclude catalog records (dcat:CatalogRecord or targets of schema:subjectOf)
        subject_of_objs = set(graph.objects(None, SCHEMA.subjectOf))
        non_catalog = []
        for c in candidates:
            c_types = {str(o) for o in graph.objects(c, RDF.type)} | {
                str(o) for o in graph.objects(c, SCHEMA.additionalType)
            }
            if c in subject_of_objs or (c_types & _CATALOG_RECORD_TOKENS):
                continue
            non_catalog.append(c)
        if non_catalog:
            candidates = non_catalog

        if len(candidates) == 1:
            return cast(URIRef | BNode, candidates[0])

        # 2. Exclude schema:hasPart members
        has_part_objs = set(graph.objects(None, SCHEMA.hasPart))
        non_parts = [c for c in candidates if c not in has_part_objs]
        if non_parts:
            candidates = non_parts

        if len(candidates) == 1:
            return cast(URIRef | BNode, candidates[0])

        # 3. Prefer nodes carrying schema:subjectOf
        with_subject_of = [c for c in candidates if any(graph.objects(c, SCHEMA.subjectOf))]
        if with_subject_of:
            candidates = with_subject_of

        if len(candidates) == 1:
            return cast(URIRef | BNode, candidates[0])

        # 4. Prefer nodes carrying schema:distribution or schema:url
        with_dist_or_url = [
            c for c in candidates if any(graph.objects(c, SCHEMA.distribution)) or any(graph.objects(c, SCHEMA.url))
        ]
        if len(with_dist_or_url) == 1:
            return cast(URIRef | BNode, with_dist_or_url[0])

        return super()._infer_subject(graph)


def _pick_main_jsonld_node(nodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the primary entity node from a framed JSON-LD ``@graph`` list."""
    if not nodes:
        return None
    if len(nodes) == 1:
        return nodes[0]

    def _is_cat_rec(node: dict[str, Any]) -> bool:
        at = node.get("schema:additionalType") or node.get("additionalType")
        vals = at if isinstance(at, list) else ([at] if at is not None else [])
        for v in vals:
            tok = v.get("@id") if isinstance(v, dict) else v
            if isinstance(tok, str) and tok in _CATALOG_RECORD_TOKENS:
                return True
        return False

    candidates = [n for n in nodes if not _is_cat_rec(n)] or nodes
    part_ids: set[str] = set()
    for n in nodes:
        hp = n.get("schema:hasPart") or n.get("hasPart")
        for p in hp if isinstance(hp, list) else ([hp] if hp is not None else []):
            if isinstance(p, dict) and isinstance(p.get("@id"), str):
                part_ids.add(p["@id"])
    non_parts = [n for n in candidates if n.get("@id") not in part_ids]
    if non_parts:
        candidates = non_parts

    with_so = [n for n in candidates if "schema:subjectOf" in n or "subjectOf" in n]
    if with_so:
        return with_so[0]
    return candidates[0]


__all__ = ["CdifBaseModel"]
