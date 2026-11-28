"""Resolve CDIF JSON Schemas, JSON-LD contexts, and RDF vocabularies into IR modules."""

from __future__ import annotations

import keyword
import re
from typing import Any

from dartfx.cdif.codegen.config import PROFILE_SPECS, ProfileSpec
from dartfx.cdif.codegen.ir import ClassIR, EnumIR, FieldIR, ModuleIR, TypeAliasIR
from dartfx.cdif.codegen.loader import LoadedArtifacts
from dartfx.cdif.namespaces import prefix_expr_for_curie

_RESERVED_FIELD_NAMES = frozenset(
    {
        "id",
        "rdf_type",
        "rdf_namespace",
        "rdf_id_field",
        "rdf_prefixes",
        "rdf_uri_generator",
        "rdf_preserve_unmodeled_types",
        "rdf_types_jsonld",
        "jsonld_context",
        "cdif_profile_uri",
        "cdif_required_fields",
        "cdif_any_of_required",
        "model_config",
        "model_fields",
        "model_extra",
        "object",
        "type",
        "list",
        "dict",
        "set",
        "tuple",
        "str",
        "int",
        "float",
        "bool",
        "bytes",
        "any",
        "format",
    }
)

_TYPE_ALIAS_DEFS = frozenset({"cdifConceptOrTermOrString", "ThingValue", "IsStructuredByProperty"})
_CONSTRAINT_ONLY_DEFS = frozenset({"KindInstrument", "KindSoftware", "KindReagent"})
_SKIP_PROPS = frozenset({"@id", "@type", "@context"})

_INLINE_SPEC_BY_TYPE: dict[str, str] = {
    "schema:DataDownload": "DataDownload",
    "schema:WebAPI": "WebAPI",
    "schema:LinkRole": "LinkRole",
    "schema:EntryPoint": "EntryPoint",
    "schema:MonetaryGrant": "MonetaryGrant",
    "schema:Place": "Place",
    "schema:GeoCoordinates": "GeoCoordinates",
    "schema:GeoShape": "GeoShape",
    "geosparql:wktLiteral": "WktLiteralValue",
    "time:ProperInterval": "ProperInterval",
    "time:Instant": "Instant",
    "time:TimePosition": "TimePosition",
    "dqv:QualityMeasurement": "QualityMeasurement",
    "spdx:Checksum": "Checksum",
    "schema:QuantitativeValue": "QuantitativeValue",
    "schema:ProductModel": "ProductModel",
    "schema:PropertyValueSpecification": "PropertyValueSpecification",
    "schema:DataCatalog": "DataCatalog",
    "schema:CreativeWork": "CreativeWorkRef",
    "cdif:Key": "CdifKey",
    "cdi:ComponentPosition": "ComponentPosition",
    "cdif:SentinelValueDomain": "SentinelValueDomain",
    "cdif:SubstantiveValueDomain": "SubstantiveValueDomain",
    "cdif:EnumerationDomain": "EnumerationDomain",
    "cdi:DataStructure": "DataStructure",
    "cdi:DimensionalDataStructure": "DimensionalDataStructure",
    "cdi:LongDataStructure": "LongDataStructure",
    "cdi:WideDataStructure": "WideDataStructure",
    "cdif:TextMapping": "TextMapping",
    "cdif:LocatorMapping": "LocatorMapping",
}


def _to_snake_case(name: str) -> str:
    """Convert a CURIE or camelCase property name into a valid Python snake_case identifier."""
    local = name.split(":", 1)[1] if ":" in name else name
    local = re.sub(r"[^A-Za-z0-9_]", "_", local)
    # Handle CamelCase / acronyms cleanly
    s1 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", local)
    s2 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1)
    cleaned = re.sub(r"_+", "_", s2).strip("_").lower()
    if not cleaned:
        cleaned = "field"
    if cleaned[0].isdigit():
        cleaned = f"f_{cleaned}"
    if keyword.iskeyword(cleaned) or cleaned in _RESERVED_FIELD_NAMES:
        cleaned = f"{cleaned}_value"
    return cleaned


def _to_pascal_case(name: str) -> str:
    """Convert an identifier or CURIE into a valid PascalCase Python class name."""
    local = name.split(":", 1)[1] if ":" in name else name
    parts = re.split(r"[^A-Za-z0-9]+", local)
    out = "".join(p[0].upper() + p[1:] if p else "" for p in parts)
    if not out:
        return "CdifModel"
    if out[0].isdigit():
        return f"Cdif{out}"
    return out


def _sanitize_enum_member(raw: str, used: set[str]) -> str:
    """Create a unique uppercase Python Enum member name."""
    local = raw.split(":", 1)[1] if ":" in raw else raw
    s1 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", local)
    ident = re.sub(r"[^A-Za-z0-9]+", "_", s1).strip("_").upper()
    if not ident:
        ident = "VALUE"
    if ident[0].isdigit():
        ident = f"V_{ident}"
    if keyword.iskeyword(ident.lower()):
        ident = f"{ident}_VALUE"
    candidate = ident
    idx = 2
    while candidate in used:
        candidate = f"{ident}_{idx}"
        idx += 1
    used.add(candidate)
    return candidate


def _clean_doc(text: str | None) -> str:
    """Normalize schema description text for docstrings and Field descriptions."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def _extract_rdf_types_from_schema(schema: dict[str, Any]) -> list[str]:
    """Extract CURIE rdf:type declarations from ``@type`` constraints in a JSON Schema."""
    found: list[str] = []

    def _add(val: Any) -> None:
        if isinstance(val, str) and ":" in val and not val.startswith("http"):
            if val not in found:
                found.append(val)

    def _inspect_type_prop(tp: Any) -> None:
        if not isinstance(tp, dict):
            return
        if "const" in tp:
            _add(tp["const"])
        if "contains" in tp and isinstance(tp["contains"], dict):
            contains = tp["contains"]
            if "const" in contains:
                _add(contains["const"])
            elif isinstance(contains.get("anyOf"), list):
                for branch in contains["anyOf"]:
                    if isinstance(branch, dict) and isinstance(branch.get("const"), str):
                        _add(branch["const"])
                        break
        if "default" in tp:
            default_val = tp["default"]
            if isinstance(default_val, list):
                for item in default_val:
                    _add(item)
            else:
                _add(default_val)
        if "items" in tp and isinstance(tp["items"], dict) and "const" in tp["items"]:
            _add(tp["items"]["const"])

    def _walk(node: Any) -> None:
        if not isinstance(node, dict):
            return
        props = node.get("properties")
        if isinstance(props, dict) and "@type" in props:
            _inspect_type_prop(props["@type"])
        for sub in node.get("allOf", []):
            _walk(sub)

    _walk(schema)
    return found


def _collect_merged_properties(
    schema: dict[str, Any],
    defs: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[str], list[list[str]]]:
    """Collect properties, required field names, and conditional anyOf required groups."""
    properties: dict[str, dict[str, Any]] = {}
    required: list[str] = []
    any_of_required: list[list[str]] = []
    visited_refs: set[str] = set()

    def _merge_prop(name: str, prop_schema: dict[str, Any]) -> None:
        if name not in properties:
            properties[name] = dict(prop_schema)
        else:
            existing = properties[name]
            # Merge missing metadata without overwriting more detailed schema
            for k, v in prop_schema.items():
                if k not in existing:
                    existing[k] = v
                elif k == "properties" and isinstance(existing[k], dict) and isinstance(v, dict):
                    merged_nested = dict(existing[k])
                    for nk, nv in v.items():
                        merged_nested.setdefault(nk, nv)
                    existing[k] = merged_nested

    def _walk(node: Any) -> None:
        if not isinstance(node, dict):
            return
        if isinstance(node.get("$ref"), str) and defs is not None:
            ref_name = node["$ref"].rsplit("/", 1)[-1]
            if ref_name in defs and ref_name not in visited_refs:
                visited_refs.add(ref_name)
                _walk(defs[ref_name])
        props = node.get("properties")
        if isinstance(props, dict):
            for k, v in props.items():
                if isinstance(v, dict):
                    _merge_prop(k, v)
        for req in node.get("required", []):
            if isinstance(req, str) and req not in required:
                required.append(req)
        for sub in node.get("allOf", []):
            _walk(sub)
        if "anyOf" in node and "properties" not in node and "type" not in node:
            # Top-level conditional required constraint like license OR conditionsOfAccess
            group: list[str] = []
            for branch in node["anyOf"]:
                if isinstance(branch, dict) and isinstance(branch.get("required"), list):
                    for r in branch["required"]:
                        if isinstance(r, str) and r not in group:
                            group.append(r)
            if group and group not in any_of_required:
                any_of_required.append(group)

    _walk(schema)
    return properties, required, any_of_required


def _curies_to_prefix_exprs(curies: list[str], prefix_vars: set[str]) -> list[str]:
    exprs: list[str] = []
    for curie in curies:
        res = prefix_expr_for_curie(curie)
        if res is not None:
            pvar, expr = res
            prefix_vars.add(pvar)
            if expr not in exprs:
                exprs.append(expr)
    return exprs


class _SchemaResolver:
    """Stateful resolver transforming CDIF schemas into ``ModuleIR`` objects."""

    def __init__(self, artifacts: LoadedArtifacts) -> None:
        self.artifacts = artifacts
        self.context = artifacts.context
        self.common_classes: dict[str, ClassIR] = {}
        self.common_prefix_vars: set[str] = {"SCHEMA", "RDF"}
        self.common_extra_imports: set[str] = set()
        self.raw_defs: dict[str, dict[str, Any]] = {}
        self.known_def_names: set[str] = set()
        self.inline_schemas: dict[str, dict[str, Any]] = {}
        self.inline_rdf_types: dict[str, list[str]] = {}

    def resolve_all(self) -> list[ModuleIR]:
        """Build all ``ModuleIR`` objects for ``models/``."""
        vocab_mod = self._build_vocabularies_module()
        self._collect_all_defs_and_inlines()
        common_mod = self._build_common_module()
        profile_mods = self._build_profile_modules()
        return [vocab_mod, common_mod, *profile_mods]

    def _build_vocabularies_module(self) -> ModuleIR:
        enums: list[EnumIR] = []

        # 1. XsdDataType from complete, data_description, or any other profile schema
        xsd_enum: list[Any] = []
        search_order = list(
            dict.fromkeys(["complete", "data_description", "data_structure", *self.artifacts.schemas.keys()])
        )
        for schema_key in search_order:
            candidate = self.artifacts.schemas.get(schema_key, {}).get("$defs", {}).get("xsdDataType", {}).get("enum")
            if isinstance(candidate, list) and candidate:
                xsd_enum = candidate
                break
        if xsd_enum:
            used: set[str] = set()
            values = [(_sanitize_enum_member(v, used), str(v)) for v in xsd_enum]
            enums.append(
                EnumIR(
                    name="XsdDataType",
                    docstring="Supported XML Schema (XSD) datatype CURIEs from CDIF schemas.",
                    values=values,
                )
            )

        # 2. CdifActivityType from CDIF_Activities.ttl
        if self.artifacts.provenance_activities:
            used_act: set[str] = set()
            act_values = [
                (_sanitize_enum_member(act.notation, used_act), act.uri) for act in self.artifacts.provenance_activities
            ]
            enums.append(
                EnumIR(
                    name="CdifActivityType",
                    docstring="SKOS provenance activity concepts from CDIF_Activities.ttl.",
                    values=act_values,
                )
            )

        return ModuleIR(
            name="vocabularies",
            rel_path="vocabularies.py",
            docstring="Controlled vocabulary enums generated from CDIF schemas and SKOS Turtle files.",
            extra_imports=["from enum import StrEnum"],
            enums=enums,
            exports=[e.name for e in enums],
        )

    def _collect_all_defs_and_inlines(self) -> None:
        # Merge $defs with priority: complete -> data_description -> data_structure
        # -> provenance -> core -> discovery -> manifest -> codelist
        order = [
            "complete",
            "data_description",
            "data_structure",
            "provenance",
            "core",
            "discovery",
            "manifest",
            "codelist",
        ]
        raw_defs: dict[str, dict[str, Any]] = {}
        for key in order:
            schema = self.artifacts.schemas.get(key)
            if not schema:
                continue
            for def_name, def_schema in schema.get("$defs", {}).items():
                if def_name in {"xsdDataType"} or def_name in _CONSTRAINT_ONLY_DEFS:
                    continue
                if def_name not in raw_defs:
                    raw_defs[def_name] = def_schema

        self.raw_defs = raw_defs
        self.known_def_names = {_to_pascal_case(k) for k in raw_defs}

        # Collect inline object subschemas from profile root schemas and $defs
        for key in order:
            schema = self.artifacts.schemas.get(key)
            if schema:
                self._scan_for_inline_objects(schema, parent_prop="")

        # Ensure known inline names are included in known_def_names
        self.known_def_names.update(self.inline_schemas.keys())

    def _scan_for_inline_objects(self, node: Any, parent_prop: str) -> None:
        if isinstance(node, list):
            for item in node:
                self._scan_for_inline_objects(item, parent_prop)
            return
        if not isinstance(node, dict):
            return
        for k, v in node.items():
            if k == "if":
                continue
            if k == "$defs" and isinstance(v, dict):
                for def_name, def_schema in v.items():
                    if def_name in _TYPE_ALIAS_DEFS:
                        self._maybe_register_inline(def_schema, def_name)
                    else:
                        self._scan_for_inline_objects(def_schema, def_name)
                continue
            if k == "properties" and isinstance(v, dict):
                for prop_name, prop_schema in v.items():
                    if prop_name in _SKIP_PROPS:
                        continue
                    self._maybe_register_inline(prop_schema, prop_name)
            elif k in {"then", "else", "anyOf", "oneOf", "allOf"}:
                if isinstance(v, list):
                    for branch in v:
                        self._maybe_register_inline(branch, parent_prop)
                elif isinstance(v, dict):
                    self._maybe_register_inline(v, parent_prop)
            else:
                self._scan_for_inline_objects(v, parent_prop)

    def _maybe_register_inline(self, schema: Any, prop_name: str) -> None:
        if not isinstance(schema, dict):
            return
        if "$ref" in schema:
            return
        if schema.get("type") == "array" and isinstance(schema.get("items"), dict):
            self._maybe_register_inline(schema["items"], prop_name)
            return
        if "anyOf" in schema and "properties" not in schema:
            for branch in schema["anyOf"]:
                self._maybe_register_inline(branch, prop_name)
            return
        if "oneOf" in schema and "properties" not in schema:
            for branch in schema["oneOf"]:
                self._maybe_register_inline(branch, prop_name)
            return
        if "allOf" in schema and "properties" not in schema:
            # e.g. prov:wasGeneratedBy items allOf[Activity, Action]
            rdf_types = _extract_rdf_types_from_schema(schema)
            if prop_name == "prov:wasGeneratedBy":
                self._register_inline_class("CdifProvActivity", schema, rdf_types or ["prov:Activity", "schema:Action"])
            for branch in schema["allOf"]:
                self._scan_for_inline_objects(branch, prop_name)
            return

        if "then" in schema or "else" in schema:
            if isinstance(schema.get("then"), dict):
                self._maybe_register_inline(schema["then"], prop_name)
            if isinstance(schema.get("else"), dict):
                self._maybe_register_inline(schema["else"], prop_name)
            return

        if schema.get("type") == "object" or "properties" in schema:
            props = schema.get("properties", {})
            if set(props.keys()) <= {"@id"}:
                self._scan_for_inline_objects(schema, prop_name)
                return
            rdf_types = _extract_rdf_types_from_schema(schema)
            class_name = self._inline_name_for(prop_name, rdf_types, schema)
            if class_name and class_name not in self.raw_defs:
                self._register_inline_class(class_name, schema, rdf_types)
            self._scan_for_inline_objects(schema, prop_name)

    def _inline_name_for(self, prop_name: str, rdf_types: list[str], schema: dict[str, Any]) -> str | None:
        if prop_name == "schema:subjectOf":
            return "CatalogRecord"
        if prop_name == "schema:hasPart":
            if "schema:MediaObject" in rdf_types:
                return "ArchivePart"
            if "@type" in schema.get("properties", {}) and "schema:url" in schema.get("properties", {}):
                return "ManifestPart"
            return "PartNode"
        if prop_name == "prov:wasGeneratedBy" or "prov:Activity" in rdf_types:
            return "CdifProvActivity"
        if prop_name == "schema:actionProcess" and "schema:HowTo" in rdf_types:
            return "HowTo"
        if prop_name == "schema:instrument":
            if "schema:Product" in rdf_types:
                return "InstrumentProduct"
            if "schema:SoftwareApplication" in rdf_types:
                return "SoftwareApplication"
        for t in rdf_types:
            if t in _INLINE_SPEC_BY_TYPE:
                return _INLINE_SPEC_BY_TYPE[t]
        if rdf_types:
            return _to_pascal_case(rdf_types[0])
        if prop_name == "schema:variableMeasured" and "schema:name" in schema.get("properties", {}):
            return "VariableMeasured"
        if prop_name == "cdi:fingerprint":
            return "Fingerprint"
        if prop_name == "schema:contributor" and "schema:roleName" in schema.get("properties", {}):
            return "Contributor"
        return None

    def _register_inline_class(self, class_name: str, schema: dict[str, Any], rdf_types: list[str]) -> None:
        if class_name not in self.inline_schemas:
            self.inline_schemas[class_name] = schema
            self.inline_rdf_types[class_name] = list(rdf_types)
        else:
            # Merge properties into existing inline schema (e.g. DataDownload enriched by datadescription/manifest)
            existing = self.inline_schemas[class_name]
            merged_props = dict(existing.get("properties", {}))
            p_props, _, _ = _collect_merged_properties(schema, defs=self.raw_defs)
            for pk, pv in p_props.items():
                if pk not in merged_props:
                    merged_props[pk] = pv
            existing_copy = dict(existing)
            existing_copy["properties"] = merged_props
            self.inline_schemas[class_name] = existing_copy
            for t in rdf_types:
                if t not in self.inline_rdf_types[class_name]:
                    self.inline_rdf_types[class_name].append(t)

    def _build_common_module(self) -> ModuleIR:
        classes: list[ClassIR] = []
        aliases: list[TypeAliasIR] = []

        # 1. Process $defs
        for raw_name, def_schema in sorted(self.raw_defs.items()):
            py_name = _to_pascal_case(raw_name)
            if raw_name in _TYPE_ALIAS_DEFS:
                alias_ir = self._resolve_type_alias(py_name, def_schema)
                if alias_ir is not None:
                    aliases.append(alias_ir)
                continue

            if py_name == "CdifConcept":
                # Keep CdifConcept as a class if distinct from Concept
                pass
            cls_ir = self._schema_to_class_ir(
                class_name=py_name,
                schema=def_schema,
                prefix_vars=self.common_prefix_vars,
                extra_imports=self.common_extra_imports,
                strict_object_ref=(raw_name == "ObjectReference"),
            )
            classes.append(cls_ir)

        # 2. Process registered inline classes that don't collide with $defs
        existing_names = {c.name for c in classes}
        for inline_name, inline_schema in sorted(self.inline_schemas.items()):
            if inline_name in existing_names:
                # Enrich existing $def class if inline schema added extra properties (e.g. DataDownload)
                continue
            cls_ir = self._schema_to_class_ir(
                class_name=inline_name,
                schema=inline_schema,
                prefix_vars=self.common_prefix_vars,
                extra_imports=self.common_extra_imports,
                override_rdf_types=self.inline_rdf_types.get(inline_name),
            )
            classes.append(cls_ir)

        # Ensure Reference / ObjectReference / LanguageTaggedValue support
        exports = [c.name for c in classes] + [a.name for a in aliases]
        return ModuleIR(
            name="common",
            rel_path="common.py",
            docstring="Shared CDIF building-block Pydantic + RDF models generated from CDIF JSON Schemas.",
            prefix_vars=set(self.common_prefix_vars),
            extra_imports=sorted(self.common_extra_imports),
            type_aliases=aliases,
            classes=classes,
            exports=exports,
        )

    def _resolve_type_alias(self, name: str, schema: dict[str, Any]) -> TypeAliasIR | None:
        doc = _clean_doc(schema.get("description") or schema.get("title"))
        if name == "CdifConceptOrTermOrString":
            self.common_extra_imports.add("from rdflib import URIRef")
            return TypeAliasIR(
                name=name,
                target_expr="DefinedTerm | Concept | CdifConcept | ObjectReference | str | URIRef",
                docstring=doc,
            )
        if name == "ThingValue":
            self.common_extra_imports.add("from rdflib import URIRef")
            return TypeAliasIR(
                name=name,
                target_expr="ObjectReference | dict[str, Any] | str | URIRef",
                docstring=doc,
            )
        if name == "IsStructuredByProperty":
            self.common_extra_imports.add("from rdflib import URIRef")
            return TypeAliasIR(
                name=name,
                target_expr=(
                    "DataStructure | DimensionalDataStructure | LongDataStructure | WideDataStructure "
                    "| ObjectReference | str | URIRef"
                ),
                docstring=doc,
            )
        return None

    def _schema_to_class_ir(
        self,
        class_name: str,
        schema: dict[str, Any],
        prefix_vars: set[str],
        extra_imports: set[str],
        *,
        base_classes: list[str] | None = None,
        profile_uri: str | None = None,
        is_mixin: bool = False,
        skip_fields: set[str] | None = None,
        override_rdf_types: list[str] | None = None,
        strict_object_ref: bool = False,
    ) -> ClassIR:
        props, required, any_of_required = _collect_merged_properties(schema, defs=self.raw_defs)
        if class_name == "Place" and "schema:description" not in props:
            props["schema:description"] = {
                "type": "string",
                "description": "A description of the place or its role (e.g. portal-level value).",
            }
        rdf_type_curies = list(
            override_rdf_types if override_rdf_types is not None else _extract_rdf_types_from_schema(schema)
        )
        if class_name == "CdifInstanceVariable" and "schema:PropertyValue" not in rdf_type_curies:
            rdf_type_curies.insert(0, "schema:PropertyValue")
        rdf_type_exprs = _curies_to_prefix_exprs(rdf_type_curies, prefix_vars) if not is_mixin else []

        doc = _clean_doc(schema.get("description") or schema.get("title"))
        fields: list[FieldIR] = []
        used_py_names: set[str] = set()

        # Special case: ObjectReference inherits `id` (`@id`) from CdifBaseModel
        if strict_object_ref:
            return ClassIR(
                name=class_name,
                docstring=doc or "A reference to a node defined elsewhere by its @id.",
                base_classes=base_classes or ["CdifBaseModel"],
                rdf_types=[],
                fields=[],
                profile_uri=profile_uri,
                required_fields=["@id"],
                any_of_required=[],
                is_mixin=False,
                forbid_extra=True,
            )

        # Special case: LanguageTaggedValue / SkosConcept_LanguageTaggedValue (@value / @language)
        if "@value" in props and "@language" in props:
            fields.append(
                FieldIR(
                    python_name="value",
                    alias="@value",
                    predicate_expr=None,
                    type_annotation="str | None",
                    description=_clean_doc(props["@value"].get("description")),
                )
            )
            fields.append(
                FieldIR(
                    python_name="language",
                    alias="@language",
                    predicate_expr=None,
                    type_annotation="str | None",
                    description=_clean_doc(props["@language"].get("description")),
                )
            )
            return ClassIR(
                name=class_name,
                docstring=doc,
                base_classes=base_classes or ["CdifBaseModel"],
                rdf_types=[],
                fields=fields,
            )

        for prop_key, prop_schema in props.items():
            if prop_key in _SKIP_PROPS:
                continue
            if skip_fields and prop_key in skip_fields:
                continue

            py_name = _to_snake_case(prop_key)
            while py_name in used_py_names:
                py_name = f"{py_name}_alt"
            used_py_names.add(py_name)

            # Resolve predicate CURIE (direct prefix or JSON-LD @context mapping)
            curie_for_pred = prop_key
            if ":" not in curie_for_pred:
                ctx_entry = self.context.get(prop_key)
                if isinstance(ctx_entry, str):
                    curie_for_pred = ctx_entry
                elif isinstance(ctx_entry, dict) and isinstance(ctx_entry.get("@id"), str):
                    curie_for_pred = ctx_entry["@id"]

            pred_res = prefix_expr_for_curie(curie_for_pred)
            if pred_res is not None:
                pvar, pred_expr = pred_res
                prefix_vars.add(pvar)
            else:
                pred_expr = None

            type_expr = self._resolve_property_type(prop_key, prop_schema, extra_imports=extra_imports)
            desc = _clean_doc(prop_schema.get("description") or prop_schema.get("title"))
            fields.append(
                FieldIR(
                    python_name=py_name,
                    alias=prop_key,
                    predicate_expr=pred_expr,
                    type_annotation=type_expr,
                    description=desc,
                    is_required=prop_key in required,
                )
            )

        return ClassIR(
            name=class_name,
            docstring=doc,
            base_classes=base_classes or ["CdifBaseModel"],
            rdf_types=rdf_type_exprs,
            fields=fields,
            profile_uri=profile_uri,
            required_fields=required,
            any_of_required=any_of_required,
            is_mixin=is_mixin,
        )

    def _resolve_property_type(
        self,
        prop_name: str,
        schema: dict[str, Any],
        *,
        extra_imports: set[str],
    ) -> str:
        """Infer a flexible Python type expression compatible with JSON-LD & dartfx-rdf."""
        types_collected: list[str] = []

        def _add(t: str) -> None:
            if t not in types_collected:
                types_collected.append(t)

        def _collect(node: Any) -> None:
            if not isinstance(node, dict):
                return
            if "$ref" in node:
                ref = node["$ref"].rsplit("/", 1)[-1]
                py_ref = _to_pascal_case(ref)
                if ref == "xsdDataType":
                    extra_imports.add("from dartfx.cdif.models.vocabularies import XsdDataType")
                    _add("XsdDataType")
                    _add("str")
                    return
                if ref in _CONSTRAINT_ONLY_DEFS:
                    return
                if py_ref in self.known_def_names:
                    _add(py_ref)
                if py_ref == "ObjectReference":
                    extra_imports.add("from rdflib import URIRef")
                    _add("str")
                    _add("URIRef")
                return
            if "anyOf" in node and "properties" not in node:
                for branch in node["anyOf"]:
                    _collect(branch)
                return
            if "oneOf" in node and "properties" not in node:
                for branch in node["oneOf"]:
                    _collect(branch)
                return
            if "allOf" in node:
                for branch in node["allOf"]:
                    _collect(branch)
                if prop_name == "prov:wasGeneratedBy" and "CdifProvActivity" in self.known_def_names:
                    _add("CdifProvActivity")
                return

            if "then" in node or "else" in node:
                if isinstance(node.get("then"), dict):
                    _collect(node["then"])
                if isinstance(node.get("else"), dict):
                    _collect(node["else"])
                return

            jtype = node.get("type")
            if jtype == "array" and "items" in node:
                _collect(node["items"])
                return
            if isinstance(jtype, list):
                for jt in jtype:
                    if jt == "string":
                        _add("str")
                    elif jt == "number":
                        _add("float")
                    elif jt == "integer":
                        _add("int")
                    elif jt == "boolean":
                        _add("bool")
                return
            if jtype == "string":
                _add("str")
                if node.get("format") == "uri":
                    extra_imports.add("from rdflib import URIRef")
                    _add("URIRef")
                return
            if jtype == "number":
                _add("float")
                _add("int")
                return
            if jtype == "integer":
                _add("int")
                return
            if jtype == "boolean":
                _add("bool")
                return
            if jtype == "object" or "properties" in node:
                props = node.get("properties", {})
                if "@list" in props:
                    _collect(props["@list"])
                    _add("dict[str, Any]")
                    return
                if set(props.keys()) <= {"@id"}:
                    if "ObjectReference" in self.known_def_names:
                        _add("ObjectReference")
                    extra_imports.add("from rdflib import URIRef")
                    _add("str")
                    _add("URIRef")
                    return
                rdf_types = _extract_rdf_types_from_schema(node)
                inline_name = self._inline_name_for(prop_name, rdf_types, node)
                if inline_name and inline_name in self.known_def_names:
                    _add(inline_name)
                else:
                    _add("dict[str, Any]")
                return

        _collect(schema)

        if not types_collected:
            types_collected = ["Any"]

        # Place more specific model classes before generic fallback types (ObjectReference, dict, str, URIRef)
        priority_tail = {"ObjectReference", "dict[str, Any]", "str", "URIRef", "float", "int", "bool", "Any"}
        models = [t for t in types_collected if t not in priority_tail]
        if prop_name == "schema:variableMeasured" and "CdifInstanceVariable" in self.known_def_names:
            if "CdifInstanceVariable" not in models:
                models.insert(0, "CdifInstanceVariable")
        tail = [t for t in types_collected if t in priority_tail]

        # Preserve order for tail: ObjectReference before dict before URIRef before str
        tail_order = ["ObjectReference", "dict[str, Any]", "URIRef", "str", "int", "float", "bool", "Any"]
        tail_sorted = sorted(tail, key=lambda x: tail_order.index(x) if x in tail_order else 99)
        ordered = models + tail_sorted

        scalar_expr = " | ".join(ordered)
        # In JSON-LD & RDF, single values and lists are both commonly encountered
        _ = (schema.get("type") == "array", prop_name)
        return f"{scalar_expr} | list[{scalar_expr}] | None"

    def _build_profile_modules(self) -> list[ModuleIR]:
        modules: list[ModuleIR] = []
        core_props: set[str] = set()
        discovery_props: set[str] = set()

        for spec in PROFILE_SPECS:
            schema = self.artifacts.schemas[spec.key]
            prefix_vars: set[str] = {"SCHEMA"}
            extra_imports: set[str] = set()

            if spec.key == "core":
                cls_ir = self._schema_to_class_ir(
                    class_name=spec.root_class_name or "CdifCoreDataset",
                    schema=schema,
                    prefix_vars=prefix_vars,
                    extra_imports=extra_imports,
                    base_classes=list(spec.base_classes),
                    profile_uri=spec.profile_uris[0],
                )
                core_props = {f.alias for f in cls_ir.fields}
                mod = self._make_profile_module(
                    spec, [cls_ir], prefix_vars, extra_imports, extra_exports=self._profile_def_exports(schema)
                )
                modules.append(mod)

            elif spec.key in {"discovery", "data_description", "provenance", "manifest"}:
                # Skip properties already defined on ancestor Dataset classes to avoid MRO/override conflicts
                skip = set(core_props)
                if spec.key == "data_description":
                    skip |= discovery_props

                if spec.key == "discovery":
                    comp = self.artifacts.composite_schemas.get("discovery_composite", {})
                    _, comp_req, comp_any_of = _collect_merged_properties(comp)
                else:
                    comp_req, comp_any_of = [], []

                mixin_fields_ir = self._schema_to_class_ir(
                    class_name=spec.mixin_class_name or f"Cdif{spec.key.title()}Mixin",
                    schema=schema,
                    prefix_vars=prefix_vars,
                    extra_imports=extra_imports,
                    base_classes=["CdifBaseModel"],
                    is_mixin=True,
                    skip_fields=skip,
                )

                if spec.key == "discovery":
                    discovery_props = {f.alias for f in mixin_fields_ir.fields}

                _, root_req, root_any_of = _collect_merged_properties(schema)
                dataset_ir = ClassIR(
                    name=spec.root_class_name or f"Cdif{spec.key.title()}Dataset",
                    docstring=spec.description,
                    base_classes=list(spec.base_classes),
                    rdf_types=["SCHEMA.Dataset"],
                    fields=[],
                    profile_uri=spec.profile_uris[0],
                    required_fields=comp_req
                    or root_req
                    or [
                        "@id",
                        "@type",
                        "@context",
                        "schema:name",
                        "schema:identifier",
                        "schema:dateModified",
                        "schema:subjectOf",
                    ],
                    any_of_required=comp_any_of
                    or root_any_of
                    or [
                        ["schema:license", "schema:conditionsOfAccess"],
                        ["schema:url", "schema:distribution"],
                    ],
                )
                if "CdifCoreDataset" in spec.base_classes:
                    extra_imports.add("from dartfx.cdif.models.profiles.core import CdifCoreDataset")
                if "CdifDiscoveryDataset" in spec.base_classes:
                    extra_imports.add("from dartfx.cdif.models.profiles.discovery import CdifDiscoveryDataset")

                mod = self._make_profile_module(
                    spec,
                    [mixin_fields_ir, dataset_ir],
                    prefix_vars,
                    extra_imports,
                    extra_exports=self._profile_def_exports(schema),
                )
                modules.append(mod)

            elif spec.key == "data_structure":
                # Re-exports DDI-CDI structural component classes from common.py
                mod = self._make_profile_module(
                    spec,
                    [],
                    set(),
                    set(),
                    extra_exports=self._profile_def_exports(schema)
                    + ["DataStructure", "DimensionalDataStructure", "LongDataStructure", "WideDataStructure"],
                )
                modules.append(mod)

            elif spec.key == "codelist":
                cls_ir = self._schema_to_class_ir(
                    class_name=spec.root_class_name or "CdifCodelist",
                    schema=schema,
                    prefix_vars=prefix_vars,
                    extra_imports=extra_imports,
                    base_classes=["CdifBaseModel"],
                    profile_uri=spec.profile_uris[0],
                )
                mod = self._make_profile_module(
                    spec,
                    [cls_ir],
                    prefix_vars,
                    extra_imports,
                    extra_exports=["CdifCodelistConcept"],
                )
                modules.append(mod)

            elif spec.key == "complete":
                _, comp_req, comp_any_of = _collect_merged_properties(schema)
                dataset_ir = ClassIR(
                    name=spec.root_class_name or "CdifCompleteDataset",
                    docstring=spec.description,
                    base_classes=list(spec.base_classes),
                    rdf_types=["SCHEMA.Dataset"],
                    fields=[],
                    profile_uri=spec.profile_uris[0],
                    required_fields=comp_req,
                    any_of_required=comp_any_of,
                )
                extra_imports.update(
                    {
                        "from dartfx.cdif.models.profiles.datadescription import CdifDataDescriptionDataset",
                        "from dartfx.cdif.models.profiles.manifest import CdifManifestMixin",
                        "from dartfx.cdif.models.profiles.provenance import CdifProvenanceMixin",
                    }
                )
                mod = self._make_profile_module(
                    spec,
                    [dataset_ir],
                    prefix_vars,
                    extra_imports,
                    extra_exports=self._profile_def_exports(schema),
                )
                modules.append(mod)

        return modules

    def _profile_def_exports(self, schema: dict[str, Any]) -> list[str]:
        exports: list[str] = []
        for raw_name in schema.get("$defs", {}):
            if raw_name in {"xsdDataType"} or raw_name in _CONSTRAINT_ONLY_DEFS:
                continue
            py_name = _to_pascal_case(raw_name)
            if py_name not in exports:
                exports.append(py_name)
        return exports

    def _make_profile_module(
        self,
        spec: ProfileSpec,
        classes: list[ClassIR],
        prefix_vars: set[str],
        extra_imports: set[str],
        extra_exports: list[str] | None = None,
    ) -> ModuleIR:
        exports = [c.name for c in classes]
        common_imports: list[str] = []
        if extra_exports:
            valid_common = [e for e in extra_exports if e not in exports]
            if valid_common:
                common_imports = sorted(set(valid_common))
                exports.extend(common_imports)

        # Also check any common classes referenced in field annotations of `classes`
        referenced_common: set[str] = set(common_imports)
        for cls in classes:
            for f in cls.fields:
                for token in re.findall(r"\b[A-Z][A-Za-z0-9_]+\b", f.type_annotation):
                    if token in self.known_def_names and token not in {c.name for c in classes}:
                        referenced_common.add(token)

        final_imports = set(extra_imports)
        if referenced_common:
            joined = ", ".join(sorted(referenced_common))
            final_imports.add(f"from dartfx.cdif.models.common import {joined}")

        return ModuleIR(
            name=spec.module_name,
            rel_path=f"profiles/{spec.module_name}.py",
            docstring=spec.description,
            prefix_vars=prefix_vars,
            extra_imports=sorted(final_imports),
            classes=classes,
            exports=sorted(set(exports)),
        )


def resolve_modules(artifacts: LoadedArtifacts) -> list[ModuleIR]:
    """Resolve loaded CDIF schemas and vocabularies into ``ModuleIR`` objects."""
    return _SchemaResolver(artifacts).resolve_all()


__all__ = ["resolve_modules"]
