"""Intermediate Representation (IR) data structures for the CDIF code generator."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EnumIR:
    """Represents a generated ``StrEnum`` controlled vocabulary."""

    name: str
    docstring: str = ""
    values: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class TypeAliasIR:
    """Represents a module-level Python type alias."""

    name: str
    target_expr: str
    docstring: str = ""


@dataclass
class FieldIR:
    """Represents a Pydantic + ``RdfProperty`` model field."""

    python_name: str
    alias: str
    predicate_expr: str | None
    type_annotation: str
    description: str = ""
    is_required: bool = False
    datatype_expr: str | None = None


@dataclass
class ClassIR:
    """Represents a generated ``CdifBaseModel`` class or profile mixin."""

    name: str
    docstring: str = ""
    base_classes: list[str] = field(default_factory=lambda: ["CdifBaseModel"])
    rdf_types: list[str] = field(default_factory=list)
    fields: list[FieldIR] = field(default_factory=list)
    profile_uri: str | None = None
    required_fields: list[str] = field(default_factory=list)
    any_of_required: list[list[str]] = field(default_factory=list)
    is_mixin: bool = False
    forbid_extra: bool = False


@dataclass
class ModuleIR:
    """Represents a Python module to emit under ``src/dartfx/cdif/models/``."""

    name: str
    rel_path: str
    docstring: str = ""
    prefix_vars: set[str] = field(default_factory=set)
    extra_imports: list[str] = field(default_factory=list)
    enums: list[EnumIR] = field(default_factory=list)
    type_aliases: list[TypeAliasIR] = field(default_factory=list)
    classes: list[ClassIR] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)
